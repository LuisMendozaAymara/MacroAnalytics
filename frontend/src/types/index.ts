export interface SeriesMeta {
  code: string
  name: string
  name_short?: string
  category: string
  category_label?: string
  group?: string
  unit: string
  frequency: string
  value_kind?: string
  date_start?: string
  date_end?: string
  rag_distance?: number
  rag_score?: number
}

export interface SeriesSuggestResponse {
  source: 'rag' | 'text'
  suggestions: SeriesMeta[]
}

export interface PlotlySeries {
  name: string
  dates: string[]
  values: (number | null)[]
  color?: string
  labels?: string[]
  /** Institución de la serie cuando el gráfico mezcla fuentes (BCRP, Banco Mundial, FMI…). */
  source?: string
}

export interface ChartConfig {
  chart_type: 'line' | 'bar_signed' | 'bar_grouped' | 'bar_level' | 'area' | 'scatter' | 'kpi' | 'pie' | 'step' | 'histogram' | 'heatmap' | 'waterfall' | 'hbar' | RelationChartType
  title: string
  x_label: string
  y_label: string
  unit: string
  series: PlotlySeries[]
  description: string
  heatmap?: { x: string[]; y: string[]; z: (number | null)[][] }
  waterfall?: { dates: string[]; values: (number | null)[]; measures: string[] }
  metadata: {
    series_code: string
    series_codes?: string[]
    category: string
    category_label?: string
    /** Fuente(s) de la vista: «Banco Central de Reserva del Perú; Banco Mundial (WDI)». */
    source: string
    /** Fuente por código de serie. */
    sources?: Record<string, string>
    frequency: string
    n_points: number
    api_name?: string
    chart_reason?: string
    view_analysis?: string
    section_order?: number
    section_title?: string
    /** El backend marca los gráficos destacados para el perfil activo. */
    featured?: boolean
    /** Relevancia asignada por el backend (mayor = más relevante). */
    score?: number
    /** Nombre técnico BCRP cuando `api_name` ya fue humanizado por el backend. */
    technical_name?: string
    /** Etiqueta legible de la serie para cada perfil (calculada en el backend). */
    display_labels?: Partial<Record<'ciudadano' | 'estudiante' | 'profesional', string>>
    used_llm?: boolean
    confidence?: number
    llm_explanation?: string
    /** Estadísticas del par de series (vistas relacionales), calculadas en el backend. */
    relations?: ChartRelations
  }
}

/** Vistas relacionales de consultas con 2+ series. */
export type RelationChartType =
  | 'difference'
  | 'spread'
  | 'index100'
  | 'dual_axis'
  | 'scatter_regression'
  | 'lag_correlation'
  | 'rolling_correlation'

/** `metadata.relations`: r de Pearson (niveles), regresión y rezagos (variaciones). */
export interface ChartRelations {
  pearson_r?: number | null
  r2?: number | null
  n?: number | null
  slope?: number | null
  intercept?: number | null
  /** Rezago de máxima |r|; positivo = la primera serie se adelanta. */
  best_lag?: number | null
  best_lag_r?: number | null
  lag_basis?: string
  same_unit?: boolean
  comparable?: boolean
  labels?: string[]
  units?: string[]
  value_kinds?: string[]
  /** Períodos por año (12 mensual, 4 trimestral…). */
  ppy?: number
  index_base_date?: string
  lags?: { lag: number; r: number | null; n: number }[]
  max_lag?: number
  window?: number
  title_suffix?: string
  period?: string[]
}

/** Respuesta multi-gráfico + análisis */
export interface QueryResponse {
  query_text: string
  charts: ChartConfig[]
  economist_analysis: string
  metadata: {
    series_code: string
    series_codes?: string[]
    api_name?: string
    category: string
    category_label?: string
    /** Fuente(s) de la respuesta: «Banco Central de Reserva del Perú; Banco Mundial (WDI)». */
    source: string
    /** Fuente por código de serie (respuestas que combinan proveedores). */
    sources?: Record<string, string>
    frequency: string
    n_points: number
    used_llm?: boolean
    orchestrator_used_llm?: boolean
    confidence?: number
    llm_explanation?: string
    economist_used_llm?: boolean
    chart_count?: number
    openai_model?: string
    openai_usage?: OpenAIUsage
    overview?: boolean
    web_context?: WebContextSnippet[]
    web_sources?: WebSourceItem[]
    web_context_used?: boolean
    /** Fuentes numeradas [n] del informe del analista (glosario, metodología, fichas de series). */
    report_sources?: ReportSourceItem[]
    /** Chequeo posterior del informe (solo advierte; no bloquea). */
    report_checks?: ReportChecks
    analysis_type?: string
    period_note?: string
    date_from?: string
    date_to?: string
    planner_explanation?: string
    /** Otras lecturas de un término suelto («crédito», «liquidez»): se respondió con la principal. */
    alternativas?: ReadingAlternative[] | null
    /** Informe diferido (report_mode="deferred"): se recoge con GET /query/{query_id}/report. */
    report?: DeferredReportInfo
  }
}

export type ReportStatus = 'pending' | 'ready' | 'error'

/** metadata.report de una respuesta cuyo informe se genera en segundo plano. */
export interface DeferredReportInfo {
  mode: 'deferred'
  status: ReportStatus
  query_id: string
  url?: string
}

