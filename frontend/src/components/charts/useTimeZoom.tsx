'use client'

import { useMemo, useState } from 'react'
import { controlledSignal } from '@tanstack/charts/interaction/signal'
import { zoomX, type ZoomXChange, type ZoomXWindow } from '@tanstack/charts/interaction/zoom'
import { formatMonthYear } from '@/lib/chartTheme'

/**
 * Zoom temporal controlado (Ctrl+rueda / arrastre) sobre `extent`.
 * La ventana se descarta cuando cambia `resetKey` (otra serie, rango o vista).
 * Devuelve el dominio visible para la escala x y los `controls` para defineChart.
 */
export function useTimeZoom(extent: readonly [Date, Date], resetKey: string, ariaLabel: string) {
  const key = `${resetKey}|${extent[0].getTime()}|${extent[1].getTime()}`
  const [zoom, setZoom] = useState<{ key: string; window: ZoomXWindow<Date> } | null>(null)
  const isZoomed = zoom?.key === key

  const domain = useMemo<readonly [Date, Date]>(
    () => (isZoomed && zoom ? [zoom.window.start, zoom.window.end] : extent),
    [isZoomed, zoom, extent],
  )

  const controls = useMemo(() => {
    // zoomX rechaza extensiones de ancho cero: sin rango no hay zoom.
    if (extent[1].getTime() <= extent[0].getTime()) return []
    return [
      zoomX({
        window: controlledSignal<ZoomXWindow<Date>, ZoomXChange<Date>>(
          { start: domain[0], end: domain[1] },
          next => setZoom({ key, window: next }),
        ),
        extent,
        scaleExtent: [1, 40],
        wheelActivation: 'modifier',
        ariaLabel,
        format: formatMonthYear,
      }),
    ]
  }, [domain, extent, key, ariaLabel])

  return { domain, controls, isZoomed, reset: () => setZoom(null) }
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
          Restablecer zoom
        </button>
      )}
    </>
  )
}
