'use client'

import { useMemo, useState } from 'react'
import dynamic from 'next/dynamic'
import {
  linearTrend,
  movingAverage,
  periodsPerYear,
  rebaseBase100,
  transformSeries,
  type MainSeries,
  type TransformKind,
} from '@/lib/seriesAnalytics'

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false })

const PALETTE = {
  blue: '#3d8fd4',
  violet: '#a78bfa',
  amber: '#f0a93a',
  green: '#4ade80',
  red: '#f87171',
  gray: '#5c7290',
  bg: '#121c2e',
  grid: '#2a3f5f',
  text: '#e8edf4',
}

const FONT_FAMILY = "'IBM Plex Sans', system-ui, sans-serif"

interface Props {
  main: MainSeries
}

const TRANSFORMS: { key: TransformKind; label: string; hint: string }[] = [
  { key: 'level', label: 'Nivel', hint: 'Valores originales' },
  { key: 'mom', label: 'Var. período', hint: 'Cambio respecto al período anterior' },
  { key: 'yoy', label: 'Var. interanual', hint: 'Cambio respecto a 12 meses atrás' },
  { key: 'base100', label: 'Índice 100', hint: 'Reindexado a 100 al inicio del rango' },
]

const MA_OPTIONS = [0, 3, 6, 12]

function toDateAxis(d: string): string {
  return /^\d{4}-\d{2}$/.test(d) ? `${d}-01` : d
}

