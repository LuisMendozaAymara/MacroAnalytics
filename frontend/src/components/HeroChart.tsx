'use client'

import { useMemo, useState } from 'react'
import { areaY, defineChart, lineY } from '@tanstack/charts'
import { scaleUtc } from 'd3-scale'
import {
  linearTrend,
  movingAverage,
  periodsPerYear,
  transformSeries,
  type MainSeries,
  type TransformKind,
} from '@/lib/seriesAnalytics'
import {
  CHART_COLORS as PALETTE,
  CHART_THEME,
  SMOOTH,
  areaBaseline,
  areaId,
  cleanAxis,
  dateGroupTooltip,
  formatMonthYear,
  parseSeriesDate,
  signedBarMarks,
  timeExtent,
  toTimeRows,
  valueScale,
  verticalGradient,
} from '@/lib/chartTheme'
import AnimatedChart from '@/components/charts/AnimatedChart'
import ChartLegend, { type LegendItem } from '@/components/charts/ChartLegend'
import SegmentedButton from '@/components/charts/SegmentedButton'
import { useTimeZoom, ZoomHint } from '@/components/charts/useTimeZoom'
import { HERO_VIEW_ID, useLinkedViews, useSharedTimeWindow } from '@/components/charts/LinkedViewsContext'
import { formatWindow, rowsInDomain, sameWindow, timeCrosshair, windowDomain, type TimeWindow } from '@/components/charts/linkedTime'
import type { HeroControl } from '@/lib/learningProfile'

interface Props {
  main: MainSeries
  /** Controles visibles según el perfil; los botones de rango se muestran siempre. */
  controls: readonly HeroControl[]
}

const TRANSFORMS: { key: TransformKind; label: string; hint: string }[] = [
  { key: 'level', label: 'Nivel', hint: 'Valores originales' },
  { key: 'mom', label: 'Var. período', hint: 'Cambio respecto al período anterior' },
  { key: 'yoy', label: 'Var. interanual', hint: 'Cambio respecto a 12 meses atrás' },
  { key: 'base100', label: 'Índice 100', hint: 'Reindexado a 100 al inicio del periodo seleccionado' },
]

const MA_OPTIONS = [0, 3, 6, 12]

/** Atajos de periodo (años); "MÁX" quita el filtro. */
const RANGE_YEARS = [1, 3, 5, 10] as const

/**
 * Índice 100 con base en el primer valor válido (≠ 0) desde `fromMs`: el
 * reindexado sigue al periodo seleccionado, no al inicio de toda la serie.
 */
function rebaseFrom(values: readonly (number | null)[], dates: readonly (Date | null)[], fromMs: number): (number | null)[] {
  let base: number | null = null
  for (let i = 0; i < values.length; i++) {
    const v = values[i]
    const d = dates[i]
    if (d && d.getTime() >= fromMs && v !== null && v !== 0) {
      base = v
      break
    }
  }
  if (base === null) return values.slice()
  const b = base
  return values.map(v => (v === null ? null : (v / b) * 100))
}

