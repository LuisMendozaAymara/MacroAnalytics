'use client'

import { useMemo } from 'react'
import type { ChartConfig } from '@/types'
import DynamicChart from '@/components/DynamicChart'
import { CHART_TYPE_LABELS } from '@/lib/chartPickers'
import type { ChartSize } from './dynamic/frame'
import { chartInsight } from './chartInsight'
import { isTimeLinked } from './linkedTime'
import { useEnterAnimation } from './useEnterAnimation'

interface Props {
  config: ChartConfig
  /** Ancla para el "Mapa del análisis" (id del elemento). */
  viewId?: string
  /** Color de acento (borde superior y chip de tipo). */
  accent: string
  size: ChartSize
  colors?: string[]
  /** Posición en la cuadrícula: escalona la animación de entrada. */
  index?: number
  /** Clases extra de la cuadrícula (p. ej. col-span). */
  className?: string
}

const SOURCE_LABEL: Record<'relations' | 'description' | 'data', string> = {
  relations: 'Relación',
  description: 'Lectura',
  data: 'Dato',
}

/**
 * Tarjeta de gráfico de las vistas destacadas y complementarias: título, chip
 * de tipo, chip "Sincronizado" en los gráficos de tiempo vinculados, una
 * lectura de una línea basada en los datos y el gráfico. Ocupa todo el alto de
 * su celda para que las tarjetas de una fila midan lo mismo.
 */
export default function ChartCard({ config, viewId, accent, size, colors, index = 0, className = '' }: Props) {
  const ref = useEnterAnimation<HTMLElement>(index)
  const insight = useMemo(() => chartInsight(config), [config])
  const linked = isTimeLinked(config)
  const typeLabel = CHART_TYPE_LABELS[config.chart_type] ?? config.chart_type
  const titleId = viewId ? `${viewId}-titulo` : undefined

  return (
    <article
      ref={ref}
      id={viewId}
      tabIndex={viewId ? -1 : undefined}
      aria-labelledby={titleId}
      className={`h-full rounded-card border border-bcrp-dark-border bg-bcrp-dark-surface/80 overflow-hidden flex flex-col scroll-mt-24 transition-colors hover:border-bcrp-dark-subtle focus:outline-none focus-visible:ring-1 focus-visible:ring-bcrp-blue ${className}`}
      style={{ borderTop: `2px solid ${accent}` }}
    >
      <header className="px-3 py-2 border-b border-bcrp-dark-border/70 space-y-1">
        <div className="flex items-center justify-between gap-2">
          <h4 id={titleId} className="text-xs font-medium text-bcrp-dark-text truncate leading-tight" title={config.title}>
            {config.title}
          </h4>
          <div className="flex items-center gap-1 shrink-0">
            {linked && (
              <span
                className="text-[9px] uppercase tracking-wide px-1.5 py-0.5 rounded border border-bcrp-cyan/40 text-bcrp-cyan bg-bcrp-cyan/10"
                title="Comparte el cursor y el periodo con los demás gráficos de tiempo. Clic en un período: fijarlo y verlo en el gráfico principal."
              >
                Sincronizado
              </span>
            )}
            <span
              className="text-[9px] uppercase tracking-wide border px-1.5 py-0.5 rounded"
              style={{ color: accent, borderColor: `${accent}55`, backgroundColor: `${accent}14` }}
            >
              {typeLabel}
            </span>
          </div>
        </div>
        {/* Altura fija de una línea: las cabeceras de una fila quedan alineadas */}
        <p
          className="text-[11px] leading-4 h-4 text-bcrp-dark-muted truncate"
          title={insight ? config.description || insight.text : undefined}
        >
          {insight && (
            <>
              <span className="mr-1.5 text-[9px] uppercase tracking-wider" style={{ color: accent }}>
                {SOURCE_LABEL[insight.source]}
              </span>
              {insight.text}
            </>
          )}
        </p>
      </header>

      <div className="px-2 pt-2 flex-1 flex flex-col justify-center">
        <DynamicChart config={config} size={size} colors={colors} />
      </div>
      {config.metadata.source && (
        <footer
          className="px-3 pb-1.5 text-[10px] text-bcrp-dark-subtle truncate"
          title={`Fuente: ${config.metadata.source}`}
        >
          Fuente: {config.metadata.source}
        </footer>
      )}
    </article>
  )
}
