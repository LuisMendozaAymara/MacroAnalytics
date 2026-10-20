import { getAuthHeaders } from '@/lib/auth'

const BASE = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

async function adminFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...getAuthHeaders(),
      ...init?.headers,
    },
    cache: 'no-store',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error de administración' }))
    throw new Error(typeof err.detail === 'string' ? err.detail : 'Acceso denegado o error del servidor')
  }
  return res.json()
}

export interface AdminKpis {
  total_queries: number
  queries_30d: number
  total_users: number
  success_rate_pct: number
  avg_response_ms: number | null
  rag_usage_pct: number
  web_search_count?: number
  web_context_usage_pct?: number
  total_tokens: number
  estimated_cost_usd: number
  rag_indexed_docs: number
  rag_query_logs: number
  ratings_count: number
}

export interface AdminDashboard {
  ok: boolean
  kpis: AdminKpis
  rag: Record<string, unknown>
  system: {
    uptime_seconds: number
    cpu_percent: number | null
    memory_used_mb: number | null
    memory_percent: number | null
  }
}

export interface RagLogItem {
  id: number
  query_text: string
  source: string
  username: string | null
  doc_count: number
  embed_ms: number | null
  search_ms: number | null
  llm_ms: number | null
  tokens_total: number | null
  estimated_cost_usd: number | null
  created_at: string | null
}

export interface RagLogDetail extends RagLogItem {
  session_id: string | null
  documents: Array<{
    doc_type: string
    ref_id: string
    title: string
    distance?: number
    similarity?: number
    content_preview?: string
  }>
  context_sent: string | null
  response_text: string | null
}

export async function fetchAdminDashboard(): Promise<AdminDashboard> {
  return adminFetch('/admin/dashboard')
}

export interface AdminAiAnalytics {
  rag_usage_pct?: number
  web_search_count?: number
  web_context_usage_pct?: number
  rag_log_count?: number
  avg_timings_ms?: Record<string, unknown>
  daily?: Array<Record<string, unknown>>
  daily_trends?: Array<Record<string, unknown>>
}

export async function fetchAdminAiAnalytics(days = 30): Promise<AdminAiAnalytics> {
  return adminFetch(`/admin/analytics/ai?days=${days}`)
}

export interface MetadataWordItem {
  term: string
  count: number
}

export interface TermBubbleNode {
  id: string
  value?: number
  children?: TermBubbleNode[]
}

export interface MetadataAnalytics {
  ok: boolean
  source: string
  summary: {
    total_series: number
    categories: number
    groups: number
    distinct_keywords: number
    columns_detected: string[]
  }
  distributions: {
    categories: Array<{ label: string; count: number }>
    frequencies: Array<{ label: string; count: number }>
    units: Array<{ label: string; count: number }>
  }
  keywords: MetadataWordItem[]
  term_bubbles: TermBubbleNode
}

export async function fetchAdminMetadataAnalytics(): Promise<MetadataAnalytics> {
  return adminFetch('/admin/analytics/metadata')
}

/** Clases de sentimiento que emite el backend (normalizadas en minúsculas). */
export type SentimentKey = 'positive' | 'neutral' | 'negative'

export interface FeedbackSentimentItem {
  id: number | string
  series_code: string
  stars: number
  comment: string | null
  sentiment_label: string
  sentiment_score: number
  sentiment_theme: string | null
  updated_at: string | null
}

export interface FeedbackSentimentAnalytics {
  ok: boolean
  openai_available: boolean
  last_updated: string
  summary: {
    total_ratings: number
    with_comments: number
    average_stars: number | null
    positive_pct: number
    neutral_pct: number
    negative_pct: number
    average_score: number
  }
  gpt_summary: string | null
  distribution: {
    sentiment: Array<{ label: string; key: SentimentKey; count: number }>
    stars: Array<{ label: string; count: number }>
  }
  by_series: Array<{
    series_code: string
    count: number
    positive: number
    neutral: number
    negative: number
    avg_score: number
  }>
  themes: Array<{ term: string; count: number }>
  timeline: Array<{ date: string; positive: number; neutral: number; negative: number }>
  recent: FeedbackSentimentItem[]
  analysis_meta: {
    used_llm: boolean
    newly_analyzed: number
    tokens: number
  }
}

