'use client'

import { useMemo, useState } from 'react'
import { controlledSignal } from '@tanstack/charts/interaction/signal'
import { zoomX, type ZoomXChange, type ZoomXWindow } from '@tanstack/charts/interaction/zoom'
import { formatMonthYear } from '@/lib/chartTheme'
import { useSharedTimeWindow } from './LinkedViewsContext'

/** Zoom máximo por defecto respecto a la extensión completa. */
const DEFAULT_MAX_ZOOM = 40

/**
 * Zoom temporal (Ctrl+rueda / arrastre) vinculado a la ventana compartida.
 *
 * - `extent`: dominio completo que se puede recorrer.
 * - `committed`: dominio visible derivado de la ventana compartida (ver
 *   `windowDomain`).
 *
 * Mientras dura el gesto las vistas previas se quedan en este gráfico (no se
 * re-renderiza toda la página en cada paso de la rueda); al confirmar, la
 * ventana pasa a ser la compartida y todos los gráficos de tiempo la siguen.
 * Devuelve el dominio visible para la escala x y los `controls` de defineChart.
 */
export function useTimeZoom(
  extent: readonly [Date, Date],
  committed: readonly [Date, Date],
  ariaLabel: string,
  maxZoom = DEFAULT_MAX_ZOOM,
) {
  const [timeWindow, setTimeWindow] = useSharedTimeWindow()
  // La vista previa vale solo para el dominio confirmado con el que empezó.
  const key = `${extent[0].getTime()}|${extent[1].getTime()}|${committed[0].getTime()}|${committed[1].getTime()}`
  const [preview, setPreview] = useState<{ key: string; window: ZoomXWindow<Date> } | null>(null)
  const activePreview = preview?.key === key ? preview.window : null

  const domain = useMemo<readonly [Date, Date]>(
    () => (activePreview ? [activePreview.start, activePreview.end] : committed),
    [activePreview, committed],
  )

  const controls = useMemo(() => {
    // zoomX rechaza extensiones de ancho cero: sin rango no hay zoom.
    if (extent[1].getTime() <= extent[0].getTime()) return []
    return [
      zoomX({
        window: controlledSignal<ZoomXWindow<Date>, ZoomXChange<Date>>(
          { start: domain[0], end: domain[1] },
          (next, { reason }) => {
            if (reason.type === 'preview') {
              setPreview({ key, window: next })
              return
            }
            setPreview(null)
            if (reason.type === 'commit') setTimeWindow({ start: next.start, end: next.end })
          },
        ),
        extent,
        scaleExtent: [1, Math.max(DEFAULT_MAX_ZOOM, maxZoom)],
        wheelActivation: 'modifier',
        ariaLabel,
        format: formatMonthYear,
      }),
    ]
  }, [domain, extent, key, ariaLabel, maxZoom, setTimeWindow])

  return {
    domain,
    controls,
    isZoomed: timeWindow !== null || activePreview !== null,
    reset: () => {
      setPreview(null)
      setTimeWindow(null)
    },
  }
}

/** Ayuda de zoom y botón para restablecerlo (para el `trailing` de ChartLegend). */
export function ZoomHint({ isZoomed, onReset }: { isZoomed: boolean; onReset: () => void }) {
  return (
    <>
      <span className="text-bcrp-dark-subtle">Ctrl + rueda: zoom · arrastrar: desplazar</span>
      {isZoomed && (
        <button
          type="button"
          onClick={onReset}
          className="px-2 py-0.5 rounded border border-bcrp-dark-border hover:text-bcrp-dark-text"
        >
          Restablecer periodo
        </button>
      )}
    </>
  )
}
