'use client'

import { LEVELS, type LearningLevel } from '@/lib/learningProfile'
import { useLearningProfile } from '@/context/LearningProfileContext'

interface Props {
  /** Modo overlay a pantalla completa (onboarding). */
  overlay?: boolean
  onDone?: () => void
}

export default function ProfileSelector({ overlay = false, onDone }: Props) {
  const { level, setLevel } = useLearningProfile()

  function choose(id: LearningLevel) {
    setLevel(id)
    onDone?.()
  }

  const content = (
    <div className="w-full max-w-3xl">
      <div className="text-center mb-6">
        <p className="text-[11px] uppercase tracking-[0.2em] text-bcrp-teal mb-2">
          Personaliza tu experiencia
        </p>
        <h2 className="font-display text-2xl sm:text-3xl font-semibold text-bcrp-dark-text">
          ¿Cómo prefieres explorar la economía?
        </h2>
        <p className="text-sm text-bcrp-dark-muted mt-2 max-w-xl mx-auto leading-relaxed">
          Elige tu perfil para adaptar las explicaciones, el glosario y los retos. Podrás cambiarlo
          cuando quieras desde la cabecera.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {LEVELS.map(l => {
          const active = level === l.id
          return (
            <button
              key={l.id}
              type="button"
              onClick={() => choose(l.id)}
              className="text-left rounded-card border bg-bcrp-dark-surface/80 p-4 transition-all hover:-translate-y-0.5"
              style={{
                borderColor: active ? l.accent : '#2a3f5f',
                boxShadow: active ? `0 0 0 1px ${l.accent}` : undefined,
              }}
            >
              <div className="text-3xl mb-2">{l.emoji}</div>
              <h3 className="text-sm font-semibold text-bcrp-dark-text">{l.label}</h3>
              <p className="text-[11px] mt-0.5 mb-2" style={{ color: l.accent }}>
                {l.tagline}
              </p>
              <p className="text-[11px] text-bcrp-dark-subtle leading-relaxed">{l.description}</p>
            </button>
          )
        })}
      </div>
    </div>
  )

  if (!overlay) return content

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-bcrp-dark-bg/95 backdrop-blur-sm px-4 py-8 overflow-y-auto">
      {content}
    </div>
  )
}
