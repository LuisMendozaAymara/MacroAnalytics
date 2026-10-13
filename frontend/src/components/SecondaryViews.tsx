'use client'

import { useEffect, useMemo, useState } from 'react'
import type { QueryResponse, ChartConfig } from '@/types'
import DynamicChart from './DynamicChart'
import { sectionIndexWithDiverseChart } from '@/lib/chartPickers'

const CHART_LABELS: Record<string, string> = {
  line: 'Línea',
  area: 'Área',
  bar_signed: 'Variación',
  bar_grouped: 'Barras',
  bar_level: 'Barras',
  scatter: 'Dispersión',
  kpi: 'Punto',
  pie: 'Composición',
  step: 'Escalonada',
  histogram: 'Histograma',
  heatmap: 'Estacional',
  waterfall: 'Waterfall',
  hbar: 'Barras horiz.',
}

const SECTION_ACCENTS = ['#3d8fd4', '#2dd4bf', '#f0a93a', '#a78bfa', '#4ade80', '#38bdf8']

function rotatedPalette(startIndex: number): string[] {
  return SECTION_ACCENTS.map((_, i) => SECTION_ACCENTS[(startIndex + i) % SECTION_ACCENTS.length])
}

interface Section {
  title: string
  order: number
  charts: ChartConfig[]
}

function groupSections(charts: ChartConfig[]): Section[] {
  const map = new Map<string, Section>()
  for (const chart of charts) {
    const title = chart.metadata.section_title || 'Análisis'
    const order = chart.metadata.section_order ?? 99
    const key = `${order}-${title}`
    const existing = map.get(key)
    if (existing) existing.charts.push(chart)
    else map.set(key, { title, order, charts: [chart] })
  }
  return Array.from(map.values()).sort((a, b) => a.order - b.order)
}

function ChartCard({
  config,
  wide,
  accent,
  colors,
}: {
  config: ChartConfig
  wide: boolean
  accent: string
  colors: string[]
}) {
  return (
    <article
      className={`rounded-card border border-bcrp-dark-border bg-bcrp-dark-surface/80 overflow-hidden flex flex-col ${
        wide ? 'xl:col-span-2' : ''
      }`}
      style={{ borderTop: `2px solid ${accent}` }}
    >
      <header className="px-3 py-2 border-b border-bcrp-dark-border/70 flex items-center justify-between gap-2">
        <h4 className="text-xs font-medium text-bcrp-dark-text truncate leading-tight">
          {config.title}
        </h4>
        <span
          className="text-[9px] uppercase tracking-wide shrink-0 border px-1.5 py-0.5 rounded"
          style={{ color: accent, borderColor: `${accent}55`, backgroundColor: `${accent}14` }}
        >
          {CHART_LABELS[config.chart_type] ?? config.chart_type}
        </span>
      </header>

      <div className="px-2 pt-2 flex-1">
        <DynamicChart config={config} size="secondary" colors={colors} />
      </div>
    </article>
  )
}

export default function SecondaryViews({ response }: { response: QueryResponse }) {
  const sections = useMemo(() => groupSections(response.charts ?? []), [response.charts])
  const defaultTab = useMemo(() => sectionIndexWithDiverseChart(sections), [sections])
  const [active, setActive] = useState(defaultTab)

  useEffect(() => {
    setActive(defaultTab)
  }, [defaultTab, response.query_text])

  // Antes del retorno temprano: el orden de hooks debe ser estable.
  const activeIdx = Math.max(0, Math.min(active, sections.length - 1))
  const palette = useMemo(() => rotatedPalette(activeIdx), [activeIdx])

  if (sections.length === 0) return null

  const current = sections[activeIdx]
  const single = current.charts.length === 1
  const accent = SECTION_ACCENTS[activeIdx % SECTION_ACCENTS.length]

  return (
    <div>
      <div className="flex items-center gap-2 mb-3 flex-wrap">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.14em] text-bcrp-dark-muted px-1 mr-auto">
          Vistas complementarias
        </h3>
        <div className="flex items-center gap-1 flex-wrap">
          {sections.map((section, i) => {
            const isActive = i === activeIdx
            const tabAccent = SECTION_ACCENTS[i % SECTION_ACCENTS.length]
            return (
              <button
                key={`${section.order}-${section.title}`}
                type="button"
                onClick={() => setActive(i)}
                className="px-3 py-1.5 text-[11px] rounded-card border transition-colors flex items-center gap-1.5"
                style={
                  isActive
                    ? { backgroundColor: tabAccent, borderColor: tabAccent, color: '#0a0f1a', fontWeight: 600 }
                    : { borderColor: '#2a3f5f', color: '#8fa3be' }
                }
              >
                <span
                  className="h-1.5 w-1.5 rounded-full"
                  style={{ backgroundColor: isActive ? '#0a0f1a' : tabAccent }}
                />
                {section.title}
                <span className="text-[9px]" style={{ opacity: 0.7 }}>
                  {section.charts.length}
                </span>
              </button>
            )
          })}
        </div>
      </div>

      <div className={`grid gap-3 ${single ? 'grid-cols-1' : 'grid-cols-1 xl:grid-cols-2'}`}>
        {current.charts.map((chart, index) => (
          <ChartCard
            key={`${chart.metadata.series_code}-${chart.chart_type}-${index}`}
            config={chart}
            wide={single}
            accent={accent}
            colors={palette}
          />
        ))}
      </div>
    </div>
  )
}
