import { rect, ruleY } from '@tanstack/charts'
import { d3Curve } from '@tanstack/charts/d3/shape'
import { scaleLinear } from '@tanstack/charts/scales/linear'
import { tooltip } from '@tanstack/charts/tooltip'
import type {
  ChartAxisPresentationOptions,
  ChartAxisTickLabelThinOptions,
  ChartGuideLineStyle,
  ChartLinearGradient,
  ChartPoint,
  ChartTheme,
  ChartTooltipContent,
  ChartValue,
} from '@tanstack/charts/types'
import { curveMonotoneX } from 'd3-shape'

/**
 * Kit de gráficos de la app: paleta, tema, ejes, tooltips, fechas y helpers de
 * datos temporales. Todo gráfico TanStack Charts debería construirse con esto en
 * vez de redefinir sus propias versiones.
 */

// ── Colores y tema ───────────────────────────────────────────────────────────

/** Paleta: tonos claros y saturados que resaltan sobre el fondo oscuro. */
export const CHART_COLORS = {
  blue: '#60a5fa',
  violet: '#a78bfa',
  amber: '#fb923c',
  green: '#34d399',
  red: '#f87171',
  pink: '#f472b6',
  cyan: '#22d3ee',
  teal: '#2dd4bf',
  gray: '#5c7290',
  muted: '#8fa3be',
  bg: '#121c2e',
  grid: '#2a3f5f',
  text: '#e8edf4',
} as const

/** Orden de series por defecto (azul, naranja, verde, violeta, rosa, cian, rojo). */
export const SERIES_COLORS: readonly string[] = [
  CHART_COLORS.blue,
  CHART_COLORS.amber,
  CHART_COLORS.green,
  CHART_COLORS.violet,
  CHART_COLORS.pink,
  CHART_COLORS.cyan,
  CHART_COLORS.red,
]

/** Color de la serie `index`, ciclando la paleta (o una paleta propia no vacía). */
export function seriesColor(index: number, palette: readonly string[] = SERIES_COLORS): string {
  const colors = palette.length > 0 ? palette : SERIES_COLORS
  return colors[index % colors.length]
}

/** Tema oscuro compartido por todos los gráficos de la app. */
export const CHART_THEME: Partial<ChartTheme> = {
  foreground: CHART_COLORS.muted,
  muted: CHART_COLORS.muted,
  grid: CHART_COLORS.grid,
  background: 'transparent',
  palette: SERIES_COLORS,
}

/** Clase del tooltip; su estilo vive en globals.css (.ma-chart-tooltip). */
export const TOOLTIP_CLASS = 'ma-chart-tooltip'

/** Rejilla tenue y punteada (solo en el eje de valores). */
export const GRID: ChartGuideLineStyle = {
  stroke: CHART_COLORS.grid,
  strokeOpacity: 0.55,
  strokeDasharray: '3 4',
}

/** Curva suave que no sobrepasa los datos (no inventa picos entre puntos). */
export const SMOOTH = d3Curve(curveMonotoneX)

/** Radio de las esquinas de barras. */
export const BAR_RADIUS = 4

/** Grosor de anillos de dona: radio interior relativo al exterior. */
export const DONUT_INNER = 0.7

// ── Ejes ─────────────────────────────────────────────────────────────────────

export interface CleanAxisOptions<TValue extends ChartValue> {
  format?: (value: TValue) => string
  /** Título del eje. */
  label?: string
  /** Número preferido de marcas (p. ej. menos en tarjetas pequeñas). */
  tickCount?: number
  /** `true` muestra todas las etiquetas de categoría; por defecto se espacian. */
  thin?: boolean | ChartAxisTickLabelThinOptions<TValue>
  rotate?: number
  fontSize?: number
  /** Oculta las etiquetas de marcas (tarjetas tipo shadcn). */
  hideLabels?: boolean
}

/** Eje limpio: sin línea base ni marcas, etiquetas tenues. */
export function cleanAxis<TValue extends ChartValue>(
  options: CleanAxisOptions<TValue> = {},
): ChartAxisPresentationOptions<TValue> {
  const { format, label, tickCount, thin = { minGap: 28 }, rotate, fontSize = 11, hideLabels } = options
  return {
    line: false,
    ticks: { size: 0, padding: 8, format, count: tickCount },
    tickLabels: hideLabels
      ? false
      : { fontSize, opacity: 0.75, thin, ...(rotate !== undefined ? { rotate, anchor: 'end' as const } : {}) },
    ...(label ? { label: { text: label, fontSize: 11, opacity: 0.7 } } : {}),
  }
}

