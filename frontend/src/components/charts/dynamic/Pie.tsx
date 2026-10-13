'use client'

import { useMemo } from 'react'
import { seriesColor } from '@/lib/chartTheme'
import DonutChart, { type DonutSlice } from '../DonutChart'
import { isDashboard, plotHeight, type ChartRendererProps } from './frame'

/**
 * Torta / dona: `labels` de la serie 0 son las porciones. El color se asigna por
 * posición original, así una porción conserva su color aunque otra se descarte.
 */
export function PieChart({ config, size, colors }: ChartRendererProps) {
  const s = config.series[0]

  const slices = useMemo(() => {
    const out: DonutSlice[] = []
    ;(s.labels ?? []).forEach((label, i) => {
      const value = s.values[i]
      if (value !== null && value !== undefined) out.push({ label, value, color: seriesColor(i, colors) })
    })
    return out
  }, [s, colors])

  return (
    <DonutChart
      slices={slices}
      centerLabel={config.unit || 'Total'}
      valueLabel={s.name}
      // La leyenda con porcentajes ocupa una fila bajo la dona.
      height={plotHeight(size, slices.length > 0)}
      ariaLabel={config.title}
      compact={isDashboard(size)}
    />
  )
}
