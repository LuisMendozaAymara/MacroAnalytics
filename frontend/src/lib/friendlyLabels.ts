import type { LearningLevel } from '@/lib/learningProfile'
import type { QueryResponse } from '@/types'

/*
 * Nombres legibles de las series. Los calcula SIEMPRE el backend
 * (backend/app/catalog/display_labels.py) y los envía en cada gráfico:
 * `metadata.api_name` (perfil de la consulta) y `metadata.display_labels`
 * (uno por perfil). Antes este archivo mantenía una copia a mano de esas reglas.
 */

/**
 * Nombre a mostrar de una serie de la respuesta para el perfil indicado: la etiqueta
 * que el backend calculó para ese perfil o, si no la envió, el nombre tal cual.
 */
export function displayNameFor(
  name: string | undefined | null,
  response: QueryResponse,
  level: LearningLevel,
): string {
  const wanted = name?.trim() ?? ''
  for (const chart of response.charts ?? []) {
    const md = chart.metadata
    const labels = md.display_labels
    if (!labels) continue
    const names = [md.api_name, md.technical_name, ...Object.values(labels)]
    if (!wanted || names.some(n => n?.trim() === wanted)) {
      const label = labels[level] ?? md.api_name
      if (label) return label
    }
  }
  return wanted || 'este indicador'
}