/** Eje de valores numérico estándar: escala lineal "nice", rejilla y eje limpio. */
export function valueScale(options: CleanAxisOptions<number> = {}) {
  return {
    scale: scaleLinear,
    nice: true,
    grid: GRID,
    axis: cleanAxis<number>({ format: v => formatNumber(v), ...options }),
  }
}

/** Degradado vertical para áreas: color arriba que se desvanece abajo. */
export function verticalGradient(id: string, color: string, top = 0.45, bottom = 0): ChartLinearGradient {
  return {
    id,
    x1: 0,
    y1: 0,
    x2: 0,
    y2: 1,
    stops: [
      { offset: 0, color, opacity: top },
      { offset: 1, color, opacity: bottom },
    ],
  }
}

// ── Fechas y números ─────────────────────────────────────────────────────────

const DAY_MS = 864e5

/** Acepta "2024", "2024-03", "2024-03-15" e ISO completo (UTC). null si no es válida. */
export function parseSeriesDate(d: string): Date | null {
  const iso = /^\d{4}$/.test(d)
    ? `${d}-01-01T00:00:00Z`
    : /^\d{4}-\d{2}$/.test(d)
      ? `${d}-01T00:00:00Z`
      : /^\d{4}-\d{2}-\d{2}$/.test(d)
        ? `${d}T00:00:00Z`
        : d
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? null : date
}

const MONTH_YEAR = new Intl.DateTimeFormat('es-PE', { month: 'short', year: 'numeric', timeZone: 'UTC' })
const DAY_MONTH = new Intl.DateTimeFormat('es-PE', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const FULL_DAY = new Intl.DateTimeFormat('es-PE', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })

export const formatMonthYear = (d: Date): string => MONTH_YEAR.format(d)
export const formatDayMonth = (d: Date): string => DAY_MONTH.format(d)
export const formatFullDay = (d: Date): string => FULL_DAY.format(d)

export function formatNumber(v: number, digits = 2): string {
  return v.toLocaleString('es-PE', { maximumFractionDigits: digits })
}

export function formatSigned(v: number, digits = 2): string {
  return `${v > 0 ? '+' : ''}${formatNumber(v, digits)}`
}

// ── Series temporales ────────────────────────────────────────────────────────

/** Punto de una serie temporal que ocupa el período [date, end). */
export interface TimeRow {
  date: Date
  end: Date
  value: number
}

/**
 * Filas temporales válidas. `end` es la fecha siguiente de la lista COMPLETA
 * (no la siguiente válida), así una barra antes de un hueco no se estira sobre él.
 */
export function toTimeRows(dates: readonly string[], values: readonly (number | null | undefined)[]): TimeRow[] {
  const parsed = dates.map(parseSeriesDate)
  const known = parsed.filter((d): d is Date => d !== null)
  const step = known.length > 1 ? known[1].getTime() - known[0].getTime() : 30 * DAY_MS

  // Recorrido inverso: `next` es la siguiente fecha conocida, en O(n).
  const rows: TimeRow[] = []
  let next: Date | null = null
  for (let i = parsed.length - 1; i >= 0; i--) {
    const date = parsed[i]
    const value = values[i]
    if (date && value !== null && value !== undefined && Number.isFinite(value)) {
      rows.push({ date, value, end: next ?? new Date(date.getTime() + step) })
    }
    if (date) next = date
  }
  return rows.reverse()
}

/**
 * Extensión temporal [min, max] de las filas; con `includeEnd` llega al fin del
 * último período (barras). Nunca devuelve un rango de ancho cero: zoomX y las
 * escalas lo rechazan.
 */
export function timeExtent(
  rows: readonly { date: Date; end?: Date }[],
  { includeEnd = false }: { includeEnd?: boolean } = {},
): readonly [Date, Date] {
  let min = Infinity
  let max = -Infinity
  for (const r of rows) {
    min = Math.min(min, r.date.getTime())
    max = Math.max(max, (includeEnd && r.end ? r.end : r.date).getTime())
  }
  if (!Number.isFinite(min)) {
    const now = Date.now()
    return [new Date(now - 30 * DAY_MS), new Date(now)]
  }
  if (min === max) return [new Date(min - 15 * DAY_MS), new Date(max + 15 * DAY_MS)]
  return [new Date(min), new Date(max)]
}

