import type { QueryResponse } from '@/types'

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
  label: string
  value: string
  hint?: string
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

/** Localiza la mejor serie de "nivel" para el dashboard (línea de evolución más completa). */
export function extractMainSeries(response: QueryResponse): MainSeries | null {
  const charts = response.charts ?? []
  if (charts.length === 0) return null

  const scored = charts
    .map(chart => {
      const s = chart.series?.[0]
      if (!s || !s.dates?.length) return null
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
    unit: best.chart.unit,
    frequency: response.metadata.frequency ?? best.chart.metadata.frequency ?? 'mensual',
    isPct: (best.chart.unit ?? '').trim() === '%',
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

/** Calcula la faja de KPIs del dashboard a partir de la serie principal. */
export function computeKpis(main: MainSeries): KpiItem[] {
  const { values, dates, unit, isPct } = main
  const ppy = periodsPerYear(main.frequency)

  const validIdx = values
    .map((v, i) => (v === null ? -1 : i))
    .filter(i => i >= 0)

  if (validIdx.length === 0) return []

  const lastI = validIdx[validIdx.length - 1]
  const last = values[lastI] as number
  const lastDate = dates[lastI]

  const prevI = validIdx[validIdx.length - 2]
  const prev = prevI !== undefined ? (values[prevI] as number) : null
  const mom = prev === null ? null : isPct ? last - prev : pctChange(last, prev)

  const yoyIdx = lastI - ppy
  const yoyPrev = yoyIdx >= 0 ? values[yoyIdx] : null
  const yoy = yoyPrev === null || yoyPrev === undefined ? null : isPct ? last - yoyPrev : pctChange(last, yoyPrev)

  const window5y = Math.min(values.length, ppy * 5)
  const recent = values.slice(values.length - window5y).filter((v): v is number => v !== null)
  const avg5 = recent.length > 0 ? recent.reduce((a, b) => a + b, 0) / recent.length : null
  const vsAvg = avg5 === null ? null : isPct ? last - avg5 : pctChange(last, avg5)

  const trendPrev = yoyPrev ?? prev
  const trendDelta = trendPrev === null || trendPrev === undefined ? null : last - trendPrev

  const changeUnit = isPct ? ' pp' : '%'

  const kpis: KpiItem[] = [
    {
      label: 'Último valor',
      value: `${fmtNumber(last)}${unit && unit !== '%' ? ` ${unit}` : unit === '%' ? '%' : ''}`,
      hint: lastDate,
      tone: 'neutral',
    },
    {
      label: `Δ ${main.frequency.startsWith('anual') ? 'anual' : main.frequency.startsWith('trime') ? 'trim.' : 'mensual'}`,
      value: mom === null ? '—' : `${signed(mom)}${changeUnit}`,
      tone: toneOf(mom),
    },
    {
      label: 'Δ interanual',
      value: yoy === null ? '—' : `${signed(yoy)}${changeUnit}`,
      hint: yoyPrev != null ? `vs ${dates[yoyIdx]}` : undefined,
      tone: toneOf(yoy),
    },
    {
      label: 'vs prom. 5A',
      value: vsAvg === null ? '—' : `${signed(vsAvg)}${changeUnit}`,
      hint: avg5 !== null ? `prom. ${fmtNumber(avg5)}` : undefined,
      tone: toneOf(vsAvg),
    },
    {
      label: 'Tendencia 12m',
      value: trendDelta === null ? '—' : trendDelta > 0 ? '↑ Al alza' : trendDelta < 0 ? '↓ A la baja' : '→ Estable',
      tone: toneOf(trendDelta),
    },
    {
      label: 'Actualizado',
      value: lastDate,
      hint: main.frequency,
      tone: 'neutral',
    },
  ]

  return kpis
}
