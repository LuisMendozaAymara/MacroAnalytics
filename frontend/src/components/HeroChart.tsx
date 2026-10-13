'use client'

import { useMemo, useState } from 'react'
import { areaY, defineChart, lineY } from '@tanstack/charts'
import { scaleUtc } from 'd3-scale'
import {
  linearTrend,
  movingAverage,
  periodsPerYear,
  rebaseBase100,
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
  { key: 'base100', label: 'Índice 100', hint: 'Reindexado a 100 al inicio del rango' },
]

const MA_OPTIONS = [0, 3, 6, 12]

export default function HeroChart({ main, controls }: Props) {
  const ppy = periodsPerYear(main.frequency)
  const [selectedTransform, setTransform] = useState<TransformKind>('level')
  const [selectedMa, setMaWindow] = useState(0)
  const [selectedTrend, setShowTrend] = useState(false)
  const [rangeYears, setRangeYears] = useState<number | 'max'>('max')

  // Solo cuentan las opciones que el perfil muestra (p. ej. tras cambiar de perfil).
  const transforms = TRANSFORMS.filter(t => controls.includes(t.key))
  const transform = transforms.some(t => t.key === selectedTransform) ? selectedTransform : 'level'
  const showMa = controls.includes('ma')
  const maWindow = showMa ? selectedMa : 0
  const showTrendToggle = controls.includes('trend')
  const showTrend = showTrendToggle && selectedTrend

  const rangeButtons = useMemo(() => {
    const totalYears = main.dates.length / ppy
    const opts: (number | 'max')[] = []
    for (const y of [1, 3, 5, 10]) {
      if (totalYears > y) opts.push(y)
    }
    opts.push('max')
    return opts
  }, [main.dates.length, ppy])

  const chart = useMemo(() => {
    const isBar = transform === 'mom' || transform === 'yoy'

    const fullTransformed = transformSeries(
      main.values,
      transform === 'base100' ? 'level' : transform,
      ppy,
      main.isPct,
    )

    const count = rangeYears === 'max' ? main.dates.length : Math.min(main.dates.length, rangeYears * ppy)
    const start = main.dates.length - count

    // Se conservan todas las fechas (también las nulas) para que la media móvil y
    // la tendencia queden alineadas; cada serie descarta luego sus propios huecos.
    const dates = main.dates.slice(start)
    let values = fullTransformed.slice(start)
    if (transform === 'base100') values = rebaseBase100(values)

    const ma = maWindow > 1 ? movingAverage(values, maWindow) : null
    const trend = showTrend ? linearTrend(values) : null

    // Cada fila ocupa su período: de su fecha a la siguiente de la lista completa.
    const rows = toTimeRows(dates, values)
    const maRows = ma ? toTimeRows(dates, ma) : null
    const trendRows = trend ? toTimeRows(dates, trend) : null
    // Las barras llegan al fin del último período; nunca es un rango de ancho cero.
    const extent = timeExtent(rows, { includeEnd: isBar })

    return { isBar, rows, maRows, trendRows, extent, periods: dates.length }
  }, [main, transform, ppy, rangeYears, maWindow, showTrend])

  // Zoom (Ctrl+rueda / arrastre); se descarta al cambiar de serie, rango o transformación.
  const zoom = useTimeZoom(chart.extent, `${main.code}|${rangeYears}|${transform}`, 'Zoom temporal del gráfico')

  const yTitle = useMemo(() => {
    if (transform === 'base100') return 'Índice (100 = inicio)'
    if (transform === 'mom') return main.isPct ? 'Puntos porcentuales' : 'Var. % período'
    if (transform === 'yoy') return main.isPct ? 'Puntos porcentuales' : 'Var. % interanual'
    return main.unit || 'Valor'
  }, [transform, main.isPct, main.unit])

  const lineColor = transform === 'base100' ? PALETTE.violet : PALETTE.blue
  const maLabel = `Media móvil ${maWindow}`

  const definition = useMemo(() => {
    const { rows, maRows, trendRows } = chart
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

    const marks = chart.isBar
      ? [
          ...signedBarMarks(rows, { x: r => r.date, x1: r => r.date, x2: r => r.end }, { id: 'bars' }),
          ...overlays,
        ]
      : [
          areaY(rows, {
            id: areaId('main'), x: 'date', y1: areaBaseline(rows.map(r => r.value)), y2: 'value',
            fill: 'url(#hero-fill)', fillOpacity: 1, curve: SMOOTH,
          }),
          lineY(rows, { id: 'main', x: 'date', y: 'value', stroke: lineColor, strokeWidth: 2.25, curve: SMOOTH }),
          ...overlays,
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
  }, [chart, zoom.domain, zoom.controls, yTitle, lineColor, main.name, maLabel])

  const legend: LegendItem[] = [
    { label: main.name, color: chart.isBar ? PALETTE.green : lineColor, kind: chart.isBar ? 'box' : 'line' },
    ...(chart.maRows ? [{ label: maLabel, color: PALETTE.amber, kind: 'dash' as const }] : []),
    ...(chart.trendRows ? [{ label: 'Tendencia', color: PALETTE.violet, kind: 'dash' as const }] : []),
  ]

  return (
    <div className="card overflow-hidden">
      {/* Controles */}
      <div className="px-3 py-2.5 border-b border-bcrp-dark-border bg-bcrp-dark-elevated/40 flex flex-wrap items-center gap-x-4 gap-y-2">
        {/* Rango temporal */}
        <div className="flex items-center gap-1">
          {rangeButtons.map(r => (
            <SegmentedButton key={String(r)} tone="cyan" active={rangeYears === r} onClick={() => setRangeYears(r)}>
              {r === 'max' ? 'MÁX' : `${r}A`}
            </SegmentedButton>
          ))}
        </div>

        <div className="h-4 w-px bg-bcrp-dark-border hidden sm:block" />

        {/* Transformaciones */}
        <div className="flex items-center gap-1 flex-wrap">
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
            <div className="flex items-center gap-1">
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
          items={legend.length > 1 ? legend : []}
          trailing={<ZoomHint isZoomed={zoom.isZoomed} onReset={zoom.reset} />}
        />
        <AnimatedChart
          definition={definition}
          height={440}
          ariaLabel={`${main.name}: ${yTitle}`}
          ariaDescription={`Serie ${main.code}, ${chart.periods} períodos`}
        />
      </div>
    </div>
  )
}
