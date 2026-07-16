'use client'

import { useEffect, useMemo, useState } from 'react'
import { fetchRatings, getVoterId, submitRating } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { computeRealityScore, type MainSeries } from '@/lib/seriesAnalytics'
import type { RatingSummary } from '@/types'

interface Props {
  seriesCode: string
  seriesName: string
  main?: MainSeries | null
  category?: string
}

const STAR_LABELS = ['Muy mala', 'Mala', 'Regular', 'Buena', 'Muy buena']

function Star({ filled, half = false }: { filled: boolean; half?: boolean }) {
  const color = filled ? '#f0a93a' : '#3a4a63'
  return (
    <svg viewBox="0 0 24 24" width="1em" height="1em" className="shrink-0">
      {half && (
        <defs>
          <linearGradient id="halfStar">
            <stop offset="50%" stopColor="#f0a93a" />
            <stop offset="50%" stopColor="#3a4a63" />
          </linearGradient>
        </defs>
      )}
      <path
        fill={half ? 'url(#halfStar)' : color}
        d="M12 2l2.9 6.3 6.9.7-5.1 4.6 1.4 6.8L12 17.8 5.9 20.4l1.4-6.8L2.2 9l6.9-.7z"
      />
    </svg>
  )
}

function StaticStars({ value, className = '' }: { value: number; className?: string }) {
  return (
    <div className={`flex items-center gap-0.5 ${className}`}>
      {[1, 2, 3, 4, 5].map(i => {
        const filled = value >= i
        const half = !filled && value >= i - 0.5
        return <Star key={i} filled={filled} half={half} />
      })}
    </div>
  )
}

function sentimentColor(avg: number): string {
  if (avg <= 0) return '#8fa3be'
  if (avg < 2.5) return '#f87171'
  if (avg < 3.5) return '#f0a93a'
  return '#4ade80'
}

function GapAnalysis({
  perceptionScore,
  main,
  category,
}: {
  perceptionScore: number
  main: MainSeries
  category?: string
}) {
  const reality = useMemo(() => computeRealityScore(main, category), [main, category])
  if (!reality) return null

  const gap = Math.round(perceptionScore - reality.score)
  const abs = Math.abs(gap)
  let verdict: string
  let tone: string
  if (abs <= 15) {
    verdict = 'La percepción está alineada con lo que muestran los datos recientes.'
    tone = '#38bdf8'
  } else if (gap > 15) {
    verdict = 'La percepción es más optimista que lo que sugieren los datos recientes.'
    tone = '#4ade80'
  } else {
    verdict = 'La percepción es más pesimista que lo que sugieren los datos recientes.'
    tone = '#f87171'
  }

  const Bar = ({ label, value, color }: { label: string; value: number; color: string }) => (
    <div>
      <div className="flex items-center justify-between text-[11px] mb-0.5">
        <span className="text-bcrp-dark-muted">{label}</span>
        <span className="tabular-nums font-semibold" style={{ color }}>
          {value}/100
        </span>
      </div>
      <div className="h-2.5 rounded bg-bcrp-dark-elevated overflow-hidden">
        <div className="h-full rounded" style={{ width: `${value}%`, backgroundColor: color }} />
      </div>
    </div>
  )

  return (
    <div className="border-t border-bcrp-dark-border/60 px-4 py-3.5 space-y-2.5">
      <p className="text-[11px] uppercase tracking-wider text-bcrp-violet font-semibold flex items-center gap-1.5">
        <span className="h-1.5 w-1.5 rounded-full bg-bcrp-violet" />
        Brecha percepción vs. realidad
      </p>
      <Bar label="Percepción ciudadana" value={perceptionScore} color="#f0a93a" />
      <Bar label="Lectura de los datos" value={reality.score} color="#3d8fd4" />
      <div className="flex items-center gap-2 pt-0.5">
        <span
          className="text-xs font-semibold tabular-nums px-2 py-0.5 rounded-card"
          style={{ color: tone, backgroundColor: `${tone}1f` }}
        >
          {gap > 0 ? '+' : ''}
          {gap} pts
        </span>
        <p className="text-[11px] text-bcrp-dark-muted leading-snug flex-1">{verdict}</p>
      </div>
      <p className="text-[10px] text-bcrp-dark-subtle leading-relaxed">
        La lectura de los datos ubica el último valor dentro de su historia reciente y ajusta según
        si un valor alto es favorable o no para este indicador. Es una medida exploratoria para
        contrastar opinión y evidencia.
      </p>
    </div>
  )
}

