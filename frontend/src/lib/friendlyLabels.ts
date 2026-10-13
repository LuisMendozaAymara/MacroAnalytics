import type { LearningLevel } from '@/lib/learningProfile'
import type { QueryResponse } from '@/types'

/*
 * Respaldo en el cliente de backend/app/catalog/display_labels.py.
 * Cuando el backend ya humanizó los nombres (marca `metadata.technical_name`),
 * se usa su etiqueta tal cual (ver `displayNameFor`); esta copia solo se aplica
 * a respuestas con nombres técnicos BCRP. Mantener sincronizada con el backend.
 */

const COMMODITIES = [
  'oro', 'cobre', 'plata', 'zinc', 'plomo', 'estano', 'molibdeno',
  'petroleo', 'gas natural', 'niquel', 'aluminio',
]

type LevelLabels = Record<LearningLevel, string>

/**
 * Orden: lo más específico primero. «expectativas de inflación» va antes que
 * «inflación» para que no la capture la regla general.
 */
const MACRO_HINTS: [string[], LevelLabels][] = [
  [['expectativas de inflacion', 'expectativas inflacion'], {
    ciudadano: 'expectativas de inflación',
    estudiante: 'expectativas de inflación',
    profesional: 'expectativas de inflación',
  }],
  [['tipo de cambio', 'tc venta', 'tc compra', 'tc interbancario'], {
    ciudadano: 'tipo de cambio',
    estudiante: 'tipo de cambio (S/ por US$)',
    profesional: 'tipo de cambio',
  }],
  [['inflacion', 'ipc ', 'variacion de precios', 'indice de precios'], {
    ciudadano: 'inflación',
    estudiante: 'inflación (IPC)',
    profesional: 'inflación (IPC)',
  }],
  [['tasa de referencia', 'tasa referencia'], {
    ciudadano: 'tasa de interés de referencia',
    estudiante: 'tasa de referencia del BCRP',
    profesional: 'tasa de referencia del BCRP',
  }],
  [['pbi', 'producto bruto interno', 'producto bruto'], {
    ciudadano: 'producto bruto (PBI)',
    estudiante: 'PBI — actividad económica',
    profesional: 'producto bruto interno (PBI)',
  }],
  [['desempleo', 'tasa de desempleo'], {
    ciudadano: 'desempleo',
    estudiante: 'tasa de desempleo',
    profesional: 'tasa de desempleo',
  }],
]

const UNIT_PARENS = /\s*\([^)]*(?:US\$|S\/\.|miles|millones|toneladas|onzas|barriles|kilogramos|índice|indice|var\.|promedio)[^)]*\)/gi

const REGIONAL_MINING_HINTS = [
  'productos mineros segun departamentos',
  'produccion de productos mineros',
  'tm.f',
  'informacion estadistica regional',
]

