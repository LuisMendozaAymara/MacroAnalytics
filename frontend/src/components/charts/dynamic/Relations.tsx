'use client'

import { useMemo } from 'react'
import { areaY, defineChart, differenceY, dot, lineY, linearRegressionY, rect, ruleX, ruleY } from '@tanstack/charts'
import { scaleLinear } from '@tanstack/charts/scales/linear'
import { scaleUtc } from 'd3-scale'
import type { ChartConfig, ChartRelations } from '@/types'
import {
  BAR_RADIUS,
  CHART_COLORS,
  CHART_THEME,
  SMOOTH,
  cleanAxis,
  dateGroupTooltip,
  formatMonthYear,
  formatNumber,
  formatSigned,
  signedBarMarks,
  styledTooltip,
  toTimeRows,
  verticalGradient,
  type TimeRow,
} from '@/lib/chartTheme'
import type { LegendItem } from '../ChartLegend'
import { useLinkedDomain, useLinkedViews } from '../LinkedViewsContext'
import { rowsInDomain, timeCrosshair } from '../linkedTime'
import {
  Plot,
  formatPeriodLabel,
  isDashboard,
  sizedAxis,
  sizedAxisOptions,
  sizedValueScale,
  timeAxis,
  timeSeries,
  type ChartRendererProps,
  type ChartSize,
} from './frame'

/**
 * Vistas relacionales de consultas con 2+ series. Las estadísticas (r, R², n,
 * rezago) vienen calculadas del backend en `metadata.relations`; aquí solo se
 * dibujan y se muestran como entradas de la leyenda.
 */

const rel = (config: ChartConfig): ChartRelations => config.metadata.relations ?? {}

