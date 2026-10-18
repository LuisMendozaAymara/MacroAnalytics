import { AssistantAnswer, ChartConfig, DeferredReport, NLQueryOutcome, NLQueryRequest, PopularSeries, QueryRequest, QueryResponse, RatingSummary, SeriesMeta, SeriesSuggestResponse } from '@/types'
import { getAuthHeaders, notifyAuthExpired, type AuthUser } from '@/lib/auth'
import { getStoredLevel, type LearningLevel } from '@/lib/learningProfile'
import { friendlyApiError, SERVICE_UNAVAILABLE } from '@/lib/userText'

const BASE = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

/** Perfil de aprendizaje para nombres legibles en el backend. */
export function getAudienceLevel(): LearningLevel {
  return getStoredLevel() ?? 'ciudadano'
}

export interface BackendHealth {
  ok: boolean
  message: string
  version?: string
  llmConfigured?: boolean
  multiChart?: boolean
}

/** Verifica backend v2 y POST /query. */
export async function checkBackendHealth(): Promise<BackendHealth> {
  try {
    const res = await fetch(`${BASE}/`, { cache: 'no-store' })
    if (!res.ok) {
      return { ok: false, message: SERVICE_UNAVAILABLE }
    }

    const data = await res.json()

    if (data.version === '2.0') {
      if (!data.multi_chart) {
        return { ok: false, message: 'Servicio no disponible.', version: '2.0' }
      }
      return {
        ok: true,
        message: 'Servicio disponible',
        version: '2.0',
        llmConfigured: Boolean(data.llm_configured),
        multiChart: true,
      }
    }

    const openapiRes = await fetch(`${BASE}/openapi.json`, { cache: 'no-store' })
    const openapi = openapiRes.ok ? await openapiRes.json() : { paths: {} }
    if (!openapi.paths?.['/query']) {
      return { ok: false, message: SERVICE_UNAVAILABLE }
    }

    return { ok: true, message: 'Servicio disponible', version: data.version }
  } catch {
    return { ok: false, message: 'No pudimos conectar con el servicio. Verifica que la aplicación esté en ejecución.' }
  }
}


export interface CatalogSearchParams {
  featured?: boolean
  q?: string
  category?: string
  frequency?: string
  limit?: number
}

/** v1 compat — lista destacadas o busca por filtros */
export async function fetchSeries(params: CatalogSearchParams = {}): Promise<SeriesMeta[]> {
  const search = new URLSearchParams()
  if (params.featured) search.set('featured', 'true')
  if (params.q) search.set('q', params.q)
  if (params.category) search.set('category', params.category)
  if (params.frequency) search.set('frequency', params.frequency)
  if (params.limit) search.set('limit', String(params.limit))
  const qs = search.toString()
  const res = await fetch(`${BASE}/series${qs ? `?${qs}` : ''}`)
  if (!res.ok) throw new Error('Error al cargar el catálogo de series')
  return res.json()
}

/** v2 — búsqueda en /catalog/search */
export async function searchCatalog(q: string, limit = 20): Promise<SeriesMeta[]> {
  const params = new URLSearchParams({ q, limit: String(limit) })
  const res = await fetch(`${BASE}/catalog/search?${params}`)
  if (!res.ok) throw new Error('Error al buscar indicadores')
  return res.json()
}

/** v2 — sugerencias semánticas RAG (fallback textual) para autocompletado NL */
export async function suggestSeries(q: string, limit = 6): Promise<SeriesSuggestResponse> {
  const params = new URLSearchParams({ q, limit: String(limit) })
  const res = await fetch(`${BASE}/catalog/suggest?${params}`)
  if (!res.ok) throw new Error('Error al obtener sugerencias')
  return res.json()
}

function toAuthUser(data: {
  token: string
  username: string
  expires_in?: number
  is_admin?: boolean
}): AuthUser {
  const expiresAt =
    typeof data.expires_in === 'number' ? Date.now() + data.expires_in * 1000 : undefined
  return {
    token: data.token,
    username: data.username,
    expiresAt,
    isAdmin: Boolean(data.is_admin),
  }
}

