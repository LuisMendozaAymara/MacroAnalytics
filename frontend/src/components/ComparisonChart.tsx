'use client'

import { useMemo, useState } from 'react'
import dynamic from 'next/dynamic'
import { rebaseBase100, type MainSeries } from '@/lib/seriesAnalytics'

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false })

const COLORS = ['#3d8fd4', '#2dd4bf', '#f0a93a', '#a78bfa', '#4ade80', '#38bdf8', '#f472b6']

const PALETTE = {
  bg: '#121c2e',
  grid: '#2a3f5f',
  text: '#e8edf4',
  gray: '#5c7290',
}
const FONT_FAMILY = "'IBM Plex Sans', system-ui, sans-serif"

function toDateAxis(d: string): string {
  return /^\d{4}-\d{2}$/.test(d) ? `${d}-01` : d
}

interface Props {
  series: MainSeries[]
}

export default function ComparisonChart({ series }: Props) {
  const sameUnit = useMemo(
    () => series.every(s => s.unit === series[0].unit),
    [series],
  )
  const [mode, setMode] = useState<'level' | 'base100'>(sameUnit ? 'level' : 'base100')
  const [active, setActive] = useState<Set<number>>(
    () => new Set(series.map((_, i) => i).slice(0, Math.min(series.length, 4))),
  )

  const toggle = (i: number) =>
    setActive(prev => {
      const next = new Set(prev)
      if (next.has(i)) {
        if (next.size > 1) next.delete(i)
      } else {
        next.add(i)
      }
      return next
    })

  const traces = useMemo(() => {
    return series
      .map((s, i) => ({ s, i }))
      .filter(({ i }) => active.has(i))
      .map(({ s, i }) => {
        const color = COLORS[i % COLORS.length]
        const values = mode === 'base100' ? rebaseBase100(s.values) : s.values
        return {
          type: 'scatter' as const,
          mode: 'lines' as const,
          name: s.name.length > 42 ? `${s.name.slice(0, 42)}…` : s.name,
          x: s.dates.map(toDateAxis),
          y: values,
          line: { color, width: 2 },
          connectgaps: true,
          hovertemplate: '%{x|%b %Y}: %{y:.2f}<extra></extra>',
        }
      })
  }, [series, active, mode])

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
      title: {
        text: mode === 'base100' ? 'Índice (100 = inicio)' : series[0]?.unit || 'Valor',
        font: { size: 10, color: PALETTE.gray, family: FONT_FAMILY },
      },
      gridcolor: PALETTE.grid,
      linecolor: PALETTE.grid,
      tickfont: { size: 10, color: PALETTE.gray },
    },
    legend: {
      orientation: 'h',
      y: -0.22,
      font: { size: 10, family: FONT_FAMILY, color: PALETTE.text },
      bgcolor: 'rgba(0,0,0,0)',
    },
    showlegend: true,
    hovermode: 'x unified',
    hoverlabel: { font: { family: FONT_FAMILY, size: 11, color: PALETTE.text }, bgcolor: '#1a2840', bordercolor: PALETTE.grid },
    dragmode: 'zoom',
  }

  return (
    <div className="card overflow-hidden">
      <div className="px-3 py-2.5 border-b border-bcrp-dark-border bg-bcrp-dark-elevated/40 flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-bcrp-teal mr-auto">
          Comparación de indicadores
        </span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setMode('level')}
            className={`px-2 py-1 text-[11px] rounded transition-colors ${
              mode === 'level'
                ? 'bg-bcrp-teal text-bcrp-dark-bg font-semibold'
                : 'text-bcrp-dark-muted hover:text-bcrp-dark-text hover:bg-bcrp-dark-elevated'
            }`}
            title={sameUnit ? undefined : 'Los indicadores tienen unidades distintas; usa Índice 100 para comparar'}
          >
            Nivel
          </button>
          <button
            type="button"
            onClick={() => setMode('base100')}
            className={`px-2 py-1 text-[11px] rounded transition-colors ${
              mode === 'base100'
                ? 'bg-bcrp-teal text-bcrp-dark-bg font-semibold'
                : 'text-bcrp-dark-muted hover:text-bcrp-dark-text hover:bg-bcrp-dark-elevated'
            }`}
          >
            Índice 100
          </button>
        </div>
      </div>

      {/* Selector de series */}
      <div className="px-3 py-2 border-b border-bcrp-dark-border/60 flex flex-wrap gap-1.5">
        {series.map((s, i) => {
          const on = active.has(i)
          const color = COLORS[i % COLORS.length]
          return (
            <button
              key={`${s.code}-${i}`}
              type="button"
              onClick={() => toggle(i)}
              className={`px-2 py-1 text-[11px] rounded-card border transition-colors flex items-center gap-1.5 ${
                on ? 'text-bcrp-dark-text' : 'text-bcrp-dark-subtle'
              }`}
              style={{
                borderColor: on ? color : '#2a3f5f',
                backgroundColor: on ? `${color}1f` : 'transparent',
              }}
              title={s.name}
            >
              <span
                className="h-2 w-2 rounded-full shrink-0"
                style={{ backgroundColor: on ? color : '#3a4a63' }}
              />
              <span className="max-w-[220px] truncate">{s.name}</span>
            </button>
          )
        })}
      </div>

      <div className="p-2">
        <Plot
          data={traces}
          layout={layout}
          config={{
            responsive: true,
            displaylogo: false,
            displayModeBar: true,
            modeBarButtonsToRemove: ['select2d', 'lasso2d', 'autoScale2d'],
          }}
          style={{ width: '100%', height: '420px' }}
          useResizeHandler
        />
      </div>
    </div>
  )
}
