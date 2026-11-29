'use client'

import Link from 'next/link'
import { useEffect, useRef, useState } from 'react'
import {
  checkBackendHealth,
  fetchPopular,
  getOrCreateSessionId,
  submitNLQuery,
  submitStructuredQuery,
} from '@/lib/api'
import type { BackendHealth } from '@/lib/api'
import {
  isQueryNotice,
  type ClarificationOptionItem,
  type ClarificationPrompt,
  type NLQueryOutcome,
  type OutOfDomainNotice,
  type PopularSeries,
  type QueryRequest,
  type QueryResponse,
} from '@/types'
import { useAuth } from '@/context/AuthContext'
import { useLearningProfile } from '@/context/LearningProfileContext'
import type { LearningLevel } from '@/lib/learningProfile'
import {
  buildSavedId,
  clearHistory,
  getHistory,
  getWatchlist,
  isWatched,
  pushHistory,
  removeHistory,
  removeWatchlist,
  toggleWatchlist,
  type SavedQuery,
} from '@/lib/library'
import BackgroundWatermark from '@/components/BackgroundWatermark'
import BrandLogo from '@/components/BrandLogo'
import AuthScreen from '@/components/AuthScreen'
import QueryPanel from '@/components/QueryPanel'
import QueryNotice from '@/components/QueryNotice'
import StructuredQueryPanel from '@/components/StructuredQueryPanel'
import MultiResultPanel from '@/components/MultiResultPanel'
import PopularCard from '@/components/PopularCard'
import CollapsibleSidebar from '@/components/CollapsibleSidebar'
import LibraryPanel from '@/components/LibraryPanel'
import ProfileSelector from '@/components/ProfileSelector'
import ConceptAssistant from '@/components/ConceptAssistant'
import { friendlyApiError, SERVICE_UNAVAILABLE } from '@/lib/userText'
import { lastYearsRange } from '@/lib/seriesDates'

function makeNlSaved(response: QueryResponse): SavedQuery {
  const base = {
    kind: 'nl' as const,
    queryText: response.query_text,
    label: response.charts[0]?.title ?? response.query_text,
    category: response.metadata.category_label ?? response.metadata.category,
  }
  return { ...base, id: buildSavedId(base), ts: Date.now() }
}

function makeStructuredSaved(req: QueryRequest, response: QueryResponse): SavedQuery {
  const base = {
    kind: 'structured' as const,
    request: req,
    label: response.charts[0]?.title ?? 'Consulta manual',
    category: response.metadata.category_label ?? response.metadata.category,
  }
  return { ...base, id: buildSavedId(base), ts: Date.now() }
}


