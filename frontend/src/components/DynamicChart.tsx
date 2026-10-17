'use client'

import type { ReactElement } from 'react'
import type { ChartConfig } from '@/types'
import { BAR_GROUPED_OPACITY, BAR_LEVEL_OPACITY, GroupedBarChart, HbarChart, SignedBarChart, WaterfallChart } from '@/components/charts/dynamic/BarCharts'
import { HeatmapChart } from '@/components/charts/dynamic/Heatmap'
import { HistogramChart } from '@/components/charts/dynamic/Histogram'
import { KpiCard } from '@/components/charts/dynamic/Kpi'
import { PieChart } from '@/components/charts/dynamic/Pie'
import { ScatterChart } from '@/components/charts/dynamic/Scatter'
import {
  DifferenceChart,
  DualAxisChart,
  Index100Chart,
  LagCorrelationChart,
  RollingCorrelationChart,
  ScatterRegressionChart,
  SpreadChart,
} from '@/components/charts/dynamic/Relations'
import { TimeChart } from '@/components/charts/dynamic/TimeCharts'
import { isDashboard, type ChartRendererProps, type ChartSize } from '@/components/charts/dynamic/frame'

interface Props {
  config: ChartConfig
  compact?: boolean
  size?: ChartSize
  colors?: string[]
}

type ChartRenderer = (props: ChartRendererProps) => ReactElement

/**
 * Un renderizador por `chart_type`. Los tipos que necesitan datos extra
 * (heatmap, waterfall) o dos series (scatter) caen a una vista equivalente
 * cuando faltan.
 */
const CHART_RENDERERS: Record<ChartConfig['chart_type'], ChartRenderer> = {
  line: p => <TimeChart {...p} variant="line" />,
  step: p => <TimeChart {...p} variant="step" />,
  area: p => <TimeChart {...p} variant="area" />,
  bar_signed: p => <SignedBarChart {...p} />,
  bar_grouped: p => <GroupedBarChart {...p} opacity={BAR_GROUPED_OPACITY} />,
  bar_level: p => <GroupedBarChart {...p} opacity={BAR_LEVEL_OPACITY} />,
  hbar: p => <HbarChart {...p} />,
  waterfall: p =>
    p.config.waterfall ? <WaterfallChart {...p} wf={p.config.waterfall} /> : <GroupedBarChart {...p} opacity={BAR_LEVEL_OPACITY} />,
  scatter: p => (p.config.series.length < 2 ? <TimeChart {...p} variant="line" /> : <ScatterChart {...p} />),
  histogram: p => <HistogramChart {...p} />,
  heatmap: p => (p.config.heatmap ? <HeatmapChart {...p} hm={p.config.heatmap} /> : <TimeChart {...p} variant="line" />),
  pie: p => <PieChart {...p} />,
  kpi: p => <KpiCard config={p.config} mini={isDashboard(p.size)} />,
  // Vistas relacionales (2+ series): sin la segunda serie caen a una línea.
  difference: p => (p.config.series.length < 2 ? <TimeChart {...p} variant="line" /> : <DifferenceChart {...p} />),
  index100: p => <Index100Chart {...p} />,
  dual_axis: p => (p.config.series.length < 2 ? <TimeChart {...p} variant="line" /> : <DualAxisChart {...p} />),
  spread: p => <SpreadChart {...p} />,
  scatter_regression: p =>
    p.config.series.length < 2 ? <TimeChart {...p} variant="line" /> : <ScatterRegressionChart {...p} />,
  lag_correlation: p => <LagCorrelationChart {...p} />,
  rolling_correlation: p => <RollingCorrelationChart {...p} />,
}

/** ¿Hay algo que dibujar? Cascada y mapa de calor traen sus propios datos. */
function hasData(config: ChartConfig): boolean {
  if (config.chart_type === 'waterfall' && config.waterfall) return true
  if (config.chart_type === 'heatmap' && config.heatmap) return true
  return config.series.some(s => s.values.some(v => v !== null && Number.isFinite(v)))
}

export default function DynamicChart({ config, compact = false, size, colors }: Props) {
  const resolvedSize: ChartSize = size ?? (compact ? 'compact' : 'default')
  if (!hasData(config)) {
    return (
      <div className="flex min-h-[120px] items-center justify-center text-xs text-bcrp-dark-subtle">
        Sin datos para este gráfico
      </div>
    )
  }
  const render = CHART_RENDERERS[config.chart_type] ?? CHART_RENDERERS.line
  return render({ config, size: resolvedSize, colors })
}
