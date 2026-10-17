'use client'

import type { ChartConfig } from '@/types'
import ChartCard from './charts/ChartCard'
import { useLinkedViews } from './charts/LinkedViewsContext'
import type { ChartSize } from './charts/dynamic/frame'

interface Props {
  /** Gráficos ya elegidos como destacados (ver `splitFeatured`). */
  charts: ChartConfig[]
}

const ACCENT = '#a78bfa'

/**
 * Cuadrícula según cuántos destacados hay (clases literales para Tailwind):
 * 1 → ancho completo; 2 → dos columnas; 3 → dos en md (el tercero ocupa la
 * fila) y tres en xl; más → 2/3 columnas.
 */
function gridClass(count: number): string {
  if (count === 1) return 'grid-cols-1'
  if (count === 2) return 'grid-cols-1 md:grid-cols-2'
  return 'grid-cols-1 md:grid-cols-2 xl:grid-cols-3'
}

/** Con tres, el último abarca la fila en md para no dejar un hueco. */
function cellClass(count: number, index: number): string {
  return count === 3 && index === 2 ? 'md:col-span-2 xl:col-span-1' : ''
}

/** Un solo destacado se muestra más alto; varios comparten el alto compacto. */
function sizeFor(count: number): ChartSize {
  return count === 1 ? 'default' : 'compact'
}

export default function FeaturedCharts({ charts }: Props) {
  const linked = useLinkedViews()
  if (charts.length === 0) return null

  return (
    <section className="space-y-2" aria-label="Visualizaciones destacadas">
      <div className="flex items-center justify-between gap-2 px-1">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.14em] text-bcrp-dark-muted">
          Visualizaciones del análisis
        </h3>
        <span className="text-[10px] text-bcrp-dark-subtle">
          {charts.length} {charts.length === 1 ? 'gráfico destacado' : 'gráficos destacados'}
        </span>
      </div>
      <div className={`grid gap-3 items-stretch ${gridClass(charts.length)}`}>
        {charts.map((config, i) => (
          <ChartCard
            key={`${config.metadata.series_code}-${config.chart_type}-${i}`}
            config={config}
            viewId={linked?.viewIdOf(config)}
            accent={ACCENT}
            size={sizeFor(charts.length)}
            index={i}
            className={cellClass(charts.length, i)}
          />
        ))}
      </div>
    </section>
  )
}
