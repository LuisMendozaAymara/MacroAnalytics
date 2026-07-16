'use client'

import { useEffect, useMemo, useState } from 'react'
import { fetchRatingsBatch, getVoterId } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { computeRealityScore, type MainSeries } from '@/lib/seriesAnalytics'
import type { RatingSummary } from '@/types'

interface Props {
  series: MainSeries[]
}

interface GapRow {
  code: string
  name: string
  reality: number
  perception: number | null
  count: number
  gap: number | null
}

function gapTone(gap: number): string {
  if (Math.abs(gap) <= 15) return '#38bdf8'
  return gap > 0 ? '#4ade80' : '#f87171'
}

function MiniBar({ value, color }: { value: number | null; color: string }) {
  return (
    <div className="h-2 rounded bg-bcrp-dark-elevated overflow-hidden">
      {value !== null && (
        <div className="h-full rounded" style={{ width: `${value}%`, backgroundColor: color }} />
      )}
    </div>
  )
}

export default function PerceptionGapPanel({ series }: Props) {
  const { user, isAuthenticated } = useAuth()
  const voterId = useMemo(
    () => (isAuthenticated && user ? `u:${user.username}` : getVoterId()),
    [isAuthenticated, user],
  )

  const scored = useMemo(
    () =>
      series
        .map(s => ({ s, reality: computeRealityScore(s) }))
        .filter((x): x is { s: MainSeries; reality: NonNullable<ReturnType<typeof computeRealityScore>> } =>
          x.reality !== null,
        ),
    [series],
  )

  const [ratings, setRatings] = useState<Record<string, RatingSummary>>({})

  useEffect(() => {
    const codes = scored.map(x => x.s.code)
    if (codes.length === 0) return
    let cancelled = false
    fetchRatingsBatch(codes, voterId)
      .then(data => {
        if (!cancelled) setRatings(data)
      })
      .catch(() => {
        if (!cancelled) setRatings({})
      })
    return () => {
      cancelled = true
    }
  }, [scored, voterId])

  const rows: GapRow[] = useMemo(() => {
    const seen = new Set<string>()
    const list = scored
      .filter(({ s }) => {
        const k = s.code.toUpperCase()
        if (seen.has(k)) return false
        seen.add(k)
        return true
      })
      .map(({ s, reality }) => {
      const r = ratings[s.code]
      const perception = r && r.count > 0 ? Math.round(r.average * 20) : null
      return {
        code: s.code,
        name: s.name,
        reality: reality.score,
        perception,
        count: r?.count ?? 0,
        gap: perception !== null ? Math.round(perception - reality.score) : null,
      }
    })
    return list.sort((a, b) => {
      if (a.gap === null && b.gap === null) return b.reality - a.reality
      if (a.gap === null) return 1
      if (b.gap === null) return -1
      return Math.abs(b.gap) - Math.abs(a.gap)
    })
  }, [scored, ratings])

  if (scored.length < 2) return null

  const rated = rows.filter(r => r.perception !== null)

  return (
    <div className="card overflow-hidden">
      <div className="px-4 py-3 border-b border-bcrp-dark-border bg-bcrp-dark-elevated/40 border-l-4 border-l-bcrp-violet">
        <p className="card-section-title flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-bcrp-violet" />
          Brechas percepción vs. realidad por indicador
        </p>
        <p className="text-[11px] text-bcrp-dark-subtle mt-1 leading-relaxed">
          Compara la valoración ciudadana (estrellas) con la lectura objetiva de cada indicador.
          Ordenado por mayor divergencia. Útil para identificar dónde la percepción se aleja de la
          evidencia.
        </p>
      </div>

      <div className="p-4 space-y-3">
        <div className="hidden sm:flex items-center gap-3 text-[9px] uppercase tracking-wider text-bcrp-dark-subtle">
          <span className="flex-1">Indicador</span>
          <span className="w-40">Percepción / Realidad</span>
          <span className="w-16 text-right">Brecha</span>
        </div>

        {rows.map(row => (
          <div key={`${row.code}-${row.name}`} className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
            <span className="flex-1 text-xs text-bcrp-dark-text truncate" title={row.name}>
              {row.name}
            </span>
            <div className="w-full sm:w-40 space-y-1">
              <MiniBar value={row.perception} color="#f0a93a" />
              <MiniBar value={row.reality} color="#3d8fd4" />
            </div>
            <span className="w-16 text-right shrink-0">
              {row.gap !== null ? (
                <span
                  className="text-[11px] font-semibold tabular-nums px-1.5 py-0.5 rounded"
                  style={{ color: gapTone(row.gap), backgroundColor: `${gapTone(row.gap)}1f` }}
                >
                  {row.gap > 0 ? '+' : ''}
                  {row.gap}
                </span>
              ) : (
                <span className="text-[10px] text-bcrp-dark-subtle">sin votos</span>
              )}
            </span>
          </div>
        ))}

        <div className="flex items-center gap-4 pt-1 text-[10px] text-bcrp-dark-subtle">
          <span className="flex items-center gap-1">
            <span className="h-2 w-3 rounded-sm" style={{ backgroundColor: '#f0a93a' }} />
            Percepción
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2 w-3 rounded-sm" style={{ backgroundColor: '#3d8fd4' }} />
            Realidad
          </span>
        </div>

        {rated.length === 0 && (
          <p className="text-[11px] text-bcrp-dark-subtle leading-relaxed pt-1">
            Todavía no hay valoraciones ciudadanas para estos indicadores. Se muestra el índice de
            realidad; cuando las personas voten, aparecerá la brecha.
          </p>
        )}
      </div>
    </div>
  )
}
