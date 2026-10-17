'use client'

import { useMemo } from 'react'
import { barX, barY, defineChart, rect, text } from '@tanstack/charts'
import { scaleBand } from '@tanstack/charts/scales/band'
import { scaleUtc } from 'd3-scale'
import type { ChartConfig } from '@/types'
import {
  BAR_RADIUS,
  CHART_COLORS,
  CHART_THEME,
  dateGroupTooltip,
  formatNumber,
  formatSigned,
  seriesColor,
  signedBarMarks,
  styledTooltip,
  toTimeRows,
  type TimeRow,
} from '@/lib/chartTheme'
import {
  Plot,
  formatPeriodLabel,
  isDashboard,
  seriesLegend,
  showSeriesLegend,
  sizedAxis,
  sizedValueScale,
  timeAxis,
  timeSeries,
  type ChartRendererProps,
} from './frame'
import { useLinkedDomain, useLinkedViews } from '../LinkedViewsContext'
import { rowsInDomain, timeCrosshair } from '../linkedTime'

/** Fracción de cada período que queda vacía a cada lado de la barra (separación entre barras). */
const BAR_GAP = 0.12

/** Separación en px entre barras de un mismo período cuando hay varias series. */
const GROUP_INSET = 1

/** Máximo de barras con etiqueta "+x,xx%" encima; con más no caben. */
const MAX_LABELED_BARS = 24

/**
 * bar_grouped y bar_level dibujan lo mismo (una barra por serie y período);
 * solo cambia la opacidad: las de nivel van algo atenuadas porque muestran
 * magnitudes, no comparaciones entre series.
 */
export const BAR_GROUPED_OPACITY = 1
export const BAR_LEVEL_OPACITY = 0.85

/** Recorta el período [date, end] para dejar un hueco entre barras consecutivas. */
function barSpan(r: TimeRow): { x1: Date; x2: Date } {
  const span = r.end.getTime() - r.date.getTime()
  return { x1: new Date(r.date.getTime() + span * BAR_GAP), x2: new Date(r.end.getTime() - span * BAR_GAP) }
}

/** Sub-intervalo `k` de `n` dentro del período (barras agrupadas lado a lado). */
function groupSpan(r: TimeRow, k: number, n: number): { x1: Date; x2: Date } {
  if (n === 1) return barSpan(r)
  const span = r.end.getTime() - r.date.getTime()
  const width = (span * (1 - 2 * BAR_GAP)) / n
  const x1 = r.date.getTime() + span * BAR_GAP + k * width
  return { x1: new Date(x1), x2: new Date(x1 + width) }
}

// ── Barras con signo (verde/rojo) ────────────────────────────────────────────

export function SignedBarChart({ config, size }: ChartRendererProps) {
  const s = config.series[0]
  const allRows = useMemo(() => toTimeRows(s.dates, s.values).map(r => ({ ...r, ...barSpan(r) })), [s])
  // Periodo compartido: solo las barras que empiezan dentro (la escala y se ajusta).
  const domain = useLinkedDomain(allRows, { includeEnd: true })
  const rows = useMemo(() => rowsInDomain(allRows, domain, { includeEnd: true }), [allRows, domain])
  const cursorBinding = useLinkedViews()?.cursorBinding

  const definition = useMemo(() => {
    // Etiquetas "+x,xx%" sobre cada barra solo cuando caben.
    const showText = !isDashboard(size) && rows.length <= MAX_LABELED_BARS
    const mid = (r: TimeRow) => new Date((r.date.getTime() + r.end.getTime()) / 2)
    const label = (r: TimeRow) => `${formatSigned(r.value)}%`
    const labelMark = (data: typeof rows, id: string, dy: number) =>
      text(data, { id, x: mid, y: 'value', text: label, dy, fontSize: 10, fill: CHART_COLORS.muted })
    const series = { label: s.name, series: 'signed' }
    return defineChart({
      marks: [
        ...signedBarMarks(rows, { x: r => r.date, x1: r => r.x1, x2: r => r.x2 }, { id: 'signed', inset: 0 }),
        ...(showText
          ? [
              labelMark(rows.filter(r => r.value >= 0), 'up-label', -6),
              labelMark(rows.filter(r => r.value < 0), 'down-label', 13),
            ]
          : []),
        timeCrosshair(),
      ],
      scales: {
        x: {
          scale: scaleUtc().domain([domain[0], domain[1]]),
          axis: timeAxis(size, config.x_label),
        },
        y: sizedValueScale(size, 'y', config.y_label),
      },
      cursor: cursorBinding,
      clip: true,
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: dateGroupTooltip({ 'signed-up': series, 'signed-down': series }),
    })
  }, [rows, domain, cursorBinding, s.name, size, config.x_label, config.y_label])

  return <Plot definition={definition} config={config} size={size} linkTime />
}

