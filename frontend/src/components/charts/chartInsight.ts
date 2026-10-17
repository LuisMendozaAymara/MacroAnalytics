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

/** "meses", "trimestres", "años" según la frecuencia (singular con 1). */
function lagUnit(frequency: string, n: number): string {
  const f = frequency.toLowerCase()
  const [one, many] = f.startsWith('anual')
    ? ['año', 'años']
    : f.startsWith('trime')
      ? ['trimestre', 'trimestres']
      : f.startsWith('diar')
        ? ['día', 'días']
        : ['mes', 'meses']
  return n === 1 ? one : many
}

/** `metadata.relations` sin tipar: puede no existir, ser un objeto o una lista. */
function readRelations(config: ChartConfig): UnknownRecord[] {
  const metadata: object = config.metadata
  if (!('relations' in metadata)) return []
  const raw = metadata.relations
  if (Array.isArray(raw)) return raw.filter(isRecord)
  return isRecord(raw) ? [raw] : []
}

function relationText(relation: UnknownRecord, config: ChartConfig): string | null {
  const summary = pickString(relation, ['summary', 'text', 'insight', 'label', 'description'])
  const r = pickNumber(relation, ['r', 'correlation', 'pearson', 'corr', 'coefficient'])
  const lag = pickNumber(relation, ['lag', 'lag_months', 'lead_months', 'lag_periods', 'lead', 'best_lag'])
  const a = pickString(relation, ['leader', 'x', 'from', 'source', 'series_a', 'a', 'x_name'])
  const b = pickString(relation, ['follower', 'y', 'to', 'target', 'series_b', 'b', 'y_name'])

  const parts: string[] = []
  if (r !== undefined) parts.push(`r = ${formatNumber(r, 2)}`)
  if (summary) {
    parts.push(summary)
  } else if (lag !== undefined && a && b) {
    const n = Math.abs(Math.round(lag))
    const [leader, follower] = lag >= 0 ? [a, b] : [b, a]
    parts.push(
      n === 0
        ? `${shorten(a, MAX_NAME)} y ${shorten(b, MAX_NAME)} se mueven a la vez`
        : `${shorten(leader, MAX_NAME)} anticipa a ${shorten(follower, MAX_NAME)} en ${n} ${lagUnit(config.metadata.frequency ?? '', n)}`,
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
