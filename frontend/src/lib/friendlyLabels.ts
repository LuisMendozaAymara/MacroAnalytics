import type { LearningLevel } from '@/lib/learningProfile'

const COMMODITIES = [
  'oro', 'cobre', 'plata', 'zinc', 'plomo', 'estaño', 'molibdeno', 'petróleo', 'gas natural',
]

const UNIT_PARENS = /\s*\([^)]*(?:US\$|S\/\.|miles|millones|toneladas|onzas|barriles|kilogramos|índice|indice|var\.|promedio)[^)]*\)/gi

function norm(text: string): string {
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function extractLmeCommodity(text: string): string | null {
  const m = text.match(/-\s*([A-Za-zÁÉÍÓÚáéíóúñÑ\s]+?)\s*-\s*(?:LME|LBMA|promedio)/i)
  if (m) return m[1].trim().toLowerCase()
  const blob = norm(text)
  return COMMODITIES.find(c => blob.includes(norm(c))) ?? null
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
  if (blob.includes('tipo de cambio') || blob.includes('tc venta')) {
    return level === 'ciudadano' ? 'tipo de cambio' : 'tipo de cambio (S/ por US$)'
  }
  if (blob.includes('inflacion') || blob.includes('ipc')) {
    return level === 'profesional' ? 'inflación (IPC)' : 'inflación'
  }
  if (blob.includes('tasa de referencia')) {
    return level === 'ciudadano' ? 'tasa de interés de referencia' : 'tasa de referencia del BCRP'
  }
  if (blob.includes('pbi') || blob.includes('producto bruto')) {
    if (level === 'ciudadano') return 'producto bruto (PBI)'
    if (level === 'estudiante') return 'PBI — actividad económica'
    return 'producto bruto interno (PBI)'
  }
  if (blob.includes('desempleo')) {
    return level === 'ciudadano' ? 'desempleo' : 'tasa de desempleo'
  }
  return null
}

/** Etiqueta legible según perfil de aprendizaje del usuario. */
export function friendlyLabel(
  raw: string | undefined | null,
  level: LearningLevel = 'ciudadano',
  queryText = '',
): string {
  let text = (raw ?? '').trim()
  if (!text) return 'este indicador'

  const blob = norm(`${text} ${queryText}`)
  const commodity = extractLmeCommodity(text)
  if (commodity) {
    if (level === 'ciudadano') return `precio del ${commodity}`
    if (level === 'estudiante') return `precio internacional del ${commodity}`
    return `cotización del ${commodity} (LME)`
  }

  const macro = macroLabel(blob, level)
  if (macro) return macro

  if (level === 'profesional') {
    const cleaned = stripTechnicalNoise(text.includes(' — ') ? text.split(' — ').pop()! : text)
    return cleaned.slice(0, 90) || text.slice(0, 90)
  }

  if (text.includes(' — ')) text = text.split(' — ').pop()!.trim()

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
  if (cleaned && cleaned[0] === cleaned[0]?.toLowerCase()) {
    cleaned = cleaned.charAt(0).toUpperCase() + cleaned.slice(1)
  }
  return cleaned.slice(0, 56) || 'este indicador'
}
