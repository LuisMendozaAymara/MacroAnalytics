'use client'

import { useMemo } from 'react'
import { areaY, defineChart, lineY } from '@tanstack/charts'
import type { ChartCurve } from '@tanstack/charts/types'
import { scaleUtc } from 'd3-scale'
import {
  CHART_THEME,
  SMOOTH,
  areaBaseline,
  dateGroupTooltip,
  timeExtent,
  verticalGradient,
} from '@/lib/chartTheme'
import {
  Plot,
  seriesLegend,
  showSeriesLegend,
  sizedValueScale,
  timeAxis,
  timeSeries,
  type ChartRendererProps,
} from './frame'

export type TimeVariant = 'line' | 'step' | 'area'

/**
 * Curva escalonada: cada valor se mantiene horizontal hasta la fecha siguiente
 * y ahí sube o baja en vertical (tasas de referencia, tramos fijos).
 */
const STEP_AFTER: ChartCurve = {
  line: points => points.map(([x, y], i) => (i === 0 ? `M${x},${y}` : `H${x}V${y}`)).join(''),
  area: (top, bottom) => {
    const upper = STEP_AFTER.line(top)
    const lower = bottom
      .slice()
      .reverse()
      .map(([x, y]) => `L${x},${y}`)
      .join('')
    return `${upper}${lower}Z`
  },
}

/** Opacidad superior del degradado: con varias áreas superpuestas se atenúa para que no se tapen. */
const AREA_TOP_OPACITY = { single: 0.45, multi: 0.3 } as const

/**
 * Líneas, escalones y áreas. Los nulos se omiten y la línea une los puntos
 * válidos vecinos.
 */
export function TimeChart({ config, size, colors, variant }: ChartRendererProps & { variant: TimeVariant }) {
  const series = useMemo(() => timeSeries(config, colors), [config, colors])

  const definition = useMemo(() => {
    const curve = variant === 'step' ? STEP_AFTER : SMOOTH
    // Base común para todas las áreas, relativa a los datos (no siempre 0).
    const baseline = areaBaseline(series.flatMap(s => s.rows.map(r => r.value)))
    const marks = series.flatMap((s, i) => [
      ...(variant === 'area'
        ? [areaY(s.rows, {
            id: `fill${i}`, x: 'date', y1: baseline, y2: 'value',
            fill: `url(#dc-fill-${i})`, fillOpacity: 1, curve,
          })]
        : []),
      lineY(s.rows, { id: s.id, x: 'date', y: 'value', stroke: s.color, strokeWidth: 2, curve }),
    ])
    // Solo las líneas generan fila en el tooltip (el área repetiría la serie con
    // el color del degradado). Se agrupa por id de serie, no por nombre visible.
    // El área recibe el foco si el puntero cae dentro del relleno: también necesita fila.
    const labels = Object.fromEntries(
      series.flatMap((s, i) => [
        [s.id, { label: s.name, series: s.id, color: s.color }],
        [`fill${i}`, { label: s.name, series: s.id, color: s.color }],
      ]),
    )
    const top = series.length > 1 ? AREA_TOP_OPACITY.multi : AREA_TOP_OPACITY.single
    return defineChart({
      marks,
      scales: {
        x: {
          scale: scaleUtc().domain(timeExtent(series.flatMap(s => s.rows))),
          axis: timeAxis(size, config.x_label),
        },
        y: sizedValueScale(size, 'y', config.y_label),
      },
      gradients: variant === 'area' ? series.map((s, i) => verticalGradient(`dc-fill-${i}`, s.color, top)) : [],
      clip: true,
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: dateGroupTooltip(labels),
    })
  }, [series, variant, size, config.x_label, config.y_label])

  const legend = showSeriesLegend(config, size) ? seriesLegend(series, 'line') : []
  return <Plot definition={definition} config={config} size={size} legend={legend} />
}
