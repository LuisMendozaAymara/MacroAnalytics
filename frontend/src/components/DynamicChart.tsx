'use client'

import dynamic from 'next/dynamic'
import { ChartConfig } from '@/types'

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false })

type ChartSize = 'default' | 'compact' | 'dashboard' | 'secondary'

interface Props {
  config: ChartConfig
  compact?: boolean
  size?: ChartSize
  colors?: string[]
}

const SERIES_COLORS = ['#3d8fd4', '#2dd4bf', '#f0a93a', '#a78bfa', '#4ade80', '#38bdf8', '#f472b6']

function seriesColor(index: number, override?: string[]): string {
  const palette = override && override.length > 0 ? override : SERIES_COLORS
  return palette[index % palette.length]
}

const CHART_HEIGHTS = {
  default: 440,
  compact: 320,
  dashboard: 168,
  secondary: 300,
} as const

const PALETTE = {
  navy: '#8fa3be',
  blue: '#3d8fd4',
  red: '#e57373',
  green: '#66bb6a',
  orange: '#ffb74d',
  gray: '#5c7290',
  bg: '#121c2e',
  gridline: '#2a3f5f',
  text: '#e8edf4',
}

const FONT_FAMILY = "'IBM Plex Sans', system-ui, sans-serif"

function buildLineTraces(config: ChartConfig, colors?: string[], step = false) {
  return config.series.map((s, i) => {
    const color = seriesColor(i, colors)
    return {
      type: 'scatter' as const,
      mode: 'lines' as const,
      name: s.name,
      x: s.dates,
      y: s.values,
      line: { color, width: 2, shape: step ? ('hv' as const) : ('linear' as const) },
      marker: { size: 3, color },
      connectgaps: true,
    }
  })
}

function buildBarSignedTraces(config: ChartConfig) {
  const s = config.series[0]
  const colors = s.values.map(v =>
    v === null ? PALETTE.gray : v >= 0 ? PALETTE.green : PALETTE.red
  )
  return [{
    type: 'bar' as const,
    name: s.name,
    x: s.dates,
    y: s.values,
    marker: { color: colors, line: { width: 0 } },
    text: s.values.map(v => (v !== null ? `${v > 0 ? '+' : ''}${v?.toFixed(2)}%` : '')),
    textposition: 'outside' as const,
    textfont: { size: 9, color: PALETTE.text, family: FONT_FAMILY },
  }]
}

function buildAreaTraces(config: ChartConfig, colors?: string[]) {
  return config.series.map((s, i) => {
    const color = seriesColor(i, colors)
    return {
      type: 'scatter' as const,
      mode: 'lines' as const,
      name: s.name,
      x: s.dates,
      y: s.values,
      line: { color, width: 2 },
      fill: 'tozeroy' as const,
      fillcolor: `${color}33`,
      connectgaps: true,
    }
  })
}

function buildBarLevelTraces(config: ChartConfig, colors?: string[]) {
  return config.series.map((s, i) => ({
    type: 'bar' as const,
    name: s.name,
    x: s.dates,
    y: s.values,
    marker: { color: seriesColor(i, colors), opacity: 0.85, line: { width: 0 } },
  }))
}

function buildBarGroupedTraces(config: ChartConfig, colors?: string[]) {
  return config.series.map((s, i) => ({
    type: 'bar' as const,
    name: s.name,
    x: s.dates,
    y: s.values,
    marker: { color: seriesColor(i, colors), opacity: 0.9, line: { width: 0 } },
  }))
}

function buildScatterTraces(config: ChartConfig) {
  if (config.series.length < 2) return buildLineTraces(config)
  const a = config.series[0]
  const b = config.series[1]
  const aMap = Object.fromEntries(a.dates.map((d, i) => [d, a.values[i]]))
  const bMap = Object.fromEntries(b.dates.map((d, i) => [d, b.values[i]]))
  const dates = a.dates.filter(d => d in bMap)
  return [{
    type: 'scatter' as const,
    mode: 'markers' as const,
    name: `${a.name} vs ${b.name}`,
    x: dates.map(d => aMap[d]),
    y: dates.map(d => bMap[d]),
    text: dates,
    hovertemplate: `${a.name}: %{x}<br>${b.name}: %{y}<br>Período: %{text}<extra></extra>`,
    marker: { color: PALETTE.blue, size: 6, opacity: 0.85, line: { color: PALETTE.text, width: 0.5 } },
  }]
}

function buildHistogramTraces(config: ChartConfig) {
  const s = config.series[0]
  const vals = s.values.filter((v): v is number => v !== null)
  return [{
    type: 'histogram' as const,
    name: s.name,
    x: vals,
    nbinsx: Math.min(20, Math.max(6, Math.floor(vals.length / 2))),
    marker: { color: PALETTE.blue, opacity: 0.85 },
  }]
}

