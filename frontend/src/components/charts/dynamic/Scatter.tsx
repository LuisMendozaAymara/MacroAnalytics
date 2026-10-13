'use client'

import { useMemo } from 'react'
import { defineChart, dot } from '@tanstack/charts'
import { scaleLinear } from '@tanstack/charts/scales/linear'
import { CHART_COLORS, CHART_THEME, formatNumber, styledTooltip } from '@/lib/chartTheme'
import { Plot, formatPeriodLabel, sizedAxis, sizedValueScale, type ChartRendererProps } from './frame'

/** Dispersión de la serie 0 (x) contra la serie 1 (y), emparejadas por fecha. */
export function ScatterChart({ config, size }: ChartRendererProps) {
  const a = config.series[0]
  const b = config.series[1]

  const rows = useMemo(() => {
    const bMap = new Map<string, number | null>()
    b.dates.forEach((d, i) => bMap.set(d, b.values[i]))
    const out: { x: number; y: number; period: string }[] = []
    a.dates.forEach((d, i) => {
      const x = a.values[i]
      const y = bMap.get(d)
      if (x !== null && x !== undefined && y !== null && y !== undefined) out.push({ x, y, period: d })
    })
    return out
  }, [a, b])

  const definition = useMemo(
    () =>
      defineChart({
        marks: [
          dot(rows, {
            id: 'pts', x: 'x', y: 'y', r: 4,
            fill: CHART_COLORS.blue, fillOpacity: 0.75, stroke: CHART_COLORS.bg, strokeWidth: 1,
          }),
        ],
        scales: {
          x: {
            scale: scaleLinear,
            nice: true,
            axis: sizedAxis<number>(size, 'x', { format: v => formatNumber(v), label: a.name }),
          },
          y: sizedValueScale(size, 'y', b.name),
        },
        focus: 'nearest',
        theme: CHART_THEME,
        tooltip: styledTooltip(points => {
          const row = rows[points[0]?.datumIndex ?? -1]
          if (!row) return { rows: [] }
          return {
            title: `Período: ${formatPeriodLabel(row.period)}`,
            rows: [
              { label: a.name, value: formatNumber(row.x), color: CHART_COLORS.blue },
              { label: b.name, value: formatNumber(row.y), color: CHART_COLORS.blue },
            ],
          }
        }),
      }),
    [rows, a.name, b.name, size],
  )

  return <Plot definition={definition} config={config} size={size} ariaLabel={`${a.name} vs ${b.name}`} />
}