function norm(text: string): string {
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/** Solo cotizaciones LME/LBMA, no producción departamental «Zinc - Cusco». */
function extractLmeCommodity(text: string): string | null {
  const blob = norm(text)
  const isQuote = ['lme', 'lbma', 'cotizacion internacional', 'promedio del periodo'].some(x =>
    blob.includes(x),
  )
  if (!isQuote) return null
  const m = text.match(/-\s*([A-Za-zÁÉÍÓÚáéíóúñÑ\s]+?)\s*-\s*(?:LME|LBMA|promedio)/i)
  if (m) return m[1].trim().toLowerCase()
  return (
    COMMODITIES.find(c => new RegExp(`(?<![a-z])${escapeRegExp(c)}(?![a-z])`).test(blob)) ?? null
  )
}

/** «Zinc - Cusco (TM.F)» de la estadística regional minera. */
function isRegionalMineralProduction(name: string, context: string): boolean {
  if (!name.includes(' - ')) return false
  const suffix = name.split(' - ').slice(1).join(' - ').toLowerCase()
  if (['lme', 'lbma', 'total', 'nacional'].some(x => suffix.includes(x))) return false
  const blob = norm(`${name} ${context}`)
  return REGIONAL_MINING_HINTS.some(k => blob.includes(k))
}

function departmentalLabel(name: string, level: LearningLevel): string {
  const [product, ...restParts] = name.split(' - ')
  const dept = restParts.join(' - ').split('(')[0].trim()
  const prod = product.trim()
  if (level === 'ciudadano') return `Producción de ${prod.toLowerCase()} en ${dept}`
  if (level === 'estudiante') return `${prod} en ${dept} (producción minera)`
  return `${prod} - ${dept}`
}

function stripTechnicalNoise(text: string): string {
  return text
    .replace(/cotizaciones de productos\s*\(promedio del periodo\)\s*-?\s*/gi, '')
    .replace(UNIT_PARENS, '')
    .replace(/\s*-\s*LME\s*/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^[-–—\s]+|[-–—\s]+$/g, '')
}

function macroLabel(blob: string, level: LearningLevel): string | null {
  for (const [keys, labels] of MACRO_HINTS) {
    if (keys.some(k => blob.includes(k))) return labels[level]
  }
  return null
}

function afterEmDash(text: string): string {
  const idx = text.indexOf(' — ')
  return idx >= 0 ? text.slice(idx + 3).trim() : text
}

/**
 * Etiqueta legible según perfil (copia de `display_label` del backend).
 * `context` admite grupo/categoría de la serie para detectar la estadística regional.
 */
export function friendlyLabel(
  raw: string | undefined | null,
  level: LearningLevel = 'ciudadano',
  queryText = '',
  context = '',
): string {
  let text = (raw ?? '').trim()
  if (!text) return 'este indicador'

  if (isRegionalMineralProduction(text, context)) return departmentalLabel(text, level)

  const commodity = extractLmeCommodity(text)
  if (commodity) {
    if (level === 'ciudadano') return `precio del ${commodity}`
    if (level === 'estudiante') return `precio internacional del ${commodity}`
    return `cotización del ${commodity} (LME)`
  }

  const macro = macroLabel(norm(`${text} ${queryText}`), level)
  if (macro) return macro

  if (level === 'profesional') {
    const cleaned = afterEmDash(stripTechnicalNoise(text))
    return cleaned.slice(0, 90) || text.slice(0, 90)
  }

  text = afterEmDash(text)

  if (level === 'estudiante') {
    let cleaned = stripTechnicalNoise(text)
    if (cleaned.length > 72 && cleaned.includes(' - ')) {
      const parts = cleaned.split(' - ').map(p => p.trim()).filter(Boolean)
      cleaned = parts[parts.length - 1] ?? cleaned
    }
    return cleaned.slice(0, 80) || text.slice(0, 80)
  }

  let cleaned = stripTechnicalNoise(text)
  if (cleaned.length > 40 && cleaned.includes(' - ')) {
    const parts = cleaned.split(' - ').map(p => p.trim()).filter(Boolean)
    cleaned = parts[parts.length - 1] ?? cleaned
  }
  cleaned = cleaned.toLowerCase()
  if (cleaned.startsWith('produccion ')) cleaned = cleaned.replace('produccion ', 'producción de ')
  if (cleaned) cleaned = cleaned.charAt(0).toUpperCase() + cleaned.slice(1)
  return cleaned.slice(0, 56) || 'este indicador'
}

/**
 * Nombre a mostrar de una serie de la respuesta. Si el backend ya humanizó los
 * nombres para el perfil (presencia de `technical_name`), se usa tal cual; si no,
 * se aplica la copia local de las reglas.
 */
export function displayNameFor(
  name: string | undefined | null,
  response: QueryResponse,
  level: LearningLevel,
): string {
  const humanizedByBackend = response.charts.some(c => Boolean(c.metadata.technical_name))
  if (humanizedByBackend && name?.trim()) return name.trim()
  const context = response.metadata.category_label ?? response.metadata.category ?? ''
  return friendlyLabel(name, level, response.query_text, context)
}
