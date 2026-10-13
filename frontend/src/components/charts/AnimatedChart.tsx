'use client'

import { useMemo } from 'react'
import { motion } from '@tanstack/charts/motion'
import { Chart, type ChartProps } from '@tanstack/charts/react/core'
import type { ChartValue } from '@tanstack/charts/types'

type AnimatedChartProps<TDatum, TX extends ChartValue, TY extends ChartValue> = Omit<
  ChartProps<TDatum, TX, TY>,
  'renderer'
>

/**
 * `Chart` de TanStack con animación de resorte al aparecer y al cambiar datos.
 * Respeta "reducir movimiento" del sistema.
 */
export default function AnimatedChart<TDatum, TX extends ChartValue, TY extends ChartValue>(
  props: AnimatedChartProps<TDatum, TX, TY>,
) {
  const renderer = useMemo(
    () =>
      motion<TDatum, TX, TY>({
        initial: 'always',
        transition: { type: 'spring', stiffness: 170, damping: 20, mass: 1 },
      }),
    [],
  )
  return <Chart {...props} renderer={renderer} />
}
