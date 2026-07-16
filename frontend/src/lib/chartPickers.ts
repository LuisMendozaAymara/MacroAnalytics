import type { ChartConfig } from '@/types'

const TYPE_PRIORITY: ChartConfig['chart_type'][] = [
  'heatmap',
  'waterfall',
  'step',
  'histogram',
  'scatter',
  'hbar',
  'pie',
  'bar_signed',
  'area',
  'bar_level',
  'bar_grouped',
  'line',
  'kpi',
]

/** Elige el gráfico más representativo (prioriza tipos distintos a línea/KPI). */
export function pickFeaturedChart(charts: ChartConfig[]): ChartConfig | null {
  if (!charts.length) return null
  for (const type of TYPE_PRIORITY) {
    const found = charts.find(c => c.chart_type === type)
    if (found) return found
  }
  return charts[0]
}

/** Hasta N gráficos con tipos distintos para mostrar variedad visual. */
export function pickDiverseCharts(charts: ChartConfig[], max = 3): ChartConfig[] {
  const out: ChartConfig[] = []
  const seen = new Set<string>()
  for (const type of TYPE_PRIORITY) {
    const found = charts.find(c => c.chart_type === type && !seen.has(c.chart_type))
    if (found) {
      seen.add(found.chart_type)
      out.push(found)
    }
    if (out.length >= max) break
  }
  return out.length > 0 ? out : charts.slice(0, max)
}

export function sectionIndexWithDiverseChart(sections: { charts: ChartConfig[] }[]): number {
  for (const type of TYPE_PRIORITY) {
    if (type === 'line' || type === 'kpi') continue
    const idx = sections.findIndex(s => s.charts.some(c => c.chart_type === type))
    if (idx >= 0) return idx
  }
  return 0
}

export const CHART_TYPE_LABELS: Record<string, string> = {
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
}
