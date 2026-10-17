'use client'

import { useLinkedViews } from './charts/LinkedViewsContext'

export interface AnalysisMapItem {
  /** Id del elemento de la vista (ancla). */
  id: string
  label: string
  /** Tipo de gráfico o rol ("Principal", "Comparación"). */
  kind: string
  /** Grupo visible en el título del chip (Destacado, sección…). */
  group: string
  color: string
}

/**
 * "Mapa del análisis": todas las vistas de la página como chips en una fila
 * desplazable. Un clic lleva a la vista (abriendo su pestaña si hace falta) y
 * le pasa el foco del teclado.
 */
export default function AnalysisMap({ items }: { items: readonly AnalysisMapItem[] }) {
  const linked = useLinkedViews()
  if (!linked || items.length < 2) return null

  return (
    <nav aria-label="Mapa del análisis" className="flex items-center gap-2 min-w-0">
      <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-bcrp-dark-muted shrink-0">
        Mapa del análisis
      </span>
      <ul className="flex items-center gap-1.5 overflow-x-auto py-0.5 min-w-0 [scrollbar-width:thin]">
        {items.map(item => (
          <li key={item.id} className="shrink-0">
            <button
              type="button"
              onClick={() => linked.navigateTo(item.id)}
              title={`${item.group} · ${item.kind}: ${item.label}`}
              aria-label={`Ir a ${item.label} (${item.kind})`}
              className="flex items-center gap-1.5 rounded-full border border-bcrp-dark-border bg-bcrp-dark-elevated/40 px-2.5 py-1 text-[11px] text-bcrp-dark-muted transition-colors hover:text-bcrp-dark-text hover:border-bcrp-dark-subtle focus:outline-none focus-visible:ring-1 focus-visible:ring-bcrp-blue"
            >
              <span className="h-1.5 w-1.5 rounded-full shrink-0" style={{ backgroundColor: item.color }} aria-hidden />
              <span className="max-w-[180px] truncate">{item.label}</span>
              <span className="text-[9px] uppercase tracking-wide text-bcrp-dark-subtle">{item.kind}</span>
            </button>
          </li>
        ))}
      </ul>
    </nav>
  )
}