export default function PerceptionRating({ seriesCode, seriesName, main, category }: Props) {
  const { user, isAuthenticated } = useAuth()
  const voterId = useMemo(
    () => (isAuthenticated && user ? `u:${user.username}` : getVoterId()),
    [isAuthenticated, user],
  )

  const [summary, setSummary] = useState<RatingSummary | null>(null)
  const [hover, setHover] = useState(0)
  const [selected, setSelected] = useState(0)
  const [comment, setComment] = useState('')
  const [saving, setSaving] = useState(false)
  const [justSaved, setJustSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setSummary(null)
    setJustSaved(false)
    setError(null)
    fetchRatings(seriesCode, voterId)
      .then(data => {
        if (cancelled) return
        setSummary(data)
        setSelected(data.my_rating ?? 0)
        setComment(data.my_comment ?? '')
      })
      .catch(() => {
        if (!cancelled) setError('No se pudieron cargar las valoraciones.')
      })
    return () => {
      cancelled = true
    }
  }, [seriesCode, voterId])

  async function handleSubmit() {
    if (selected < 1) return
    setSaving(true)
    setError(null)
    try {
      const updated = await submitRating({
        seriesCode,
        voterId,
        stars: selected,
        comment: comment.trim() || undefined,
      })
      setSummary(updated)
      setJustSaved(true)
    } catch {
      setError('No se pudo enviar tu valoración. Intenta de nuevo.')
    } finally {
      setSaving(false)
    }
  }

  const display = hover || selected
  const maxBar = summary
    ? Math.max(1, ...Object.values(summary.distribution))
    : 1
  const avgColor = sentimentColor(summary?.average ?? 0)

  return (
    <div className="card overflow-hidden">
      <div className="px-4 py-3 border-b border-bcrp-dark-border bg-bcrp-dark-elevated/40 border-l-4 border-l-bcrp-amber">
        <p className="card-section-title flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-bcrp-amber" />
          Percepción ciudadana
        </p>
        <p className="text-[11px] text-bcrp-dark-subtle mt-1 leading-relaxed">
          Valoración subjetiva de las personas sobre la situación de este indicador. No proviene del
          BCRP; complementa los datos con la percepción de la realidad.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-0">
        {/* Resumen agregado */}
        <div className="p-4 border-b md:border-b-0 md:border-r border-bcrp-dark-border/60">
          {summary && summary.count > 0 ? (
            <div className="space-y-3">
              <div className="flex items-center gap-3">
                <span className="text-4xl font-semibold tabular-nums" style={{ color: avgColor }}>
                  {summary.average.toFixed(1)}
                </span>
                <div>
                  <StaticStars value={summary.average} className="text-lg" />
                  <p className="text-[11px] text-bcrp-dark-subtle mt-0.5">
                    {summary.count} {summary.count === 1 ? 'valoración' : 'valoraciones'}
                  </p>
                </div>
              </div>

              <div className="space-y-1">
                {[5, 4, 3, 2, 1].map(star => {
                  const count = summary.distribution[String(star)] ?? 0
                  const width = (count / maxBar) * 100
                  return (
                    <div key={star} className="flex items-center gap-2">
                      <span className="text-[10px] text-bcrp-dark-subtle w-3 text-right">{star}</span>
                      <div className="flex-1 h-2 rounded bg-bcrp-dark-elevated overflow-hidden">
                        <div
                          className="h-full rounded"
                          style={{ width: `${width}%`, backgroundColor: '#f0a93a' }}
                        />
                      </div>
                      <span className="text-[10px] text-bcrp-dark-subtle w-5">{count}</span>
                    </div>
                  )
                })}
              </div>
            </div>
          ) : (
            <div className="h-full flex items-center justify-center text-center py-6">
              <p className="text-xs text-bcrp-dark-subtle leading-relaxed">
                Aún no hay valoraciones para este indicador.
                <br />
                ¡Sé la primera persona en opinar!
              </p>
            </div>
          )}
        </div>

        {/* Formulario de valoración */}
        <div className="p-4">
          <p className="text-xs text-bcrp-dark-muted leading-snug mb-2">
            ¿Cómo valoras la situación de{' '}
            <span className="text-bcrp-dark-text font-medium">«{seriesName}»</span> según tu
            percepción?
          </p>

          <div className="flex items-center gap-1.5 mb-1">
            <div className="flex items-center gap-1 text-2xl">
              {[1, 2, 3, 4, 5].map(i => (
                <button
                  key={i}
                  type="button"
                  onClick={() => setSelected(i)}
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(0)}
                  aria-label={`${i} de 5 estrellas`}
                  className="transition-transform hover:scale-110"
                >
                  <Star filled={display >= i} />
                </button>
              ))}
            </div>
            {display > 0 && (
              <span className="text-[11px] text-bcrp-amber ml-1">{STAR_LABELS[display - 1]}</span>
            )}
          </div>

          <textarea
            value={comment}
            onChange={e => setComment(e.target.value)}
            maxLength={400}
            rows={2}
            placeholder="Comentario opcional sobre tu percepción…"
            className="w-full mt-2 text-xs rounded-card bg-bcrp-dark-bg/60 border border-bcrp-dark-border px-2.5 py-2 text-bcrp-dark-text placeholder:text-bcrp-dark-subtle focus:outline-none focus:border-bcrp-amber resize-none"
          />

          <div className="flex items-center gap-3 mt-2">
            <button
              type="button"
              onClick={handleSubmit}
              disabled={selected < 1 || saving}
              className="text-xs px-3 py-1.5 rounded-card bg-bcrp-amber text-bcrp-dark-bg font-semibold disabled:opacity-40 disabled:cursor-not-allowed hover:brightness-110 transition"
            >
              {saving ? 'Enviando…' : summary?.my_rating ? 'Actualizar' : 'Enviar valoración'}
            </button>
            {justSaved && <span className="text-[11px] text-bcrp-green">¡Gracias por tu opinión!</span>}
            {error && <span className="text-[11px] text-bcrp-red">{error}</span>}
          </div>

          {summary && summary.recent_comments.length > 0 && (
            <div className="mt-3 pt-3 border-t border-bcrp-dark-border/60 space-y-2">
              <p className="text-[10px] uppercase tracking-wider text-bcrp-dark-subtle">
                Opiniones recientes
              </p>
              {summary.recent_comments.slice(0, 3).map((c, i) => (
                <div key={i} className="flex items-start gap-2">
                  <StaticStars value={c.stars} className="text-[10px] mt-0.5" />
                  <p className="text-[11px] text-bcrp-dark-muted leading-snug flex-1">{c.comment}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {summary && summary.count > 0 && main && (
        <GapAnalysis
          perceptionScore={Math.round(summary.average * 20)}
          main={main}
          category={category}
        />
      )}
    </div>
  )
}
