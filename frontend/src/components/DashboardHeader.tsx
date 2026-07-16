'use client'

import type { QueryResponse } from '@/types'
import { computeKpis, type MainSeries } from '@/lib/seriesAnalytics'
import { formatFrequency } from '@/lib/userText'

interface Props {
  response: QueryResponse
  main: MainSeries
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

function ContextItem({ label, value }: { label: string; value: string }) {
  return (
    <span className="inline-flex items-baseline gap-1.5 whitespace-nowrap">
      <span className="text-[10px] uppercase tracking-wider text-bcrp-dark-subtle">{label}</span>
      <span className="text-xs text-bcrp-dark-text font-medium">{value}</span>
    </span>
  )
}

export default function DashboardHeader({ response, main }: Props) {
  const { metadata } = response
  const kpis = computeKpis(main)
  const categoryLabel = metadata.category_label ?? metadata.category ?? '—'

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
          <ContextItem label="Unidad" value={main.unit || '—'} />
          <ContextItem label="Fuente" value="Banco Central de Reserva del Perú" />
        </div>
      </div>

      {/* Faja de KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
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
              key={kpi.label}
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
              {kpi.hint && (
                <p className="text-[9px] text-bcrp-dark-subtle truncate mt-0.5">{kpi.hint}</p>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
