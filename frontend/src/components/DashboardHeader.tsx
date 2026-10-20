'use client'

import { useMemo } from 'react'
import type { QueryResponse } from '@/types'
import {
  computeKpis,
  computeSeriesStats,
  type KpiItem,
  type MainSeries,
} from '@/lib/seriesAnalytics'
import type { KpiCaption, LevelLayout } from '@/lib/learningProfile'
import { formatFrequency } from '@/lib/userText'
import { timeExtent, toTimeRows } from '@/lib/chartTheme'
import { useLinkedViews } from './charts/LinkedViewsContext'
import { formatWindow } from './charts/linkedTime'

interface Props {
  response: QueryResponse
  main: MainSeries
  layout: LevelLayout
}

/** Columnas de la faja según cuántos KPIs muestra el perfil (clases literales para Tailwind). */
function kpiGridClass(count: number): string {
  if (count <= 3) return 'grid-cols-1 sm:grid-cols-3'
  if (count === 4) return 'grid-cols-2 lg:grid-cols-4'
  return 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-6'
}

/** Texto bajo el valor: frase simple, «¿qué mide?» o pista técnica. */
function KpiCaptionText({ kpi, caption }: { kpi: KpiItem; caption: KpiCaption }) {
  if (caption === 'plain') {
    const text = kpi.plain ?? kpi.hint
    return text ? <p className="text-[11px] text-bcrp-dark-muted leading-snug mt-1">{text}</p> : null
  }
  if (caption === 'whatItMeasures') {
    return (
      <>
        {kpi.hint && <p className="text-[9px] text-bcrp-dark-subtle truncate mt-0.5">{kpi.hint}</p>}
        {kpi.measures && (
          <p className="text-[10px] text-bcrp-dark-muted leading-snug mt-1">
            <span className="font-semibold text-bcrp-dark-text">¿Qué mide? </span>
            {kpi.measures}
          </p>
        )}
      </>
    )
  }
  return kpi.hint ? <p className="text-[9px] text-bcrp-dark-subtle truncate mt-0.5">{kpi.hint}</p> : null
}

interface KpiStyle {
  bar: string
  label: string
  neutralValue: string
  dot: string
}

/** Estilo por posición de KPI para dar variedad cromática. */
const KPI_STYLES: KpiStyle[] = [
  { bar: 'bg-bcrp-blue', label: 'text-bcrp-blue', neutralValue: 'text-bcrp-dark-text', dot: 'bg-bcrp-blue' },
  { bar: 'bg-bcrp-cyan', label: 'text-bcrp-cyan', neutralValue: 'text-bcrp-dark-text', dot: 'bg-bcrp-cyan' },
  { bar: 'bg-bcrp-violet', label: 'text-bcrp-violet', neutralValue: 'text-bcrp-dark-text', dot: 'bg-bcrp-violet' },
  { bar: 'bg-bcrp-amber', label: 'text-bcrp-amber', neutralValue: 'text-bcrp-dark-text', dot: 'bg-bcrp-amber' },
  { bar: 'bg-bcrp-teal', label: 'text-bcrp-teal', neutralValue: 'text-bcrp-dark-text', dot: 'bg-bcrp-teal' },
  { bar: 'bg-bcrp-dark-subtle', label: 'text-bcrp-dark-muted', neutralValue: 'text-bcrp-dark-text', dot: 'bg-bcrp-dark-subtle' },
]

function ContextItem({ label, value, highlight = false }: { label: string; value: string; highlight?: boolean }) {
  return (
    <span className="inline-flex items-baseline gap-1.5 whitespace-nowrap">
      <span className="text-[10px] uppercase tracking-wider text-bcrp-dark-subtle">{label}</span>
      <span className={`text-xs font-medium tabular-nums ${highlight ? 'text-bcrp-cyan' : 'text-bcrp-dark-text'}`}>{value}</span>
    </span>
  )
}

