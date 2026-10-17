import { crosshair } from '@tanstack/charts/crosshair'
import { CHART_COLORS, formatMonthYear, timeExtent } from '@/lib/chartTheme'
import type { ChartConfig } from '@/types'

/**
 * Utilidades puras de las vistas vinculadas: ventana temporal compartida,
 * dominio visible de cada gráfico y filas que caen dentro.
 */

/** Ventana temporal compartida por todos los gráficos de tiempo de la página. */
export interface TimeWindow {
  readonly start: Date
  readonly end: Date
}

/** Fila mínima de una serie temporal: período [date, end). */
interface PeriodRow {
  date: Date
  end: Date
}

/** Tipos de gráfico que se dibujan sobre un eje de fechas y siguen cursor y ventana. */
const TIME_LINKED_TYPES: ReadonlySet<ChartConfig['chart_type']> = new Set<ChartConfig['chart_type']>([
  'line',
  'step',
  'area',
  'bar_signed',
  'bar_grouped',
  'bar_level',
  // Vistas de relación indexadas por fecha (no la dispersión ni los rezagos).
  'difference',
  'spread',
  'index100',
  'dual_axis',
  'rolling_correlation',
])

export function isTimeLinked(config: ChartConfig): boolean {
  return TIME_LINKED_TYPES.has(config.chart_type)
}

/**
 * Dominio x visible de un gráfico: la ventana compartida recortada a sus datos.
 * Con `includeEnd` (barras) llega al fin del último período que empieza dentro
 * de la ventana. Si la ventana no toca ningún dato se ignora y se usa la
 * extensión completa (el gráfico nunca queda vacío por un filtro ajeno).
 */
export function windowDomain(
  rows: readonly PeriodRow[],
  window: TimeWindow | null,
  { includeEnd = false }: { includeEnd?: boolean } = {},
): readonly [Date, Date] {
  const full = timeExtent(rows, { includeEnd })
  if (!window || rows.length === 0) return full
  const start = Math.max(window.start.getTime(), full[0].getTime())
  const windowEnd = window.end.getTime()
  let end = Math.min(windowEnd, full[1].getTime())
  let visible = 0
  let lastEnd = -Infinity
  for (const r of rows) {
    const t = r.date.getTime()
    if (t >= start && t <= windowEnd) {
      visible++
      lastEnd = Math.max(lastEnd, r.end.getTime())
    }
  }
  if (visible === 0) return full
  if (includeEnd) end = lastEnd
  if (!(end > start)) return full
  return [new Date(start), new Date(end)]
}

/**
 * Filas visibles en el dominio (ordenadas por fecha, como `toTimeRows`), para
 * que la escala y se ajuste a lo que se ve.
 * - Barras: los períodos que empiezan dentro; el borde derecho es el fin del
 *   último período visible, así que se excluye.
 * - Líneas: los puntos dentro más el vecino de cada lado, para que el trazo
 *   llegue a los bordes (el recorte del gráfico oculta lo que sobra) y el
 *   desplazamiento del zoom sea continuo.
 */
export function rowsInDomain<T extends PeriodRow>(
  rows: readonly T[],
  domain: readonly [Date, Date],
  { includeEnd = false }: { includeEnd?: boolean } = {},
): T[] {
  const s = domain[0].getTime()
  const e = domain[1].getTime()
  if (includeEnd) {
    return rows.filter(r => {
      const t = r.date.getTime()
      return t >= s && t < e
    })
  }
  // Primer índice con fecha ≥ s y último con fecha ≤ e.
  let first = rows.length
  let last = -1
  rows.forEach((r, i) => {
    const t = r.date.getTime()
    if (t >= s && i < first) first = i
    if (t <= e) last = i
  })
  // Sin puntos dentro (first = last + 1) basta el par que rodea la vista.
  const inside = first <= last
  const lo = Math.max(0, inside ? first - 1 : last)
  const hi = Math.min(rows.length - 1, inside ? last + 1 : first)
  return hi >= lo ? rows.slice(lo, hi + 1) : []
}

/** ¿La ventana cubre (casi) toda la extensión? Entonces equivale a "sin filtro". */
export function coversExtent(window: TimeWindow, extent: readonly [Date, Date]): boolean {
  const span = extent[1].getTime() - extent[0].getTime()
  const tolerance = span * 0.002
  return (
    window.start.getTime() <= extent[0].getTime() + tolerance &&
    window.end.getTime() >= extent[1].getTime() - tolerance
  )
}

export function sameWindow(a: TimeWindow | null, b: TimeWindow | null): boolean {
  if (a === null || b === null) return a === b
  return a.start.getTime() === b.start.getTime() && a.end.getTime() === b.end.getTime()
}

/**
 * Desplaza la ventana (mismo ancho) para centrarla en `date`, sin salir de la
 * extensión. Si la ventana ya cubre la extensión devuelve null (sin filtro).
 */
export function shiftWindowTo(window: TimeWindow, date: Date, extent: readonly [Date, Date]): TimeWindow | null {
  const width = window.end.getTime() - window.start.getTime()
  const lo = extent[0].getTime()
  const hi = extent[1].getTime()
  if (width >= hi - lo) return null
  const start = Math.min(Math.max(date.getTime() - width / 2, lo), hi - width)
  return { start: new Date(start), end: new Date(start + width) }
}

export function windowContains(window: TimeWindow, date: Date): boolean {
  const t = date.getTime()
  return t >= window.start.getTime() && t <= window.end.getTime()
}

/** "ene. 2020 – dic. 2024". */
export function formatWindow(window: TimeWindow): string {
  return `${formatMonthYear(window.start)} – ${formatMonthYear(window.end)}`
}

/** ¿El año (cadena "2021") se cruza con la ventana? Para resaltar filas del mapa de calor. */
export function yearInWindow(year: string, window: TimeWindow): boolean {
  const y = Number.parseInt(year, 10)
  if (!Number.isFinite(y)) return true
  return y >= window.start.getUTCFullYear() && y <= window.end.getUTCFullYear()
}

/**
 * Guía vertical de los gráficos de tiempo: sigue el foco local y el cursor
 * compartido (presentación pura, `aria-hidden`).
 */
export function timeCrosshair() {
  return crosshair<Date, number>({
    id: 'cursor-x',
    x: { stroke: CHART_COLORS.muted, strokeOpacity: 0.6, strokeWidth: 1, strokeDasharray: '3 3' },
    y: false,
  })
}