export default function Home() {
  const { ready, isAuthenticated, isGuest, isAdmin, user, logout, exitGuestToAuth } = useAuth()
  const canAccessApp = isAuthenticated || isGuest
  const { ready: profileReady, hasChosen, level, info: levelInfo } = useLearningProfile()
  const [profileOpen, setProfileOpen] = useState(false)
  const [popular, setPopular] = useState<PopularSeries[]>([])
  const [result, setResult] = useState<QueryResponse | null>(null)
  // Negativa fuera de dominio o pregunta de aclaración (respuesta de /query sin gráficos).
  const [notice, setNotice] = useState<OutOfDomainNotice | ClarificationPrompt | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [watchlist, setWatchlist] = useState<SavedQuery[]>([])
  const [historyLib, setHistoryLib] = useState<SavedQuery[]>([])
  const [currentSaved, setCurrentSaved] = useState<SavedQuery | null>(null)
  const [isCurrentWatched, setIsCurrentWatched] = useState(false)
  const [popularLoading, setPopularLoading] = useState(true)
  const [backend, setBackend] = useState<BackendHealth | null>(null)
  // Cada consulta lanzada desde aquí recibe un número; solo la última puede pintar su resultado.
  const requestSeq = useRef(0)

  useEffect(() => {
    checkBackendHealth().then(setBackend)
  }, [])

  useEffect(() => {
    if (!ready || !isAuthenticated || !backend?.ok) {
      if (!backend?.ok) {
        setPopular([])
        setPopularLoading(false)
      }
      return
    }
    setPopularLoading(true)
    fetchPopular(8)
      .then(setPopular)
      .catch(() => setPopular([]))
      .finally(() => setPopularLoading(false))
  }, [backend?.ok, ready, isAuthenticated])

  useEffect(() => {
    if (isAuthenticated && user) {
      setWatchlist(getWatchlist(user.username))
      setHistoryLib(getHistory(user.username))
    } else {
      setWatchlist([])
      setHistoryLib([])
      setCurrentSaved(null)
      setIsCurrentWatched(false)
    }
  }, [isAuthenticated, user])

  function handleLogout() {
    logout()
    setResult(null)
    setNotice(null)
    setCurrentSaved(null)
  }

  function recordQuery(saved: SavedQuery) {
    setCurrentSaved(saved)
    if (isAuthenticated && user) {
      setHistoryLib(pushHistory(user.username, saved))
      setIsCurrentWatched(isWatched(user.username, saved.id))
    }
  }

  function handleNLResult(outcome: NLQueryOutcome) {
    if (isQueryNotice(outcome)) {
      setResult(null)
      setNotice(outcome)
      return
    }
    setNotice(null)
    setResult(outcome)
    recordQuery(makeNlSaved(outcome))
  }

  function handleChooseOption(prompt: ClarificationPrompt, option: ClarificationOptionItem) {
    executeNL(prompt.original_query, levelInfo.id, {
      clarification_answer: option.id,
      clarification_context: prompt.context,
    })
  }

  async function executeNL(
    queryText: string,
    audience: LearningLevel = levelInfo.id,
    clarification?: { clarification_answer: string; clarification_context: Record<string, unknown> },
  ) {
    if (!backend?.ok) {
      setError(backend?.message ?? 'No pudimos conectar con el servicio.')
      return
    }
    const seq = ++requestSeq.current
    setLoading(true)
    setError(null)
    try {
      const outcome = await submitNLQuery({
        query_text: queryText,
        session_id: getOrCreateSessionId(),
        audience_level: audience,
        ...clarification,
      })
      if (seq === requestSeq.current) handleNLResult(outcome)
    } catch (e: unknown) {
      if (seq === requestSeq.current) {
        setError(friendlyApiError(e instanceof Error ? e.message : 'Ocurrió un error inesperado'))
      }
    } finally {
      if (seq === requestSeq.current) setLoading(false)
    }
  }

  async function executeStructured(req: QueryRequest, audience: LearningLevel = levelInfo.id) {
    if (!backend?.ok) {
      setError(backend?.message ?? 'No pudimos conectar con el servicio.')
      return
    }

    const seq = ++requestSeq.current
    setLoading(true)
    setError(null)
    try {
      // El perfil vigente manda sobre el que pudiera traer una consulta guardada.
      const response = await submitStructuredQuery({ ...req, audience_level: audience })
      if (seq !== requestSeq.current) return
      setNotice(null)
      setResult(response)
      // Se guarda sin perfil para que al repetirla use el perfil de ese momento.
      const saved: QueryRequest = { ...req }
      delete saved.audience_level
      recordQuery(makeStructuredSaved(saved, response))
    } catch (e: unknown) {
      if (seq !== requestSeq.current) return
      const message = e instanceof Error ? e.message : 'Ocurrió un error inesperado'
      setError(friendlyApiError(message))
    } finally {
      if (seq === requestSeq.current) setLoading(false)
    }
  }

  // Al cambiar de perfil se repite la consulta actual: el backend adapta nombres,
  // número de gráficos, destacados e informe al nuevo nivel.
  const rerunForLevel = useRef<(level: LearningLevel) => void>(() => {})
  rerunForLevel.current = (nextLevel: LearningLevel) => {
    if (!result || !currentSaved) return
    if (currentSaved.kind === 'nl' && currentSaved.queryText) {
      executeNL(currentSaved.queryText, nextLevel)
    } else if (currentSaved.kind === 'structured' && currentSaved.request) {
      executeStructured(currentSaved.request, nextLevel)
    }
  }
  const previousLevel = useRef<LearningLevel | null>(null)
  useEffect(() => {
    if (!profileReady || !level) return
    const prev = previousLevel.current
    previousLevel.current = level
    // storeLevel() ya guardó el nivel (setLevel lo hace antes de re-renderizar) y
    // además se pasa explícito como audience_level.
    if (prev !== null && prev !== level) rerunForLevel.current(level)
  }, [level, profileReady])

  // Consulta ESTRUCTURADA por código: antes se reenviaba el nombre como texto libre
  // («Evolución de … en los últimos 5 años») y el planificador podía graficar otra serie.
  function handlePopularClick(item: PopularSeries) {
    executeStructured({
      series_code: item.series_code,
      ...lastYearsRange(5),
      analysis_type: 'evolution',
    })
  }

  function runSaved(saved: SavedQuery) {
    if (saved.kind === 'nl' && saved.queryText) {
      executeNL(saved.queryText)
    } else if (saved.kind === 'structured' && saved.request) {
      executeStructured(saved.request)
    }
  }

  function handleToggleWatch() {
    if (!currentSaved || !isAuthenticated || !user) return
    const { list, watched } = toggleWatchlist(user.username, currentSaved)
    setWatchlist(list)
    setIsCurrentWatched(watched)
  }

  function handleRemoveWatch(id: string) {
    if (!user) return
    setWatchlist(removeWatchlist(user.username, id))
    if (currentSaved?.id === id) setIsCurrentWatched(false)
  }

  function handleRemoveHistory(id: string) {
    if (!user) return
    setHistoryLib(removeHistory(user.username, id))
  }

  function handleClearHistory() {
    if (!user) return
    setHistoryLib(clearHistory(user.username))
  }

  function handleHome() {
    if (isGuest) {
      exitGuestToAuth()
    }
    setResult(null)
    setNotice(null)
    setError(null)
    setCurrentSaved(null)
  }

  const backendOk = backend?.ok === true

  if (!ready) {
    return <div className="min-h-screen bg-bcrp-dark-bg" />
  }

  if (!canAccessApp) {
    return <AuthScreen />
  }

  return (
    <div className="min-h-screen flex flex-col relative bg-bcrp-dark-bg">
      <BackgroundWatermark />

      {profileReady && isAuthenticated && (!hasChosen || profileOpen) && (
        <ProfileSelector overlay onDone={() => setProfileOpen(false)} />
      )}

      <header className="relative z-10 bg-bcrp-dark-surface/90 backdrop-blur-md border-b border-bcrp-dark-border shadow-header">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center gap-5">
          <BrandLogo onHome={handleHome} />
          <h1 className="font-display text-bcrp-dark-text text-xl sm:text-2xl font-semibold leading-tight tracking-tight flex-1">
            MacroAnalytics
          </h1>
          <div className="flex items-center gap-3 shrink-0">
            {!isGuest && (
              <button
                type="button"
                onClick={() => setProfileOpen(true)}
                className="text-[11px] flex items-center gap-1.5 border rounded-card px-2.5 py-1.5 transition-colors hover:brightness-110"
                style={{ color: levelInfo.accent, borderColor: `${levelInfo.accent}55`, backgroundColor: `${levelInfo.accent}14` }}
                title="Cambiar perfil de aprendizaje"
              >
                <span>{levelInfo.emoji}</span>
                <span className="hidden sm:inline">{levelInfo.label}</span>
              </button>
            )}
            {isGuest ? (
              <>
                <span className="text-xs text-amber-200/90 border border-amber-700/50 bg-amber-950/30 rounded-card px-3 py-1.5">
                  Modo invitado
                </span>
                <button
                  type="button"
                  onClick={() => {
                    exitGuestToAuth()
                    setResult(null)
                    setError(null)
                    setCurrentSaved(null)
                  }}
                  className="text-xs text-bcrp-blue hover:underline border border-bcrp-blue/40 rounded-card px-3 py-1.5 transition-colors"
                >
                  Iniciar sesión
                </button>
              </>
            ) : (
              <>
                <span className="text-xs text-bcrp-dark-muted hidden sm:inline">
                  {user?.username}
                </span>
                {isAdmin && (
                  <Link
                    href="/admin"
                    className="text-xs text-bcrp-blue hover:underline border border-bcrp-blue/40 rounded-card px-3 py-1.5 transition-colors"
                  >
                    Administración
                  </Link>
                )}
                <button
                  type="button"
                  onClick={handleLogout}
                  className="text-xs text-bcrp-dark-muted hover:text-bcrp-blue border border-bcrp-dark-border rounded-card px-3 py-1.5 transition-colors"
                >
                  Salir
                </button>
              </>
            )}
          </div>
        </div>
      </header>

      {backend && !backendOk && (
        <div
          className="relative z-10 bg-amber-950/40 border-b border-amber-900/50 px-6 py-3"
          role="alert"
        >
          <div className="max-w-7xl mx-auto text-sm text-amber-200/90">
            {backend.message || SERVICE_UNAVAILABLE}
          </div>
        </div>
      )}

      <main className="relative z-10 flex-1 max-w-[1600px] w-full mx-auto px-4 sm:px-6 py-5 space-y-5">
        {isAuthenticated && !result && !notice && !loading && backendOk && popular.length > 0 && (
          <section>
            <h2 className="text-sm font-semibold text-bcrp-dark-text uppercase tracking-wider mb-4">
              Consulta frecuente
            </h2>

            {popularLoading ? (
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
                {[...Array(6)].map((_, i) => (
                  <div
                    key={i}
                    className="card p-4 h-40 animate-pulse bg-bcrp-dark-elevated/40"
                  />
                ))}
              </div>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
                {popular.map(item => (
                  <PopularCard
                    key={item.series_code}
                    item={item}
                    onClick={handlePopularClick}
                  />
                ))}
              </div>
            )}
          </section>
        )}

        <CollapsibleSidebar
          main={
            <>
              {error && !loading && (
                <div
                  className="card p-4 text-sm text-red-300 border-red-900/50 bg-red-950/30 mb-5"
                  role="alert"
                >
                  {friendlyApiError(error)}
                </div>
              )}

              {loading && (
                <div className="card p-16 flex flex-col items-center gap-4">
                  <div
                    className="w-9 h-9 border-2 border-bcrp-blue border-t-transparent rounded-full animate-spin"
                    aria-hidden
                  />
                  <p className="text-sm text-bcrp-dark-muted">Procesando consulta…</p>
                </div>
              )}

              {!loading && result && <MultiResultPanel
                  key={levelInfo.id}
                  response={result}
                  onChooseAlternative={(alt, dateFrom, dateTo) => {
                    const range = lastYearsRange(5)
                    executeStructured({
                      series_code: alt.series[0],
                      date_from: dateFrom ?? range.date_from,
                      date_to: dateTo ?? range.date_to,
                      analysis_type: alt.analysis_type,
                    })
                  }}
                />}

              {!loading && !result && notice && !error && (
                <QueryNotice
                  notice={notice}
                  onSuggestion={queryText => executeNL(queryText)}
                  onChooseOption={handleChooseOption}
                />
              )}

              {!loading && !result && !notice && !error && (
                <div className="card border-dashed border-bcrp-dark-border/80 p-16 flex items-center justify-center text-center">
                  <p className="text-sm text-bcrp-dark-muted">
                    {isGuest
                      ? 'Elige un indicador y un período en el panel lateral para explorar datos.'
                      : 'Elige un indicador y un período, o escribe tu pregunta en el panel de consulta'}
                  </p>
                </div>
              )}
            </>
          }
        >
          <StructuredQueryPanel
            variant={isGuest ? 'guest' : 'full'}
            onQuery={executeStructured}
            loading={loading}
            backendOk={backendOk}
          />

          {isAuthenticated && (
            <>
              <QueryPanel
                onResult={handleNLResult}
                loading={loading}
                backendOk={backendOk}
                onLoadingChange={setLoading}
                onError={setError}
              />

              <LibraryPanel
                watchlist={watchlist}
                history={historyLib}
                currentSaved={currentSaved}
                isCurrentWatched={isCurrentWatched}
                onRun={runSaved}
                onToggleWatch={handleToggleWatch}
                onRemoveWatch={handleRemoveWatch}
                onRemoveHistory={handleRemoveHistory}
                onClearHistory={handleClearHistory}
              />
            </>
          )}
        </CollapsibleSidebar>
      </main>

      {backendOk && isAuthenticated && <ConceptAssistant />}
    </div>
  )
}
