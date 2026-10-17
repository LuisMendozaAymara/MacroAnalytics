'use client'

import { useMemo } from 'react'
import { areaY, defineChart, lineY } from '@tanstack/charts'
import { focusDisabled } from '@tanstack/charts/focus/disabled'
import { brushX, type BrushRange, type BrushXChange } from '@tanstack/charts/interaction/brush'
import { controlledSignal } from '@tanstack/charts/interaction/signal'
import { scaleLinear } from '@tanstack/charts/scales/linear'
import { scaleUtc } from 'd3-scale'
import type { MainSeries } from '@/lib/seriesAnalytics'
import {
  CHART_COLORS,
  CHART_THEME,
  SMOOTH,
  areaBaseline,
  cleanAxis,
  formatMonthYear,
  timeExtent,
  toTimeRows,
  verticalGradient,
} from '@/lib/chartTheme'
import AnimatedChart from './AnimatedChart'
import { useSharedTimeWindow } from './LinkedViewsContext'
import { formatWindow, type TimeWindow } from './linkedTime'

/** Alto de la franja (eje de años incluido). */
const STRIP_HEIGHT = 78

/** Mínimo de fechas para que tenga sentido elegir un periodo. */
const MIN_POINTS = 3

/** Períodos que abarca la ventana creada con un clic suelto (sin arrastrar). */
const CLICK_WINDOW_PERIODS = 12

/** Ajusta la ventana a fechas observadas: el brush solo acepta valores de `values`. */
function snapToValues(values: readonly Date[], window: TimeWindow | null): BrushRange<Date> | null {
  if (values.length === 0) return null
  const first = values[0]
  const last = values[values.length - 1]
  if (!window) return { start: first, end: last }
  const s = window.start.getTime()
  const e = window.end.getTime()
  const start = values.find(d => d.getTime() >= s) ?? first
  let end = last
  for (let i = values.length - 1; i >= 0; i--) {
    if (values[i].getTime() <= e) {
      end = values[i]
      break
    }
  }
  return start.getTime() < end.getTime() ? { start, end } : { start: first, end: last }
}

/**
 * Ventana de `CLICK_WINDOW_PERIODS` períodos centrada en `at` (un clic sin
 * arrastre propone un rango de ancho cero).
 */
function windowAround(values: readonly Date[], at: Date): TimeWindow {
  const idx = Math.max(0, values.findIndex(d => d.getTime() >= at.getTime()))
  const half = Math.floor(CLICK_WINDOW_PERIODS / 2)
  const lo = Math.max(0, Math.min(idx - half, values.length - 1 - CLICK_WINDOW_PERIODS))
  const hi = Math.min(values.length - 1, lo + CLICK_WINDOW_PERIODS)
  return { start: values[lo], end: values[hi] }
}

/**
 * "Línea de tiempo": franja compacta con la serie principal y un brush que
 * fija el periodo de TODOS los gráficos de tiempo de la página. Arrastrar crea
 * o mueve el rango; las asas se mueven con flechas (Inicio/Fin del teclado).
 */
export default function TimelineBrush({ main }: { main: MainSeries }) {
  const [timeWindow, setTimeWindow] = useSharedTimeWindow()
  const rows = useMemo(() => toTimeRows(main.dates, main.values), [main.dates, main.values])
  const values = useMemo(() => rows.map(r => r.date), [rows])
  const range = useMemo(() => snapToValues(values, timeWindow), [values, timeWindow])

  const enough = values.length >= MIN_POINTS

  const definition = useMemo(
    () =>
      enough &&
      range !== null &&
      defineChart({
        marks: [
          areaY(rows, {
            id: 'timeline-area', x: 'date', y1: areaBaseline(rows.map(r => r.value)), y2: 'value',
            fill: 'url(#timeline-fill)', fillOpacity: 1, curve: SMOOTH,
          }),
          lineY(rows, { id: 'timeline', x: 'date', y: 'value', stroke: CHART_COLORS.cyan, strokeWidth: 1.25, curve: SMOOTH }),
        ],
        scales: {
          x: {
            scale: scaleUtc().domain(timeExtent(rows)),
            axis: cleanAxis<Date>({ format: formatMonthYear, tickCount: 8, fontSize: 10 }),
          },
          y: { scale: scaleLinear, nice: true, axis: false },
        },
        controls: [
          brushX<Date>({
            range: controlledSignal<BrushRange<Date>, BrushXChange<Date>>(range, (next, { reason }) => {
              if (reason.type !== 'commit') return
              const zeroWidth = next.start.getTime() === next.end.getTime()
              setTimeWindow(zeroWidth ? windowAround(values, next.start) : { start: next.start, end: next.end })
            }),
            values,
            format: d => formatMonthYear(d),
            ariaLabel: 'Periodo de todos los gráficos',
            startAriaLabel: 'Inicio del periodo',
            endAriaLabel: 'Fin del periodo',
            selectionStyle: { fill: CHART_COLORS.cyan, fillOpacity: 0.14, stroke: CHART_COLORS.cyan, strokeOpacity: 0.7 },
          }),
        ],
        gradients: [verticalGradient('timeline-fill', CHART_COLORS.cyan, 0.35)],
        focus: focusDisabled,
        tooltip: false,
        theme: CHART_THEME,
      }),
    [enough, rows, values, range, setTimeWindow],
  )

  if (!definition || !range) return null

  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-1">
        <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-bcrp-cyan">Línea de tiempo</span>
        <span className="text-[10px] text-bcrp-dark-subtle">
          Arrastra para elegir el periodo de todos los gráficos
        </span>
        <span className="ml-auto flex items-center gap-2 text-[11px]" role="status" aria-live="polite">
          {timeWindow ? (
            <>
              <span className="text-bcrp-dark-muted">Periodo seleccionado:</span>
              <span className="text-bcrp-dark-text font-medium tabular-nums">{formatWindow(range)}</span>
              <button
                type="button"
                onClick={() => setTimeWindow(null)}
                className="px-2 py-0.5 rounded border border-bcrp-dark-border text-bcrp-dark-muted hover:text-bcrp-dark-text hover:border-bcrp-cyan/60 transition-colors"
              >
                Restablecer
              </button>
            </>
          ) : (
            <span className="text-bcrp-dark-subtle tabular-nums">Todo el rango · {formatWindow(range)}</span>
          )}
        </span>
      </div>
      <div className="text-bcrp-dark-text">
        <AnimatedChart
          definition={definition}
          height={STRIP_HEIGHT}
          ariaLabel={`Línea de tiempo de ${main.name}`}
          ariaDescription="Selector del periodo que filtra todos los gráficos temporales de la página."
        />
      </div>
    </div>
  )
}