export async function loginUser(username: string, password: string): Promise<AuthUser> {
  const res = await fetch(`${BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error al iniciar sesión' }))
    throw new Error(typeof err.detail === 'string' ? err.detail : 'Error al iniciar sesión')
  }
  return toAuthUser(await res.json())
}

export async function registerUser(username: string, password: string): Promise<AuthUser> {
  const res = await fetch(`${BASE}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error al registrarse' }))
    throw new Error(typeof err.detail === 'string' ? err.detail : 'Error al registrarse')
  }
  return toAuthUser(await res.json())
}

/** Cierra sesión en el servidor (revoca el token). Best-effort. */
export async function logoutServer(): Promise<void> {
  try {
    await fetch(`${BASE}/auth/logout`, {
      method: 'POST',
      headers: { ...getAuthHeaders() },
    })
  } catch {
    /* ignore */
  }
}

/** Error al verificar sesión; `status` 401 = token inválido o expirado. */
export class AuthVerificationError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message)
    this.name = 'AuthVerificationError'
  }
}

/** Valida el token almacenado contra el backend. */
export async function fetchAuthMe(): Promise<{ username: string; isAdmin: boolean }> {
  const res = await fetch(`${BASE}/auth/me`, {
    headers: { ...getAuthHeaders() },
    cache: 'no-store',
  })
  if (res.status === 401) {
    notifyAuthExpired()
    throw new AuthVerificationError('Sesión expirada', 401)
  }
  if (!res.ok) {
    throw new AuthVerificationError('No se pudo verificar la sesión', res.status)
  }
  const data = await res.json()
  return { username: data.username, isAdmin: Boolean(data.is_admin) }
}

export async function submitNLQuery(req: NLQueryRequest): Promise<NLQueryOutcome> {
  const payload = {
    ...req,
    audience_level: req.audience_level ?? getAudienceLevel(),
    // Gráficos al instante; el informe del analista llega después (fetchDeferredReport).
    report_mode: req.report_mode ?? 'deferred',
  }
  const res = await fetch(`${BASE}/query`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error desconocido' }))
    const detail = err.detail

    if (res.status === 401) {
      notifyAuthExpired()
      throw new Error(
        typeof detail === 'string' ? detail : 'Tu sesión expiró. Vuelve a iniciar sesión.',
      )
    }

    if (res.status === 404 && detail === 'Not Found') {
      throw new Error(
        'El servicio no está disponible en este momento. Inténtalo de nuevo en unos momentos.',
      )
    }

    const message =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('. ')
          : 'No fue posible generar la visualización'

    if (res.status === 404 && message.includes('No hay datos')) {
      throw new Error(
        `${message} Sea más específico con indicador y fechas.`,
      )
    }

    throw new Error(friendlyApiError(message))
  }

  const data: unknown = await res.json()
  const kind = (data as { kind?: unknown } | null)?.kind
  if (kind === 'out_of_domain' || kind === 'clarification') {
    return data as NLQueryOutcome
  }
  return normalizeQueryResponse(data, req.query_text) as QueryResponse
}

/** Espera máxima por petición del informe diferido (sondeo largo en el servidor). */
const REPORT_WAIT_S = 20
/** Plazo total para recibir el informe diferido antes de rendirse. */
const REPORT_DEADLINE_MS = 120_000
const REPORT_UNAVAILABLE =
  'No pudimos obtener el informe del analista. Los gráficos y los datos siguen siendo válidos.'

function waitMs(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(timer)
        reject(new DOMException('Cancelado', 'AbortError'))
      },
      { once: true },
    )
  })
}

/**
 * Informe del analista de una consulta con report_mode="deferred".
 * Sondea GET /query/{id}/report (el servidor espera hasta REPORT_WAIT_S por petición)
 * hasta que el informe esté listo o falle; tolera cortes de red puntuales.
 */
