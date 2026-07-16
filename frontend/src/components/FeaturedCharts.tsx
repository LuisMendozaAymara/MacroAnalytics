'use client'

import type { ChartConfig } from '@/types'
import DynamicChart from './DynamicChart'
import { CHART_TYPE_LABELS, pickDiverseCharts } from '@/lib/chartPickers'

interface Props {
  charts: ChartConfig[]
}

export default function FeaturedCharts({ charts }: Props) {
  const featured = pickDiverseCharts(charts, 3)
  if (featured.length === 0) return null

  const types = new Set(featured.map(c => c.chart_type))
  if (types.size <= 1 && featured[0]?.chart_type === 'line') return null

  return (
    <section className="space-y-2">
      <div className="flex items-center justify-between gap-2 px-1">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.14em] text-bcrp-dark-muted">
          Visualizaciones del análisis
        </h3>
        <span className="text-[10px] text-bcrp-dark-subtle">
          {types.size} tipos de gráfico
        </span>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
        {featured.map((config, i) => (
          <article
            key={`${config.metadata.series_code}-${config.chart_type}-${i}`}
            className="card overflow-hidden border-t-2 border-t-bcrp-violet"
          >
            <header className="px-3 py-2 border-b border-bcrp-dark-border/70 flex items-center justify-between gap-2">
              <h4 className="text-xs font-medium text-bcrp-dark-text truncate">{config.title}</h4>
              <span className="text-[9px] uppercase tracking-wide shrink-0 px-1.5 py-0.5 rounded border border-bcrp-violet/40 text-bcrp-violet bg-bcrp-violet/10">
                {CHART_TYPE_LABELS[config.chart_type] ?? config.chart_type}
              </span>
            </header>
            <div className="px-2 pt-2">
              <DynamicChart config={config} size="compact" />
            </div>
          </article>
        ))}
      </div>
    </section>
  )
}