export default function DashboardHeader({ response, main, layout }: Props) {
  const { metadata } = response
  const kpis = useMemo(() => computeKpis(main, layout.kpiKeys), [main, layout.kpiKeys])
  const stats = useMemo(
    () => (layout.showStatsRow ? computeSeriesStats(main) : []),
    [main, layout.showStatsRow],
  )
  const categoryLabel = metadata.category_label ?? metadata.category ?? '—'
  // Periodo: el seleccionado en los gráficos (vistas vinculadas) o el rango de la serie.
  const timeWindow = useLinkedViews()?.timeWindow ?? null
  const fullRange = useMemo(() => {
    const rows = toTimeRows(main.dates, main.values)
    if (rows.length === 0) return '—'
    const [start, end] = timeExtent(rows)
    return formatWindow({ start, end })
  }, [main.dates, main.values])

  return (
    <div className="space-y-3">
      {/* Barra de contexto */}
      <div className="rounded-card border border-bcrp-dark-border bg-bcrp-dark-elevated/50 px-3 py-2.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 border-l-4 border-l-bcrp-teal">
        <span
          className="text-sm font-semibold text-bcrp-dark-text truncate max-w-full sm:max-w-[min(100%,48ch)]"
        >
          {main.name}
        </span>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 sm:ml-auto">
          <ContextItem label="Categoría" value={categoryLabel} />
          <ContextItem label="Frecuencia" value={formatFrequency(main.frequency)} />
          <ContextItem
            label={timeWindow ? 'Periodo seleccionado' : 'Periodo'}
            value={timeWindow ? formatWindow(timeWindow) : fullRange}
            highlight={timeWindow !== null}
          />
          <ContextItem label="Unidad" value={main.unit || '—'} />
          <ContextItem label="Fuente" value={metadata.source || 'Banco Central de Reserva del Perú'} />
        </div>
      </div>

      {/* Faja de KPIs */}
      <div className={`grid gap-2 ${kpiGridClass(kpis.length)}`}>
        {kpis.map((kpi, i) => {
          const style = KPI_STYLES[i % KPI_STYLES.length]
          const valueColor =
            kpi.tone === 'up'
              ? 'text-bcrp-green'
              : kpi.tone === 'down'
              ? 'text-bcrp-red'
              : style.neutralValue
          return (
            <div
              key={kpi.key}
              className="relative rounded-card border border-bcrp-dark-border bg-bcrp-dark-surface/80 pl-3.5 pr-3 py-2.5 flex flex-col justify-between min-h-[74px] overflow-hidden hover:border-bcrp-dark-subtle transition-colors"
            >
              <span className={`absolute left-0 top-0 h-full w-1 ${style.bar}`} />
              <div className="flex items-center gap-1.5">
                <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
                <p className={`text-[9px] uppercase tracking-wider leading-tight ${style.label}`}>
                  {kpi.label}
                </p>
              </div>
              <p className={`text-lg font-semibold tabular-nums leading-tight mt-1 ${valueColor}`}>
                {kpi.value}
              </p>
              <KpiCaptionText kpi={kpi} caption={layout.kpiCaption} />
            </div>
          )
        })}
      </div>

      {/* Estadísticas del rango (perfil profesional) */}
      {stats.length > 0 && (
        <dl className="rounded-card border border-bcrp-dark-border bg-bcrp-dark-elevated/30 px-3 py-2 grid grid-cols-2 lg:grid-cols-4 gap-x-4 gap-y-1.5">
          {stats.map(stat => (
            <div key={stat.label} className="flex items-baseline gap-2 min-w-0">
              <dt className="text-[9px] uppercase tracking-wider text-bcrp-dark-subtle shrink-0">{stat.label}</dt>
              <dd className="text-xs font-semibold tabular-nums text-bcrp-dark-text truncate">
                {stat.value}
                {stat.hint && (
                  <span className="ml-1.5 text-[9px] font-normal text-bcrp-dark-subtle">{stat.hint}</span>
                )}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  )
}