export async function fetchDeferredReport(queryId: string, signal?: AbortSignal): Promise<DeferredReport> {
  const deadline = Date.now() + REPORT_DEADLINE_MS
  let failures = 0
  while (Date.now() < deadline) {
    let res: Response
    try {
      res = await fetch(
        `${BASE}/query/${encodeURIComponent(queryId)}/report?wait=${REPORT_WAIT_S}`,
        { headers: { ...getAuthHeaders() }, cache: 'no-store', signal },
      )
    } catch (e) {
      if (signal?.aborted) throw e
      if (++failures >= 3) throw new Error(REPORT_UNAVAILABLE)
      await waitMs(1500, signal)
      continue
    }
    if (res.status === 401) {
      notifyAuthExpired()
      throw new Error('Tu sesión expiró. Vuelve a iniciar sesión.')
    }
    if (res.status === 404) {
      throw new Error('El informe ya no está disponible. Vuelve a realizar la consulta para generarlo.')
    }
    if (!res.ok) {
      if (++failures >= 3) throw new Error(REPORT_UNAVAILABLE)
      await waitMs(1500, signal)
      continue
    }
    const data = (await res.json()) as DeferredReport
    if (data.status !== 'pending') return data
  }
  throw new Error(
    'El informe está tardando más de lo esperado. Los gráficos y los datos ya son válidos; vuelve a intentarlo en unos momentos.',
  )
}

/** Respuesta con el informe diferido incorporado (texto + campos de metadata del informe). */
export function mergeDeferredReport(response: QueryResponse, report: DeferredReport): QueryResponse {
  const info = response.metadata.report
  return {
    ...response,
    economist_analysis: report.economist_analysis ?? '',
    metadata: {
      ...response.metadata,
      ...(report.metadata ?? {}),
      report: info ? { ...info, status: report.status } : info,
    },
  }
}

function normalizeQueryResponse(data: unknown, queryText: string): QueryResponse {
  const raw = data as Record<string, unknown>

  if (raw && Array.isArray(raw.charts) && raw.charts.length > 0) {
    return raw as unknown as QueryResponse
  }

  if (raw && typeof raw.chart_type === 'string' && Array.isArray(raw.series)) {
    const chart = raw as unknown as ChartConfig
    return {
      query_text: queryText,
      charts: [chart],
      economist_analysis: chart.description,
      metadata: {
        series_code: chart.metadata.series_code,
        series_codes: chart.metadata.series_codes,
        api_name: chart.metadata.api_name,
        category: chart.metadata.category,
        category_label: chart.metadata.category_label,
        source: chart.metadata.source,
        frequency: chart.metadata.frequency,
        n_points: chart.metadata.n_points,
        used_llm: chart.metadata.used_llm,
        confidence: chart.metadata.confidence,
        llm_explanation: chart.metadata.llm_explanation,
        economist_used_llm: false,
        chart_count: 1,
      },
    }
  }

  throw new Error('No pudimos mostrar los resultados. Inténtalo de nuevo.')
}

export async function fetchVisualization(req: QueryRequest): Promise<ChartConfig> {
  const res = await fetch(`${BASE}/visualize`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error desconocido' }))
    const detail = err.detail
    const message =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('. ')
          : 'Error al generar la visualización'
    throw new Error(friendlyApiError(message || 'Error al generar la visualización'))
  }
  return res.json()
}

/** Convierte respuesta v1 /visualize al formato multi-gráfico del frontend. */
export function chartToQueryResponse(chart: ChartConfig, queryText: string): QueryResponse {
  return {
    query_text: queryText,
    charts: [chart],
    economist_analysis: chart.description,
    metadata: {
      series_code: chart.metadata.series_code,
      series_codes: chart.metadata.series_codes,
      api_name: chart.metadata.api_name,
      category: chart.metadata.category,
      category_label: chart.metadata.category_label,
      source: chart.metadata.source,
      frequency: chart.metadata.frequency,
      n_points: chart.metadata.n_points,
      used_llm: false,
      economist_used_llm: false,
      chart_count: 1,
    },
  }
}

