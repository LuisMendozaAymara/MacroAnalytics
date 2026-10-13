import type { ChartConfig } from '@/types'

/** Último valor de la serie 0 con su variación frente al anterior. */
export function KpiCard({ config, mini = false }: { config: ChartConfig; mini?: boolean }) {
  const s = config.series[0]
  const valid = s.values.filter((v): v is number => v !== null && Number.isFinite(v))
  const last = valid.at(-1)
  const prev = valid.at(-2)
  // Un valor previo de 0 es válido para la variación absoluta, no para la porcentual.
  const change = last !== undefined && prev !== undefined ? last - prev : null
  const pct = change !== null && prev ? (change / Math.abs(prev)) * 100 : null

  return (
    <div
      className={`flex flex-col items-center justify-center gap-2 ${
        mini ? 'min-h-[168px] py-4' : 'min-h-[320px] gap-5 py-12'
      }`}
    >
      <p className="text-[10px] font-medium uppercase tracking-wide text-bcrp-dark-muted truncate max-w-full px-2">
        {s.name}
      </p>
      <p
        className={`font-display font-semibold text-bcrp-dark-text tabular-nums ${
          mini ? 'text-2xl' : 'text-5xl sm:text-6xl'
        }`}
      >
        {last !== undefined ? last.toFixed(2) : '—'}
        <span className={`font-sans font-normal text-bcrp-dark-subtle ml-1 ${mini ? 'text-xs' : 'text-xl'}`}>
          {config.unit}
        </span>
      </p>
      {change !== null && (
        <p
          className={`font-medium tabular-nums ${mini ? 'text-xs' : 'text-base'} ${
            change >= 0 ? 'text-emerald-400' : 'text-red-400'
          }`}
        >
          {change >= 0 ? '+' : '−'}
          {Math.abs(change).toFixed(mini ? 2 : 4)}
          {pct !== null && (
            <span className="text-bcrp-dark-subtle font-normal">
              {' '}
              ({pct > 0 ? '+' : ''}
              {pct.toFixed(1)}%)
            </span>
          )}
        </p>
      )}
      <p className="text-[10px] text-bcrp-dark-subtle">{s.dates.at(-1)}</p>
    </div>
  )
}