export default function HeroChart({ main, controls }: Props) {
  const ppy = periodsPerYear(main.frequency)
  const linked = useLinkedViews()
  const [timeWindow, setTimeWindow] = useSharedTimeWindow()
  const [selectedTransform, setTransform] = useState<TransformKind>('level')
  const [selectedMa, setMaWindow] = useState(0)
  const [selectedTrend, setShowTrend] = useState(false)

  // Solo cuentan las opciones que el perfil muestra (p. ej. tras cambiar de perfil).
  const transforms = TRANSFORMS.filter(t => controls.includes(t.key))
  const transform = transforms.some(t => t.key === selectedTransform) ? selectedTransform : 'level'
  const showMa = controls.includes('ma')
  const maWindow = showMa ? selectedMa : 0
  const showTrendToggle = controls.includes('trend')
  const showTrend = showTrendToggle && selectedTrend
  const isBar = transform === 'mom' || transform === 'yoy'

  const parsedDates = useMemo(() => main.dates.map(parseSeriesDate), [main.dates])

  // Atajos de periodo: los últimos N años de la serie, como ventana compartida.
  const presets = useMemo(() => {
    const known = parsedDates.filter((d): d is Date => d !== null)
    const last = known[known.length - 1]
    const totalYears = main.dates.length / ppy
    const out: { years: number; window: TimeWindow }[] = []
    if (!last) return out
    for (const years of RANGE_YEARS) {
      if (totalYears <= years) continue
      const start = known[Math.max(0, known.length - years * ppy)]
      out.push({ years, window: { start, end: last } })
    }
    return out
  }, [parsedDates, main.dates.length, ppy])

  // Serie transformada completa (antes del reindexado): las fechas no cambian.
  const base = useMemo(() => {
    const values = transformSeries(main.values, transform === 'base100' ? 'level' : transform, ppy, main.isPct)
    const rows = toTimeRows(main.dates, values)
    // Las barras llegan al fin del último período; nunca es un rango de ancho cero.
    return { values, rows, extent: timeExtent(rows, { includeEnd: isBar }) }
  }, [main, transform, ppy, isBar])

  // Dominio confirmado por la ventana compartida (zoom, línea de tiempo o atajo).
  const committed = useMemo(
    () => windowDomain(base.rows, timeWindow, { includeEnd: isBar }),
    [base.rows, timeWindow, isBar],
  )

  const chart = useMemo(() => {
    const fromMs = committed[0].getTime()
    const toMs = committed[1].getTime()
    const values = transform === 'base100' ? rebaseFrom(base.values, parsedDates, fromMs) : base.values
    // Media móvil sobre toda la serie (el inicio del periodo conserva su historia);
    // tendencia ajustada solo al periodo seleccionado.
    const ma = maWindow > 1 ? movingAverage(values, maWindow) : null
    let trend: (number | null)[] | null = null
    if (showTrend) {
      const inside = values.map((v, i) => {
        const d = parsedDates[i]
        return d && d.getTime() >= fromMs && d.getTime() <= toMs ? v : null
      })
      trend = linearTrend(inside).map((v, i) => (inside[i] === null ? null : v))
    }
    return {
      rows: transform === 'base100' ? toTimeRows(main.dates, values) : base.rows,
      maRows: ma ? toTimeRows(main.dates, ma) : null,
      trendRows: trend ? toTimeRows(main.dates, trend) : null,
    }
  }, [base, committed, transform, parsedDates, main.dates, maWindow, showTrend])

  // Zoom (Ctrl+rueda / arrastre): al soltar, la ventana pasa a ser la de toda la página.
  const zoom = useTimeZoom(base.extent, committed, 'Zoom temporal del gráfico principal', base.rows.length)

  const yTitle = useMemo(() => {
    if (transform === 'base100') return 'Índice (100 = inicio del periodo)'
    if (transform === 'mom') return main.isPct ? 'Puntos porcentuales' : 'Var. % período'
    if (transform === 'yoy') return main.isPct ? 'Puntos porcentuales' : 'Var. % interanual'
    return main.unit || 'Valor'
  }, [transform, main.isPct, main.unit])

  const lineColor = transform === 'base100' ? PALETTE.violet : PALETTE.blue
  const maLabel = `Media móvil ${maWindow}`
  const cursorBinding = linked?.cursorBinding

  // Filas visibles: la escala y se ajusta al periodo que se ve.
  const visible = useMemo(() => {
    const opts = { includeEnd: isBar }
    return {
      rows: rowsInDomain(chart.rows, zoom.domain, opts),
      maRows: chart.maRows ? rowsInDomain(chart.maRows, zoom.domain, opts) : null,
      trendRows: chart.trendRows ? rowsInDomain(chart.trendRows, zoom.domain, opts) : null,
    }
  }, [chart, zoom.domain, isBar])

  const definition = useMemo(() => {
    const { rows, maRows, trendRows } = visible
    const overlays = [
      ...(maRows
        ? [lineY(maRows, {
            id: 'ma', x: 'date', y: 'value', stroke: PALETTE.amber, strokeWidth: 1.75, strokeDasharray: '2 4', curve: SMOOTH,
          })]
        : []),
      ...(trendRows
        ? [lineY(trendRows, {
            id: 'trend', x: 'date', y: 'value', stroke: PALETTE.violet, strokeWidth: 1.5, strokeDasharray: '6 4',
          })]
        : []),
    ]

    const marks = isBar
      ? [
          ...signedBarMarks(rows, { x: r => r.date, x1: r => r.date, x2: r => r.end }, { id: 'bars' }),
          ...overlays,
          timeCrosshair(),
        ]
      : [
          areaY(rows, {
            id: areaId('main'), x: 'date', y1: areaBaseline(rows.map(r => r.value)), y2: 'value',
            fill: 'url(#hero-fill)', fillOpacity: 1, curve: SMOOTH,
          }),
          lineY(rows, { id: 'main', x: 'date', y: 'value', stroke: lineColor, strokeWidth: 2.25, curve: SMOOTH }),
          ...overlays,
          timeCrosshair(),
        ]

    // Área, línea y barras son la misma serie: una sola fila en el tooltip.
    const mainLabel = { label: main.name, series: 'main' }

    return defineChart({
      marks,
      scales: {
        x: {
          scale: scaleUtc().domain([zoom.domain[0], zoom.domain[1]]),
          axis: cleanAxis({ format: formatMonthYear }),
        },
        y: valueScale({ label: yTitle }),
      },
      controls: zoom.controls,
      cursor: cursorBinding,
      gradients: [verticalGradient('hero-fill', lineColor)],
      clip: true,
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: dateGroupTooltip({
        main: { ...mainLabel, color: lineColor },
        'bars-up': mainLabel,
        'bars-down': mainLabel,
        ma: maLabel,
        trend: 'Tendencia',
      }),
    })
  }, [visible, isBar, zoom.domain, zoom.controls, cursorBinding, yTitle, lineColor, main.name, maLabel])

  const legend: LegendItem[] = [
    { label: main.name, color: isBar ? PALETTE.green : lineColor, kind: isBar ? 'box' : 'line' },
    ...(chart.maRows ? [{ label: maLabel, color: PALETTE.amber, kind: 'dash' as const }] : []),
    ...(chart.trendRows ? [{ label: 'Tendencia', color: PALETTE.violet, kind: 'dash' as const }] : []),
  ]

  const periodText = timeWindow ? formatWindow({ start: committed[0], end: committed[1] }) : null

  return (
    <section
      id={HERO_VIEW_ID}
      ref={linked?.registerHero}
      tabIndex={-1}
      aria-label={`Gráfico principal: ${main.name}`}
      className="card overflow-hidden scroll-mt-24 focus:outline-none focus-visible:ring-1 focus-visible:ring-bcrp-blue"
    >
      {/* Controles */}
      <div className="px-3 py-2.5 border-b border-bcrp-dark-border bg-bcrp-dark-elevated/40 flex flex-wrap items-center gap-x-4 gap-y-2">
        {/* Periodo (compartido con todos los gráficos de tiempo) */}
        <div className="flex items-center gap-1" role="group" aria-label="Periodo">
          {presets.map(p => (
            <SegmentedButton
              key={p.years}
              tone="cyan"
              active={sameWindow(timeWindow, p.window)}
              onClick={() => setTimeWindow(p.window)}
              title={`Últimos ${p.years} ${p.years === 1 ? 'año' : 'años'} en todos los gráficos`}
            >
              {`${p.years}A`}
            </SegmentedButton>
          ))}
          <SegmentedButton
            tone="cyan"
            active={timeWindow === null}
            onClick={() => setTimeWindow(null)}
            title="Todo el rango disponible"
          >
            MÁX
          </SegmentedButton>
        </div>

        <div className="h-4 w-px bg-bcrp-dark-border hidden sm:block" />

        {/* Transformaciones */}
        <div className="flex items-center gap-1 flex-wrap" role="group" aria-label="Transformación">
          {transforms.map(t => (
            <SegmentedButton
              key={t.key}
              tone="blue"
              active={transform === t.key}
              onClick={() => setTransform(t.key)}
              title={t.hint}
            >
              {t.label}
            </SegmentedButton>
          ))}
        </div>

        {showMa && (
          <>
            <div className="h-4 w-px bg-bcrp-dark-border hidden sm:block" />

            {/* Media móvil */}
            <div className="flex items-center gap-1" role="group" aria-label="Media móvil">
              <span className="text-[10px] text-bcrp-dark-subtle uppercase tracking-wide">MM</span>
              {MA_OPTIONS.map(w => (
                <SegmentedButton key={w} tone="amber" active={maWindow === w} onClick={() => setMaWindow(w)}>
                  {w === 0 ? 'Off' : w}
                </SegmentedButton>
              ))}
            </div>
          </>
        )}

        {/* Tendencia */}
        {showTrendToggle && (
          <SegmentedButton
            tone="violet"
            outlined
            className="ml-auto"
            active={showTrend}
            onClick={() => setShowTrend(v => !v)}
          >
            Tendencia
          </SegmentedButton>
        )}
      </div>

      {/* Gráfico */}
      <div className="p-2 text-bcrp-dark-text">
        <ChartLegend
          items={legend.length > 1 || periodText ? legend : []}
          trailing={
            <>
              {periodText && <span className="text-bcrp-cyan tabular-nums">{periodText}</span>}
              <ZoomHint isZoomed={zoom.isZoomed} onReset={zoom.reset} />
            </>
          }
        />
        <AnimatedChart
          definition={definition}
          height={440}
          ariaLabel={`${main.name}: ${yTitle}`}
          ariaDescription={`Serie ${main.code}, ${visible.rows.length} períodos visibles${periodText ? ` (${periodText})` : ''}. Clic o Enter fija la fecha en todos los gráficos.`}
        />
      </div>
    </section>
  )
}