export async function submitStructuredQuery(req: QueryRequest): Promise<QueryResponse> {
  const payload = {
    ...req,
    audience_level: req.audience_level ?? getAudienceLevel(),
  }
  const res = await fetch(`${BASE}/report`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error desconocido' }))
    const detail = err.detail
    const message =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('. ')
          : 'No fue posible generar el informe'
    throw new Error(friendlyApiError(message || 'No fue posible generar el informe'))
  }
  const data = await res.json()
  const label = req.series_code
  const queryText = `${label} (${req.date_from} – ${req.date_to})`
  return normalizeQueryResponse(data, (data as QueryResponse).query_text || queryText)
}


export async function fetchPopular(limit = 8): Promise<PopularSeries[]> {
  const res = await fetch(`${BASE}/popular?limit=${limit}`)
  if (!res.ok) throw new Error('Error al cargar series populares')
  return res.json()
}

export async function fetchPreview(
  code: string,
  months = 12,
): Promise<{ series_code: string; data: { date: string; value: number | null }[] }> {
  const res = await fetch(`${BASE}/series/${code}/preview?months=${months}`)
  if (!res.ok) throw new Error('No pudimos cargar la vista previa del indicador.')
  return res.json()
}

/** Asistente educativo conceptual, adaptado al nivel de aprendizaje. */
export async function askAssistant(
  question: string,
  level: string,
  sessionId: string,
): Promise<AssistantAnswer> {
  const res = await fetch(`${BASE}/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, level, session_id: sessionId }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error al consultar el asistente' }))
    throw new Error(typeof err.detail === 'string' ? err.detail : 'Error al consultar el asistente')
  }
  return res.json()
}

export function getOrCreateSessionId(): string {
  const key = 'macroanalytics_session_id'
  if (typeof window === 'undefined') return 'ssr'
  let id = sessionStorage.getItem(key)
  if (!id) {
    id = `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`
    sessionStorage.setItem(key, id)
  }
  return id
}

/** Identificador estable del votante (persistente entre sesiones) para valoraciones. */
export function getVoterId(): string {
  const key = 'macroanalytics_voter_id'
  if (typeof window === 'undefined') return 'ssr'
  let id = window.localStorage.getItem(key)
  if (!id) {
    id = `v-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
    window.localStorage.setItem(key, id)
  }
  return id
}

export async function fetchRatings(seriesCode: string, voterId: string): Promise<RatingSummary> {
  const params = new URLSearchParams({ voter_id: voterId })
  const res = await fetch(`${BASE}/ratings/${encodeURIComponent(seriesCode)}?${params}`, {
    cache: 'no-store',
  })
  if (!res.ok) throw new Error('Error al cargar las valoraciones')
  return res.json()
}

export async function fetchRatingsBatch(
  codes: string[],
  voterId: string,
): Promise<Record<string, RatingSummary>> {
  if (codes.length === 0) return {}
  const params = new URLSearchParams({ codes: codes.join(','), voter_id: voterId })
  const res = await fetch(`${BASE}/ratings?${params}`, { cache: 'no-store' })
  if (!res.ok) throw new Error('Error al cargar las valoraciones')
  return res.json()
}

export async function submitRating(input: {
  seriesCode: string
  voterId: string
  stars: number
  comment?: string
}): Promise<RatingSummary> {
  const res = await fetch(`${BASE}/ratings`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      series_code: input.seriesCode,
      voter_id: input.voterId,
      stars: input.stars,
      comment: input.comment ?? null,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error al enviar la valoración' }))
    throw new Error(typeof err.detail === 'string' ? err.detail : 'Error al enviar la valoración')
  }
  return res.json()
}