export async function fetchAdminFeedbackSentiment(refresh = true): Promise<FeedbackSentimentAnalytics> {
  return adminFetch(`/admin/analytics/feedback-sentiment?refresh=${refresh ? 'true' : 'false'}`)
}

export async function fetchRagLogs(limit = 50, offset = 0) {
  return adminFetch<{ items: RagLogItem[]; total: number }>(
    `/admin/rag/logs?limit=${limit}&offset=${offset}`,
  )
}

export async function fetchRagLogDetail(id: number): Promise<RagLogDetail> {
  return adminFetch(`/admin/rag/logs/${id}`)
}

export async function fetchAdminKnowledge() {
  return adminFetch('/admin/knowledge')
}

export async function triggerAdminReindex(force = false) {
  return adminFetch('/admin/knowledge/reindex', {
    method: 'POST',
    body: JSON.stringify({ include_series: true, force }),
  })
}

/** Una ejecución de la ingesta de documentos oficiales (BCRP/INEI). */
export interface DocIngestRun {
  motivo: string
  inicio: string
  fin: string | null
  ok: boolean
  fuentes: Record<
    string,
    { estado: string; detalle?: string; candidatos: number; nuevos: number; ya_indexados: number; errores: number }
  >
  nuevos: { doc_id: string; titulo: string; fuente_id: string; periodo: string | null; fragmentos: number }[]
  errores: string[]
  tokens: number
  costo_usd: number
  tope_usd: number
  presupuesto_agotado: boolean
  peticiones: number
  mb_descargados: number
  duracion_s: number
}

export interface DocIngestStatus {
  en_curso: boolean
  inicio_actual: string | null
  ultima: DocIngestRun | null
  proxima: string | null
  intervalo_horas: number
  max_usd_por_ejecucion: number
  manifiesto: {
    documentos: number
    por_estado: Record<string, number>
    fuentes: Record<string, { estado?: string; detalle?: string; candidatos?: number; revisado?: string }>
    actualizado: string | null
  }
  /** Carpeta de entrada: PDF descargados a mano (p. ej. BCRP). */
  entrada?: DocInboxStatus
}

export interface DocInboxStatus {
  directorio: string
  /** Archivos que esperan la próxima ejecución. */
  pendientes: string[]
  /** Archivos en rechazados/ con el motivo de su .error.txt. */
  rechazados: { archivo: string; motivo: string }[]
  procesados_ultima: { archivo: string; doc_type: string; titulo: string; periodo: string | null; fragmentos: number }[]
  duplicados_ultima: { archivo: string; sha256: string }[]
  pendientes_ultima: { archivo: string; motivo: string }[]
  max_mb: number
  error?: string
}

export async function fetchDocIngestStatus(): Promise<DocIngestStatus> {
  return adminFetch('/admin/fuentes/estado')
}

export async function triggerDocIngest(): Promise<{ started: boolean; estado: DocIngestStatus }> {
  return adminFetch('/admin/fuentes/actualizar', { method: 'POST' })
}

export async function fetchAdminUsage(limit = 20): Promise<Record<string, unknown>> {
  return adminFetch(`/admin/usage?limit=${limit}`)
}

export async function fetchAdminFeedback(limit = 50): Promise<Record<string, unknown>> {
  return adminFetch(`/admin/feedback?limit=${limit}`)
}

export async function fetchAdminEvents(limit = 80): Promise<Record<string, unknown>> {
  return adminFetch(`/admin/events?limit=${limit}`)
}

export async function fetchAdminQueries(limit = 50): Promise<Record<string, unknown>> {
  return adminFetch(`/admin/queries?limit=${limit}`)
}

export async function fetchAuthMe(): Promise<{ username: string; is_admin: boolean }> {
  return adminFetch('/auth/me')
}
