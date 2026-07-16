import type { QueryRequest } from '@/types'

export interface SavedQuery {
  id: string
  kind: 'nl' | 'structured'
  label: string
  category?: string
  queryText?: string
  request?: QueryRequest
  ts: number
}

const HISTORY_CAP = 25
const WATCHLIST_CAP = 40

function historyKey(username: string): string {
  return `macroanalytics:history:${username}`
}

function watchlistKey(username: string): string {
  return `macroanalytics:watchlist:${username}`
}

function load(key: string): SavedQuery[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(key)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? (parsed as SavedQuery[]) : []
  } catch {
    return []
  }
}

function save(key: string, list: SavedQuery[]): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(key, JSON.stringify(list))
  } catch {
    /* ignora cuota / modo privado */
  }
}

export function buildSavedId(saved: Omit<SavedQuery, 'id' | 'ts'>): string {
  if (saved.kind === 'nl') {
    return `nl:${(saved.queryText ?? saved.label).trim().toLowerCase()}`
  }
  const r = saved.request
  return `st:${r?.series_code ?? ''}:${r?.date_from ?? ''}:${r?.date_to ?? ''}:${r?.analysis_type ?? ''}:${r?.compare_series_code ?? ''}`
}

export function getHistory(username: string): SavedQuery[] {
  return load(historyKey(username))
}

export function getWatchlist(username: string): SavedQuery[] {
  return load(watchlistKey(username))
}

export function pushHistory(username: string, item: SavedQuery): SavedQuery[] {
  const current = load(historyKey(username)).filter(x => x.id !== item.id)
  const next = [item, ...current].slice(0, HISTORY_CAP)
  save(historyKey(username), next)
  return next
}

export function removeHistory(username: string, id: string): SavedQuery[] {
  const next = load(historyKey(username)).filter(x => x.id !== id)
  save(historyKey(username), next)
  return next
}

export function clearHistory(username: string): SavedQuery[] {
  save(historyKey(username), [])
  return []
}

export function isWatched(username: string, id: string): boolean {
  return load(watchlistKey(username)).some(x => x.id === id)
}

export function toggleWatchlist(
  username: string,
  item: SavedQuery,
): { list: SavedQuery[]; watched: boolean } {
  const current = load(watchlistKey(username))
  const exists = current.some(x => x.id === item.id)
  const list = exists
    ? current.filter(x => x.id !== item.id)
    : [item, ...current].slice(0, WATCHLIST_CAP)
  save(watchlistKey(username), list)
  return { list, watched: !exists }
}

export function removeWatchlist(username: string, id: string): SavedQuery[] {
  const next = load(watchlistKey(username)).filter(x => x.id !== id)
  save(watchlistKey(username), next)
  return next
}
