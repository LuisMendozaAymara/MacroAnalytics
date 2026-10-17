'use client'

import { useMemo, useState } from 'react'
import { defineChart, lineY } from '@tanstack/charts'
import { scaleUtc } from 'd3-scale'
import type { MainSeries } from '@/lib/seriesAnalytics'
import {
  CHART_COLORS,
  CHART_THEME,
  SMOOTH,
  cleanAxis,
  dateGroupTooltip,
  formatMonthYear,
  seriesColor,
  timeExtent,
  toTimeRows,
  valueScale,
  type TimeRow,
} from '@/lib/chartTheme'
import AnimatedChart from '@/components/charts/AnimatedChart'
import ChartLegend from '@/components/charts/ChartLegend'
import SegmentedButton from '@/components/charts/SegmentedButton'
import { useTimeZoom, ZoomHint } from '@/components/charts/useTimeZoom'
import { COMPARISON_VIEW_ID, useLinkedViews, useSharedTimeWindow } from '@/components/charts/LinkedViewsContext'
import { rowsInDomain, timeCrosshair, windowDomain } from '@/components/charts/linkedTime'

interface CompTrace {
  id: string
  name: string
  color: string
  rows: TimeRow[]
}

interface Props {
  series: MainSeries[]
}

/** Índice 100 con base en el primer valor (≠ 0) desde `from`: sigue al periodo seleccionado. */
function rebaseRowsFrom(rows: readonly TimeRow[], from: Date): TimeRow[] {
  const base = rows.find(r => r.date.getTime() >= from.getTime() && r.value !== 0)?.value
  if (base === undefined) return rows.slice()
  return rows.map(r => ({ ...r, value: (r.value / base) * 100 }))
}

export default function ComparisonChart({ series }: Props) {
  const sameUnit = useMemo(
    () => series.every(s => s.unit === series[0].unit),
    [series],
  )
  const [mode, setMode] = useState<'level' | 'base100'>(sameUnit ? 'level' : 'base100')
  const [active, setActive] = useState<Set<number>>(
    () => new Set(series.map((_, i) => i).slice(0, Math.min(series.length, 4))),
  )

  const toggle = (i: number) =>
    setActive(prev => {
      const next = new Set(prev)
      if (next.has(i)) {
        if (next.size > 1) next.delete(i)
      } else {
        next.add(i)
      }
      return next
    })

  // Series activas en nivel; el Índice 100 se calcula después, con base en el
  // inicio del periodo seleccionado.
  const levelTraces = useMemo<CompTrace[]>(() => {
    return series
      .map((s, i) => ({ s, i }))
      .filter(({ i }) => active.has(i))
      .map(({ s, i }) => ({
        id: `s${i}`,
        name: s.name.length > 42 ? `${s.name.slice(0, 42)}…` : s.name,
        // Color estable según la posición de la serie, no según cuáles estén activas.
        color: seriesColor(i),
        // La línea une los puntos válidos: los períodos sin dato se omiten.
        rows: toTimeRows(s.dates, s.values),
      }))
  }, [series, active])

  // Extensión temporal común a las series activas (nunca de ancho cero, aunque
  // todas tengan una sola fecha).
  const allRows = useMemo(() => levelTraces.flatMap(t => t.rows), [levelTraces])
  const extent = useMemo(() => timeExtent(allRows), [allRows])

  // Periodo compartido con el resto de la página; el zoom (Ctrl+rueda / arrastre)
  // lo actualiza al soltar.
  const linked = useLinkedViews()
  const [timeWindow] = useSharedTimeWindow()
  const committed = useMemo(() => windowDomain(allRows, timeWindow), [allRows, timeWindow])

  const traces = useMemo<CompTrace[]>(
    () =>
      mode === 'base100'
        ? levelTraces.map(t => ({ ...t, rows: rebaseRowsFrom(t.rows, committed[0]) }))
        : levelTraces,
    [levelTraces, mode, committed],
  )
  const zoom = useTimeZoom(extent, committed, 'Zoom temporal de la comparación', allRows.length)
  const cursorBinding = linked?.cursorBinding

  const yTitle = mode === 'base100' ? 'Índice (100 = inicio del periodo)' : series[0]?.unit || 'Valor'

  const definition = useMemo(() => {
    const labels: Record<string, string> = {}
    for (const t of traces) labels[t.id] = t.name

    return defineChart({
      marks: [
        ...traces.map(t =>
          lineY(rowsInDomain(t.rows, zoom.domain), {
            id: t.id, x: 'date', y: 'value', stroke: t.color, strokeWidth: 2, curve: SMOOTH,
          }),
        ),
        timeCrosshair(),
      ],
      scales: {
        x: {
          scale: scaleUtc().domain([zoom.domain[0], zoom.domain[1]]),
          axis: cleanAxis({ format: formatMonthYear }),
        },
        y: valueScale({ label: yTitle }),
      },
      controls: zoom.controls,
      cursor: cursorBinding,
      clip: true,
      // Tooltip único por fecha con una fila por serie activa.
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: dateGroupTooltip(labels),
    })
  }, [traces, zoom.domain, zoom.controls, cursorBinding, yTitle])

  return (
    <section
      id={COMPARISON_VIEW_ID}
      tabIndex={-1}
      aria-label="Comparación de indicadores"
      className="card overflow-hidden scroll-mt-24 focus:outline-none focus-visible:ring-1 focus-visible:ring-bcrp-blue"
    >
      <div className="px-3 py-2.5 border-b border-bcrp-dark-border bg-bcrp-dark-elevated/40 flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-bcrp-teal mr-auto">
          Comparación de indicadores
        </span>
        <div className="flex items-center gap-1">
          <SegmentedButton
            tone="teal"
            active={mode === 'level'}
            onClick={() => setMode('level')}
            title={sameUnit ? undefined : 'Los indicadores tienen unidades distintas; usa Índice 100 para comparar'}
          >
            Nivel
          </SegmentedButton>
          <SegmentedButton tone="teal" active={mode === 'base100'} onClick={() => setMode('base100')}>
            Índice 100
          </SegmentedButton>
        </div>
      </div>

      {/* Selector de series */}
      <div className="px-3 py-2 border-b border-bcrp-dark-border/60 flex flex-wrap gap-1.5">
        {series.map((s, i) => {
          const on = active.has(i)
          const color = seriesColor(i)
          return (
            <button
              key={`${s.code}-${i}`}
              type="button"
              onClick={() => toggle(i)}
              className={`px-2 py-1 text-[11px] rounded-card border transition-colors flex items-center gap-1.5 ${
                on ? 'text-bcrp-dark-text' : 'text-bcrp-dark-subtle'
              }`}
              style={{
                borderColor: on ? color : CHART_COLORS.grid,
                backgroundColor: on ? `${color}1f` : 'transparent',
              }}
              title={s.name}
            >
              <span
                className="h-2 w-2 rounded-full shrink-0"
                style={{ backgroundColor: on ? color : CHART_COLORS.gray }}
              />
              <span className="max-w-[220px] truncate">{s.name}</span>
            </button>
          )
        })}
      </div>

      <div className="p-2 text-bcrp-dark-text">
        <ChartLegend
          items={traces.map(t => ({ label: t.name, color: t.color, kind: 'line' as const }))}
          trailing={<ZoomHint isZoomed={zoom.isZoomed} onReset={zoom.reset} />}
        />
        <AnimatedChart
          definition={definition}
          height={420}
          ariaLabel={`Comparación de indicadores: ${yTitle}`}
          ariaDescription={`${traces.length} series: ${traces.map(t => t.name).join(', ')}`}
        />
      </div>
    </section>
  )
}