/**
 * Base del relleno de un área. Si la serie toca o cruza 0, rellena hasta 0; si
 * vive lejos de 0 (p. ej. tipo de cambio 3,5–3,8), la base queda justo bajo el
 * mínimo para no aplastar la variación.
 */
export function areaBaseline(values: readonly number[], pad = 0.15): number {
  if (values.length === 0) return 0
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  const margin = (hi - lo) * pad || Math.abs(lo) * 0.05 || 1
  return lo - margin <= 0 && hi >= 0 ? 0 : lo - margin
}

/**
 * Barras temporales con signo: verdes las positivas, rojas las negativas
 * (`rect` solo admite un relleno por mark) y línea de cero.
 */
export function signedBarMarks<TRow extends { value: number }>(
  rows: readonly TRow[],
  channels: { x: (r: TRow) => Date; x1: (r: TRow) => Date; x2: (r: TRow) => Date },
  { id = 'signed', inset = 1, opacity = 1 }: { id?: string; inset?: number; opacity?: number } = {},
) {
  const bar = (data: readonly TRow[], suffix: string, fill: string) =>
    rect(data, {
      id: `${id}-${suffix}`,
      x: channels.x,
      x1: channels.x1,
      x2: channels.x2,
      y1: () => 0,
      y2: r => r.value,
      fill,
      fillOpacity: opacity,
      inset,
      radius: BAR_RADIUS,
    })
  return [
    bar(rows.filter(r => r.value >= 0), 'up', CHART_COLORS.green),
    bar(rows.filter(r => r.value < 0), 'down', CHART_COLORS.red),
    ruleY([0], { stroke: CHART_COLORS.muted, strokeOpacity: 0.5 }),
  ] as const
}

// ── Tooltips ─────────────────────────────────────────────────────────────────

/** Tooltip con el estilo de la app; `grouped` lo centra sobre el grupo enfocado. */
export function styledTooltip<TDatum>(
  content: (points: readonly ChartPoint<TDatum>[]) => ChartTooltipContent,
  { grouped = false }: { grouped?: boolean } = {},
) {
  return {
    use: tooltip,
    className: TOOLTIP_CLASS,
    ...(grouped ? { anchor: 'group-center' as const } : {}),
    content,
  }
}

/**
 * Id del área de relleno de una serie. Con esta convención el tooltip asocia el
 * área a su serie sin registrarla: si el puntero cae dentro del relleno, el
 * foco es el área y la fila igual aparece.
 */
export const areaId = (seriesId: string): string => `${seriesId}-area`

/**
 * Etiqueta de un mark en el tooltip; `series` agrupa marks de la misma serie.
 * `color` fija la muestra (necesario si el área pinta con un degradado `url(#…)`).
 */
export type TooltipSeriesLabel = string | { label: string; series: string; color?: string }

/**
 * Tooltip agrupado por fecha: título con la fecha y una fila por serie.
 * `labels` mapea markId → etiqueta; un mark `areaId(id)` usa la etiqueta de `id`.
 * Los marks no listados no generan fila. Se deduplica por serie (no por texto),
 * así dos series con el mismo nombre visible conservan sus dos filas.
 */
export function dateGroupTooltip(
  labels: Record<string, TooltipSeriesLabel>,
  { digits = 2, title = formatMonthYear }: { digits?: number; title?: (d: Date) => string } = {},
) {
  const entry = (markId: string) => {
    const id = markId in labels ? markId : markId.replace(/-area$/, '')
    const l = labels[id]
    if (l === undefined) return null
    return typeof l === 'string' ? { label: l, series: id, color: undefined } : l
  }
  return styledTooltip(
    points => {
      const x = points[0]?.xValue
      const seen = new Set<string>()
      return {
        title: x instanceof Date ? title(x) : String(x ?? ''),
        rows: points.flatMap(p => {
          const e = entry(p.markId)
          if (!e || typeof p.yValue !== 'number' || seen.has(e.series)) return []
          seen.add(e.series)
          // Un degradado no sirve como muestra de color: se omite si no hay color fijo.
          const color = e.color ?? (p.color.startsWith('url(') ? undefined : p.color)
          return [{ label: e.label, value: formatNumber(p.yValue, digits), color }]
        }),
      }
    },
    { grouped: true },
  )
}