function buildHeatmapTraces(config: ChartConfig) {
  const hm = config.heatmap
  if (!hm) return buildLineTraces(config)
  return [{
    type: 'heatmap' as const,
    x: hm.x,
    y: hm.y,
    z: hm.z,
    colorscale: 'Blues',
    hoverongaps: false,
  }]
}

function buildWaterfallTraces(config: ChartConfig) {
  const wf = config.waterfall
  if (!wf) return buildBarLevelTraces(config)
  return [{
    type: 'waterfall' as const,
    name: config.series[0]?.name ?? config.title,
    x: wf.dates,
    y: wf.values,
    measure: wf.measures,
    increasing: { marker: { color: PALETTE.green } },
    decreasing: { marker: { color: PALETTE.red } },
    totals: { marker: { color: PALETTE.blue } },
  }]
}

function buildHbarTraces(config: ChartConfig, colors?: string[]) {
  const s = config.series[0]
  return [{
    type: 'bar' as const,
    orientation: 'h' as const,
    name: s.name,
    y: s.dates,
    x: s.values,
    marker: { color: seriesColor(0, colors), opacity: 0.9 },
  }]
}

function buildPieTraces(config: ChartConfig, colors?: string[]) {
  const s = config.series[0]
  const labels = s.labels ?? []
  const values = s.values.filter((v): v is number => v !== null && v !== undefined)
  const palette = colors && colors.length > 0 ? colors : SERIES_COLORS
  return [{
    type: 'pie' as const,
    labels,
    values,
    name: s.name,
    hole: 0.38,
    textinfo: 'label+percent' as const,
    textposition: 'outside' as const,
    marker: {
      colors: labels.map((_, i) => palette[i % palette.length]),
      line: { color: PALETTE.bg, width: 1 },
    },
    hovertemplate: '%{label}: %{value:.2f}<br>%{percent}<extra></extra>',
  }]
}

function buildLayout(
  config: ChartConfig,
  chartType: string,
  size: ChartSize = 'default',
): Partial<Plotly.Layout> {
  const isPie = chartType === 'pie'
  const isScatter = chartType === 'scatter'
  const isHeatmap = chartType === 'heatmap'
  const isHbar = chartType === 'hbar'
  const isHistogram = chartType === 'histogram'
  const isDashboard = size === 'dashboard'
  const isSecondary = size === 'secondary'
  const fontSize = isDashboard ? 9 : 11
  const tickSize = isDashboard ? 8 : 10
  return {
    title: { text: '' },
    paper_bgcolor: PALETTE.bg,
    plot_bgcolor: PALETTE.bg,
    font: { family: FONT_FAMILY, color: PALETTE.text, size: fontSize },
    xaxis: isPie
      ? { visible: false }
      : isHeatmap
      ? { tickfont: { size: tickSize, color: PALETTE.gray }, gridcolor: PALETTE.gridline }
      : {
      title: isDashboard
        ? undefined
        : {
            text: isScatter ? config.series[0]?.name : isHbar ? config.unit : config.x_label,
            font: { size: fontSize, color: PALETTE.gray, family: FONT_FAMILY },
          },
      gridcolor: PALETTE.gridline,
      showgrid: chartType !== 'bar_signed' && !isDashboard,
      zeroline: false,
      tickfont: { size: tickSize, color: PALETTE.gray },
      linecolor: PALETTE.gridline,
      nticks: isDashboard ? 5 : undefined,
    },
    yaxis: isPie
      ? { visible: false }
      : isHeatmap
      ? { title: undefined, gridcolor: PALETTE.gridline, tickfont: { size: tickSize, color: PALETTE.gray } }
      : {
      title: isDashboard
        ? undefined
        : {
            text: isScatter ? config.series[1]?.name : isHbar ? config.x_label : config.y_label,
            font: { size: fontSize, color: PALETTE.gray, family: FONT_FAMILY },
          },
      gridcolor: PALETTE.gridline,
      showgrid: !isDashboard,
      zeroline: chartType === 'bar_signed',
      zerolinecolor: PALETTE.text,
      zerolinewidth: 1,
      tickfont: { size: tickSize, color: PALETTE.gray },
      linecolor: PALETTE.gridline,
      nticks: isDashboard ? 4 : undefined,
    },
    legend: isDashboard || isPie
      ? undefined
      : {
          orientation: 'h' as const,
          y: isSecondary ? -0.24 : -0.2,
          font: { size: 10, family: FONT_FAMILY, color: PALETTE.text },
          bgcolor: 'rgba(0,0,0,0)',
        },
    showlegend: isPie || isHeatmap ? false : !isDashboard && config.series.length > 1,
    margin: isPie || isHeatmap
      ? { l: 16, r: 16, t: 12, b: 12 }
      : isDashboard
      ? { l: 36, r: 8, t: 4, b: 28 }
      : isSecondary
      ? { l: 50, r: 16, t: 12, b: 48 }
      : { l: 56, r: 24, t: 24, b: 72 },
    hovermode: 'x unified' as const,
    hoverlabel: {
      font: { family: FONT_FAMILY, size: fontSize, color: PALETTE.text },
      bgcolor: '#1a2840',
      bordercolor: PALETTE.gridline,
    },
    barmode: chartType === 'bar_grouped' ? ('group' as const) : undefined,
  }
}

