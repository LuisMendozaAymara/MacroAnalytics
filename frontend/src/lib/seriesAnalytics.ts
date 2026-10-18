import type { ChartConfig, QueryResponse } from '@/types'
import type { KpiKey } from '@/lib/learningProfile'

/**
 * Vistas cuyos valores no son la serie original (índices, correlaciones,
 * diferenciales): nunca sirven como serie principal del tablero.
 */
const DERIVED_CHART_TYPES: ReadonlySet<ChartConfig['chart_type']> = new Set<ChartConfig['chart_type']>([
  'index100',
  'spread',
  // La brecha mezcla dos series: no es el nivel de la principal.
  'difference',
  'lag_correlation',
  'rolling_correlation',
])

export interface MainSeries {
  code: string
  name: string
  unit: string
  frequency: string
  isPct: boolean
  dates: string[]
  values: (number | null)[]
}

export type TransformKind = 'level' | 'mom' | 'yoy' | 'base100'

export interface KpiItem {
  key: KpiKey
  label: string
  value: string
  /** Pista técnica (fechas de referencia, promedio, frecuencia). */
  hint?: string
  /** Frase en lenguaje cotidiano (perfil ciudadano). */
  plain?: string
  /** Qué mide el KPI (perfil estudiante). */
  measures?: string
  tone: 'neutral' | 'up' | 'down'
}

export function periodsPerYear(frequency: string): number {
  const f = (frequency || '').toLowerCase()
  if (f.startsWith('anual') || f.startsWith('year')) return 1
  if (f.startsWith('trime') || f.startsWith('quart')) return 4
  if (f.startsWith('semes')) return 2
  if (f.startsWith('diar') || f.startsWith('dai')) return 252
  return 12
}

/**
 * Unidad de la primera serie del gráfico. En la dispersión, `unit` es la del eje Y
 * (la serie comparada); la de la principal viene en las relaciones.
 */
function mainUnit(chart: ChartConfig): string {
  if (chart.chart_type === 'scatter_regression') return chart.metadata.relations?.units?.[0] ?? ''
  return chart.unit ?? ''
}

/** Localiza la mejor serie de "nivel" para el dashboard (línea de evolución más completa). */
export function extractMainSeries(response: QueryResponse): MainSeries | null {
  const charts = response.charts ?? []
  if (charts.length === 0) return null

  const scored = charts
    .map(chart => {
      const s = chart.series?.[0]
      if (!s || !s.dates?.length || DERIVED_CHART_TYPES.has(chart.chart_type)) return null
      const isEvolutionLine =
        chart.chart_type === 'line' && chart.metadata.view_analysis === 'evolution'
      const isArea = chart.chart_type === 'area'
      const priority = isEvolutionLine ? 3 : isArea ? 2 : chart.chart_type === 'kpi' ? 0 : 1
      return { chart, s, priority, points: s.dates.length }
    })
    .filter((x): x is NonNullable<typeof x> => x !== null)

  if (scored.length === 0) return null

  scored.sort((a, b) => b.priority - a.priority || b.points - a.points)
  const best = scored[0]

  return {
    code: best.chart.metadata.series_code,
    name: best.s.name ?? best.chart.metadata.api_name ?? best.chart.title,
    unit: mainUnit(best.chart),
    frequency: response.metadata.frequency ?? best.chart.metadata.frequency ?? 'mensual',
    isPct: mainUnit(best.chart).trim() === '%',
    dates: best.s.dates,
    values: best.s.values,
  }
}

export type IndicatorDirection = 'higher_better' | 'higher_worse'

function normalizeName(text: string): string {
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
}

/** Determina si un valor más alto del indicador se percibe como bueno o malo. */
export function indicatorDirection(name: string, category?: string): IndicatorDirection | null {
  const t = normalizeName(`${name} ${category ?? ''}`)
  const worse = ['inflaci', 'desemple', 'tipo de cambio', 'deficit', 'deuda', 'pobreza', 'morosidad']
  const better = [
    'pbi', 'producto bruto', 'actividad economica', 'empleo', 'pea ocupada', 'ocupad',
    'exportaci', 'reserva', 'expectativ', 'produccion', 'ingreso', 'consumo', 'inversion',
  ]
  if (worse.some(w => t.includes(w))) return 'higher_worse'
  if (better.some(w => t.includes(w))) return 'higher_better'
  return null
}

