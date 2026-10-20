'use client'

import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { useAuth } from '@/context/AuthContext'
import MetadataDashboard from '@/components/admin/MetadataDashboard'
import FeedbackSentimentDashboard from '@/components/admin/FeedbackSentimentDashboard'
import DailyTrendChart from '@/components/admin/DailyTrendChart'
import FuentesDatosPanel from '@/components/admin/FuentesDatosPanel'
import DocumentSourcesPanel from '@/components/admin/DocumentSourcesPanel'
import { ADMIN_PALETTE } from '@/components/admin/theme'
import { KpiTile } from '@/components/admin/ui'
import {
  fetchAdminAiAnalytics,
  fetchAdminDashboard,
  fetchAdminEvents,
  fetchAdminFeedback,
  fetchAdminFeedbackSentiment,
  fetchAdminMetadataAnalytics,
  fetchAdminQueries,
  fetchAdminUsage,
  fetchAuthMe,
  fetchRagLogDetail,
  fetchRagLogs,
  type AdminDashboard,
  type AdminAiAnalytics,
  type FeedbackSentimentAnalytics,
  type MetadataAnalytics,
  type RagLogDetail,
  type RagLogItem,
} from '@/lib/adminApi'

type Tab =
  | 'dashboard'
  | 'metadata'
  | 'ai'
  | 'rag'
  | 'usage'
  | 'system'
  | 'feedback'
  | 'sentiment'
  | 'events'
  | 'fuentesDatos'

const TABS: { id: Tab; label: string; icon: string }[] = [
  { id: 'dashboard', label: 'Panel general', icon: '◫' },
  { id: 'metadata', label: 'Metadatos', icon: '◉' },
  { id: 'ai', label: 'Motor inteligente', icon: '◎' },
  { id: 'rag', label: 'Contexto documental', icon: '⬡' },
  { id: 'usage', label: 'Uso', icon: '▥' },
  { id: 'system', label: 'Sistema', icon: '⬢' },
  { id: 'feedback', label: 'Valoraciones', icon: '★' },
  { id: 'sentiment', label: 'Sentimientos', icon: '◔' },
  { id: 'events', label: 'Eventos', icon: '≡' },
  { id: 'fuentesDatos', label: 'Fuentes de datos', icon: '⊕' },
]