function KpiCard({ config, mini = false }: { config: ChartConfig; mini?: boolean }) {
  const s = config.series[0]
  const valid = s.values.filter((v): v is number => v !== null)
  const last = valid[valid.length - 1]
  const prev = valid[valid.length - 2]
  const change = prev ? last - prev : null
  const pct = prev ? ((last - prev) / Math.abs(prev)) * 100 : null

  return (
    <div
      className={`flex flex-col items-center justify-center gap-2 ${
        mini ? 'min-h-[168px] py-4' : 'min-h-[320px] gap-5 py-12'
      }`}
    >
      <p className="text-[10px] font-medium uppercase tracking-wide text-bcrp-dark-muted truncate max-w-full px-2">
        {s.name}
      </p>
      <p
        className={`font-display font-semibold text-bcrp-dark-text tabular-nums ${
          mini ? 'text-2xl' : 'text-5xl sm:text-6xl'
        }`}
      >
        {last?.toFixed(2)}
        <span className={`font-sans font-normal text-bcrp-dark-subtle ml-1 ${mini ? 'text-xs' : 'text-xl'}`}>
          {config.unit}
        </span>
      </p>
      {change !== null && (
        <p
          className={`font-medium tabular-nums ${mini ? 'text-xs' : 'text-base'} ${
            change >= 0 ? 'text-emerald-400' : 'text-red-400'
          }`}
        >
          {change >= 0 ? '+' : '−'}
          {Math.abs(change).toFixed(mini ? 2 : 4)}
          {pct !== null && (
            <span className="text-bcrp-dark-subtle font-normal">
              {' '}
              ({pct > 0 ? '+' : ''}
              {pct.toFixed(1)}%)
            </span>
          )}
        </p>
      )}
      <p className="text-[10px] text-bcrp-dark-subtle">{s.dates[s.dates.length - 1]}</p>
    </div>
  )
}

export default function DynamicChart({ config, compact = false, size, colors }: Props) {
  const resolvedSize = size ?? (compact ? 'compact' : 'default')
  const height = CHART_HEIGHTS[resolvedSize]

  if (config.chart_type === 'kpi') {
    return <KpiCard config={config} mini={resolvedSize === 'dashboard'} />
  }

  let traces: Plotly.Data[]
  switch (config.chart_type) {
    case 'bar_signed':
      traces = buildBarSignedTraces(config)
      break
    case 'bar_grouped':
      traces = buildBarGroupedTraces(config, colors)
      break
    case 'bar_level':
      traces = buildBarLevelTraces(config, colors)
      break
    case 'area':
      traces = buildAreaTraces(config, colors)
      break
    case 'scatter':
      traces = buildScatterTraces(config)
      break
    case 'pie':
      traces = buildPieTraces(config, colors)
      break
    case 'step':
      traces = buildLineTraces(config, colors, true)
      break
    case 'histogram':
      traces = buildHistogramTraces(config)
      break
    case 'heatmap':
      traces = buildHeatmapTraces(config)
      break
    case 'waterfall':
      traces = buildWaterfallTraces(config)
      break
    case 'hbar':
      traces = buildHbarTraces(config, colors)
      break
    default:
      traces = buildLineTraces(config, colors)
  }

  return (
    <Plot
      data={traces}
      layout={buildLayout(config, config.chart_type, resolvedSize)}
      config={{
        responsive: true,
        displaylogo: false,
        displayModeBar: resolvedSize !== 'dashboard',
        modeBarButtonsToRemove: ['select2d', 'lasso2d', 'autoScale2d'],
        toImageButtonOptions: {
          format: 'png',
          filename: config.title.replace(/\s+/g, '_'),
          scale: 2,
        },
      }}
      style={{ width: '100%', height: `${height}px` }}
    />
  )
}