export interface RealityScore {
  score: number
  percentile: number
  direction: IndicatorDirection
}

/**
 * Puntúa de 0 a 100 qué tan "buena" es la situación reciente del indicador,
 * comparando el último valor con su propia historia y ajustando por dirección.
 */
export function computeRealityScore(main: MainSeries, category?: string): RealityScore | null {
  const dir = indicatorDirection(main.name, category)
  if (!dir) return null

  const vals = main.values.filter((v): v is number => v !== null)
  if (vals.length < 6) return null

  const windowVals = vals.slice(-Math.min(vals.length, 60))
  const last = vals[vals.length - 1]
  const belowOrEqual = windowVals.filter(v => v <= last).length
  const percentile = belowOrEqual / windowVals.length
  const good = dir === 'higher_better' ? percentile : 1 - percentile

  return { score: Math.round(good * 100), percentile, direction: dir }
}

/** Reúne todas las series distintas presentes en la respuesta (para comparación). */
export function extractAllSeries(response: QueryResponse): MainSeries[] {
  const byKey = new Map<string, MainSeries>()

  for (const chart of response.charts ?? []) {
    for (const s of chart.series ?? []) {
      if (!s.dates?.length) continue
      const code = (chart.metadata.series_code || '').trim().toUpperCase()
      const key = code || (s.name || '').trim().toLowerCase()
      if (!key) continue
      const candidate: MainSeries = {
        code: code || key,
        name: s.name ?? chart.metadata.api_name ?? chart.title,
        unit: chart.unit,
        frequency: response.metadata.frequency ?? chart.metadata.frequency ?? 'mensual',
        isPct: (chart.unit ?? '').trim() === '%',
        dates: s.dates,
        values: s.values,
      }
      const existing = byKey.get(key)
      if (!existing || candidate.dates.length > existing.dates.length) {
        byKey.set(key, candidate)
      }
    }
  }

  return Array.from(byKey.values())
}

function pctChange(curr: number | null, prev: number | null): number | null {
  if (curr === null || prev === null || prev === 0) return null
  return ((curr - prev) / Math.abs(prev)) * 100
}

/** MoM / YoY sobre toda la serie (nivel → % ; series ya en % → diferencia en puntos). */
export function transformSeries(
  values: (number | null)[],
  kind: TransformKind,
  ppy: number,
  isPct: boolean,
): (number | null)[] {
  if (kind === 'level' || kind === 'base100') return values

  const lag = kind === 'yoy' ? ppy : 1
  return values.map((v, i) => {
    if (i < lag) return null
    const prev = values[i - lag]
    if (v === null || prev === null) return null
    return isPct ? v - prev : pctChange(v, prev)
  })
}

/** Reindexa a base 100 en el primer valor válido del tramo visible. */
export function rebaseBase100(values: (number | null)[]): (number | null)[] {
  const firstValid = values.find(v => v !== null && v !== 0)
  if (firstValid === undefined || firstValid === null) return values
  return values.map(v => (v === null ? null : (v / firstValid) * 100))
}

export function movingAverage(values: (number | null)[], window: number): (number | null)[] {
  if (window <= 1) return values.map(() => null)
  return values.map((_, i) => {
    if (i < window - 1) return null
    const slice = values.slice(i - window + 1, i + 1)
    const valid = slice.filter((v): v is number => v !== null)
    if (valid.length < window) return null
    return valid.reduce((a, b) => a + b, 0) / valid.length
  })
}

/** Recta de tendencia por mínimos cuadrados sobre los puntos válidos. */
export function linearTrend(values: (number | null)[]): (number | null)[] {
  const pts = values
    .map((v, i) => (v === null ? null : { x: i, y: v }))
    .filter((p): p is { x: number; y: number } => p !== null)

  if (pts.length < 2) return values.map(() => null)

  const n = pts.length
  const sumX = pts.reduce((a, p) => a + p.x, 0)
  const sumY = pts.reduce((a, p) => a + p.y, 0)
  const sumXY = pts.reduce((a, p) => a + p.x * p.y, 0)
  const sumXX = pts.reduce((a, p) => a + p.x * p.x, 0)
  const denom = n * sumXX - sumX * sumX
  if (denom === 0) return values.map(() => null)

  const slope = (n * sumXY - sumX * sumY) / denom
  const intercept = (sumY - slope * sumX) / n
  return values.map((v, i) => (v === null ? null : intercept + slope * i))
}

