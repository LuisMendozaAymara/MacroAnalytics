'use client'

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from 'react'
import { createChartCursor, cursorHost } from '@tanstack/charts/cursor'
import type { ChartCursorController, ChartFocusCursorBinding } from '@tanstack/charts/types'
import type { ChartConfig } from '@/types'
import { coversExtent, sameWindow, shiftWindowTo, windowContains, windowDomain, type TimeWindow } from './linkedTime'

/**
 * Vistas vinculadas (coordinadas) de la página de resultados:
 *
 * - Cursor temporal compartido: un `createChartCursor` de TanStack con
 *   `match: 'x'`. Cada gráfico de tiempo lo recibe en su definición y resuelve
 *   la misma fecha con sus propias escalas. Mover el puntero NO re-renderiza
 *   React: solo cambia el estado del cursor y cada host repinta su foco.
 * - Ventana temporal compartida (estado React): zoom/brush en el gráfico
 *   principal o en la línea de tiempo filtra todos los gráficos de tiempo.
 * - Navegación: "Mapa del análisis" y clic-para-profundizar llevan a cada vista.
 */

export const HERO_VIEW_ID = 'vista-principal'
export const COMPARISON_VIEW_ID = 'vista-comparacion'

/** Id de ancla del gráfico `index` de la respuesta. */
export function chartViewId(index: number): string {
  return `vista-grafico-${index}`
}

export type TimeCursor = ChartCursorController<Date, number>

interface LinkedViews {
  cursor: TimeCursor
  /** Enlace de cursor para `defineChart({ cursor })` de los gráficos de tiempo. */
  cursorBinding: ChartFocusCursorBinding<unknown, Date, number>
  /** Ventana compartida; null = sin filtro (todo el rango). */
  timeWindow: TimeWindow | null
  setTimeWindow: (next: TimeWindow | null) => void
  /** Extensión de la serie principal (para acotar la ventana). */
  extent: readonly [Date, Date] | null
  /** Fija el cursor en `date`, ajusta la ventana si hace falta y lleva al gráfico principal. */
  drillTo: (date: Date) => void
  /** Ref de callback del contenedor del gráfico principal. */
  registerHero: (element: HTMLElement | null) => void
  /** Desplaza la página hasta la vista `viewId` (cambia de pestaña si hace falta). */
  navigateTo: (viewId: string) => void
  /** Vista pedida por la navegación que aún no se ha mostrado. */
  pendingView: string | null
  /** Id de ancla de un gráfico de la respuesta. */
  viewIdOf: (config: ChartConfig) => string | undefined
}

const LinkedViewsContext = createContext<LinkedViews | null>(null)

/** Contexto de vistas vinculadas; null fuera del panel de resultados. */
export function useLinkedViews(): LinkedViews | null {
  return useContext(LinkedViewsContext)
}

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches === true
}

/** Máximo de cuadros que se espera a que una vista aparezca (p. ej. tras cambiar de pestaña). */
const NAVIGATION_FRAMES = 30

interface Props {
  /** Gráficos de la respuesta (definen los ids de ancla `vista-grafico-N`). */
  charts: readonly ChartConfig[]
  extent: readonly [Date, Date] | null
  /** Cambia con cada respuesta: la ventana y el cursor se descartan. */
  resetToken: unknown
  children: ReactNode
}

