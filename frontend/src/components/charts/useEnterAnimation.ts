'use client'

import { useEffect, useLayoutEffect, useRef } from 'react'

/** useLayoutEffect en el navegador (sin parpadeo); useEffect en el servidor (sin aviso). */
const useIsomorphicLayoutEffect = typeof window !== 'undefined' ? useLayoutEffect : useEffect

/** Separación entre tarjetas consecutivas y tope del retraso. */
const STAGGER_MS = 70
const MAX_STAGGER = 6

/**
 * Entrada suave (fundido + leve subida) al montar, escalonada por `index`.
 * Usa la Web Animations API sin `fill: 'forwards'`: al terminar no queda
 * ningún `transform` en la tarjeta (un transform residual desplazaría los
 * tooltips posicionados del gráfico). Respeta "reducir movimiento".
 */
export function useEnterAnimation<T extends HTMLElement>(index = 0) {
  const ref = useRef<T>(null)
  useIsomorphicLayoutEffect(() => {
    const element = ref.current
    if (!element || typeof element.animate !== 'function') return
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    const animation = element.animate(
      [
        { opacity: 0, transform: 'translateY(10px)' },
        { opacity: 1, transform: 'translateY(0)' },
      ],
      {
        duration: 420,
        delay: Math.min(index, MAX_STAGGER) * STAGGER_MS,
        easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
        fill: 'backwards',
      },
    )
    return () => animation.cancel()
    // Solo al montar: re-renders posteriores no repiten la entrada.
  }, [])
  return ref
}