/** Etiqueta de estadística para la leyenda («r = 0,82»). */
const stat = (name: string, v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? null : `${name} = ${formatNumber(v, digits)}`

/** Leyenda solo fuera de las tarjetas de dashboard (no caben). */
const legendFor = (size: ChartSize, items: (LegendItem | null)[]): LegendItem[] =>
  isDashboard(size) ? [] : items.filter((i): i is LegendItem => i !== null)

/** Eje de correlación fijo en [−1, 1] con marcas cada 0,5. */
function corrScale(size: ChartSize, label = 'Correlación (r)') {
  return {
    scale: scaleLinear().domain([-1, 1]),
    grid: { stroke: CHART_COLORS.grid, strokeOpacity: 0.55, strokeDasharray: '3 4' },
    axis: sizedAxis<number>(size, 'y', { format: v => formatNumber(v, 1), label, hideInDashboard: true, tickCount: 5 }),
  }
}

const zeroRule = () => ruleY([0], { stroke: CHART_COLORS.muted, strokeOpacity: 0.5 })

/** Series temporales del config recortadas al periodo compartido de las vistas vinculadas. */
function useLinkedSeries(config: ChartConfig, colors?: string[]) {
  const full = useMemo(() => timeSeries(config, colors), [config, colors])
  const allRows = useMemo(() => full.flatMap(s => s.rows), [full])
  const domain = useLinkedDomain(allRows)
  const series = useMemo(() => full.map(s => ({ ...s, rows: rowsInDomain(s.rows, domain) })), [full, domain])
  const cursorBinding = useLinkedViews()?.cursorBinding
  return { series, domain, cursorBinding }
}

// ── Brecha entre dos series (misma unidad) ───────────────────────────────────

interface PairRow {
  date: Date
  a: number
  b: number
}

export function DifferenceChart({ config, size, colors }: ChartRendererProps) {
  const { series, domain, cursorBinding } = useLinkedSeries(config, colors)
  const [sa, sb] = series

  const rows = useMemo(() => {
    const bMap = new Map(sb.rows.map(r => [r.date.getTime(), r.value]))
    const out: PairRow[] = []
    for (const r of sa.rows) {
      const b = bMap.get(r.date.getTime())
      if (b !== undefined) out.push({ date: r.date, a: r.value, b })
    }
    return out
  }, [sa, sb])

  const definition = useMemo(() => {
    const byTime = new Map(rows.map(r => [r.date.getTime(), r]))
    return defineChart({
      marks: [
        // Área positiva = la serie principal supera a la comparada.
        differenceY(rows, {
          id: 'gap', x: 'date', y1: 'b', y2: 'a',
          positiveFill: sa.color, negativeFill: sb.color, fillOpacity: 0.18,
          stroke: sa.color, comparisonStroke: sb.color, strokeWidth: 2,
        }),
        timeCrosshair(),
      ],
      scales: {
        x: { scale: scaleUtc().domain([domain[0], domain[1]]), axis: timeAxis(size, config.x_label) },
        y: sizedValueScale(size, 'y', config.unit),
      },
      cursor: cursorBinding,
      clip: true,
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: styledTooltip(points => {
        const x = points[0]?.xValue
        const row = x instanceof Date ? byTime.get(x.getTime()) : undefined
        if (!row) return { rows: [] }
        return {
          title: formatMonthYear(row.date),
          rows: [
            { label: sa.name, value: formatNumber(row.a), color: sa.color },
            { label: sb.name, value: formatNumber(row.b), color: sb.color },
            { label: 'Brecha', value: formatSigned(row.a - row.b) },
          ],
        }
      }, { grouped: true }),
    })
  }, [rows, domain, cursorBinding, sa, sb, size, config.x_label, config.unit])

  const last = rows[rows.length - 1]
  const legend = legendFor(size, [
    { label: sa.name, color: sa.color, kind: 'line' },
    { label: sb.name, color: sb.color, kind: 'line' },
    last ? { label: `Brecha actual ${formatSigned(last.a - last.b)}`, color: sa.color, kind: 'box' } : null,
    stat('r', rel(config).pearson_r) ? { label: stat('r', rel(config).pearson_r)!, color: CHART_COLORS.muted, kind: 'dash' } : null,
  ])
  return <Plot definition={definition} config={config} size={size} legend={legend} linkTime />
}

// ── Diferencial (serie principal − comparada) ────────────────────────────────

export function SpreadChart({ config, size }: ChartRendererProps) {
  const s = config.series[0]
  const allRows = useMemo(() => toTimeRows(s.dates, s.values), [s])
  const domain = useLinkedDomain(allRows, { includeEnd: true })
  const rows = useMemo(() => rowsInDomain(allRows, domain, { includeEnd: true }), [allRows, domain])
  const cursorBinding = useLinkedViews()?.cursorBinding

  const definition = useMemo(() => {
    const label = { label: s.name, series: 'spread' }
    return defineChart({
      marks: [
        ...signedBarMarks(rows, { x: r => r.date, x1: r => r.date, x2: r => r.end }, { id: 'spread', inset: 1 }),
        timeCrosshair(),
      ],
      scales: {
        x: { scale: scaleUtc().domain([domain[0], domain[1]]), axis: timeAxis(size, config.x_label) },
        y: sizedValueScale(size, 'y', config.y_label),
      },
      cursor: cursorBinding,
      clip: true,
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: dateGroupTooltip({ 'spread-up': label, 'spread-down': label }),
    })
  }, [rows, domain, cursorBinding, s.name, size, config.x_label, config.y_label])

  const last = allRows[allRows.length - 1]
  const legend = legendFor(size, [
    { label: `${s.name} > 0`, color: CHART_COLORS.green, kind: 'box' },
    { label: '< 0', color: CHART_COLORS.red, kind: 'box' },
    last ? { label: `Actual ${formatSigned(last.value)} ${config.unit}`.trim(), color: CHART_COLORS.muted, kind: 'dash' } : null,
  ])
  return <Plot definition={definition} config={config} size={size} legend={legend} linkTime />
}

// ── Base 100 y doble eje ─────────────────────────────────────────────────────

export function Index100Chart({ config, size, colors }: ChartRendererProps) {
  const { series, domain, cursorBinding } = useLinkedSeries(config, colors)
  const base = rel(config).index_base_date

  const definition = useMemo(() => {
    const labels = Object.fromEntries(series.map(s => [s.id, { label: s.name, series: s.id, color: s.color }]))
    return defineChart({
      marks: [
        ruleY([100], { stroke: CHART_COLORS.muted, strokeOpacity: 0.6, strokeDasharray: '4 4' }),
        ...series.map(s => lineY(s.rows, { id: s.id, x: 'date', y: 'value', stroke: s.color, strokeWidth: 2, curve: SMOOTH })),
        timeCrosshair(),
      ],
      scales: {
        x: { scale: scaleUtc().domain([domain[0], domain[1]]), axis: timeAxis(size, config.x_label) },
        y: sizedValueScale(size, 'y', config.y_label),
      },
      cursor: cursorBinding,
      clip: true,
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: dateGroupTooltip(labels, { digits: 1 }),
    })
  }, [series, domain, cursorBinding, size, config.x_label, config.y_label])

  const legend = legendFor(size, [
    ...series.map(s => ({ label: s.name, color: s.color, kind: 'line' as const })),
    base ? { label: `Base 100 = ${formatPeriodLabel(base)}`, color: CHART_COLORS.muted, kind: 'dash' } : null,
  ])
  return <Plot definition={definition} config={config} size={size} legend={legend} linkTime />
}

export function DualAxisChart({ config, size, colors }: ChartRendererProps) {
  const { series, domain, cursorBinding } = useLinkedSeries(config, colors)
  const [sa, sb] = series
  const units = rel(config).units ?? []

  const definition = useMemo(() => {
    const labels = {
      [sa.id]: { label: sa.name, series: sa.id, color: sa.color },
      [sb.id]: { label: sb.name, series: sb.id, color: sb.color },
    }
    return defineChart({
      marks: [
        lineY(sa.rows, { id: sa.id, x: 'date', y: 'value', stroke: sa.color, strokeWidth: 2, curve: SMOOTH }),
        lineY(sb.rows, { id: sb.id, x: 'date', y: 'value', yScale: 'right', stroke: sb.color, strokeWidth: 2, curve: SMOOTH }),
        timeCrosshair(),
      ],
      scales: {
        x: { scale: scaleUtc().domain([domain[0], domain[1]]), axis: timeAxis(size, config.x_label) },
        y: sizedValueScale(size, 'y', units[0] || sa.name),
        // Segundo eje (derecha) para la serie comparada, sin rejilla propia.
        right: {
          channel: 'y' as const,
          scale: scaleLinear,
          nice: true,
          side: 'right' as const,
          axis: cleanAxis<number>(
            sizedAxisOptions<number>(size, 'y', { format: v => formatNumber(v), label: units[1] || sb.name, hideInDashboard: true }),
          ),
        },
      },
      cursor: cursorBinding,
      clip: true,
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: dateGroupTooltip(labels),
    })
  }, [sa, sb, units, domain, cursorBinding, size, config.x_label])

  const legend = legendFor(size, [
    { label: `${sa.name} (eje izq.)`, color: sa.color, kind: 'line' },
    { label: `${sb.name} (eje der.)`, color: sb.color, kind: 'line' },
  ])
  return <Plot definition={definition} config={config} size={size} legend={legend} linkTime />
}

// ── Dispersión con recta de regresión ────────────────────────────────────────

export function ScatterRegressionChart({ config, size }: ChartRendererProps) {
  const a = config.series[0]
  const b = config.series[1]
  const stats = rel(config)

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
            fill: CHART_COLORS.blue, fillOpacity: 0.7, stroke: CHART_COLORS.bg, strokeWidth: 1,
          }),
          // Banda de confianza del 95 % de la media ajustada + recta MCO.
          linearRegressionY(rows, {
            id: 'fit', x: 'x', y: 'y', ci: 0.95,
            stroke: CHART_COLORS.amber, strokeWidth: 2, fill: CHART_COLORS.amber, fillOpacity: 0.12,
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
          const p = points[0]
          if (!p) return { rows: [] }
          if (p.markId === 'pts') {
            const row = rows[p.datumIndex]
            if (!row) return { rows: [] }
            return {
              title: `Período: ${formatPeriodLabel(row.period)}`,
              rows: [
                { label: a.name, value: formatNumber(row.x), color: CHART_COLORS.blue },
                { label: b.name, value: formatNumber(row.y), color: CHART_COLORS.blue },
              ],
            }
          }
          const x = typeof p.xValue === 'number' ? p.xValue : null
          const y = typeof p.yValue === 'number' ? p.yValue : null
          return {
            title: 'Recta de regresión',
            rows: [
              ...(x !== null ? [{ label: a.name, value: formatNumber(x) }] : []),
              ...(y !== null ? [{ label: `${b.name} (ajustado)`, value: formatNumber(y), color: CHART_COLORS.amber }] : []),
            ],
          }
        }),
      }),
    [rows, a.name, b.name, size],
  )

  const fitLabel = [stat('r', stats.pearson_r), stat('R²', stats.r2), stats.n ? `n = ${stats.n}` : null]
    .filter(Boolean)
    .join(' · ')
  const legend = legendFor(size, [
    { label: 'Observaciones', color: CHART_COLORS.blue, kind: 'box' },
    { label: fitLabel ? `Regresión lineal (${fitLabel})` : 'Regresión lineal', color: CHART_COLORS.amber, kind: 'line' },
  ])
  return <Plot definition={definition} config={config} size={size} legend={legend} ariaLabel={`${a.name} vs ${b.name}`} />
}

