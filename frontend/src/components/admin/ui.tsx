'use client'

import { useMemo, type ReactNode } from 'react'
import { ParentSize } from '@visx/responsive'
import { Wordcloud } from '@visx/wordcloud'
import { Text } from '@visx/text'
import { scaleSqrt } from 'd3-scale'
import { seriesColor } from '@/lib/chartTheme'
import { ADMIN_PALETTE } from './theme'

/** Tarjeta de indicador: etiqueta, valor destacado y nota opcional. */
export function KpiTile({
  label,
  value,
  sub,
  accent = ADMIN_PALETTE.text,
}: {
  label: string
  value: string | number
  sub?: string
  accent?: string
}) {
  return (
    <div
      className="rounded-xl border px-4 py-3 min-h-[92px] flex flex-col justify-between"
      style={{ background: ADMIN_PALETTE.panel, borderColor: ADMIN_PALETTE.border }}
    >
      <p className="text-[10px] uppercase tracking-[0.14em] font-semibold" style={{ color: ADMIN_PALETTE.muted }}>
        {label}
      </p>
      <p className="text-2xl font-semibold tabular-nums leading-none mt-2" style={{ color: accent }}>
        {value}
      </p>
      {sub && (
        <p className="text-[10px] mt-1 truncate" style={{ color: ADMIN_PALETTE.muted }}>
          {sub}
        </p>
      )}
    </div>
  )
}

/** Panel con título y subtítulo que envuelve un gráfico; `tall` para gráficos altos. */
export function ChartCard({
  title,
  subtitle,
  children,
  tall,
}: {
  title: string
  subtitle: string
  children: ReactNode
  tall?: boolean
}) {
  return (
    <section
      className={`rounded-xl border flex flex-col overflow-hidden ${tall ? 'min-h-[440px]' : 'min-h-[300px]'}`}
      style={{ background: ADMIN_PALETTE.panel, borderColor: ADMIN_PALETTE.border }}
    >
      <header className="px-4 pt-4 pb-3 border-b shrink-0" style={{ borderColor: `${ADMIN_PALETTE.border}88` }}>
        <h3 className="text-sm font-semibold" style={{ color: ADMIN_PALETTE.text }}>
          {title}
        </h3>
        <p className="text-[11px] mt-0.5 leading-snug" style={{ color: ADMIN_PALETTE.muted }}>
          {subtitle}
        </p>
      </header>
      <div className="flex-1 p-4 min-h-0">{children}</div>
    </section>
  )
}

/** Mensaje centrado para gráficos sin datos. */
export function EmptyChart({ message, minHeight = 260 }: { message: string; minHeight?: number }) {
  return (
    <div
      className="h-full flex items-center justify-center text-sm"
      style={{ minHeight, color: ADMIN_PALETTE.muted }}
    >
      {message}
    </div>
  )
}

/**
 * Nube de palabras: tamaño de fuente proporcional a la raíz de la frecuencia
 * (así los términos dominantes no aplastan al resto) y colores de la paleta de series.
 */
export function WordCloud({
  terms,
  maxWords,
  fontRange,
  height,
  padding = 3,
  emptyMessage,
}: {
  terms: readonly { term: string; count: number }[]
  maxWords: number
  /** Tamaño de fuente [mínimo, máximo] en píxeles. */
  fontRange: readonly [number, number]
  height: number
  padding?: number
  emptyMessage: string
}) {
  const words = useMemo(() => terms.slice(0, maxWords).map(t => ({ text: t.term, value: t.count })), [terms, maxWords])

  const fontScale = useMemo(() => {
    const values = words.map(w => w.value)
    return scaleSqrt()
      .domain([Math.min(...values), Math.max(...values)])
      .range([fontRange[0], fontRange[1]])
  }, [words, fontRange])

  if (words.length === 0) return <EmptyChart message={emptyMessage} minHeight={height} />

  return (
    <div className="w-full" style={{ height }}>
      <ParentSize debounceTime={10}>
        {({ width, height: h }) =>
          width > 0 && h > 0 ? (
            <svg width={width} height={h}>
              <Wordcloud
                words={words}
                width={width}
                height={h}
                fontSize={d => fontScale(d.value)}
                font="Segoe UI, system-ui, sans-serif"
                padding={padding}
                spiral="archimedean"
                rotate={0}
              >
                {cloudWords =>
                  cloudWords.map((w, i) => (
                    <Text
                      key={`${w.text}-${i}`}
                      fill={seriesColor(i)}
                      textAnchor="middle"
                      transform={`translate(${w.x ?? 0}, ${w.y ?? 0})`}
                      fontSize={w.size}
                      fontFamily={w.font}
                      style={{ cursor: 'default' }}
                    >
                      {w.text}
                    </Text>
                  ))
                }
              </Wordcloud>
            </svg>
          ) : null
        }
      </ParentSize>
    </div>
  )
}
