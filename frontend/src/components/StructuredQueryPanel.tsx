'use client'

import { useEffect, useMemo, useState } from 'react'
import { searchCatalog } from '@/lib/api'
import {
  buildRangeSummary,
  getSeriesDateBounds,
  suggestDefaultYears,
  yearToDateFrom,
  yearToDateTo,
  type SeriesDateBounds,
} from '@/lib/seriesDates'
import { AnalysisType, QueryRequest, SeriesMeta } from '@/types'

interface Props {
  onQuery: (req: QueryRequest) => void
  loading: boolean
  backendOk: boolean
  variant?: 'guest' | 'full'
}

const ANALYSIS_OPTIONS: { value: AnalysisType; label: string }[] = [
  { value: 'evolution', label: 'Evolución' },
  { value: 'variation', label: 'Variación' },
  { value: 'point', label: 'Valor puntual' },
]

export default function StructuredQueryPanel({
  onQuery,
  loading,
  backendOk,
  variant = 'full',
}: Props) {
  const [search, setSearch] = useState('')
  const [results, setResults] = useState<SeriesMeta[]>([])
  const [selected, setSelected] = useState<SeriesMeta | null>(null)
  const [bounds, setBounds] = useState<SeriesDateBounds | null>(null)
  const [fromYear, setFromYear] = useState<number | null>(null)
  const [toYear, setToYear] = useState<number | null>(null)
  const [analysisType, setAnalysisType] = useState<AnalysisType>('evolution')
  const [searching, setSearching] = useState(false)

  const yearOptions = bounds?.years ?? []

  const toYearOptions = useMemo(() => {
    if (!bounds || fromYear === null) return yearOptions
    return bounds.years.filter(y => y >= fromYear)
  }, [bounds, fromYear, yearOptions])

  const fromYearOptions = useMemo(() => {
    if (!bounds || toYear === null) return yearOptions
    return bounds.years.filter(y => y <= toYear)
  }, [bounds, toYear, yearOptions])

  useEffect(() => {
    if (!search.trim() || search.trim().length < 2) {
      setResults([])
      return
    }

    const timer = setTimeout(() => {
      setSearching(true)
      searchCatalog(search.trim(), 8)
        .then(setResults)
        .catch(() => setResults([]))
        .finally(() => setSearching(false))
    }, 300)

    return () => clearTimeout(timer)
  }, [search])

  function selectIndicator(item: SeriesMeta) {
    const nextBounds = getSeriesDateBounds(item)
    const defaults = suggestDefaultYears(nextBounds)
    setSelected(item)
    setBounds(nextBounds)
    setFromYear(defaults.fromYear)
    setToYear(defaults.toYear)
    setSearch('')
    setResults([])
  }

  function clearSelection() {
    setSelected(null)
    setBounds(null)
    setFromYear(null)
    setToYear(null)
    setSearch('')
    setResults([])
  }

  function handleFromYearChange(value: string) {
    const year = Number(value)
    setFromYear(year)
    if (toYear !== null && year > toYear) {
      setToYear(year)
    }
  }

  function handleToYearChange(value: string) {
    const year = Number(value)
    setToYear(year)
    if (fromYear !== null && year < fromYear) {
      setFromYear(year)
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!selected || !bounds || fromYear === null || toYear === null || !backendOk) return

    onQuery({
      series_code: selected.code,
      date_from: yearToDateFrom(fromYear, bounds),
      date_to: yearToDateTo(toYear, bounds),
      analysis_type: analysisType,
    })
  }

  const rangeReady = selected && bounds && fromYear !== null && toYear !== null

  return (
    <form onSubmit={handleSubmit} className="card p-5 space-y-4">
      <div>
        <h2 className="card-section-title">
          {variant === 'guest' ? 'Explorar indicadores' : 'Indicador y período'}
        </h2>
        <p className="text-[10px] text-bcrp-dark-subtle mt-1">
          {variant === 'guest'
            ? 'Elige un indicador y los años con datos publicados.'
            : 'Selecciona el indicador y el rango de años que quieres analizar.'}
        </p>
      </div>

      <div>
        <label htmlFor="indicator-search" className="label-field">
          Indicador
        </label>
        <input
          id="indicator-search"
          type="text"
          value={selected ? (selected.name_short ?? selected.name) : search}
          onChange={e => {
            if (selected) clearSelection()
            setSearch(e.target.value)
          }}
          placeholder="Buscar por nombre…"
          disabled={loading || !backendOk}
          className="input-field"
        />
        {searching && (
          <p className="text-[10px] text-bcrp-dark-subtle mt-1">Buscando…</p>
        )}
        {!selected && results.length > 0 && (
          <ul className="mt-1 max-h-48 overflow-y-auto overflow-x-auto border border-bcrp-dark-border rounded-card divide-y divide-bcrp-dark-border/60">
            {results.map(item => (
              <li key={item.code}>
                <button
                  type="button"
                  onClick={() => selectIndicator(item)}
                  className="w-full min-w-0 text-left px-3 py-2.5 text-sm hover:bg-bcrp-dark-elevated transition-colors"
                  title={`${item.name_short ?? item.name}${item.category_label ? ` · ${item.category_label}` : ''}`}
                >
                  <span className="font-medium text-bcrp-dark-text block leading-snug break-words whitespace-normal">
                    {item.name_short ?? item.name}
                  </span>
                  {(item.category_label || item.category) && (
                    <span className="text-xs text-bcrp-dark-subtle block mt-0.5 break-words whitespace-normal">
                      {item.category_label ?? item.category}
                    </span>
                  )}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {selected && bounds && (
        <div className="rounded-card border border-bcrp-blue/30 bg-bcrp-dark-elevated/60 px-3 py-2.5 space-y-1">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-bcrp-blue">
            Disponibilidad
          </p>
          <p className="text-xs text-bcrp-dark-text leading-snug">
            {buildRangeSummary(selected, bounds)}
          </p>
          <p className="text-[10px] text-bcrp-dark-subtle">
            Solo puedes elegir años entre {bounds.minYear} y {bounds.maxYear}.
          </p>
          <button
            type="button"
            onClick={clearSelection}
            className="text-[10px] text-bcrp-dark-muted hover:text-bcrp-blue transition-colors"
          >
            Cambiar indicador
          </button>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="year-from" className="label-field">
            Desde (año)
          </label>
          <select
            id="year-from"
            value={fromYear ?? ''}
            onChange={e => handleFromYearChange(e.target.value)}
            disabled={loading || !backendOk || !rangeReady}
            className="input-field disabled:opacity-50"
          >
            {!rangeReady && <option value="">—</option>}
            {fromYearOptions.map(year => (
              <option key={year} value={year}>
                {year}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="year-to" className="label-field">
            Hasta (año)
          </label>
          <select
            id="year-to"
            value={toYear ?? ''}
            onChange={e => handleToYearChange(e.target.value)}
            disabled={loading || !backendOk || !rangeReady}
            className="input-field disabled:opacity-50"
          >
            {!rangeReady && <option value="">—</option>}
            {toYearOptions.map(year => (
              <option key={year} value={year}>
                {year}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div>
        <p className="label-field">Tipo de análisis</p>
        <div className="space-y-2">
          {ANALYSIS_OPTIONS.map(opt => (
            <label key={opt.value} className="option-choice">
              <input
                type="radio"
                name="analysis"
                value={opt.value}
                checked={analysisType === opt.value}
                onChange={() => setAnalysisType(opt.value)}
                disabled={loading || !backendOk || !selected}
                className="mt-0.5 accent-bcrp-blue"
              />
              <span className="text-sm text-bcrp-dark-text">{opt.label}</span>
            </label>
          ))}
        </div>
      </div>

      <button
        type="submit"
        disabled={loading || !rangeReady || !backendOk}
        className="btn-primary w-full disabled:opacity-50"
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
