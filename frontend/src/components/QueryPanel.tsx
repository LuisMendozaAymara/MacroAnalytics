'use client'

import { useEffect, useRef, useState } from 'react'
import { submitNLQuery, suggestSeries } from '@/lib/api'
import { getOrCreateSessionId } from '@/lib/api'
import type { NLQueryOutcome, SeriesMeta } from '@/types'
import { friendlyApiError } from '@/lib/userText'

interface Props {
  onResult: (outcome: NLQueryOutcome) => void
  loading: boolean
  backendOk: boolean
  onLoadingChange: (loading: boolean) => void
  onError: (message: string | null) => void
}

function buildSuggestionQuery(item: SeriesMeta): string {
  const label = (item.name_short ?? item.name).trim()
  return `¿Cómo evolucionó ${label} en los últimos cinco años?`
}

export default function QueryPanel({
  onResult,
  loading,
  backendOk,
  onLoadingChange,
  onError,
}: Props) {
  const [query, setQuery] = useState('')
  const [suggestions, setSuggestions] = useState<SeriesMeta[]>([])
  const [suggestSource, setSuggestSource] = useState<'rag' | 'text' | null>(null)
  const [searchingSuggest, setSearchingSuggest] = useState(false)
  const [showSuggestions, setShowSuggestions] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const formRef = useRef<HTMLFormElement>(null)

  function dismissSuggestions() {
    setShowSuggestions(false)
  }

  useEffect(() => {
    const trimmed = query.trim()
    if (!backendOk || trimmed.length < 3 || loading) {
      setSuggestions([])
      setSuggestSource(null)
      setShowSuggestions(false)
      return
    }

    const timer = setTimeout(() => {
      setSearchingSuggest(true)
      suggestSeries(trimmed, 5)
        .then(data => {
          setSuggestions(data.suggestions)
          setSuggestSource(data.source)
          setShowSuggestions(data.suggestions.length > 0)
        })
        .catch(() => {
          setSuggestions([])
          setSuggestSource(null)
          setShowSuggestions(false)
        })
        .finally(() => setSearchingSuggest(false))
    }, 400)

    return () => clearTimeout(timer)
  }, [query, backendOk, loading])

  async function runQuery(text: string) {
    if (!backendOk) return

    dismissSuggestions()
    setSuggestions([])
    onLoadingChange(true)
    onError(null)
    try {
      const outcome = await submitNLQuery({
        query_text: text,
        session_id: getOrCreateSessionId(),
      })
      setQuery('')
      onResult(outcome)
    } catch (e: unknown) {
      onError(friendlyApiError(e instanceof Error ? e.message : 'Ocurrió un error inesperado'))
    } finally {
      onLoadingChange(false)
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    dismissSuggestions()
    const text = query.trim()
    if (!text || !backendOk) return
    runQuery(text)
  }

  function applySuggestion(item: SeriesMeta) {
    setQuery(buildSuggestionQuery(item))
    dismissSuggestions()
    setSuggestions([])
    textareaRef.current?.focus()
  }

  const suggestionsVisible = showSuggestions && suggestions.length > 0 && !loading

  return (
    <form ref={formRef} onSubmit={handleSubmit} className="card p-5 space-y-4">
      <h2 className="card-section-title">Consulta</h2>
      <p className="text-[10px] text-bcrp-dark-subtle -mt-2">
        Escribe tu pregunta y pulsa Consultar. Las sugerencias son opcionales y no bloquean el envío.
      </p>

      <textarea
        ref={textareaRef}
        value={query}
        onChange={e => setQuery(e.target.value)}
        onFocus={() => {
          if (suggestions.length > 0) setShowSuggestions(true)
        }}
        onKeyDown={e => {
          if (e.key === 'Escape') {
            dismissSuggestions()
            return
          }
          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
            e.preventDefault()
            handleSubmit(e as unknown as React.FormEvent)
          }
        }}
        placeholder="Ej.: Compara el precio del oro y el zinc en los últimos 5 años"
        rows={4}
        disabled={loading || !backendOk}
        className="input-field resize-none w-full text-sm leading-relaxed disabled:opacity-50"
        aria-autocomplete="list"
        aria-expanded={suggestionsVisible}
      />

      {searchingSuggest && (
        <p className="text-[10px] text-bcrp-dark-subtle -mt-2">Buscando series relacionadas…</p>
      )}

      {suggestionsVisible && (
        <div className="rounded-card border border-bcrp-dark-border/80 bg-bcrp-dark-elevated/40 overflow-hidden">
          <div className="flex items-center justify-between px-3 py-2 border-b border-bcrp-dark-border/60">
            <p className="text-[10px] text-bcrp-dark-subtle">
              {suggestSource === 'rag' ? 'Sugerencias (opcional)' : 'Coincidencias en catálogo'}
            </p>
            <button
              type="button"
              onClick={dismissSuggestions}
              className="text-[10px] text-bcrp-dark-muted hover:text-bcrp-blue px-1"
            >
              Ocultar
            </button>
          </div>
          <ul className="max-h-36 overflow-y-auto divide-y divide-bcrp-dark-border/50" role="listbox">
            {suggestions.map(item => (
              <li key={item.code} role="option">
                <button
                  type="button"
                  onClick={() => applySuggestion(item)}
                  className="w-full min-w-0 text-left px-3 py-2 text-sm hover:bg-bcrp-dark-elevated transition-colors"
                >
                  <span className="font-medium text-bcrp-dark-text block leading-snug break-words">
                    {item.name_short ?? item.name}
                  </span>
                  <span className="text-[11px] text-bcrp-dark-subtle block mt-0.5">
                    {[item.category_label ?? item.category, item.code].filter(Boolean).join(' · ')}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <button
        type="submit"
        disabled={loading || !query.trim() || !backendOk}
        onMouseDown={dismissSuggestions}
        className="btn-primary w-full disabled:opacity-50 relative z-10"
      >
        {loading ? (
          <span className="flex items-center justify-center gap-2">
            <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
            Procesando…
          </span>
        ) : (
          'Consultar'
        )}
      </button>
    </form>
  )
}
