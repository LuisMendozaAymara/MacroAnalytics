'use client'

import { Fragment, useMemo } from 'react'
import { lookupTerm, useGlossary, type GlossaryIndex, type GlossaryTerm } from '@/lib/glossary'

interface Props {
  text: string
  simplify?: boolean
  className?: string
  accent?: string
}

function escapeRegex(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function allKeys(index: GlossaryIndex): string[] {
  const keys = new Set<string>()
  for (const t of index.terms) {
    keys.add(t.term)
    for (const a of t.aliases ?? []) keys.add(a)
  }
  return Array.from(keys).sort((a, b) => b.length - a.length)
}

function TermChip({
  label,
  term,
  simplify,
  accent,
}: {
  label: string
  term: GlossaryTerm
  simplify: boolean
  accent: string
}) {
  return (
    <span className="relative inline-block group align-baseline">
      <span
        tabIndex={0}
        className="border-b border-dashed cursor-help outline-none focus:bg-bcrp-dark-elevated/60 rounded-sm"
        style={{ borderColor: accent, color: '#e8edf4' }}
      >
        {label}
      </span>
      <span
        role="tooltip"
        className="pointer-events-none absolute left-1/2 bottom-full z-50 mb-1.5 w-60 -translate-x-1/2 rounded-card border border-bcrp-dark-border bg-bcrp-dark-elevated px-3 py-2 text-[11px] leading-snug text-bcrp-dark-muted opacity-0 shadow-card transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100"
      >
        <span className="block font-semibold mb-0.5" style={{ color: accent }}>
          {term.term}
        </span>
        {simplify ? term.simple : term.short}
      </span>
    </span>
  )
}

export default function GlossaryText({ text, simplify = false, className = '', accent = '#f0a93a' }: Props) {
  const glossary = useGlossary()
  const nodes = useMemo(() => {
    if (!text) return null
    const keys = allKeys(glossary)
    // Mientras el glosario carga (o si el backend no responde) el texto va sin marcas.
    if (keys.length === 0) return [<Fragment key={0}>{text}</Fragment>]
    const pattern = new RegExp(
      `(?<![\\p{L}])(${keys.map(escapeRegex).join('|')})(?![\\p{L}])`,
      'giu',
    )

    const out: React.ReactNode[] = []
    const seen = new Set<string>()
    let last = 0
    let key = 0

    for (const match of Array.from(text.matchAll(pattern))) {
      const start = match.index ?? 0
      const matched = match[0]
      const term = lookupTerm(matched, glossary)

      if (start > last) out.push(<Fragment key={key++}>{text.slice(last, start)}</Fragment>)

      if (term && !seen.has(term.term)) {
        seen.add(term.term)
        out.push(
          <TermChip key={key++} label={matched} term={term} simplify={simplify} accent={accent} />,
        )
      } else {
        out.push(<Fragment key={key++}>{matched}</Fragment>)
      }
      last = start + matched.length
    }

    if (last < text.length) out.push(<Fragment key={key++}>{text.slice(last)}</Fragment>)
    return out
  }, [text, simplify, accent, glossary])

  return <p className={className}>{nodes}</p>
}
