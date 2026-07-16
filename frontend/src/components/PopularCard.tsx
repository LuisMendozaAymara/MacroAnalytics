'use client'

import { PopularSeries } from '@/types'
import dynamic from 'next/dynamic'

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false })

interface Props {
  item: PopularSeries
  onClick: (queryText: string) => void
}

const SPARK_COLOR = '#3d8fd4'
const BG = '#121c2e'
const GRID = '#1e2e47'

function Sparkline({ data }: { data: { date: string; value: number | null }[] }) {
  const valid = data.filter(p => p.value !== null)
  if (valid.length < 2) {
    return (
      <div className="h-14 flex items-center justify-center text-[10px] text-bcrp-dark-subtle">
        Sin datos recientes
      </div>
    )
  }

  const first = valid[0].value as number
  const last = valid[valid.length - 1].value as number
  const up = last >= first
  const lineColor = up ? '#66bb6a' : '#e57373'

  return (
    <Plot
      data={[
        {
          type: 'scatter',
          mode: 'lines',
          x: valid.map(p => p.date),
          y: valid.map(p => p.value),
          line: { color: lineColor, width: 1.5 },
          fill: 'tozeroy',
          fillcolor: `${lineColor}18`,
          hoverinfo: 'skip',
          connectgaps: true,
        },
      ]}
      layout={{
        paper_bgcolor: BG,
        plot_bgcolor: BG,
        margin: { l: 0, r: 0, t: 0, b: 0 },
        xaxis: { visible: false },
        yaxis: { visible: false },
        showlegend: false,
        height: 56,
      }}
      config={{ displayModeBar: false, responsive: true }}
      style={{ width: '100%', height: '56px' }}
    />
  )
}

export default function PopularCard({ item, onClick }: Props) {
  const sparkData = item.sparkline.map(p => ({ date: p.date, value: p.value }))
  const valid = sparkData.filter(p => p.value !== null)
  const lastValue = valid.length > 0 ? (valid[valid.length - 1].value as number) : null
  const prevValue = valid.length > 1 ? (valid[valid.length - 2].value as number) : null
  const trend =
    lastValue !== null && prevValue !== null
      ? lastValue > prevValue
        ? 'up'
        : lastValue < prevValue
          ? 'down'
          : 'flat'
      : 'flat'

  const trendClass =
    trend === 'up'
      ? 'text-emerald-400'
      : trend === 'down'
        ? 'text-red-400'
        : 'text-bcrp-dark-subtle'

  const trendArrow = trend === 'up' ? '↑' : trend === 'down' ? '↓' : '→'

  return (
    <button
      type="button"
      onClick={() => onClick(`Evolución de ${item.series_name} en los últimos 5 años`)}
      className="card p-4 text-left hover:border-bcrp-blue/60 hover:bg-bcrp-dark-elevated/80 transition-all duration-150 group"
    >
      {/* Encabezado */}
      <div className="mb-2">
        <p className="text-[11px] font-medium uppercase tracking-wider text-bcrp-dark-muted truncate">
          {item.category}
        </p>
        <p className="text-sm font-semibold text-bcrp-dark-text leading-snug mt-0.5 line-clamp-2 group-hover:text-bcrp-blue transition-colors">
          {item.series_name}
        </p>
      </div>

      {/* Sparkline */}
      <div className="my-2 -mx-1">
        <Sparkline data={sparkData} />
      </div>

      {/* Pie */}
      <div className="flex items-center justify-between mt-1">
        <div className="flex items-baseline gap-1">
          {lastValue !== null && (
            <>
              <span className={`text-sm font-semibold tabular-nums ${trendClass}`}>
                {trendArrow} {lastValue.toFixed(2)}
              </span>
              <span className="text-[10px] text-bcrp-dark-subtle">{item.unit}</span>
            </>
          )}
        </div>
        <div className="flex items-center gap-2">
          {item.rating_count && item.rating_count > 0 && item.avg_rating ? (
            <span
              className="flex items-center gap-0.5 text-[10px] text-amber-300"
              title={`${item.avg_rating.toFixed(1)} / 5 · ${item.rating_count} valoración(es)`}
            >
              <span aria-hidden>★</span>
              <span className="tabular-nums">{item.avg_rating.toFixed(1)}</span>
            </span>
          ) : null}
          <span className="text-[10px] text-bcrp-dark-muted">
            {item.query_count.toLocaleString('es-PE')} consultas
          </span>
        </div>
      </div>
    </button>
  )
}
