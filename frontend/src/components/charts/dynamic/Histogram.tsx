'use client'

import { useMemo } from 'react'
import { defineChart, rect } from '@tanstack/charts'
import { scaleLinear } from '@tanstack/charts/scales/linear'
import { binX } from '@tanstack/charts/transform/bin'
import { BAR_RADIUS, CHART_COLORS, CHART_THEME, formatNumber, styledTooltip } from '@/lib/chartTheme'
import { Plot, sizedAxis, sizedValueScale, type ChartRendererProps } from './frame'

/** Número de intervalos: ~la mitad de las observaciones, entre 6 y 20. */
const MIN_BINS = 6
const MAX_BINS = 20

/** Ancho mínimo de un intervalo degenerado: ±5 % de |x|, o ±0,5 si x es 0. */
const DEGENERATE_PAD_RATIO = 0.05
const DEGENERATE_PAD_MIN = 0.5

interface HistogramBin {
  x: number
  x1: number
  x2: number
  count: number
}

/**
 * Si todos los valores son iguales (o hay uno solo), el intervalo queda con
 * x1 === x2 y la barra tendría ancho cero; se ensancha alrededor del valor.
 */
function widenDegenerate(bin: HistogramBin): HistogramBin {
  if (bin.x2 > bin.x1) return bin
  const pad = Math.abs(bin.x1) * DEGENERATE_PAD_RATIO || DEGENERATE_PAD_MIN
  return { ...bin, x1: bin.x1 - pad, x2: bin.x1 + pad, x: bin.x1 }
}

export function HistogramChart({ config, size }: ChartRendererProps) {
  const s = config.series[0]

  const bins = useMemo(() => {
    const vals = s.values.filter((v): v is number => v !== null && Number.isFinite(v))
    const thresholds = Math.min(MAX_BINS, Math.max(MIN_BINS, Math.floor(vals.length / 2)))
    return binX(vals, { value: (v: number) => v, thresholds, outputs: { count: { reduce: 'count' } } })
      .filter(b => b.count > 0 || b.x2 > b.x1)
      .map(b => widenDegenerate({ x: b.x, x1: b.x1, x2: b.x2, count: b.count }))
  }, [s])

  const definition = useMemo(
    () =>
      defineChart({
        marks: [
          rect(bins, {
            id: 'bins', x: 'x', x1: 'x1', x2: 'x2', y1: () => 0, y2: 'count',
            fill: CHART_COLORS.blue, inset: 2, radius: BAR_RADIUS,
          }),
        ],
        scales: {
          x: {
            scale: scaleLinear,
            axis: sizedAxis<number>(size, 'x', { format: v => formatNumber(v), label: s.name }),
          },
          y: {
            ...sizedValueScale(size, 'y', 'Frecuencia'),
            axis: sizedAxis<number>(size, 'y', {
              format: v => formatNumber(v, 0),
              label: 'Frecuencia',
              hideInDashboard: true,
            }),
          },
        },
        focus: 'group-x',
        theme: CHART_THEME,
        tooltip: styledTooltip(points => {
          const bin = bins[points[0]?.datumIndex ?? -1]
          if (!bin) return { rows: [] }
          return {
            title: `${formatNumber(bin.x1)} a ${formatNumber(bin.x2)}`,
            rows: [{ label: 'Frecuencia', value: formatNumber(bin.count, 0), color: CHART_COLORS.blue }],
          }
        }, { grouped: true }),
      }),
    [bins, s.name, size],
  )

  return <Plot definition={definition} config={config} size={size} />
}