function RagPipelineDiagram() {
  const steps = [
    { t: 'Consulta NL', c: ADMIN_PALETTE.blue },
    { t: 'Embedding', c: ADMIN_PALETTE.purple },
    { t: 'Búsqueda semántica', c: ADMIN_PALETTE.teal },
    { t: 'Contexto + LLM', c: ADMIN_PALETTE.amber },
    { t: 'Gráficos + informe', c: ADMIN_PALETTE.green },
  ]
  return (
    <div
      className="rounded-lg border p-4 overflow-x-auto"
      style={{ background: ADMIN_PALETTE.panel, borderColor: ADMIN_PALETTE.border }}
    >
      <p className="text-[10px] uppercase tracking-widest mb-3" style={{ color: ADMIN_PALETTE.muted }}>
        Flujo de consulta inteligente
      </p>
      <div className="flex items-center gap-2 min-w-[640px]">
        {steps.map((s, i) => (
          <div key={s.t} className="flex items-center gap-2 flex-1">
            <div
              className="rounded-md px-3 py-2 text-center text-xs font-medium flex-1 border"
              style={{ borderColor: s.c, color: s.c, background: `${s.c}18` }}
            >
              {s.t}
            </div>
            {i < steps.length - 1 && (
              <span style={{ color: ADMIN_PALETTE.muted }} aria-hidden>
                →
              </span>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

export default function AdminPage() {
  const { ready, isAuthenticated, isAdmin, user } = useAuth()
  const [tab, setTab] = useState<Tab>('dashboard')
  const [verified, setVerified] = useState<boolean | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const [dashboard, setDashboard] = useState<AdminDashboard | null>(null)
  const [aiData, setAiData] = useState<AdminAiAnalytics | null>(null)
  const [ragLogs, setRagLogs] = useState<RagLogItem[]>([])
  const [ragDetail, setRagDetail] = useState<RagLogDetail | null>(null)
  const [usage, setUsage] = useState<Record<string, unknown> | null>(null)
  const [feedback, setFeedback] = useState<Record<string, unknown> | null>(null)
  const [events, setEvents] = useState<Record<string, unknown> | null>(null)
  const [queries, setQueries] = useState<Record<string, unknown> | null>(null)
  const [metadata, setMetadata] = useState<MetadataAnalytics | null>(null)
  const [sentiment, setSentiment] = useState<FeedbackSentimentAnalytics | null>(null)
  const [sentimentRefreshing, setSentimentRefreshing] = useState(false)

  useEffect(() => {
    if (!ready || !isAuthenticated) {
      setVerified(false)
      return
    }
    fetchAuthMe()
      .then(me => setVerified(me.is_admin))
      .catch(() => setVerified(false))
  }, [ready, isAuthenticated])

  const loadTab = useCallback(async (t: Tab) => {
    setLoading(true)
    setError(null)
    try {
      if (t === 'dashboard') setDashboard(await fetchAdminDashboard())
      if (t === 'metadata') setMetadata(await fetchAdminMetadataAnalytics())
      if (t === 'sentiment') setSentiment(await fetchAdminFeedbackSentiment(true))
      if (t === 'ai') setAiData(await fetchAdminAiAnalytics(30))
      if (t === 'rag') {
        const r = await fetchRagLogs(40)
        setRagLogs(r.items)
      }
      if (t === 'usage') setUsage(await fetchAdminUsage(15))
      if (t === 'feedback') setFeedback(await fetchAdminFeedback(40))
      if (t === 'events') {
        const [ev, q] = await Promise.all([fetchAdminEvents(60), fetchAdminQueries(40)])
        setEvents(ev)
        setQueries(q)
      }
      if (t === 'system') setDashboard(await fetchAdminDashboard())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Error cargando datos')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (verified) loadTab(tab)
  }, [verified, tab, loadTab])

  const refreshSentiment = useCallback(async () => {
    setSentimentRefreshing(true)
    setError(null)
    try {
      setSentiment(await fetchAdminFeedbackSentiment(true))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Error analizando sentimientos')
    } finally {
      setSentimentRefreshing(false)
    }
  }, [])

  useEffect(() => {
    if (tab !== 'sentiment' || !verified) return
    const timer = setInterval(() => {
      fetchAdminFeedbackSentiment(true)
        .then(setSentiment)
        .catch(() => undefined)
    }, 60000)
    return () => clearInterval(timer)
  }, [tab, verified])

  if (!ready || verified === null) {
    return (
      <div className="min-h-screen flex items-center justify-center" style={{ background: ADMIN_PALETTE.bg }}>
        <p style={{ color: ADMIN_PALETTE.muted }}>Verificando acceso…</p>
      </div>
    )
  }

  if (!isAuthenticated || !verified) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-4 px-4" style={{ background: ADMIN_PALETTE.bg }}>
        <p className="text-lg" style={{ color: ADMIN_PALETTE.text }}>
          Acceso restringido al administrador
        </p>
        <p className="text-sm text-center max-w-md" style={{ color: ADMIN_PALETTE.muted }}>
          Inicia sesión con una cuenta autorizada como administrador.
        </p>
        <Link href="/" className="text-sm underline" style={{ color: ADMIN_PALETTE.blue }}>
          Volver al inicio
        </Link>
      </div>
    )
  }

  const kpis = dashboard?.kpis

  return (
    <div className="min-h-screen flex" style={{ background: ADMIN_PALETTE.bg, color: ADMIN_PALETTE.text }}>
      <aside
        className="w-56 shrink-0 border-r flex flex-col"
        style={{ borderColor: ADMIN_PALETTE.border, background: ADMIN_PALETTE.sidebar }}
      >
        <div className="p-4 border-b" style={{ borderColor: ADMIN_PALETTE.border }}>
          <p className="text-xs font-bold uppercase tracking-widest" style={{ color: ADMIN_PALETTE.blue }}>
            MacroAnalytics Admin
          </p>
          <p className="text-[11px] mt-1 truncate" style={{ color: ADMIN_PALETTE.muted }}>
            {user?.username}
          </p>
        </div>
        <nav className="flex-1 p-2 space-y-0.5">
          {TABS.map(t => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className="w-full text-left px-3 py-2 rounded-md text-sm flex items-center gap-2 transition-colors"
              style={{
                background: tab === t.id ? `${ADMIN_PALETTE.blue}22` : 'transparent',
                color: tab === t.id ? ADMIN_PALETTE.blue : ADMIN_PALETTE.muted,
              }}
            >
              <span>{t.icon}</span>
              {t.label}
            </button>
          ))}
        </nav>
        <div className="p-3 border-t" style={{ borderColor: ADMIN_PALETTE.border }}>
          <Link href="/" className="text-xs hover:underline" style={{ color: ADMIN_PALETTE.muted }}>
            ← Volver a la app
          </Link>
        </div>
      </aside>

      <main className="flex-1 overflow-auto p-6 space-y-6">
        <header className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold">
              {TABS.find(t => t.id === tab)?.label}
            </h1>
            <p className="text-xs mt-0.5" style={{ color: ADMIN_PALETTE.muted }}>
              Monitoreo y administración de la plataforma de indicadores
            </p>
          </div>
          <button
            type="button"
            onClick={() => loadTab(tab)}
            className="text-xs px-3 py-1.5 rounded border"
            style={{ borderColor: ADMIN_PALETTE.border, color: ADMIN_PALETTE.muted }}
          >
            Actualizar
          </button>
        </header>

        {error && (
          <div className="rounded border px-4 py-3 text-sm" style={{ borderColor: ADMIN_PALETTE.red, color: ADMIN_PALETTE.red }}>
            {error}
          </div>
        )}

        {loading && (
          <p className="text-sm" style={{ color: ADMIN_PALETTE.muted }}>
            Cargando métricas…
          </p>
        )}

        {!loading && tab === 'dashboard' && kpis && (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 xl:grid-cols-5 gap-3">
              <KpiTile label="Consultas totales" value={kpis.total_queries} sub={`${kpis.queries_30d} últimos 30d`} accent={ADMIN_PALETTE.blue} />
              <KpiTile label="Usuarios" value={kpis.total_users} accent={ADMIN_PALETTE.purple} />
              <KpiTile label="Éxito" value={`${kpis.success_rate_pct}%`} accent={ADMIN_PALETTE.green} />
              <KpiTile label="Tiempo medio" value={kpis.avg_response_ms != null ? `${kpis.avg_response_ms} ms` : '—'} accent={ADMIN_PALETTE.amber} />
              <KpiTile label="Contexto documental" value={`${kpis.rag_usage_pct}%`} sub={`${kpis.rag_indexed_docs} documentos indexados`} accent={ADMIN_PALETTE.teal} />
              <KpiTile label="Búsquedas web" value={String(kpis.web_search_count ?? 0)} sub={`${kpis.web_context_usage_pct ?? 0}% consultas`} accent={ADMIN_PALETTE.purple} />
              <KpiTile label="Tokens" value={kpis.total_tokens.toLocaleString('es-PE')} accent={ADMIN_PALETTE.blue} />
              <KpiTile label="Costo est." value={`$${kpis.estimated_cost_usd.toFixed(4)}`} sub="USD aprox." accent={ADMIN_PALETTE.amber} />
              <KpiTile label="Trazas de contexto" value={kpis.rag_query_logs} accent={ADMIN_PALETTE.purple} />
              <KpiTile label="Valoraciones" value={kpis.ratings_count} accent={ADMIN_PALETTE.green} />
            </div>
            <RagPipelineDiagram />
          </>
        )}

        {!loading && tab === 'metadata' && metadata && <MetadataDashboard data={metadata} />}

        {!loading && tab === 'sentiment' && sentiment && (
          <FeedbackSentimentDashboard data={sentiment} onRefresh={refreshSentiment} refreshing={sentimentRefreshing} />
        )}

        {!loading && tab === 'ai' && aiData && (
          <div className="grid lg:grid-cols-2 gap-4">
            <div className="rounded-lg border p-3" style={{ background: ADMIN_PALETTE.panel, borderColor: ADMIN_PALETTE.border }}>
              <p className="text-[10px] uppercase tracking-widest mb-2" style={{ color: ADMIN_PALETTE.muted }}>
                Tendencia diaria de consultas
              </p>
              <DailyTrendChart trends={aiData.daily_trends ?? []} />
            </div>
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <KpiTile label="% con contexto documental" value={`${aiData.rag_usage_pct ?? 0}%`} accent={ADMIN_PALETTE.teal} />
                <KpiTile label="Búsquedas web" value={String(aiData.web_search_count ?? 0)} accent={ADMIN_PALETTE.purple} />
                <KpiTile label="% con contexto web" value={`${aiData.web_context_usage_pct ?? 0}%`} accent={ADMIN_PALETTE.amber} />
                <KpiTile label="Registros de contexto" value={String(aiData.rag_log_count ?? 0)} accent={ADMIN_PALETTE.purple} />
              </div>
              <div className="rounded-lg border p-3 text-sm space-y-2" style={{ background: ADMIN_PALETTE.panel, borderColor: ADMIN_PALETTE.border }}>
                <p className="text-[10px] uppercase tracking-widest" style={{ color: ADMIN_PALETTE.muted }}>
                  Tiempos medios del pipeline (ms)
                </p>
                <p>Embedding: {String((aiData.avg_timings_ms as Record<string, unknown>)?.embedding ?? '—')}</p>
                <p>Búsqueda vectorial: {String((aiData.avg_timings_ms as Record<string, unknown>)?.vector_search ?? '—')}</p>
                <p>Generación LLM: {String((aiData.avg_timings_ms as Record<string, unknown>)?.llm_generation ?? '—')}</p>
              </div>
            </div>
          </div>
        )}

        {!loading && tab === 'rag' && (
          <div className="space-y-4">
            <RagPipelineDiagram />
            <DocumentSourcesPanel />
            <div className="rounded-lg border overflow-hidden" style={{ borderColor: ADMIN_PALETTE.border }}>
              <table className="w-full text-sm">
                <thead style={{ background: ADMIN_PALETTE.panel }}>
                  <tr className="text-left text-[10px] uppercase tracking-wider" style={{ color: ADMIN_PALETTE.muted }}>
                    <th className="p-3">Fecha</th>
                    <th className="p-3">Consulta</th>
                    <th className="p-3">Docs</th>
                    <th className="p-3">Embed</th>
                    <th className="p-3">Búsqueda</th>
                    <th className="p-3"></th>
                  </tr>
                </thead>
                <tbody>
                  {ragLogs.map(log => (
                    <tr key={log.id} className="border-t" style={{ borderColor: ADMIN_PALETTE.border }}>
                      <td className="p-3 text-xs whitespace-nowrap" style={{ color: ADMIN_PALETTE.muted }}>
                        {log.created_at?.slice(0, 16).replace('T', ' ')}
                      </td>
                      <td className="p-3 max-w-xs truncate">{log.query_text}</td>
                      <td className="p-3 tabular-nums">{log.doc_count}</td>
                      <td className="p-3 tabular-nums">{log.embed_ms ?? '—'} ms</td>
                      <td className="p-3 tabular-nums">{log.search_ms ?? '—'} ms</td>
                      <td className="p-3">
                        <button
                          type="button"
                          className="text-xs underline"
                          style={{ color: ADMIN_PALETTE.blue }}
                          onClick={async () => {
                            try {
                              setRagDetail(await fetchRagLogDetail(log.id))
                            } catch (e) {
                              setError(e instanceof Error ? e.message : 'Error')
                            }
                          }}
                        >
                          Inspeccionar
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {ragDetail && (
              <div
                className="rounded-lg border p-4 space-y-4 max-h-[70vh] overflow-y-auto"
                style={{ background: ADMIN_PALETTE.panel, borderColor: ADMIN_PALETTE.blue }}
              >
                <div className="flex justify-between items-start gap-2">
                  <h3 className="font-medium">Detalle de contexto #{ragDetail.id}</h3>
                  <button type="button" onClick={() => setRagDetail(null)} style={{ color: ADMIN_PALETTE.muted }}>
                    ✕
                  </button>
                </div>
                <div>
                  <p className="text-[10px] uppercase tracking-widest mb-1" style={{ color: ADMIN_PALETTE.muted }}>
                    Consulta
                  </p>
                  <p className="text-sm">{ragDetail.query_text}</p>
                </div>
                <div>
                  <p className="text-[10px] uppercase tracking-widest mb-2" style={{ color: ADMIN_PALETTE.muted }}>
                    Documentos recuperados (similitud)
                  </p>
                  <ul className="space-y-2">
                    {ragDetail.documents.map((d, i) => (
                      <li key={i} className="text-xs rounded border p-2" style={{ borderColor: ADMIN_PALETTE.border }}>
                        <span className="font-medium">{d.title}</span>
                        <span className="ml-2" style={{ color: ADMIN_PALETTE.teal }}>
                          sim={d.similarity ?? '—'}
                        </span>
                        <p className="mt-1" style={{ color: ADMIN_PALETTE.muted }}>
                          {d.content_preview}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
                {ragDetail.context_sent && (
                  <div>
                    <p className="text-[10px] uppercase tracking-widest mb-1" style={{ color: ADMIN_PALETTE.muted }}>
                      Contexto enviado al LLM
                    </p>
                    <pre className="text-xs whitespace-pre-wrap rounded p-2 max-h-40 overflow-y-auto" style={{ background: ADMIN_PALETTE.bg }}>
                      {ragDetail.context_sent}
                    </pre>
                  </div>
                )}
                {ragDetail.response_text && (
                  <div>
                    <p className="text-[10px] uppercase tracking-widest mb-1" style={{ color: ADMIN_PALETTE.muted }}>
                      Respuesta generada
                    </p>
                    <p className="text-sm">{ragDetail.response_text}</p>
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {!loading && tab === 'usage' && usage && (
          <div className="grid lg:grid-cols-2 gap-4">
            <div className="rounded-lg border overflow-hidden" style={{ borderColor: ADMIN_PALETTE.border }}>
              <p className="p-3 text-[10px] uppercase tracking-widest border-b" style={{ borderColor: ADMIN_PALETTE.border, color: ADMIN_PALETTE.muted }}>
                Series más consultadas
              </p>
              <table className="w-full text-sm">
                <tbody>
                  {((usage.top_series as Array<Record<string, unknown>>) ?? []).map(s => (
                    <tr key={String(s.series_code)} className="border-t" style={{ borderColor: ADMIN_PALETTE.border }}>
                      <td className="p-2 pl-3">{String(s.series_name)}</td>
                      <td className="p-2 text-right tabular-nums" style={{ color: ADMIN_PALETTE.blue }}>
                        {String(s.query_count)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="rounded-lg border p-3" style={{ background: ADMIN_PALETTE.panel, borderColor: ADMIN_PALETTE.border }}>
              <p className="text-[10px] uppercase tracking-widest mb-2" style={{ color: ADMIN_PALETTE.muted }}>
                Palabras clave frecuentes
              </p>
              <div className="flex flex-wrap gap-2">
                {((usage.keywords as Array<{ term: string; count: number }>) ?? []).map(k => (
                  <span
                    key={k.term}
                    className="text-xs px-2 py-1 rounded-full border"
                    style={{ borderColor: ADMIN_PALETTE.border, color: ADMIN_PALETTE.teal }}
                  >
                    {k.term} ({k.count})
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}

        {!loading && tab === 'system' && dashboard?.system && (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <KpiTile label="CPU" value={dashboard.system.cpu_percent != null ? `${dashboard.system.cpu_percent}%` : 'N/D'} accent={ADMIN_PALETTE.amber} />
            <KpiTile label="Memoria" value={dashboard.system.memory_used_mb != null ? `${dashboard.system.memory_used_mb} MB` : 'N/D'} sub={dashboard.system.memory_percent != null ? `${dashboard.system.memory_percent}%` : undefined} accent={ADMIN_PALETTE.purple} />
            <KpiTile label="Uptime" value={`${Math.floor(dashboard.system.uptime_seconds / 3600)}h`} accent={ADMIN_PALETTE.green} />
            <KpiTile label="Tiempo resp. medio" value={dashboard.kpis.avg_response_ms != null ? `${dashboard.kpis.avg_response_ms} ms` : '—'} accent={ADMIN_PALETTE.blue} />
          </div>
        )}

        {!loading && tab === 'feedback' && feedback && (
          <div className="rounded-lg border overflow-hidden" style={{ borderColor: ADMIN_PALETTE.border }}>
            <p className="p-3 text-sm border-b" style={{ borderColor: ADMIN_PALETTE.border }}>
              Promedio: <strong>{String(feedback.average_stars ?? '—')}</strong> ★ ({String(feedback.total)} valoraciones)
            </p>
            <table className="w-full text-sm">
              <thead style={{ background: ADMIN_PALETTE.panel }}>
                <tr className="text-left text-[10px] uppercase" style={{ color: ADMIN_PALETTE.muted }}>
                  <th className="p-3">Serie</th>
                  <th className="p-3">Estrellas</th>
                  <th className="p-3">Comentario</th>
                  <th className="p-3">Fecha</th>
                </tr>
              </thead>
              <tbody>
                {((feedback.items as Array<Record<string, unknown>>) ?? []).map((r, i) => (
                  <tr key={i} className="border-t" style={{ borderColor: ADMIN_PALETTE.border }}>
                    <td className="p-3 font-mono text-xs">{String(r.series_code)}</td>
                    <td className="p-3">{String(r.stars)} ★</td>
                    <td className="p-3 max-w-md truncate" style={{ color: ADMIN_PALETTE.muted }}>
                      {String(r.comment ?? '—')}
                    </td>
                    <td className="p-3 text-xs whitespace-nowrap">{String(r.updated_at).slice(0, 10)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Panel propio: carga su estado y se actualiza solo mientras hay una corrida. */}
        {tab === 'fuentesDatos' && <FuentesDatosPanel />}

        {!loading && tab === 'events' && (
          <div className="space-y-4">
            <div className="rounded-lg border overflow-hidden" style={{ borderColor: ADMIN_PALETTE.border }}>
              <p className="p-3 text-[10px] uppercase tracking-widest border-b" style={{ borderColor: ADMIN_PALETTE.border, color: ADMIN_PALETTE.muted }}>
                Registro de consultas
              </p>
              <table className="w-full text-xs">
                <thead style={{ background: ADMIN_PALETTE.panel }}>
                  <tr className="text-left uppercase" style={{ color: ADMIN_PALETTE.muted }}>
                    <th className="p-2">Fecha</th>
                    <th className="p-2">Usuario</th>
                    <th className="p-2">Consulta</th>
                    <th className="p-2">ms</th>
                    <th className="p-2">Contexto</th>
                    <th className="p-2">Web</th>
                    <th className="p-2">Tokens</th>
                    <th className="p-2">$</th>
                  </tr>
                </thead>
                <tbody>
                  {((queries?.items as Array<Record<string, unknown>>) ?? []).map(q => (
                    <tr key={String(q.query_id)} className="border-t" style={{ borderColor: ADMIN_PALETTE.border }}>
                      <td className="p-2 whitespace-nowrap">{String(q.created_at).slice(0, 16)}</td>
                      <td className="p-2">{String(q.username ?? '—')}</td>
                      <td className="p-2 max-w-[200px] truncate">{String(q.query_text)}</td>
                      <td className="p-2 tabular-nums">{String(q.execution_ms ?? '—')}</td>
                      <td className="p-2">{q.rag_used ? '✓' : '—'}</td>
                      <td className="p-2">{q.web_context_used ? '✓' : '—'}</td>
                      <td className="p-2 tabular-nums">{String(q.tokens_total ?? '—')}</td>
                      <td className="p-2 tabular-nums">{q.estimated_cost_usd != null ? Number(q.estimated_cost_usd).toFixed(4) : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="rounded-lg border overflow-hidden" style={{ borderColor: ADMIN_PALETTE.border }}>
              <p className="p-3 text-[10px] uppercase tracking-widest border-b" style={{ borderColor: ADMIN_PALETTE.border, color: ADMIN_PALETTE.muted }}>
                Eventos del sistema
              </p>
              <table className="w-full text-xs">
                <tbody>
                  {((events?.items as Array<Record<string, unknown>>) ?? []).map(ev => (
                    <tr key={String(ev.id)} className="border-t" style={{ borderColor: ADMIN_PALETTE.border }}>
                      <td className="p-2 w-36 whitespace-nowrap" style={{ color: ADMIN_PALETTE.muted }}>
                        {String(ev.created_at).slice(0, 19)}
                      </td>
                      <td className="p-2 w-16">
                        <span
                          className="px-1.5 py-0.5 rounded text-[10px] uppercase"
                          style={{
                            background: `${ev.level === 'error' ? ADMIN_PALETTE.red : ADMIN_PALETTE.green}22`,
                            color: ev.level === 'error' ? ADMIN_PALETTE.red : ADMIN_PALETTE.green,
                          }}
                        >
                          {String(ev.level)}
                        </span>
                      </td>
                      <td className="p-2">{String(ev.message)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
