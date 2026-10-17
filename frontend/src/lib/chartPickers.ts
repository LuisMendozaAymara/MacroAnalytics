import type { ChartConfig } from '@/types'

/** Cantidad de destacados cuando el backend no marca ninguno. */
const FALLBACK_FEATURED = 3

function sectionOrder(chart: ChartConfig): number {
  return chart.metadata.section_order ?? 99
}

/** Copia ordenada por `section_order` (estable: respeta el orden del backend dentro de cada sección). */
export function sortBySection(charts: ChartConfig[]): ChartConfig[] {
  return charts
    .map((chart, index) => ({ chart, index }))
    .sort((a, b) => sectionOrder(a.chart) - sectionOrder(b.chart) || a.index - b.index)
    .map(x => x.chart)
}

/**
 * Gráficos destacados: los que el backend marca con `metadata.featured`.
 * Si no marca ninguno, los primeros no-KPI según `section_order`.
 */
export function pickFeaturedCharts(charts: ChartConfig[]): ChartConfig[] {
  const flagged = charts.filter(c => c.metadata.featured === true)
  if (flagged.length > 0) return flagged
  return sortBySection(charts)
    .filter(c => c.chart_type !== 'kpi')
    .slice(0, FALLBACK_FEATURED)
}

/** Separa destacados y complementarios sin repetir gráficos entre ambos. */
export function splitFeatured(charts: ChartConfig[]): {
  featured: ChartConfig[]
  rest: ChartConfig[]
} {
  const featured = pickFeaturedCharts(charts)
  const taken = new Set(featured)
  return { featured, rest: charts.filter(c => !taken.has(c)) }
}

export const CHART_TYPE_LABELS: Record<ChartConfig['chart_type'], string> = {
  line: 'Línea',
  area: 'Área',
  bar_signed: 'Variación ±',
  bar_grouped: 'Barras agrupadas',
  bar_level: 'Barras',
  scatter: 'Dispersión',
  kpi: 'Indicador',
  pie: 'Composición',
  step: 'Escalonada',
  histogram: 'Histograma',
  heatmap: 'Estacional',
  waterfall: 'Waterfall',
  hbar: 'Barras horiz.',
  difference: 'Brecha',
  spread: 'Diferencial',
  index100: 'Base 100',
  dual_axis: 'Doble eje',
  scatter_regression: 'Regresión',
  lag_correlation: 'Rezagos',
  rolling_correlation: 'Correlación móvil',
}
