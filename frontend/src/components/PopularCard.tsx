'use client'

import { useId, useMemo } from 'react'
import { areaY, defineChart, lineY } from '@tanstack/charts'
import { scaleLinear } from '@tanstack/charts/scales/linear'
import { scaleUtc } from 'd3-scale'
import { PopularSeries } from '@/types'
import {
  CHART_COLORS,
  CHART_THEME,
  SMOOTH,
  areaBaseline,
  timeExtent,
  toTimeRows,
  verticalGradient,
  type TimeRow,
} from '@/lib/chartTheme'
import AnimatedChart from '@/components/charts/AnimatedChart'

interface Props {
  item: PopularSeries
  /** Recibe la serie: el padre la consulta por su código (consulta estructurada). */
  onClick: (item: PopularSeries) => void
}

type Trend = 'up' | 'down' | 'flat'

/** Presentación de la tendencia, compartida por el sparkline y la flecha del pie. */
const TREND_STYLE: Record<Trend, { color: string; arrow: string; label: string }> = {
  up: { color: CHART_COLORS.green, arrow: '↑', label: 'al alza' },
  down: { color: CHART_COLORS.red, arrow: '↓', label: 'a la baja' },
  flat: { color: CHART_COLORS.muted, arrow: '→', label: 'estable' },
}

function Sparkline({ rows, trend, name }: { rows: readonly TimeRow[]; trend: Trend; name: string }) {
  const lineColor = TREND_STYLE[trend].color

  // Id de degradado único por tarjeta: varias PopularCard conviven en la página.
  const gradientId = `spark-fill-${useId().replace(/[^a-zA-Z0-9-]/g, '')}`

  const definition = useMemo(() => {
    const [start, end] = timeExtent(rows)
    return defineChart({
      marks: [
        areaY(rows, {
          id: 'area', x: 'date', y1: areaBaseline(rows.map(r => r.value)), y2: 'value',
          fill: `url(#${gradientId})`, fillOpacity: 1, curve: SMOOTH,
        }),
        lineY(rows, { id: 'line', x: 'date', y: 'value', stroke: lineColor, strokeWidth: 2, curve: SMOOTH }),
      ],
      scales: {
        x: { scale: scaleUtc().domain([start, end]), axis: false },
        y: { scale: scaleLinear, axis: false },
      },
      gradients: [verticalGradient(gradientId, lineColor, 0.35, 0)],
      // Sparkline estático: sin ejes, foco ni tooltip. Margen mínimo para que
      // el trazo no se recorte en los bordes.
      guides: false,
      margin: { top: 2, right: 1, bottom: 0, left: 1 },
      clip: true,
      focus: false,
      pointer: false,
      keyboard: false,
      tooltip: false,
      theme: CHART_THEME,
    })
  }, [rows, lineColor, gradientId])

  if (rows.length < 2) {
    return (
      <div className="h-14 flex items-center justify-center text-[10px] text-bcrp-dark-subtle">
        Sin datos recientes
      </div>
    )
  }

  return (
    <div className="text-bcrp-dark-text">
      <AnimatedChart
        definition={definition}
        height={56}
        tabIndex={-1}
        ariaLabel={`Evolución reciente de ${name}`}
        ariaDescription={`${rows.length} observaciones, tendencia ${TREND_STYLE[trend].label}`}
      />
    </div>
  )
}

export default function PopularCard({ item, onClick }: Props) {
  // Solo puntos válidos: la línea une los períodos con dato y omite los huecos.
  const rows = useMemo(
    () => toTimeRows(item.sparkline.map(p => p.date), item.sparkline.map(p => p.value)),
    [item.sparkline],
  )
  // Una sola comparación (último vs. anterior) colorea el sparkline y la flecha.
  const lastValue = rows.length > 0 ? rows[rows.length - 1].value : null
  const prevValue = rows.length > 1 ? rows[rows.length - 2].value : null
  const trend: Trend =
    lastValue === null || prevValue === null || lastValue === prevValue
      ? 'flat'
      : lastValue > prevValue
        ? 'up'
        : 'down'
  const trendStyle = TREND_STYLE[trend]

  return (
    <button
      type="button"
      onClick={() => onClick(item)}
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
        <Sparkline rows={rows} trend={trend} name={item.series_name} />
      </div>

      {/* Pie */}
      <div className="flex items-center justify-between mt-1">
        <div className="flex items-baseline gap-1">
          {lastValue !== null && (
            <>
              <span className="text-sm font-semibold tabular-nums" style={{ color: trendStyle.color }}>
                {trendStyle.arrow} {lastValue.toFixed(2)}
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
