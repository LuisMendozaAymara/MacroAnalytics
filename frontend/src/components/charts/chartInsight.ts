import type { ChartConfig } from '@/types'
import { formatMonthYear, formatNumber, formatSigned, parseSeriesDate } from '@/lib/chartTheme'
import { sanitizeUserText } from '@/lib/userText'

/**
 * Lectura de una línea para la cabecera de cada tarjeta de gráfico, en orden:
 * 1. `metadata.relations` (si el backend la envía): "r = 0,82 · X anticipa a Y en 3 meses".
 * 2. Primera oración de `description`.
 * 3. Dato calculado de la serie: último valor, fecha y cambio.
 */

export interface ChartInsight {
  text: string
  source: 'relations' | 'description' | 'data'
}

/** Largo máximo visible; el texto completo queda en el `title`. */
const MAX_LENGTH = 150
const MAX_NAME = 34

type UnknownRecord = Record<string, unknown>

function isRecord(value: unknown): value is UnknownRecord {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function pickString(record: UnknownRecord, keys: readonly string[]): string | undefined {
  for (const key of keys) {
    const v = record[key]
    if (typeof v === 'string' && v.trim()) return v.trim()
  }
  return undefined
}

function pickNumber(record: UnknownRecord, keys: readonly string[]): number | undefined {
  for (const key of keys) {
    const v = record[key]
    if (typeof v === 'number' && Number.isFinite(v)) return v
  }
  return undefined
}

function shorten(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text
}

/** Palabra del período según los períodos por año (ppy) o la frecuencia; singular con 1. */
function lagUnit(ppy: number | undefined, frequency: string, n: number): string {
  const f = frequency.toLowerCase()
  const perYear =
    ppy ?? (f.startsWith('anual') ? 1 : f.startsWith('semes') ? 2 : f.startsWith('trime') ? 4 : f.startsWith('diar') ? 252 : 12)
  const words: Record<number, [string, string]> = {
    1: ['año', 'años'],
    2: ['semestre', 'semestres'],
    4: ['trimestre', 'trimestres'],
  }
  const [one, many] = words[perYear] ?? (perYear > 12 ? ['día', 'días'] : ['mes', 'meses'])
  return n === 1 ? one : many
}

/** Por debajo de este |r| el rezago no se interpreta (igual que el backend). */
const MIN_LAG_R = 0.2

/** `metadata.relations` sin tipar: puede no existir, ser un objeto o una lista. */
function readRelations(config: ChartConfig): UnknownRecord[] {
  const metadata: object = config.metadata
  if (!('relations' in metadata)) return []
  const raw = metadata.relations
  if (Array.isArray(raw)) return raw.filter(isRecord)
  return isRecord(raw) ? [raw] : []
}

/** Nombres del par: `labels: [a, b]` (backend) o campos sueltos. */
function pairNames(relation: UnknownRecord): [string, string] | null {
  const labels = relation.labels
  if (Array.isArray(labels) && typeof labels[0] === 'string' && typeof labels[1] === 'string') {
    return [labels[0], labels[1]]
  }
  const a = pickString(relation, ['leader', 'x', 'from', 'series_a', 'a', 'x_name'])
  const b = pickString(relation, ['follower', 'y', 'to', 'target', 'series_b', 'b', 'y_name'])
  return a && b ? [a, b] : null
}

/**
 * Estadísticas del par (`relation_builder` del backend): `pearson_r`,
 * `best_lag` y `best_lag_r`, `labels`, `ppy`. Se aceptan también nombres
 * alternativos y un `summary` ya redactado.
 */
function relationText(relation: UnknownRecord, config: ChartConfig): string | null {
  const summary = pickString(relation, ['summary', 'text', 'insight'])
  const r = pickNumber(relation, ['pearson_r', 'r', 'correlation', 'pearson', 'corr'])
  const lag = pickNumber(relation, ['best_lag', 'lag', 'lag_periods', 'lead'])
  const lagR = pickNumber(relation, ['best_lag_r', 'lag_r'])
  const ppy = pickNumber(relation, ['ppy'])
  const names = pairNames(relation)

  const parts: string[] = []
  if (r !== undefined) parts.push(`r = ${formatNumber(r, 2)}`)
  if (summary) {
    parts.push(summary)
  } else if (lag !== undefined && names && (lagR === undefined || Math.abs(lagR) >= MIN_LAG_R)) {
    const [a, b] = names.map(name => shorten(name, MAX_NAME))
    const n = Math.abs(Math.round(lag))
    const [leader, follower] = lag >= 0 ? [a, b] : [b, a]
    parts.push(
      n === 0
        ? `${a} y ${b} se mueven a la vez`
        : `${leader} anticipa a ${follower} en ${n} ${lagUnit(ppy, config.metadata.frequency || '', n)}`,
    )
  }
  return parts.length > 0 ? parts.join(' · ') : null
}

/**
 * Primera oración: corta en ". ", "! " o "? " seguido de mayúscula o signo de
 * apertura (no corta decimales como "3.5").
 */
function firstSentence(text: string): string {
  const clean = sanitizeUserText(text).replace(/\*\*|__|`/g, '').replace(/\s+/g, ' ').trim()
  const match = /[.!?]\s+[A-ZÁÉÍÓÚÑ¿¡]/.exec(clean)
  return match ? clean.slice(0, match.index + 1) : clean
}

/** Último dato de la serie 0 y su cambio frente al dato válido anterior. */
function dataText(config: ChartConfig): string | null {
  const s = config.series[0]
  if (!s) return null
  let last = -1
  let prev = -1
  for (let i = s.values.length - 1; i >= 0; i--) {
    const v = s.values[i]
    if (v === null || !Number.isFinite(v)) continue
    if (last < 0) last = i
    else {
      prev = i
      break
    }
  }
  if (last < 0) return null
  const value = s.values[last]
  if (value === null) return null
  const date = parseSeriesDate(s.dates[last] ?? '')
  const unit = config.unit ? ` ${config.unit}` : ''
  const parts = [`Último dato: ${formatNumber(value)}${unit}${date ? ` (${formatMonthYear(date)})` : ''}`]
  const before = prev >= 0 ? s.values[prev] : null
  if (before !== null && before !== undefined) parts.push(`${formatSigned(value - before)} vs. el dato anterior`)
  return parts.join(' · ')
}

export function chartInsight(config: ChartConfig): ChartInsight | null {
  for (const relation of readRelations(config)) {
    const text = relationText(relation, config)
    if (text) return { text: shorten(text, MAX_LENGTH), source: 'relations' }
  }
  const sentence = config.description ? firstSentence(config.description) : ''
  if (sentence) return { text: shorten(sentence, MAX_LENGTH), source: 'description' }
  const data = dataText(config)
  return data ? { text: shorten(data, MAX_LENGTH), source: 'data' } : null
}