// ── Barras agrupadas / de nivel (una barra por serie en cada período) ────────

export function GroupedBarChart({ config, size, colors, opacity }: ChartRendererProps & { opacity: number }) {
  const fullSeries = useMemo(() => timeSeries(config, colors), [config, colors])
  const allRows = useMemo(() => fullSeries.flatMap(s => s.rows), [fullSeries])
  // Periodo compartido: solo los períodos que empiezan dentro (la escala y se ajusta).
  const domain = useLinkedDomain(allRows, { includeEnd: true })
  const series = useMemo(
    () => fullSeries.map(s => ({ ...s, rows: rowsInDomain(s.rows, domain, { includeEnd: true }) })),
    [fullSeries, domain],
  )
  const cursorBinding = useLinkedViews()?.cursorBinding

  const definition = useMemo(() => {
    const n = Math.max(1, series.length)
    const bars = series.map((s, k) =>
      rect(
        s.rows.map(r => ({ date: r.date, value: r.value, ...groupSpan(r, k, n) })),
        {
          id: s.id, x: 'date', x1: 'x1', x2: 'x2', y1: () => 0, y2: 'value',
          fill: s.color, fillOpacity: opacity, inset: n === 1 ? 0 : GROUP_INSET, radius: BAR_RADIUS,
        },
      ),
    )
    const labels = Object.fromEntries(series.map(s => [s.id, { label: s.name, series: s.id }]))
    return defineChart({
      marks: [...bars, timeCrosshair()],
      scales: {
        x: {
          scale: scaleUtc().domain([domain[0], domain[1]]),
          axis: timeAxis(size, config.x_label),
        },
        y: sizedValueScale(size, 'y', config.y_label),
      },
      cursor: cursorBinding,
      clip: true,
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: dateGroupTooltip(labels),
    })
  }, [series, domain, cursorBinding, opacity, size, config.x_label, config.y_label])

  const legend = showSeriesLegend(config, size) ? seriesLegend(series, 'box') : []
  return <Plot definition={definition} config={config} size={size} legend={legend} linkTime />
}

// ── Cascada ──────────────────────────────────────────────────────────────────

type WaterfallMeasure = 'absolute' | 'relative' | 'total'

interface WaterfallRow {
  /** Posición en la cascada: clave de banda única aunque se repita el período. */
  key: string
  period: string
  start: number
  end: number
  delta: number
  measure: WaterfallMeasure
  color: string
}

function toMeasure(m: string | undefined): WaterfallMeasure {
  return m === 'absolute' || m === 'total' ? m : 'relative'
}

/**
 * 'absolute' fija el nivel (barra azul desde 0), 'relative' suma al acumulado
 * (verde si sube, roja si baja) y 'total' muestra el acumulado (azul desde 0).
 * Los valores nulos de 'absolute'/'relative' se omiten.
 */
