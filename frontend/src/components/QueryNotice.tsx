'use client'

import type { ClarificationOptionItem, ClarificationPrompt, OutOfDomainNotice } from '@/types'
import { sanitizeUserText } from '@/lib/userText'

interface Props {
  notice: OutOfDomainNotice | ClarificationPrompt
  /** Ejecuta una consulta sugerida (negativa fuera de dominio). */
  onSuggestion: (queryText: string) => void
  /** Reenvía la consulta original con la lectura elegida (aclaración). */
  onChooseOption: (notice: ClarificationPrompt, option: ClarificationOptionItem) => void
}

function formatPeriod(option: ClarificationOptionItem): string {
  const from = option.date_from?.slice(0, 7)
  const to = option.date_to?.slice(0, 7)
  return from && to ? `${from} – ${to}` : ''
}

/** Respuesta de /query sin gráficos: negativa amable o pregunta de aclaración. */
export default function QueryNotice({ notice, onSuggestion, onChooseOption }: Props) {
  if (notice.kind === 'out_of_domain') {
    return (
      <section className="card p-6 space-y-4" role="status" aria-live="polite">
        <h2 className="card-section-title">Fuera del alcance de MacroAnalytics</h2>
        <p className="text-xs text-bcrp-dark-subtle">Consulta: «{notice.original_query}»</p>
        <p className="text-sm text-bcrp-dark-text leading-relaxed">
          {sanitizeUserText(notice.message)}
        </p>
        {notice.suggestions.length > 0 && (
          <div className="space-y-2">
            <p className="text-xs text-bcrp-dark-muted">Puedes probar con:</p>
            <div className="flex flex-wrap gap-2">
              {notice.suggestions.map(s => (
                <button
                  key={s}
                  type="button"
                  onClick={() => onSuggestion(s)}
                  className="text-xs border border-bcrp-blue/40 text-bcrp-blue rounded-card px-3 py-1.5 hover:bg-bcrp-dark-elevated transition-colors"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
      </section>
    )
  }

  return (
    <section className="card p-6 space-y-4" role="status" aria-live="polite">
      <h2 className="card-section-title">¿Qué quisiste consultar?</h2>
      <p className="text-xs text-bcrp-dark-subtle">Consulta: «{notice.original_query}»</p>
      {notice.interpretation && (
        <p className="text-sm text-bcrp-dark-muted leading-relaxed">
          {sanitizeUserText(notice.interpretation)}
        </p>
      )}
      <p className="text-sm font-medium text-bcrp-dark-text">{sanitizeUserText(notice.question)}</p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {notice.options.map(option => (
          <li key={option.id}>
            <button
              type="button"
              onClick={() => onChooseOption(notice, option)}
              className="option-choice w-full text-left flex-col gap-1"
            >
              <span className="text-sm font-medium text-bcrp-dark-text leading-snug">
                {option.label}
              </span>
              {option.description && (
                <span className="text-[11px] text-bcrp-dark-subtle leading-snug">
                  {sanitizeUserText(option.description)}
                </span>
              )}
              {formatPeriod(option) && (
                <span className="text-[10px] text-bcrp-dark-subtle">{formatPeriod(option)}</span>
              )}
            </button>
          </li>
        ))}
      </ul>
      {notice.allow_free_text && (
        <p className="text-[11px] text-bcrp-dark-subtle">
          ¿No es ninguna? Reformula tu pregunta en el panel de consulta con más detalle.
        </p>
      )}
    </section>
  )
}
