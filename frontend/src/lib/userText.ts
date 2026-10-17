/** Mensaje estándar cuando el servicio no responde. */
export const SERVICE_UNAVAILABLE =
  'El servicio no está disponible en este momento. Inténtalo de nuevo en unos instantes.'

/** Limpia jerga técnica de textos mostrados al usuario final. */
export function sanitizeUserText(text: string | null | undefined): string {
  if (!text) return ''
  return text
    .replace(/\s*·\s*relevancia RAG\s*\d+%/gi, '')
    .replace(/\s*\(RAG\)/gi, '')
    .replace(/\bRAG\b/gi, '')
    .replace(/\bbúsqueda semántica\b/gi, 'búsqueda inteligente')
    .replace(/\bFallback:\s*/gi, '')
    .replace(/\bBCRPData\s*(API)?\b/gi, 'Banco Central de Reserva del Perú')
    .replace(/\\start\.ps1/gi, '')
    .replace(/\breinicie el backend\b/gi, 'inténtalo de nuevo en unos momentos')
    // Quita una etiqueta técnica final entre corchetes, pero no las citas [1] / [2, 3] del informe.
    .replace(/\s*\[(?!\d+(?:\s*,\s*\d+)*\])[^\]]+\]\s*$/g, '')
    .replace(/\s{2,}/g, ' ')
    .replace(/\s*·\s*$/g, '')
    .trim()
}

export function formatFrequency(freq: string): string {
  const map: Record<string, string> = {
    mensual: 'Mensual',
    trimestral: 'Trimestral',
    anual: 'Anual',
    diaria: 'Diaria',
  }
  const key = freq.toLowerCase()
  return map[key] ?? (freq ? freq.charAt(0).toUpperCase() + freq.slice(1) : '—')
}

/** Mensajes de error de la API en lenguaje claro para el usuario. */
export function friendlyApiError(message: string): string {
  const m = sanitizeUserText(message)
  if (/not found/i.test(m) && /servicio|consultas/i.test(m)) {
    return SERVICE_UNAVAILABLE
  }
  if (/verifica que la aplicaci/i.test(m) || /en ejecuci/i.test(m)) {
    return SERVICE_UNAVAILABLE
  }
  if (/serie.*no encontrada/i.test(m) || /no encontramos/i.test(m)) {
    return 'No encontramos ese indicador. Prueba con otro nombre o revisa la ortografía.'
  }
  if (/respuesta del backend/i.test(m) || /no reconocida/i.test(m)) {
    return 'No pudimos mostrar los resultados. Inténtalo de nuevo.'
  }
  return m || 'Ocurrió un error. Inténtalo de nuevo.'
}
