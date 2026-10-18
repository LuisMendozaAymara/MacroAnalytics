import { useEffect, useState } from 'react'

/*
 * Glosario de términos económicos. La fuente es el backend (GET /glossary, misma base
 * que el glosario del RAG en backend/app/analysis/rag_corpus.py); antes este archivo
 * mantenía una copia a mano. Se descarga una vez por sesión y se comparte.
 */

export interface GlossaryTerm {
  term: string
  /** Variantes/sinónimos que también deben detectarse en el texto */
  aliases?: string[]
  short: string
  simple: string
  category?: string | null
}

const BASE = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

const NORMALIZE = (s: string) =>
  s
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')

export interface GlossaryIndex {
  terms: GlossaryTerm[]
  /** Clave normalizada (término o alias) → término, de la más larga a la más corta. */
  entries: { key: string; term: GlossaryTerm }[]
}

const EMPTY: GlossaryIndex = { terms: [], entries: [] }

function buildIndex(terms: GlossaryTerm[]): GlossaryIndex {
  const entries: { key: string; term: GlossaryTerm }[] = []
  for (const t of terms) {
    entries.push({ key: NORMALIZE(t.term), term: t })
    for (const alias of t.aliases ?? []) entries.push({ key: NORMALIZE(alias), term: t })
  }
  entries.sort((a, b) => b.key.length - a.key.length)
  return { terms, entries }
}

let cached: GlossaryIndex | null = null
let pending: Promise<GlossaryIndex> | null = null

/** Descarga el glosario una sola vez; ante error devuelve un glosario vacío. */
export function loadGlossary(): Promise<GlossaryIndex> {
  if (cached) return Promise.resolve(cached)
  if (!pending) {
    pending = fetch(`${BASE}/glossary`)
      .then(res => (res.ok ? res.json() : []))
      .then((terms: GlossaryTerm[]) => {
        cached = buildIndex(Array.isArray(terms) ? terms : [])
        return cached
      })
      .catch(() => {
        pending = null
        return EMPTY
      })
  }
  return pending
}

/** Glosario para componentes: vacío mientras carga (los textos se muestran sin marcas). */
export function useGlossary(): GlossaryIndex {
  const [index, setIndex] = useState<GlossaryIndex>(cached ?? EMPTY)
  useEffect(() => {
    let alive = true
    loadGlossary().then(ix => {
      if (alive) setIndex(ix)
    })
    return () => {
      alive = false
    }
  }, [])
  return index
}

export function lookupTerm(word: string, index: GlossaryIndex): GlossaryTerm | null {
  const norm = NORMALIZE(word)
  return index.entries.find(e => e.key === norm)?.term ?? null
}

/** Devuelve los términos del glosario mencionados en un texto. */
export function findTermsInText(text: string, index: GlossaryIndex): GlossaryTerm[] {
  const norm = NORMALIZE(text)
  const found = new Map<string, GlossaryTerm>()
  for (const { key, term } of index.entries) {
    const pattern = new RegExp(`\\b${key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`)
    if (pattern.test(norm) && !found.has(term.term)) {
      found.set(term.term, term)
    }
  }
  return Array.from(found.values())
}