export default function HeroChart({ main }: Props) {
  const ppy = periodsPerYear(main.frequency)
  const [transform, setTransform] = useState<TransformKind>('level')
  const [maWindow, setMaWindow] = useState(0)
  const [showTrend, setShowTrend] = useState(false)
  const [rangeYears, setRangeYears] = useState<number | 'max'>('max')

  const rangeButtons = useMemo(() => {
    const totalYears = main.dates.length / ppy
    const opts: (number | 'max')[] = []
    for (const y of [1, 3, 5, 10]) {
      if (totalYears > y) opts.push(y)
    }
    opts.push('max')
    return opts
  }, [main.dates.length, ppy])

  const chart = useMemo(() => {
    const isBar = transform === 'mom' || transform === 'yoy'

    const fullTransformed = transformSeries(
      main.values,
      transform === 'base100' ? 'level' : transform,
      ppy,
      main.isPct,
    )

    const count = rangeYears === 'max' ? main.dates.length : Math.min(main.dates.length, rangeYears * ppy)
    const start = main.dates.length - count

    const dates = main.dates.slice(start).map(toDateAxis)
    let values = fullTransformed.slice(start)
    if (transform === 'base100') values = rebaseBase100(values)

    const ma = maWindow > 1 ? movingAverage(values, maWindow) : null
    const trend = showTrend ? linearTrend(values) : null

    return { isBar, dates, values, ma, trend }
  }, [main, transform, ppy, rangeYears, maWindow, showTrend])

  const yTitle = useMemo(() => {
    if (transform === 'base100') return 'Índice (100 = inicio)'
    if (transform === 'mom') return main.isPct ? 'Puntos porcentuales' : 'Var. % período'
    if (transform === 'yoy') return main.isPct ? 'Puntos porcentuales' : 'Var. % interanual'
    return main.unit || 'Valor'
  }, [transform, main.isPct, main.unit])

  const traces = useMemo(() => {
    const data: Plotly.Data[] = []

    if (chart.isBar) {
      data.push({
        type: 'bar',
        name: main.name,
        x: chart.dates,
        y: chart.values,
        marker: {
          color: chart.values.map(v =>
            v === null ? PALETTE.gray : v >= 0 ? PALETTE.green : PALETTE.red,
          ),
          line: { width: 0 },
        },
        hovertemplate: '%{x|%b %Y}: %{y:.2f}<extra></extra>',
      })
    } else {
      const lineColor = transform === 'base100' ? PALETTE.violet : PALETTE.blue
      data.push({
        type: 'scatter',
        mode: 'lines',
        name: main.name,
        x: chart.dates,
        y: chart.values,
        line: { color: lineColor, width: 2.2 },
        fill: 'tozeroy',
        fillcolor: `${lineColor}1f`,
        connectgaps: true,
        hovertemplate: '%{x|%b %Y}: %{y:.2f}<extra></extra>',
      })
    }

    if (chart.ma) {
      data.push({
        type: 'scatter',
        mode: 'lines',
        name: `Media móvil ${maWindow}`,
        x: chart.dates,
        y: chart.ma,
        line: { color: PALETTE.amber, width: 1.5, dash: 'dot' },
        connectgaps: true,
        hoverinfo: 'skip',
      })
    }

    if (chart.trend) {
      data.push({
        type: 'scatter',
        mode: 'lines',
        name: 'Tendencia',
        x: chart.dates,
        y: chart.trend,
        line: { color: PALETTE.violet, width: 1.5, dash: 'dash' },
        hoverinfo: 'skip',
      })
    }

    return data
  }, [chart, main.name, transform, maWindow])

  const layout: Partial<Plotly.Layout> = {
    paper_bgcolor: PALETTE.bg,
    plot_bgcolor: PALETTE.bg,
    font: { family: FONT_FAMILY, color: PALETTE.text, size: 11 },
    margin: { l: 56, r: 20, t: 12, b: 40 },
    xaxis: {
      type: 'date',
      gridcolor: PALETTE.grid,
      linecolor: PALETTE.grid,
      tickfont: { size: 10, color: PALETTE.gray },
      rangeslider: { visible: true, thickness: 0.06, bgcolor: '#0a0f1a' },
    },
    yaxis: {
      title: { text: yTitle, font: { size: 10, color: PALETTE.gray, family: FONT_FAMILY } },
      gridcolor: PALETTE.grid,
      linecolor: PALETTE.grid,
      zeroline: chart.isBar,
      zerolinecolor: PALETTE.text,
      tickfont: { size: 10, color: PALETTE.gray },
    },
    legend: {
      orientation: 'h',
      y: 1.08,
      x: 0,
      font: { size: 10, family: FONT_FAMILY, color: PALETTE.text },
      bgcolor: 'rgba(0,0,0,0)',
    },
    showlegend: traces.length > 1,
    hovermode: 'x unified',
    hoverlabel: { font: { family: FONT_FAMILY, size: 11, color: PALETTE.text }, bgcolor: '#1a2840', bordercolor: PALETTE.grid },
    dragmode: 'zoom',
  }

  return (
    <div className="card overflow-hidden">
      {/* Controles */}
      <div className="px-3 py-2.5 border-b border-bcrp-dark-border bg-bcrp-dark-elevated/40 flex flex-wrap items-center gap-x-4 gap-y-2">
        {/* Rango temporal */}
        <div className="flex items-center gap-1">
          {rangeButtons.map(r => (
            <button
              key={String(r)}
              type="button"
              onClick={() => setRangeYears(r)}
              className={`px-2 py-1 text-[11px] rounded transition-colors ${
                rangeYears === r
                  ? 'bg-bcrp-cyan text-bcrp-dark-bg font-semibold'
                  : 'text-bcrp-dark-muted hover:text-bcrp-dark-text hover:bg-bcrp-dark-elevated'
              }`}
            >
              {r === 'max' ? 'MÁX' : `${r}A`}
            </button>
          ))}
        </div>

        <div className="h-4 w-px bg-bcrp-dark-border hidden sm:block" />

        {/* Transformaciones */}
        <div className="flex items-center gap-1 flex-wrap">
          {TRANSFORMS.map(t => (
            <button
              key={t.key}
              type="button"
              onClick={() => setTransform(t.key)}
              title={t.hint}
              className={`px-2 py-1 text-[11px] rounded transition-colors ${
                transform === t.key
                  ? 'bg-bcrp-blue text-white font-semibold'
                  : 'text-bcrp-dark-muted hover:text-bcrp-dark-text hover:bg-bcrp-dark-elevated'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="h-4 w-px bg-bcrp-dark-border hidden sm:block" />

        {/* Media móvil */}
        <div className="flex items-center gap-1">
          <span className="text-[10px] text-bcrp-dark-subtle uppercase tracking-wide">MM</span>
          {MA_OPTIONS.map(w => (
            <button
              key={w}
              type="button"
              onClick={() => setMaWindow(w)}
              className={`px-2 py-1 text-[11px] rounded transition-colors ${
                maWindow === w
                  ? 'bg-bcrp-amber text-bcrp-dark-bg font-semibold'
                  : 'text-bcrp-dark-muted hover:text-bcrp-dark-text hover:bg-bcrp-dark-elevated'
              }`}
            >
              {w === 0 ? 'Off' : w}
            </button>
          ))}
        </div>

        {/* Tendencia */}
        <button
          type="button"
          onClick={() => setShowTrend(v => !v)}
          className={`ml-auto px-2 py-1 text-[11px] rounded border transition-colors ${
            showTrend
              ? 'bg-bcrp-violet text-white border-bcrp-violet font-semibold'
              : 'text-bcrp-dark-muted border-bcrp-dark-border hover:text-bcrp-dark-text'
          }`}
        >
          Tendencia
        </button>
      </div>

      {/* Gráfico */}
      <div className="p-2">
        <Plot
          data={traces}
          layout={layout}
          config={{
            responsive: true,
            displaylogo: false,
            displayModeBar: true,
            modeBarButtonsToRemove: ['select2d', 'lasso2d', 'autoScale2d'],
            toImageButtonOptions: { format: 'png', filename: main.code, scale: 2 },
          }}
          style={{ width: '100%', height: '460px' }}
          useResizeHandler
        />
      </div>
    </div>
  )
}
