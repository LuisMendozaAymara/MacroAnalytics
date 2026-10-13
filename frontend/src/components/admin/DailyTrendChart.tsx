'use client'

import { useMemo } from 'react'
import { areaY, defineChart, lineY } from '@tanstack/charts'
import { scaleUtc } from 'd3-scale'
import {
  CHART_COLORS,
  CHART_THEME,
  SMOOTH,
  cleanAxis,
  dateGroupTooltip,
  formatDayMonth,
  formatFullDay,
  formatNumber,
  parseSeriesDate,
  timeExtent,
  valueScale,
  verticalGradient,
} from '@/lib/chartTheme'
import AnimatedChart from '@/components/charts/AnimatedChart'
import ChartLegend, { type LegendItem } from '@/components/charts/ChartLegend'
import { EmptyChart } from './ui'

interface DailyTrendRow {
  date: Date
  queries: number
  rag: number
  web: number
}

/** Series de la tendencia diaria: markId, etiqueta, color y trazo. */
const TREND_SERIES = [
  { id: 'queries', label: 'Consultas', color: CHART_COLORS.blue, dashed: false },
  { id: 'rag', label: 'Con contexto', color: CHART_COLORS.teal, dashed: false },
  { id: 'web', label: 'Con web', color: CHART_COLORS.violet, dashed: true },
] as const

const TREND_LEGEND: LegendItem[] = TREND_SERIES.map(s => ({
  label: s.label,
  color: s.color,
  kind: s.dashed ? 'dash' : 'line',
}))

/**
 * Tooltip por día con una fila por serie. El área de "Consultas" comparte serie
 * con su línea (si el puntero cae dentro del relleno, el foco es el área).
 */
const TREND_TOOLTIP = dateGroupTooltip(
  {
    ...Object.fromEntries(TREND_SERIES.map(s => [s.id, { label: s.label, series: s.id, color: s.color }])),
    'queries-area': { label: TREND_SERIES[0].label, series: TREND_SERIES[0].id, color: TREND_SERIES[0].color },
  },
  {
    digits: 0,
    title: formatFullDay,
  },
)

/** Filas válidas de la API: se descartan las de fecha ilegible. */
function toTrendRows(trends: readonly Record<string, unknown>[]): DailyTrendRow[] {
  return trends.flatMap(r => {
    const date = parseSeriesDate(String(r.date))
    return date
      ? [{ date, queries: Number(r.queries), rag: Number(r.rag_queries), web: Number(r.web_queries ?? 0) }]
      : []
  })
}

/** Tendencia diaria de consultas: total (área + línea), con contexto documental y con web. */
export default function DailyTrendChart({ trends }: { trends: readonly Record<string, unknown>[] }) {
  const rows = useMemo(() => toTrendRows(trends), [trends])

  const definition = useMemo(
    () =>
      defineChart({
        marks: [
          areaY(rows, {
            id: 'queries-area',
            x: 'date',
            y1: () => 0,
            y2: 'queries',
            fill: 'url(#daily-queries-fill)',
            fillOpacity: 1,
            curve: SMOOTH,
          }),
          ...TREND_SERIES.map(s =>
            lineY(rows, {
              id: s.id,
              x: 'date',
              y: s.id,
              stroke: s.color,
              strokeWidth: s.id === 'queries' ? 2.25 : 1.75,
              strokeDasharray: s.dashed ? '4 4' : undefined,
              curve: SMOOTH,
            }),
          ),
        ],
        scales: {
          // timeExtent abre un margen si solo hay un día, para que el eje no colapse.
          x: { scale: scaleUtc().domain(timeExtent(rows)), axis: cleanAxis<Date>({ format: formatDayMonth }) },
          y: valueScale({ format: v => formatNumber(v, 0) }),
        },
        gradients: [verticalGradient('daily-queries-fill', CHART_COLORS.blue)],
        focus: 'group-x',
        theme: CHART_THEME,
        tooltip: TREND_TOOLTIP,
      }),
    [rows],
  )

  if (rows.length === 0) return <EmptyChart message="Sin datos históricos aún" minHeight={120} />

  return (
    <div className="text-bcrp-dark-muted">
      <AnimatedChart
        definition={definition}
        height={250}
        ariaLabel="Tendencia diaria de consultas"
        ariaDescription={`Consultas totales, con contexto documental y con web durante ${rows.length} días`}
      />
      <ChartLegend align="center" items={TREND_LEGEND} />
    </div>
  )
}