export function LinkedViewsProvider({ charts, extent, resetToken, children }: Props) {
  const [cursor] = useState<TimeCursor>(() => createChartCursor<Date, number>())
  const cursorBinding = useMemo<ChartFocusCursorBinding<unknown, Date, number>>(
    () => ({ use: cursorHost, controller: cursor, mode: 'focus', match: 'x', pin: true }),
    [cursor],
  )

  // La ventana va etiquetada con la respuesta: otra respuesta la invalida sin efectos.
  const [windowState, setWindowState] = useState<{ token: unknown; window: TimeWindow | null }>({
    token: resetToken,
    window: null,
  })
  const timeWindow = windowState.token === resetToken ? windowState.window : null

  const setTimeWindow = useCallback(
    (next: TimeWindow | null) => {
      const normalized = next && extent && coversExtent(next, extent) ? null : next
      setWindowState(prev => {
        const current = prev.token === resetToken ? prev.window : null
        return sameWindow(current, normalized) && prev.token === resetToken
          ? prev
          : { token: resetToken, window: normalized }
      })
    },
    [extent, resetToken],
  )

  // Nueva respuesta: se suelta el cursor (también uno fijado).
  useEffect(() => {
    cursor.setState(null)
  }, [cursor, resetToken])

  const heroElement = useRef<HTMLElement | null>(null)
  const registerHero = useCallback((element: HTMLElement | null) => {
    heroElement.current = element
  }, [])

  const drillTo = useCallback(
    (date: Date) => {
      setWindowState(prev => {
        const current = prev.token === resetToken ? prev.window : null
        if (!current || windowContains(current, date)) return prev
        return { token: resetToken, window: extent ? shiftWindowTo(current, date, extent) : null }
      })
      const state = cursor.getState()
      const pinnedAt = state?.pinned ? state.value?.x : undefined
      if (!(pinnedAt instanceof Date) || pinnedAt.getTime() !== date.getTime()) {
        cursor.setState({ anchor: 'value', value: { x: date }, source: 'programmatic', pinned: true })
      }
      const hero = heroElement.current
      if (hero) {
        hero.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'center' })
        // El foco del teclado acompaña al salto (lectores de pantalla anuncian el gráfico).
        hero.focus({ preventScroll: true })
      }
    },
    [cursor, extent, resetToken],
  )

  const [pendingView, setPendingView] = useState<string | null>(null)
  const navigateTo = useCallback((viewId: string) => setPendingView(viewId), [])

  // Espera a que la vista exista (otra pestaña se monta en el render siguiente),
  // la desplaza al centro y le pasa el foco del teclado sin otro salto.
  useEffect(() => {
    if (!pendingView) return
    let frame = 0
    let tries = 0
    const tick = () => {
      const element = document.getElementById(pendingView)
      if (element) {
        element.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'start' })
        element.focus({ preventScroll: true })
        setPendingView(null)
        return
      }
      if (++tries >= NAVIGATION_FRAMES) {
        setPendingView(null)
        return
      }
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [pendingView])

  const viewIds = useMemo(() => {
    const ids = new Map<ChartConfig, string>()
    charts.forEach((config, i) => ids.set(config, chartViewId(i)))
    return ids
  }, [charts])
  const viewIdOf = useCallback((config: ChartConfig) => viewIds.get(config), [viewIds])

  const value = useMemo<LinkedViews>(
    () => ({
      cursor,
      cursorBinding,
      timeWindow,
      setTimeWindow,
      extent,
      drillTo,
      registerHero,
      navigateTo,
      pendingView,
      viewIdOf,
    }),
    [cursor, cursorBinding, timeWindow, setTimeWindow, extent, drillTo, registerHero, navigateTo, pendingView, viewIdOf],
  )

  return <LinkedViewsContext.Provider value={value}>{children}</LinkedViewsContext.Provider>
}

/**
 * Ventana compartida si hay proveedor; si no, una ventana local (el gráfico
 * sigue funcionando solo, p. ej. fuera del panel de resultados).
 */
export function useSharedTimeWindow(): readonly [TimeWindow | null, (next: TimeWindow | null) => void] {
  const linked = useLinkedViews()
  const [local, setLocal] = useState<TimeWindow | null>(null)
  return linked ? [linked.timeWindow, linked.setTimeWindow] : [local, setLocal]
}

const noopSubscribe = () => () => {}

/**
 * Fecha (ms) en la que el cursor compartido está fijado, o null. Solo
 * re-renderiza cuando cambia esa fecha, no en cada movimiento del puntero.
 */
export function usePinnedTime(): number | null {
  const cursor = useLinkedViews()?.cursor
  const subscribe = useCallback(
    (listener: () => void) => (cursor ? cursor.subscribe(listener) : noopSubscribe()),
    [cursor],
  )
  const getSnapshot = useCallback(() => {
    const state = cursor?.getState()
    const x = state?.pinned ? state.value?.x : undefined
    return x instanceof Date ? x.getTime() : null
  }, [cursor])
  return useSyncExternalStore(subscribe, getSnapshot, () => null)
}

/**
 * Dominio x visible de un gráfico de tiempo según la ventana compartida
 * (memoizado: solo cambia con los datos o con la ventana confirmada).
 */
export function useLinkedDomain(
  rows: readonly { date: Date; end: Date }[],
  { includeEnd = false }: { includeEnd?: boolean } = {},
): readonly [Date, Date] {
  const [timeWindow] = useSharedTimeWindow()
  return useMemo(() => windowDomain(rows, timeWindow, { includeEnd }), [rows, timeWindow, includeEnd])
}
