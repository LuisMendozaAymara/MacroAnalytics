'use client'

import type { SavedQuery } from '@/lib/library'

interface Props {
  watchlist: SavedQuery[]
  history: SavedQuery[]
  currentSaved: SavedQuery | null
  isCurrentWatched: boolean
  onRun: (item: SavedQuery) => void
  onToggleWatch: () => void
  onRemoveWatch: (id: string) => void
  onRemoveHistory: (id: string) => void
  onClearHistory: () => void
}

function ItemRow({
  item,
  accent,
  onRun,
  onRemove,
  removeLabel,
}: {
  item: SavedQuery
  accent: string
  onRun: (item: SavedQuery) => void
  onRemove: (id: string) => void
  removeLabel: string
}) {
  return (
    <li className="group flex items-center gap-1.5 py-1.5 border-b border-bcrp-dark-border/50 last:border-0">
      <span className="h-1.5 w-1.5 rounded-full shrink-0" style={{ backgroundColor: accent }} />
      <button
        type="button"
        onClick={() => onRun(item)}
        className="flex-1 min-w-0 text-left text-xs text-bcrp-dark-muted hover:text-bcrp-dark-text transition-colors truncate"
        title={item.label}
      >
        {item.label}
      </button>
      <button
        type="button"
        onClick={() => onRemove(item.id)}
        aria-label={removeLabel}
        className="text-bcrp-dark-subtle hover:text-bcrp-red opacity-0 group-hover:opacity-100 transition-opacity shrink-0 text-sm leading-none px-1"
      >
        ×
      </button>
    </li>
  )
}

export default function LibraryPanel({
  watchlist,
  history,
  currentSaved,
  isCurrentWatched,
  onRun,
  onToggleWatch,
  onRemoveWatch,
  onRemoveHistory,
  onClearHistory,
}: Props) {
  return (
    <div className="space-y-4">
      {/* Favoritos */}
      <div className="card p-4">
        <div className="flex items-center justify-between mb-2.5">
          <p className="card-section-title flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-bcrp-teal" />
            Favoritos
          </p>
          {currentSaved && (
            <button
              type="button"
              onClick={onToggleWatch}
              className={`text-[11px] px-2 py-1 rounded-card border transition-colors flex items-center gap-1 ${
                isCurrentWatched
                  ? 'border-bcrp-teal text-bcrp-teal bg-bcrp-teal/10'
                  : 'border-bcrp-dark-border text-bcrp-dark-muted hover:text-bcrp-teal hover:border-bcrp-teal'
              }`}
              title={isCurrentWatched ? 'Quitar de favoritos' : 'Guardar en favoritos'}
            >
              <span className="leading-none">{isCurrentWatched ? '★' : '☆'}</span>
              {isCurrentWatched ? 'Guardado' : 'Guardar'}
            </button>
          )}
        </div>

        {watchlist.length === 0 ? (
          <p className="text-[11px] text-bcrp-dark-subtle leading-relaxed">
            Guarda indicadores o consultas con la estrella para acceder rápido a ellos.
          </p>
        ) : (
          <ul>
            {watchlist.map(item => (
              <ItemRow
                key={item.id}
                item={item}
                accent="#2dd4bf"
                onRun={onRun}
                onRemove={onRemoveWatch}
                removeLabel="Quitar de favoritos"
              />
            ))}
          </ul>
        )}
      </div>

      {/* Historial */}
      <div className="card p-4">
        <div className="flex items-center justify-between mb-2.5">
          <p className="card-section-title flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-bcrp-cyan" />
            Historial
          </p>
          {history.length > 0 && (
            <button
              type="button"
              onClick={onClearHistory}
              className="text-[10px] text-bcrp-dark-subtle hover:text-bcrp-red transition-colors"
            >
              Limpiar
            </button>
          )}
        </div>

        {history.length === 0 ? (
          <p className="text-[11px] text-bcrp-dark-subtle leading-relaxed">
            Tus consultas recientes aparecerán aquí.
          </p>
        ) : (
          <ul>
            {history.map(item => (
              <ItemRow
                key={item.id}
                item={item}
                accent="#38bdf8"
                onRun={onRun}
                onRemove={onRemoveHistory}
                removeLabel="Quitar del historial"
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
