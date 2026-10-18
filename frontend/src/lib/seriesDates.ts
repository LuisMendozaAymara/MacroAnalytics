import type { SeriesMeta } from '@/types'

const MONTH_MAP: Record<string, string> = {
  ene: '01',
  feb: '02',
  mar: '03',
  abr: '04',
  may: '05',
  jun: '06',
  jul: '07',
  ago: '08',
  sep: '09',
  oct: '10',
  nov: '11',
  dic: '12',
}

const MONTH_LABELS: Record<string, string> = {
  '01': 'Ene',
  '02': 'Feb',
  '03': 'Mar',
  '04': 'Abr',
  '05': 'May',
  '06': 'Jun',
  '07': 'Jul',
  '08': 'Ago',
  '09': 'Sep',
  '10': 'Oct',
  '11': 'Nov',
  '12': 'Dic',
}

export interface SeriesDateBounds {
  min: string
  max: string
  minYear: number
  maxYear: number
  minMonth: string
  maxMonth: string
  years: number[]
  spanYears: number
  labelStart: string
  labelEnd: string
}

/** Convierte fechas del catálogo BCRP (p. ej. "Ene-1949") a YYYY-MM. */
export function parseBcrpCatalogDate(raw?: string): string | null {
  if (!raw?.trim()) return null
  const text = raw.trim()

  if (/^\d{4}-\d{2}$/.test(text)) return text

  const dotted = text.match(/^([A-Za-z]{3})\.(\d{4})$/i)
  if (dotted) {
    const month = MONTH_MAP[dotted[1].toLowerCase()]
    if (month) return `${dotted[2]}-${month}`
  }

  const dashed = text.match(/^([A-Za-z]{3})-(\d{4})$/i)
  if (dashed) {
    const month = MONTH_MAP[dashed[1].toLowerCase()]
    if (month) return `${dashed[2]}-${month}`
  }

  if (/^\d{4}$/.test(text)) return `${text}-01`

  return null
}

function formatPeriodLabel(yyyyMm: string): string {
  const [year, month] = yyyyMm.split('-')
  const label = MONTH_LABELS[month] ?? month
  return `${label} ${year}`
}

function currentMonth(): string {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
}

/** Últimos `years` años hasta el mes actual (YYYY-MM). El backend ajusta el rango al
 * último periodo con datos si la serie termina antes. */
export function lastYearsRange(years = 5): { date_from: string; date_to: string } {
  const to = currentMonth()
  const from = `${parseInt(to.slice(0, 4), 10) - years}${to.slice(4)}`
  return { date_from: from, date_to: to }
}

function clampToToday(yyyyMm: string): string {
  const today = currentMonth()
  return yyyyMm > today ? today : yyyyMm
}

export function getSeriesDateBounds(meta: SeriesMeta): SeriesDateBounds {
  const now = new Date()
  const lastYear = now.getFullYear() - 1
  const fallbackMax = clampToToday(`${lastYear}-12`)
  const fallbackMin = `${now.getFullYear() - 10}-01`

  let min = parseBcrpCatalogDate(meta.date_start) ?? fallbackMin
  let max = parseBcrpCatalogDate(meta.date_end) ?? fallbackMax
  max = clampToToday(max)

  if (min > max) {
    ;[min, max] = [max, min]
  }

  const minYear = parseInt(min.slice(0, 4), 10)
  const maxYear = parseInt(max.slice(0, 4), 10)
  const years: number[] = []
  for (let y = minYear; y <= maxYear; y += 1) {
    years.push(y)
  }

  return {
    min,
    max,
    minYear,
    maxYear,
    minMonth: min.slice(5, 7),
    maxMonth: max.slice(5, 7),
    years,
    spanYears: Math.max(1, maxYear - minYear + 1),
    labelStart: formatPeriodLabel(min),
    labelEnd: formatPeriodLabel(max),
  }
}

export function suggestDefaultYears(bounds: SeriesDateBounds): { fromYear: number; toYear: number } {
  const today = currentMonth()
  const currentYear = parseInt(today.slice(0, 4), 10)
  const toYear = Math.min(bounds.maxYear, currentYear)
  const fromYear = Math.max(bounds.minYear, toYear - 5)
  return { fromYear, toYear }
}

/** Año inicial → YYYY-MM respetando el límite inferior del catálogo. */
export function yearToDateFrom(year: number, bounds: SeriesDateBounds): string {
  if (year <= bounds.minYear) return bounds.min
  return `${year}-01`
}

/** Año final → YYYY-MM respetando el límite superior del catálogo y el mes actual. */
export function yearToDateTo(year: number, bounds: SeriesDateBounds): string {
  const raw = year >= bounds.maxYear ? bounds.max : `${year}-12`
  return clampToToday(raw)
}

export function buildRangeSummary(meta: SeriesMeta, bounds: SeriesDateBounds): string {
  const freq = meta.frequency ? meta.frequency.charAt(0).toUpperCase() + meta.frequency.slice(1) : 'Serie'
  return `${bounds.labelStart} → ${bounds.labelEnd} · ${freq} · ${bounds.spanYears} año${bounds.spanYears === 1 ? '' : 's'}`
}