function fmtNumber(v: number, decimals = 2): string {
  return v.toLocaleString('es-PE', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
}

function signed(v: number, decimals = 2): string {
  return `${v > 0 ? '+' : ''}${fmtNumber(v, decimals)}`
}

function toneOf(v: number | null): 'neutral' | 'up' | 'down' {
  if (v === null || v === 0) return 'neutral'
  return v > 0 ? 'up' : 'down'
}

function fmtValue(v: number, unit: string): string {
  if (unit === '%') return `${fmtNumber(v)}%`
  return unit ? `${fmtNumber(v)} ${unit}` : fmtNumber(v)
}

/** Magnitud de un cambio en palabras: «2,35%» o «0,40 puntos porcentuales». */
function plainMagnitude(v: number, isPct: boolean): string {
  return isPct ? `${fmtNumber(Math.abs(v))} puntos porcentuales` : `${fmtNumber(Math.abs(v))}%`
}

function plainChange(v: number | null, isPct: boolean, reference: string): string | undefined {
  if (v === null) return undefined
  if (v === 0) return `Igual que ${reference}.`
  return `${v > 0 ? 'Subió' : 'Bajó'} ${plainMagnitude(v, isPct)} frente a ${reference}.`
}

function periodChangeLabel(frequency: string): string {
  const f = frequency.toLowerCase()
  if (f.startsWith('anual')) return 'Δ anual'
  if (f.startsWith('trime')) return 'Δ trim.'
  return 'Δ mensual'
}

/** «¿Qué mide?» de cada KPI, para el perfil estudiante. */
const KPI_MEASURES: Record<KpiKey, string> = {
  last: 'El valor observado en el último período publicado.',
  change: 'El cambio frente al período inmediatamente anterior.',
  yoy: 'El cambio frente al mismo período del año anterior; así se evita la estacionalidad.',
  yoyOrChange: 'Cuánto cambió el indicador en el último año.',
  vsAvg5: 'Qué tan lejos está el último dato de su promedio de 5 años: si está alto o bajo para su historia reciente.',
  trend: 'La dirección del indicador en los últimos 12 meses.',
  updated: 'La fecha del último dato disponible.',
}

/**
 * Calcula los KPIs pedidos (en ese orden) a partir de la serie principal.
 * Cada KPI trae su pista técnica (`hint`), una frase simple (`plain`) y qué mide (`measures`).
 */
export function computeKpis(main: MainSeries, keys: readonly KpiKey[]): KpiItem[] {
  const { values, dates, unit, isPct } = main
  const ppy = periodsPerYear(main.frequency)

  const validIdx = values
    .map((v, i) => (v === null ? -1 : i))
    .filter(i => i >= 0)

  if (validIdx.length === 0) return []

  const lastI = validIdx[validIdx.length - 1]
  const last = values[lastI] ?? 0
  const lastDate = dates[lastI]

  const prevI: number | undefined = validIdx[validIdx.length - 2]
  const prev = prevI !== undefined ? values[prevI] ?? null : null
  const mom = prev === null ? null : isPct ? last - prev : pctChange(last, prev)

  const yoyIdx = lastI - ppy
  const yoyPrev = yoyIdx >= 0 ? values[yoyIdx] ?? null : null
  const yoy = yoyPrev === null ? null : isPct ? last - yoyPrev : pctChange(last, yoyPrev)

  const window5y = Math.min(values.length, ppy * 5)
  const recent = values.slice(values.length - window5y).filter((v): v is number => v !== null)
  const avg5 = recent.length > 0 ? recent.reduce((a, b) => a + b, 0) / recent.length : null
  const vsAvg = avg5 === null ? null : isPct ? last - avg5 : pctChange(last, avg5)

  const trendPrev = yoyPrev ?? prev
  const trendDelta = trendPrev === null ? null : last - trendPrev

  const changeUnit = isPct ? ' pp' : '%'
  const fmtChange = (v: number | null) => (v === null ? '—' : `${signed(v)}${changeUnit}`)

  const periodChange: KpiItem = {
    key: 'change',
    label: periodChangeLabel(main.frequency),
    value: fmtChange(mom),
    hint: prevI !== undefined ? `vs ${dates[prevI]}` : undefined,
    plain: plainChange(mom, isPct, 'el período anterior'),
    measures: KPI_MEASURES.change,
    tone: toneOf(mom),
  }

  const yearChange: KpiItem = {
    key: 'yoy',
    label: 'Δ interanual',
    value: fmtChange(yoy),
    hint: yoyPrev !== null ? `vs ${dates[yoyIdx]}` : undefined,
    plain: plainChange(yoy, isPct, 'hace un año'),
    measures: KPI_MEASURES.yoy,
    tone: toneOf(yoy),
  }

  const build: Record<KpiKey, () => KpiItem> = {
    last: () => ({
      key: 'last',
      label: 'Último valor',
      value: fmtValue(last, unit),
      hint: lastDate,
      plain: `Es el dato más reciente (${lastDate}).`,
      measures: KPI_MEASURES.last,
      tone: 'neutral',
    }),
    change: () => periodChange,
    yoy: () => yearChange,
    // Interanual si hay un año de historia; si no, la variación del período.
    yoyOrChange: () =>
      yoy !== null
        ? { ...yearChange, key: 'yoyOrChange', label: 'Var. interanual' }
        : { ...periodChange, key: 'yoyOrChange', label: 'Var. del período' },
    vsAvg5: () => ({
      key: 'vsAvg5',
      label: 'vs prom. 5A',
      value: fmtChange(vsAvg),
      hint: avg5 !== null ? `prom. ${fmtNumber(avg5)}` : undefined,
      plain:
        vsAvg === null || vsAvg === 0
          ? undefined
          : `Está ${vsAvg > 0 ? 'por encima' : 'por debajo'} de su promedio de los últimos 5 años.`,
      measures: KPI_MEASURES.vsAvg5,
      tone: toneOf(vsAvg),
    }),
    trend: () => ({
      key: 'trend',
      label: 'Tendencia 12m',
      value: trendDelta === null ? '—' : trendDelta > 0 ? '↑ Al alza' : trendDelta < 0 ? '↓ A la baja' : '→ Estable',
      plain:
        trendDelta === null
          ? undefined
          : trendDelta > 0
          ? 'En el último año va subiendo.'
          : trendDelta < 0
          ? 'En el último año va bajando.'
          : 'En el último año se mantiene estable.',
      measures: KPI_MEASURES.trend,
      tone: toneOf(trendDelta),
    }),
    updated: () => ({
      key: 'updated',
      label: 'Actualizado',
      value: lastDate,
      hint: main.frequency,
      plain: `Último dato publicado: ${lastDate}.`,
      measures: KPI_MEASURES.updated,
      tone: 'neutral',
    }),
  }

  return keys.map(k => build[k]())
}

export interface StatItem {
  label: string
  value: string
  hint?: string
}

/**
 * Estadísticas descriptivas sobre todo el rango consultado (perfil profesional):
 * volatilidad de las variaciones por período, mínimo y máximo con fecha y
 * percentil del último valor dentro de la distribución del rango.
 */
export function computeSeriesStats(main: MainSeries): StatItem[] {
  const { values, dates, unit, isPct } = main
  const points = values
    .map((v, i) => (v === null ? null : { v, date: dates[i] }))
    .filter((p): p is { v: number; date: string } => p !== null)

  if (points.length < 3) return []

  const changes = transformSeries(values, 'mom', 1, isPct).filter((v): v is number => v !== null)
  let volatility: number | null = null
  if (changes.length >= 2) {
    const mean = changes.reduce((a, b) => a + b, 0) / changes.length
    const variance = changes.reduce((a, b) => a + (b - mean) ** 2, 0) / (changes.length - 1)
    volatility = Math.sqrt(variance)
  }

  let min = points[0]
  let max = points[0]
  for (const p of points) {
    if (p.v < min.v) min = p
    if (p.v > max.v) max = p
  }

  const last = points[points.length - 1].v
  const percentile = (points.filter(p => p.v <= last).length / points.length) * 100

  return [
    {
      label: 'Volatilidad',
      value: volatility === null ? '—' : `${fmtNumber(volatility)}${isPct ? ' pp' : '%'}`,
      hint: 'desv. est. de la var. por período',
    },
    { label: 'Mínimo del rango', value: fmtValue(min.v, unit), hint: min.date },
    { label: 'Máximo del rango', value: fmtValue(max.v, unit), hint: max.date },
    {
      label: 'Percentil del último',
      value: `P${Math.round(percentile)}`,
      hint: `sobre ${points.length} observaciones`,
    },
  ]
}