// ── Correlación cruzada por rezagos ──────────────────────────────────────────

interface LagRow {
  lag: number
  r: number
  n: number
}

/** Mitad del ancho de cada barra de rezago (en unidades de rezago). */
const LAG_HALF_WIDTH = 0.38

export function LagCorrelationChart({ config, size }: ChartRendererProps) {
  const stats = rel(config)
  const best = stats.best_lag ?? null
  const rows = useMemo<LagRow[]>(() => {
    const s = config.series[0]
    const ns = new Map((stats.lags ?? []).map(l => [l.lag, l.n]))
    return s.dates.flatMap((d, i) => {
      const lag = Number(d)
      const r = s.values[i]
      return Number.isFinite(lag) && r !== null && r !== undefined ? [{ lag, r, n: ns.get(lag) ?? 0 }] : []
    })
  }, [config.series, stats.lags])
  const maxLag = stats.max_lag ?? Math.max(1, ...rows.map(r => Math.abs(r.lag)))
  const unit = (stats.ppy ?? 12) === 12 ? 'meses' : (stats.ppy ?? 12) === 4 ? 'trimestres' : 'períodos'

  const definition = useMemo(() => {
    // Banda aproximada de significancia al 95 %: ±1,96/√n.
    const n = Math.max(...rows.map(r => r.n), 0)
    const band = n > 3 ? 1.96 / Math.sqrt(n) : null
    const bar = (data: LagRow[], id: string, fill: string, opacity: number) =>
      rect(data, {
        id, x: 'lag', x1: r => r.lag - LAG_HALF_WIDTH, x2: r => r.lag + LAG_HALF_WIDTH,
        y1: () => 0, y2: 'r', fill, fillOpacity: opacity, radius: BAR_RADIUS,
      })
    return defineChart({
      marks: [
        ...(band ? [ruleY([band, -band], { stroke: CHART_COLORS.muted, strokeOpacity: 0.5, strokeDasharray: '3 4' })] : []),
        ruleX([0], { stroke: CHART_COLORS.muted, strokeOpacity: 0.35 }),
        bar(rows.filter(r => r.lag !== best), 'lags', CHART_COLORS.blue, 0.75),
        bar(rows.filter(r => r.lag === best), 'best', CHART_COLORS.amber, 1),
        zeroRule(),
      ],
      scales: {
        x: {
          scale: scaleLinear().domain([-maxLag - 0.5, maxLag + 0.5]),
          axis: sizedAxis<number>(size, 'x', {
            format: v => (Number.isInteger(v) ? `${v > 0 ? '+' : ''}${v}` : ''),
            label: `Rezago (${unit}); + = ${stats.labels?.[0] ?? 'serie principal'} se adelanta`,
          }),
        },
        y: corrScale(size),
      },
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: styledTooltip(points => {
        const x = points[0]?.xValue
        const row = typeof x === 'number' ? rows.find(r => r.lag === Math.round(x)) : undefined
        if (!row) return { rows: [] }
        return {
          title: `Rezago ${row.lag > 0 ? '+' : ''}${row.lag} ${unit}`,
          rows: [
            { label: 'r', value: formatNumber(row.r), color: row.lag === best ? CHART_COLORS.amber : CHART_COLORS.blue },
            { label: 'Pares', value: formatNumber(row.n, 0) },
          ],
        }
      }, { grouped: true }),
    })
  }, [rows, best, maxLag, unit, size, stats.labels])

  const legend = legendFor(size, [
    { label: 'Correlación por rezago', color: CHART_COLORS.blue, kind: 'box' },
    best !== null && stats.best_lag_r !== null && stats.best_lag_r !== undefined
      ? { label: `Máx. |r| en ${best > 0 ? '+' : ''}${best}: r = ${formatNumber(stats.best_lag_r)}`, color: CHART_COLORS.amber, kind: 'box' }
      : null,
    { label: 'Banda ±1,96/√n', color: CHART_COLORS.muted, kind: 'dash' },
  ])
  return <Plot definition={definition} config={config} size={size} legend={legend} />
}

