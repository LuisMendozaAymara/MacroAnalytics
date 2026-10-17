'use client'

import { useCallback } from 'react'
import type { ChartProps } from '@tanstack/charts/react/core'
import type { ChartPoint, ChartValue } from '@tanstack/charts/types'
import type { ChartConfig } from '@/types'
import {
  cleanAxis,
  formatMonthYear,
  parseSeriesDate,
  seriesColor,
  toTimeRows,
  valueScale,
  type CleanAxisOptions,
  type TimeRow,
} from '@/lib/chartTheme'
import AnimatedChart from '../AnimatedChart'
import ChartLegend, { type LegendItem } from '../ChartLegend'
import { useLinkedViews } from '../LinkedViewsContext'

/**
 * Piezas comunes de los renderizadores de DynamicChart: tamaños, ejes según el
 * tamaño, el contenedor `<Plot>` (leyenda + gráfico animado) y la preparación
 * de series temporales.
 */

export type ChartSize = 'default' | 'compact' | 'dashboard' | 'secondary'

/** Props que recibe cada renderizador del mapa CHART_RENDERERS. */
export interface ChartRendererProps {
  config: ChartConfig
  size: ChartSize
  /** Paleta propia; vacía o ausente usa SERIES_COLORS. */
  colors?: string[]
}

/** Alto total (leyenda incluida) de cada tamaño. */
export const CHART_HEIGHTS: Record<ChartSize, number> = {
  default: 440,
  compact: 320,
  dashboard: 168,
  secondary: 300,
}

/** Alto reservado para la fila de leyenda HTML sobre el gráfico. */
export const LEGEND_HEIGHT = 22

/** Alto disponible para el gráfico descontando la leyenda, si la hay. */
export function plotHeight(size: ChartSize, hasLegend: boolean): number {
  return CHART_HEIGHTS[size] - (hasLegend ? LEGEND_HEIGHT : 0)
}

export const isDashboard = (size: ChartSize): boolean => size === 'dashboard'

/** Leyenda de series solo con más de una serie y fuera de las tarjetas de dashboard. */
export function showSeriesLegend(config: ChartConfig, size: ChartSize): boolean {
  return !isDashboard(size) && config.series.length > 1
}

// ── Ejes según el tamaño ─────────────────────────────────────────────────────

interface SizedAxisOptions<TValue extends ChartValue> extends CleanAxisOptions<TValue> {
  /** En dashboard oculta las etiquetas de marcas (ejes de valores, estilo shadcn). */
  hideInDashboard?: boolean
  /** Ejes de categorías que deben mostrar todas sus marcas también en dashboard. */
  allTicks?: boolean
}

/**
 * Opciones de eje ajustadas al tamaño: en tarjetas de dashboard se quita el
 * título, se limitan las marcas (5 en x, 4 en y, salvo `allTicks`) y, si se
 * pide, se ocultan las etiquetas.
 */
export function sizedAxisOptions<TValue extends ChartValue>(
  size: ChartSize,
  which: 'x' | 'y',
  { hideInDashboard = false, allTicks = false, ...options }: SizedAxisOptions<TValue> = {},
): CleanAxisOptions<TValue> {
  if (!isDashboard(size)) return options
  return {
    ...options,
    label: undefined,
    tickCount: allTicks ? undefined : (options.tickCount ?? (which === 'x' ? 5 : 4)),
    hideLabels: options.hideLabels || hideInDashboard,
  }
}

/** Eje limpio del kit con los ajustes de tamaño. */
export function sizedAxis<TValue extends ChartValue>(
  size: ChartSize,
  which: 'x' | 'y',
  options: SizedAxisOptions<TValue> = {},
) {
  return cleanAxis<TValue>(sizedAxisOptions(size, which, options))
}

/** Escala de valores del kit (lineal, nice, rejilla); en dashboard sin etiquetas. */
export function sizedValueScale(size: ChartSize, which: 'x' | 'y', label?: string) {
  return valueScale(sizedAxisOptions<number>(size, which, { label, hideInDashboard: true }))
}

/** Eje temporal x estándar (mes y año). */
export function timeAxis(size: ChartSize, label?: string) {
  return sizedAxis<Date>(size, 'x', { format: formatMonthYear, label })
}

/** "2024-03" → "mar. 2024"; si no es una fecha se devuelve tal cual (categorías). */
export function formatPeriodLabel(d: string): string {
  const date = parseSeriesDate(d)
  return date ? formatMonthYear(date) : d
}

// ── Series temporales ────────────────────────────────────────────────────────

export interface TimeSeries {
  /** Id estable del mark de la serie (`s0`, `s1`, …). */
  id: string
  name: string
  color: string
  rows: TimeRow[]
}

export function timeSeries(config: ChartConfig, colors?: readonly string[]): TimeSeries[] {
  return config.series.map((s, i) => ({
    id: `s${i}`,
    name: s.name,
    color: seriesColor(i, colors),
    rows: toTimeRows(s.dates, s.values),
  }))
}

export function seriesLegend(series: readonly TimeSeries[], kind: LegendItem['kind']): LegendItem[] {
  return series.map(s => ({ label: s.name, color: s.color, kind }))
}

// ── Contenedor ───────────────────────────────────────────────────────────────

/**
 * Leyenda opcional + gráfico animado con el alto del tamaño (descontando la
 * leyenda) y la descripción accesible del config.
 */
export function Plot<TDatum, TX extends ChartValue, TY extends ChartValue>({
  definition,
  config,
  size,
  legend = [],
  ariaLabel,
  linkTime = false,
}: {
  definition: ChartProps<TDatum, TX, TY>['definition']
  config: ChartConfig
  size: ChartSize
  legend?: readonly LegendItem[]
  /** Por defecto el título del config. */
  ariaLabel?: string
  /**
   * Gráfico de tiempo vinculado: al fijar una fecha (clic o Enter sobre una
   * barra o punto) lleva al gráfico principal enfocado en ese período.
   */
  linkTime?: boolean
}) {
  const linked = useLinkedViews()
  const hasLegend = legend.length > 0
  const drillTo = linkTime ? linked?.drillTo : undefined
  const cursor = linked?.cursor
  const onSelect = useCallback(
    (point: ChartPoint<TDatum, TX, TY> | null) => {
      const x = point?.xValue
      // El mismo clic que fija el cursor compartido lo suelta si ya estaba fijado:
      // solo se profundiza cuando, tras el clic, queda fijado.
      if (!drillTo || !(x instanceof Date) || cursor?.getState()?.pinned !== true) return
      drillTo(x)
    },
    [drillTo, cursor],
  )
  return (
    <div className="text-bcrp-dark-text">
      {hasLegend && (
        <div style={{ minHeight: LEGEND_HEIGHT }}>
          <ChartLegend items={legend} />
        </div>
      )}
      <AnimatedChart
        definition={definition}
        height={plotHeight(size, hasLegend)}
        ariaLabel={ariaLabel ?? config.title}
        ariaDescription={
          drillTo
            ? `${config.description} Clic o Enter sobre un período lo fija en todos los gráficos y abre el gráfico principal.`
            : config.description
        }
        onSelect={drillTo ? onSelect : undefined}
      />
    </div>
  )
}
