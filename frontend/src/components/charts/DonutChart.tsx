'use client'

import { useMemo } from 'react'
import { defineChart } from '@tanstack/charts'
import { pie, polar, radialArc } from '@tanstack/charts/polar'
import { CHART_THEME, DONUT_INNER, formatNumber, styledTooltip } from '@/lib/chartTheme'
import AnimatedChart from './AnimatedChart'
import ChartLegend from './ChartLegend'

export interface DonutSlice {
  label: string
  value: number
  color: string
}

/**
 * Dona estilo shadcn: anillo grueso, porciones redondeadas con hueco, total al
 * centro y leyenda con porcentajes. `compact` reduce el texto central.
 */
export default function DonutChart({
  slices,
  centerLabel,
  valueLabel,
  height,
  ariaLabel,
  compact = false,
  digits = 2,
}: {
  slices: readonly DonutSlice[]
  /** Texto bajo el total (p. ej. "Valoraciones" o la unidad). */
  centerLabel: string
  /** Nombre del valor en el tooltip. */
  valueLabel: string
  height: number
  ariaLabel: string
  compact?: boolean
  digits?: number
}) {
  const valid = useMemo(() => slices.filter(s => Number.isFinite(s.value) && s.value > 0), [slices])
  const total = useMemo(() => valid.reduce((acc, s) => acc + s.value, 0), [valid])

  const definition = useMemo(() => {
    const arcs = pie(valid, { value: 'value', gapAngle: valid.length > 1 ? 0.04 : 0 })
    return defineChart({
      marks: [
        polar({
          inset: 6,
          radiusRatio: 0.92,
          marks: [
            radialArc(arcs, {
              id: 'slices',
              key: 'label',
              innerRadius: ({ radius }) => radius * DONUT_INNER,
              cornerRadius: 5,
              fill: s => s.color,
            }),
          ],
          scales: { angle: null, radius: null },
        }),
      ],
      scales: { x: null, y: null },
      focus: 'nearest',
      theme: CHART_THEME,
      tooltip: styledTooltip(points => {
        const s = arcs[points[0]?.datumIndex ?? -1]
        if (!s) return { rows: [] }
        return {
          title: s.label,
          rows: [
            { label: valueLabel, value: formatNumber(s.value, digits), color: s.color },
            { label: 'Participación', value: `${formatNumber(s.fraction * 100, 1)}%`, color: s.color },
          ],
        }
      }),
    })
  }, [valid, valueLabel, digits])

  return (
    <div className="text-bcrp-dark-text">
      <div className="relative">
        <AnimatedChart
          definition={definition}
          height={height}
          ariaLabel={ariaLabel}
          ariaDescription={valid.map(s => `${s.label}: ${formatNumber(s.value, digits)}`).join(', ')}
        />
        {/* Total al centro; no intercepta el puntero para no tapar el tooltip. */}
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span
            className={`font-display font-semibold tabular-nums leading-none ${compact ? 'text-base' : 'text-3xl'}`}
          >
            {formatNumber(total, total >= 100 ? 0 : digits)}
          </span>
          <span className={`mt-1 max-w-[40%] truncate text-center text-bcrp-dark-muted ${compact ? 'text-[9px]' : 'text-xs'}`}>
            {centerLabel}
          </span>
        </div>
      </div>
      <ChartLegend
        align="center"
        items={valid.map(s => ({
          label: `${s.label} · ${formatNumber((s.value / (total || 1)) * 100, 1)}%`,
          color: s.color,
          kind: 'box',
        }))}
      />
    </div>
  )
}