function waterfallRows(wf: NonNullable<ChartConfig['waterfall']>): WaterfallRow[] {
  const out: WaterfallRow[] = []
  let running = 0
  wf.dates.forEach((period, i) => {
    const measure = toMeasure(wf.measures[i])
    const v = wf.values[i]
    if (measure === 'total') {
      out.push({ key: String(out.length), period, start: 0, end: running, delta: running, measure, color: CHART_COLORS.blue })
      return
    }
    if (v === null || v === undefined || !Number.isFinite(v)) return
    if (measure === 'absolute') {
      running = v
      out.push({ key: String(out.length), period, start: 0, end: v, delta: v, measure, color: CHART_COLORS.blue })
      return
    }
    const start = running
    running += v
    out.push({ key: String(out.length), period, start, end: running, delta: v, measure, color: v >= 0 ? CHART_COLORS.green : CHART_COLORS.red })
  })
  return out
}

export function WaterfallChart({ config, size, wf }: ChartRendererProps & { wf: NonNullable<ChartConfig['waterfall']> }) {
  const name = config.series[0]?.name ?? config.title
  const rows = useMemo(() => waterfallRows(wf), [wf])

  const definition = useMemo(
    () =>
      defineChart({
        marks: [
          barY(rows, {
            id: 'wf', x: 'key', y1: r => r.start, y2: r => r.end, fill: r => r.color, inset: 1, radius: BAR_RADIUS,
          }),
        ],
        scales: {
          x: {
            // Bandas por posición (dos "Total" no se superponen); la etiqueta es el período.
            scale: () => scaleBand<string>().domain(rows.map(r => r.key)).padding(0.25),
            axis: sizedAxis<string>(size, 'x', {
              format: key => formatPeriodLabel(rows[Number(key)]?.period ?? key),
              label: config.x_label,
            }),
          },
          y: sizedValueScale(size, 'y', config.y_label),
        },
        focus: 'group-x',
        theme: CHART_THEME,
        tooltip: styledTooltip(points => {
          const r = rows[points[0]?.datumIndex ?? -1]
          if (!r) return { rows: [] }
          return {
            title: formatPeriodLabel(r.period),
            rows: [
              r.measure === 'relative'
                ? { label: 'Variación', value: formatSigned(r.delta), color: r.color }
                : { label: r.measure === 'total' ? 'Total' : 'Nivel inicial', value: formatNumber(r.end), color: r.color },
              { label: `${name} (acumulado)`, value: formatNumber(r.end), color: r.color },
            ],
          }
        }, { grouped: true }),
      }),
    [rows, name, size, config.x_label, config.y_label],
  )

  return <Plot definition={definition} config={config} size={size} />
}

// ── Barras horizontales ──────────────────────────────────────────────────────

export function HbarChart({ config, size, colors }: ChartRendererProps) {
  const s = config.series[0]
  const color = seriesColor(0, colors)

  const rows = useMemo(() => {
    const out: { period: string; value: number }[] = []
    s.dates.forEach((period, i) => {
      const value = s.values[i]
      if (value !== null && value !== undefined && Number.isFinite(value)) out.push({ period, value })
    })
    return out
  }, [s])

  const definition = useMemo(
    () =>
      defineChart({
        marks: [barX(rows, { id: 'hbar', x: 'value', y: 'period', fill: color, inset: 1, radius: BAR_RADIUS })],
        scales: {
          // Barras horizontales: el eje de valores (con rejilla) es x.
          x: sizedValueScale(size, 'x', config.unit),
          y: {
            // La primera categoría va abajo: la banda en y se recorre de arriba hacia abajo.
            scale: () => scaleBand<string>().domain(rows.map(r => r.period).reverse()).padding(0.25),
            // Sin límite de marcas: cada barra conserva su categoría.
            axis: sizedAxis<string>(size, 'y', { format: formatPeriodLabel, label: config.x_label, allTicks: true }),
          },
        },
        focus: 'group-y',
        theme: CHART_THEME,
        tooltip: styledTooltip(points => {
          const r = rows[points[0]?.datumIndex ?? -1]
          if (!r) return { rows: [] }
          return {
            title: formatPeriodLabel(r.period),
            rows: [{ label: s.name, value: formatNumber(r.value), color }],
          }
        }, { grouped: true }),
      }),
    [rows, color, s.name, size, config.unit, config.x_label],
  )

  return <Plot definition={definition} config={config} size={size} />
}
