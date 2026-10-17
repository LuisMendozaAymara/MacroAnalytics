'use client'

import { formatMonthYear } from '@/lib/chartTheme'
import { useLinkedViews, usePinnedTime } from './LinkedViewsContext'
import { formatWindow } from './linkedTime'

const CHIP = 'inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] shadow-card backdrop-blur-md'
const ACTION = 'font-semibold underline-offset-2 hover:underline focus:outline-none focus-visible:underline'

/**
 * Píldora flotante (abajo, centrada) con el estado vinculado de la página:
 * periodo seleccionado y fecha fijada. Se mantiene visible al desplazarse para
 * que siempre se sepa qué filtra los gráficos y cómo quitarlo.
 */
export default function LinkedStatusBar() {
  const linked = useLinkedViews()
  const pinned = usePinnedTime()
  const timeWindow = linked?.timeWindow ?? null
  if (!linked || (!timeWindow && pinned === null)) return null

  return (
    <div
      className="fixed bottom-20 lg:bottom-5 left-1/2 z-40 -translate-x-1/2 flex flex-wrap items-center justify-center gap-2 px-2 max-w-[calc(100vw-1rem)]"
      role="status"
      aria-live="polite"
    >
      {timeWindow && (
        <span className={`${CHIP} border-bcrp-cyan/50 bg-bcrp-dark-surface/90 text-bcrp-dark-text`}>
          <span className="h-1.5 w-1.5 rounded-full bg-bcrp-cyan" aria-hidden />
          <span className="text-bcrp-dark-muted">Periodo seleccionado:</span>
          <span className="tabular-nums font-medium">{formatWindow(timeWindow)}</span>
          <span className="text-bcrp-dark-subtle" aria-hidden>·</span>
          <button type="button" onClick={() => linked.setTimeWindow(null)} className={`${ACTION} text-bcrp-cyan`}>
            Restablecer
          </button>
        </span>
      )}
      {pinned !== null && (
        <span className={`${CHIP} border-bcrp-amber/50 bg-bcrp-dark-surface/90 text-bcrp-dark-text`}>
          <span className="h-1.5 w-1.5 rounded-full bg-bcrp-amber" aria-hidden />
          <span className="text-bcrp-dark-muted">Fecha fijada:</span>
          <span className="tabular-nums font-medium">{formatMonthYear(new Date(pinned))}</span>
          <span className="text-bcrp-dark-subtle" aria-hidden>·</span>
          <button type="button" onClick={() => linked.drillTo(new Date(pinned))} className={`${ACTION} text-bcrp-amber`}>
            Ver en el principal
          </button>
          <span className="text-bcrp-dark-subtle" aria-hidden>·</span>
          <button type="button" onClick={() => linked.cursor.setState(null)} className={`${ACTION} text-bcrp-amber`}>
            Soltar
          </button>
        </span>
      )}
    </div>
  )
}