/** Campos de metadata que llegan con el informe diferido. */
export type ReportMetadata = Pick<
  QueryResponse['metadata'],
  'economist_used_llm' | 'openai_usage' | 'web_sources' | 'web_context_used' | 'report_sources' | 'report_checks'
>

/** Cuerpo de GET /query/{query_id}/report. */
export interface DeferredReport {
  query_id: string
  status: ReportStatus
  economist_analysis?: string
  metadata?: ReportMetadata
  error?: string
  elapsed_ms?: number
}

export interface OpenAIUsageDetail {
  prompt_tokens?: number
  completion_tokens?: number
  total_tokens?: number
  calls?: number
  model?: string
}

export interface OpenAIUsage {
  orchestrator?: OpenAIUsageDetail
  economist?: OpenAIUsageDetail
  total_tokens?: number
  total_calls?: number
}

export interface WebContextSnippet {
  title: string
  snippet: string
  url: string
  source?: string
}

/** Documento del CONTEXTO DOCUMENTAL citado en el informe como [n]. */
export interface ReportSourceItem {
  n: number
  doc_type:
    | 'glossary'
    | 'methodology'
    | 'series'
    | 'reporte_inflacion'
    | 'programa_monetario'
    | 'glosario'
    | 'inei_tecnico'
    | string
  ref_id: string
  title: string
  /** Institución o procedencia (BCRP, INEI, catálogo de series, redacción propia). */
  source?: string
  /** Fecha de publicación (YYYY-MM-DD) de un documento oficial. */
  date?: string | null
  /** Período que analiza el documento («setiembre 2026»). */
  period?: string | null
  /** Página(s) del fragmento citado («4» o «4-5»). */
  page?: string | null
  /** Enlace al documento (con #page=N para los PDF). */
  url?: string | null
}

export interface ReportChecks {
  period_ok: boolean
  years_outside: number[]
  allowed_years: [number, number] | null
  comparison_ok: boolean | null
  missing_series: string[]
  citations: number[]
  invalid_citations: number[]
  /** Verificación de cifras citadas (solo cuando el informe recibió documentos). */
  citation_numbers_ok?: boolean
  unsupported_numbers?: { cifra: string; citas: number[]; oracion: string }[]
  uncited_doc_numbers?: { cifra: string; oracion: string }[]
  warnings: string[]
}

export interface WebSourceItem {
  title: string
  publisher?: string
  url: string
  snippet?: string
}

export interface NLQueryRequest {
  query_text: string
  session_id: string
  audience_level?: 'ciudadano' | 'estudiante' | 'profesional'
  /** Respuesta a una aclaración previa (id de la opción elegida). */
  clarification_answer?: string
  clarification_context?: Record<string, unknown>
  /** 'deferred': gráficos al instante y el informe del analista después (por defecto en la app). */
  report_mode?: 'sync' | 'deferred'
}

/** La consulta no trata de estadísticas del BCRP (POST /query, kind=out_of_domain). */
export interface OutOfDomainNotice {
  kind: 'out_of_domain'
  original_query: string
  message: string
  suggestions: string[]
}

export interface ClarificationOptionItem {
  id: string
  label: string
  description: string
  series_codes: string[]
  date_from: string
  date_to: string
  analysis_type: string
}

/** La consulta admite varias lecturas: el usuario elige una (kind=clarification). */
export interface ClarificationPrompt {
  kind: 'clarification'
  original_query: string
  interpretation: string
  question: string
  options: ClarificationOptionItem[]
  allow_free_text: boolean
  context: Record<string, unknown>
}

/** Lo que puede devolver POST /query: resultado, negativa o pregunta de aclaración. */
export type NLQueryOutcome = QueryResponse | OutOfDomainNotice | ClarificationPrompt

export function isQueryNotice(
  outcome: NLQueryOutcome,
): outcome is OutOfDomainNotice | ClarificationPrompt {
  const kind = (outcome as { kind?: string }).kind
  return kind === 'out_of_domain' || kind === 'clarification'
}

export interface ReadingAlternative {
  label: string
  description: string
  series: string[]
  analysis_type: AnalysisType
}

export interface QueryRequest {
  series_code: string
  date_from: string
  date_to: string
  analysis_type: AnalysisType
  compare_series_code?: string
  chart_override?: string
  audience_level?: 'ciudadano' | 'estudiante' | 'profesional'
}

export type AnalysisType = 'evolution' | 'variation' | 'comparison' | 'point'

export interface SparkPoint {
  date: string
  value: number | null
}

export interface PopularSeries {
  series_code: string
  series_name: string
  category: string
  unit: string
  query_count: number
  sparkline: SparkPoint[]
  avg_rating?: number | null
  rating_count?: number
  last_queried_at?: string | null
}

export interface RatingComment {
  stars: number
  comment: string | null
  date: string
}

export interface RatingSummary {
  count: number
  average: number
  distribution: Record<string, number>
  my_rating: number | null
  my_comment: string | null
  recent_comments: RatingComment[]
}

export interface AssistantSource {
  title: string
  doc_type: 'glossary' | 'methodology' | 'series'
  ref_id: string
}

export interface AssistantAnswer {
  answer: string
  sources: AssistantSource[]
  used_llm: boolean
  rag_available: boolean
  level?: string
}