// ── Correlación móvil ────────────────────────────────────────────────────────

export function RollingCorrelationChart({ config, size }: ChartRendererProps) {
  const s = config.series[0]
  const allRows = useMemo(() => toTimeRows(s.dates, s.values), [s])
  const domain = useLinkedDomain(allRows)
  const rows = useMemo<TimeRow[]>(() => rowsInDomain(allRows, domain), [allRows, domain])
  const cursorBinding = useLinkedViews()?.cursorBinding
  const win = rel(config).window ?? 12

  const definition = useMemo(
    () =>
      defineChart({
        marks: [
          areaY(rows, { id: 'roll-area', x: 'date', y1: 0, y2: 'value', fill: 'url(#rc-fill)', fillOpacity: 1, curve: SMOOTH }),
          lineY(rows, { id: 'roll', x: 'date', y: 'value', stroke: CHART_COLORS.blue, strokeWidth: 2, curve: SMOOTH }),
          zeroRule(),
          timeCrosshair(),
        ],
        scales: {
          x: { scale: scaleUtc().domain([domain[0], domain[1]]), axis: timeAxis(size, config.x_label) },
          y: corrScale(size),
        },
        gradients: [verticalGradient('rc-fill', CHART_COLORS.blue, 0.3)],
        cursor: cursorBinding,
        clip: true,
        focus: 'group-x',
        theme: CHART_THEME,
        tooltip: dateGroupTooltip({ roll: { label: s.name, series: 'roll', color: CHART_COLORS.blue } }),
      }),
    [rows, domain, cursorBinding, s.name, size, config.x_label],
  )

  const last = allRows[allRows.length - 1]
  const legend = legendFor(size, [
    { label: `r móvil (${win} períodos)`, color: CHART_COLORS.blue, kind: 'line' },
    last ? { label: `Última r = ${formatNumber(last.value)} (${formatMonthYear(last.date)})`, color: CHART_COLORS.muted, kind: 'dash' } : null,
  ])
  return <Plot definition={definition} config={config} size={size} legend={legend} linkTime />
}
