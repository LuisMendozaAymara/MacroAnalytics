'use client'

import { useMemo } from 'react'
import { cell, defineChart } from '@tanstack/charts'
import { colorGradientLegend } from '@tanstack/charts/legend'
import { scaleBand } from '@tanstack/charts/scales/band'
import { scaleLinear as d3ScaleLinear } from 'd3-scale'
import type { ChartConfig } from '@/types'
import { CHART_COLORS, CHART_THEME, formatNumber, styledTooltip } from '@/lib/chartTheme'
import { Plot, isDashboard, sizedAxis, type ChartRendererProps } from './frame'
import { useSharedTimeWindow } from '../LinkedViewsContext'
import { yearInWindow } from '../linkedTime'

/** Escala azul (bajo = azul intenso, alto = celeste muy claro), legible sobre fondo oscuro. */
const HEATMAP_STOPS = ['#1d4ed8', CHART_COLORS.blue, '#e0f2fe']

/** Opacidad de las celdas de años fuera del periodo seleccionado. */
const OUTSIDE_OPACITY = 0.22

interface HeatCell {
  month: string
  year: string
  value: number
}

/**
 * Mapa de calor año × mes. No tiene eje de fechas continuo, así que no sigue
 * el cursor; con un periodo seleccionado atenúa los años que quedan fuera.
 */
export function HeatmapChart({ config, size, hm }: ChartRendererProps & { hm: NonNullable<ChartConfig['heatmap']> }) {
  const name = config.series[0]?.name ?? config.title
  const [timeWindow] = useSharedTimeWindow()

  const cells = useMemo(() => {
    const out: HeatCell[] = []
    hm.y.forEach((year, yi) => {
      hm.x.forEach((month, xi) => {
        const value = hm.z[yi]?.[xi]
        if (value !== null && value !== undefined && Number.isFinite(value)) out.push({ month, year, value })
      })
    })
    return out
  }, [hm])

  const definition = useMemo(() => {
    const values = cells.map(c => c.value)
    const min = values.length > 0 ? Math.min(...values) : 0
    const rawMax = values.length > 0 ? Math.max(...values) : 1
    const max = rawMax === min ? min + 1 : rawMax
    const colorScale = d3ScaleLinear<string>()
      .domain([min, (min + max) / 2, max])
      .range(HEATMAP_STOPS)
    // Dos marks (dentro / fuera del periodo) con la misma escala de color.
    const inside = timeWindow ? cells.filter(c => yearInWindow(c.year, timeWindow)) : cells
    const outside = timeWindow ? cells.filter(c => !yearInWindow(c.year, timeWindow)) : []
    const groups: Record<string, readonly HeatCell[]> = { cells: inside, 'cells-out': outside }
    return defineChart({
      marks: [
        cell(inside, { id: 'cells', x: 'month', y: 'year', color: 'value', inset: 1.5, radius: 3 }),
        cell(outside, {
          id: 'cells-out', x: 'month', y: 'year', color: 'value', inset: 1.5, radius: 3, fillOpacity: OUTSIDE_OPACITY,
        }),
      ],
      scales: {
        x: {
          scale: () => scaleBand<string>().domain(hm.x).padding(0),
          axis: sizedAxis<string>(size, 'x'),
        },
        y: {
          // El primer año va abajo: la banda en y se recorre de arriba hacia abajo.
          scale: () => scaleBand<string>().domain(hm.y.slice().reverse()).padding(0),
          axis: sizedAxis<string>(size, 'y'),
        },
      },
      color: {
        scale: colorScale,
        legend: isDashboard(size)
          ? undefined
          : colorGradientLegend({ label: config.unit || name, format: v => formatNumber(v) }),
      },
      focus: 'nearest',
      theme: CHART_THEME,
      tooltip: styledTooltip(points => {
        const p = points[0]
        const c = p ? groups[p.markId]?.[p.datumIndex] : undefined
        if (!c) return { rows: [] }
        return {
          title: `${c.month} ${c.year}`,
          rows: [{ label: name, value: formatNumber(c.value), color: colorScale(c.value) }],
        }
      }),
    })
  }, [cells, timeWindow, hm, size, config.unit, name])

  return <Plot definition={definition} config={config} size={size} />
}
