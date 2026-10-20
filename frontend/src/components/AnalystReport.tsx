'use client'

import { useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { QueryResponse, ReportSourceItem, WebSourceItem } from '@/types'
import { useLearningProfile } from '@/context/LearningProfileContext'
import { findTermsInText, useGlossary } from '@/lib/glossary'
import { displayNameFor } from '@/lib/friendlyLabels'
import type { LearningLevel } from '@/lib/learningProfile'
import { sanitizeUserText } from '@/lib/userText'
import { periodsPerYear, type MainSeries } from '@/lib/seriesAnalytics'
import GlossaryText from './GlossaryText'

interface Props {
  response: QueryResponse
  main: MainSeries | null
}

/** Líneas visibles del informe colapsado. */
const REPORT_PREVIEW_LINES = 6

/** Clases literales por tono (Tailwind necesita los nombres completos en el código). */
const DISCLOSURE_TONES = {
  violet: { dot: 'bg-bcrp-violet', text: 'text-bcrp-violet' },
  amber: { dot: 'bg-bcrp-amber', text: 'text-bcrp-amber' },
  blue: { dot: 'bg-bcrp-blue', text: 'text-bcrp-blue' },
} as const

/** Etiqueta legible del tipo de documento citado en el informe. */
const REPORT_SOURCE_KIND: Record<string, string> = {
  glossary: 'Glosario',
  methodology: 'Nota metodológica',
  series: 'Serie BCRP',
  reporte_inflacion: 'Reporte de Inflación',
  programa_monetario: 'Programa Monetario',
  glosario: 'Glosario BCRP',
  inei_tecnico: 'Informe técnico INEI',
  otro: 'Documento oficial',
}

/** «2026-10-15» → «15/10/2026» (vacío si no hay fecha). */
function formatSourceDate(date?: string | null): string {
  const m = date?.match(/^(\d{4})-(\d{2})-(\d{2})/)
  return m ? `${m[3]}/${m[2]}/${m[1]}` : ''
}

/** Solo enlaces http(s) a dominios oficiales del Estado peruano. */
function safeSourceUrl(url?: string | null): string | null {
  if (!url) return null
  try {
    const u = new URL(url)
    return u.protocol === 'https:' && /(^|\.)gob\.pe$/.test(u.hostname) ? u.toString() : null
  } catch {
    return null
  }
}

/** Fuentes [n] del informe, ordenadas por número (vacío si la API no las envía). */
function reportSourcesOf(response: QueryResponse): ReportSourceItem[] {
  return [...(response.metadata.report_sources ?? [])].sort((a, b) => a.n - b.n)
}

/** Panel plegable con cabecera en mayúsculas y punto de color. */
function Disclosure({
  title,
  tone,
  open,
  onToggle,
  children,
}: {
  title: string
  tone: keyof typeof DISCLOSURE_TONES
  open: boolean
  onToggle: () => void
  children: ReactNode
}) {
  return (
    <div className="rounded-card border border-bcrp-dark-border/70 bg-bcrp-dark-elevated/30">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="w-full flex items-center justify-between px-3 py-2 text-left hover:bg-bcrp-dark-elevated/40 transition-colors"
      >
        <span
          className={`text-[11px] font-semibold uppercase tracking-wider flex items-center gap-1.5 ${DISCLOSURE_TONES[tone].text}`}
        >
          <span className={`h-1.5 w-1.5 rounded-full ${DISCLOSURE_TONES[tone].dot}`} />
          {title}
        </span>
        <span className="text-bcrp-dark-subtle text-xs">{open ? '▾' : '▸'}</span>
      </button>
      {open && children}
    </div>
  )
}

/**
 * true si el párrafo dentro de `ref` ocupa más de REPORT_PREVIEW_LINES líneas.
 * Mide alto real (no caracteres), así el botón solo aparece si de verdad recorta.
 */
function useOverflowsLines(text: string) {
  const ref = useRef<HTMLDivElement>(null)
  const [overflows, setOverflows] = useState(false)

  useLayoutEffect(() => {
    const box = ref.current
    if (!box) return
    const measure = () => {
      const p = box.firstElementChild
      if (!(p instanceof HTMLElement)) return
      const lineHeight = parseFloat(getComputedStyle(p).lineHeight) || 20
      setOverflows(p.scrollHeight > lineHeight * REPORT_PREVIEW_LINES + 2)
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(box)
    return () => observer.disconnect()
  }, [text])

  return { ref, overflows }
}

function buildChallenge(level: LearningLevel, name: string): { title: string; body: string } {
  if (level === 'ciudadano') {
    return {
      title: 'Reto para empezar',
      body: `Mira el gráfico principal de «${name}»: ¿la línea sube o baja en el último tramo? Piensa cómo eso podría afectar el día a día de una familia.`,
    }
  }
  if (level === 'estudiante') {
    return {
      title: 'Reto de análisis',
      body: `Activa la vista «Var. interanual» en el gráfico principal e identifica el mes con mayor cambio de «${name}». ¿Con qué hecho económico podrías relacionarlo?`,
    }
  }
  return {
    title: 'Reto avanzado',
    body: `Compara la tendencia con la media móvil de 12 periodos y el índice base 100 de «${name}». ¿Detectas quiebres estructurales o cambios de régimen en el periodo?`,
  }
}

function plainLead(main: MainSeries | null, displayName: string): string | null {
  if (!main) return null
  const vals = main.values.filter((v): v is number => v !== null)
  if (vals.length < 2) return null
  const last = vals[vals.length - 1]
  const ppy = periodsPerYear(main.frequency)
  const idxAgo = main.values.length - 1 - ppy
  const yoyPrev = idxAgo >= 0 ? main.values[idxAgo] : null
  const unit = main.unit && main.unit !== '%' ? ` ${main.unit}` : main.unit === '%' ? '%' : ''

  let trend = 'se mantuvo estable'
  if (yoyPrev != null) {
    if (last > yoyPrev) trend = 'es más alto que hace un año'
    else if (last < yoyPrev) trend = 'es más bajo que hace un año'
  }
  return `En palabras simples: el valor más reciente de «${displayName}» es ${last.toFixed(2)}${unit}, y ${trend}. Abajo tienes el detalle y, si algún término te suena complejo, pasa el cursor por las palabras subrayadas.`
}

function normalizeWebSources(response: QueryResponse): WebSourceItem[] {
  const fromNew = response.metadata.web_sources ?? []
  if (fromNew.length > 0) return fromNew

  const legacy = response.metadata.web_context ?? []
  return legacy
    .filter(item => item.url || (item.title && !item.title.startsWith('http')))
    .map(item => ({
      title: item.title.startsWith('http') ? 'Noticia relacionada' : item.title,
      publisher: '',
      url: item.url,
      snippet: item.snippet?.startsWith('http') ? '' : item.snippet,
    }))
}

export default function AnalystReport({ response, main }: Props) {
  const { info } = useLearningProfile()
  const { economist_analysis } = response
  const webSources = useMemo(() => normalizeWebSources(response), [response])
  const reportSources = useMemo(() => reportSourcesOf(response), [response])

  const [glossaryOpen, setGlossaryOpen] = useState(info.glossaryOpen)
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [reportSourcesOpen, setReportSourcesOpen] = useState(false)
  // Perfiles con informe completo por defecto no muestran el botón de colapsar.
  const collapsible = info.layout.reportCollapsed
  const [reportExpanded, setReportExpanded] = useState(!collapsible)

  const reportText = sanitizeUserText(economist_analysis)
  const { ref: reportRef, overflows: reportIsLong } = useOverflowsLines(reportText)
  // Colapsado se muestra texto plano: line-clamp aplica overflow:hidden y
  // recortaría los tooltips del glosario.
  const showPreview = reportIsLong && !reportExpanded

  const glossary = useGlossary()
  const relevantTerms = useMemo(() => {
    const source = [
      economist_analysis,
      ...response.charts.map(c => c.description ?? ''),
    ].join('  ')
    return findTermsInText(source, glossary)
  }, [economist_analysis, response.charts, glossary])

  const displayName = main ? displayNameFor(main.name, response, info.id) : 'este indicador'
  const lead = info.simplify ? plainLead(main, displayName) : null
  const challenge = info.layout.showChallenge ? buildChallenge(info.id, displayName) : null

  if (!economist_analysis) return null

  return (
    <div className="card border-l-4 px-4 py-3.5 space-y-3" style={{ borderLeftColor: info.accent }}>
      <div className="flex items-center justify-between gap-2">
        <p className="card-section-title">Informe del analista</p>
        <span
          className="text-[10px] px-2 py-0.5 rounded-card border shrink-0"
          style={{ color: info.accent, borderColor: `${info.accent}55`, backgroundColor: `${info.accent}14` }}
        >
          {info.emoji} {info.label}
        </span>
      </div>

      {lead && (
        <p className="text-[12px] leading-relaxed rounded-card bg-bcrp-teal/10 border border-bcrp-teal/30 text-bcrp-dark-text px-3 py-2">
          {lead}
        </p>
      )}

      <div className="rounded-card border border-bcrp-dark-border/70 bg-bcrp-dark-elevated/20">
        <div ref={reportRef} className={`px-3 pt-3 ${showPreview ? 'pb-1' : 'pb-3'}`}>
          {showPreview ? (
            <p className="text-[13px] text-bcrp-dark-muted leading-relaxed whitespace-pre-line break-words line-clamp-6">
              {reportText}
            </p>
          ) : (
            <GlossaryText
              text={reportText}
              simplify={info.simplify}
              accent={info.accent}
              className="text-[13px] text-bcrp-dark-muted leading-relaxed whitespace-pre-line break-words"
            />
          )}
        </div>
        {collapsible && reportIsLong && (
          <button
            type="button"
            onClick={() => setReportExpanded(o => !o)}
            className="w-full flex items-center justify-between px-3 py-2 text-left border-t border-bcrp-dark-border/50 hover:bg-bcrp-dark-elevated/40 transition-colors"
            aria-expanded={reportExpanded}
          >
            <span className="text-[11px] font-semibold uppercase tracking-wider text-bcrp-blue">
              {reportExpanded ? 'Ocultar informe' : 'Ver informe completo'}
            </span>
            <span className="text-bcrp-dark-subtle text-xs">{reportExpanded ? '▾' : '▸'}</span>
          </button>
        )}
      </div>

      {reportSources.length > 0 && (
        <Disclosure
          title={`Fuentes del informe (${reportSources.length})`}
          tone="blue"
          open={reportSourcesOpen}
          onToggle={() => setReportSourcesOpen(o => !o)}
        >
            <ol className="px-3 pb-3 space-y-1.5 border-t border-bcrp-dark-border/50">
              {reportSources.map(src => {
                const url = safeSourceUrl(src.url)
                const details = [
                  src.source,
                  src.period ? `analiza ${src.period}` : '',
                  formatSourceDate(src.date) ? `publicado ${formatSourceDate(src.date)}` : '',
                  src.page ? `pág. ${src.page}` : '',
                ].filter(Boolean)
                return (
                  <li
                    key={`${src.n}-${src.doc_type}-${src.ref_id}`}
                    id={`fuente-informe-${src.n}`}
                    className="pt-1.5 first:pt-2.5 flex items-baseline gap-2 text-[12px] leading-snug"
                  >
                    <span className="font-mono text-[11px] text-bcrp-blue shrink-0">[{src.n}]</span>
                    <span className="text-bcrp-dark-text min-w-0 break-words">
                      <span className="text-bcrp-dark-subtle">
                        {REPORT_SOURCE_KIND[src.doc_type] ?? 'Documento'} ·{' '}
                      </span>
                      {url ? (
                        <a
                          href={url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-bcrp-teal hover:underline"
                        >
                          {src.title || src.ref_id}
                        </a>
                      ) : (
                        src.title || src.ref_id
                      )}
                      {src.doc_type === 'series' && src.ref_id && (
                        <span className="font-mono text-[11px] text-bcrp-dark-subtle"> ({src.ref_id})</span>
                      )}
                      {details.length > 0 && (
                        <span className="block text-[11px] text-bcrp-dark-subtle">{details.join(' · ')}</span>
                      )}
                    </span>
                  </li>
                )
              })}
            </ol>
        </Disclosure>
      )}

      {webSources.length > 0 && (
        <Disclosure
          title={`Fuentes consultadas (${webSources.length})`}
          tone="violet"
          open={sourcesOpen}
          onToggle={() => setSourcesOpen(o => !o)}
        >
            <ul className="px-3 pb-3 space-y-2.5 border-t border-bcrp-dark-border/50">
              {webSources.map(src => (
                <li key={src.url || src.title} className="pt-2 first:pt-2.5">
                  {src.url ? (
                    <a
                      href={src.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[12px] font-medium text-bcrp-teal hover:underline leading-snug block"
                    >
                      {src.publisher ? `${src.publisher} · ` : ''}
                      {src.title}
                    </a>
                  ) : (
                    <span className="text-[12px] font-medium text-bcrp-dark-text block leading-snug">
                      {src.title}
                    </span>
                  )}
                  {src.snippet && (
                    <p className="text-[11px] text-bcrp-dark-subtle mt-0.5 leading-relaxed">
                      {src.snippet}
                    </p>
                  )}
                </li>
              ))}
            </ul>
        </Disclosure>
      )}

      {relevantTerms.length > 0 && (
        <Disclosure
          title={`Glosario de esta consulta (${relevantTerms.length})`}
          tone="amber"
          open={glossaryOpen}
          onToggle={() => setGlossaryOpen(o => !o)}
        >
            <dl className="px-3 pb-3 grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-2">
              {relevantTerms.map(t => (
                <div key={t.term}>
                  <dt className="text-[11px] font-semibold text-bcrp-dark-text capitalize">{t.term}</dt>
                  <dd className="text-[11px] text-bcrp-dark-subtle leading-snug">
                    {info.simplify ? t.simple : t.short}
                  </dd>
                </div>
              ))}
            </dl>
        </Disclosure>
      )}

      {challenge && (
        <div className="rounded-card border border-dashed border-bcrp-dark-border px-3 py-2.5 flex items-start gap-2.5">
          <span className="text-base leading-none mt-0.5">💡</span>
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: info.accent }}>
              {challenge.title}
            </p>
            <p className="text-[12px] text-bcrp-dark-muted leading-relaxed mt-0.5">{challenge.body}</p>
          </div>
        </div>
      )}
    </div>
  )
}

/** Marcador mientras el informe diferido se genera (los gráficos ya están en pantalla). */
export function AnalystReportPending() {
  const { info } = useLearningProfile()
  return (
    <div
      className="card border-l-4 px-4 py-3.5 space-y-3"
      style={{ borderLeftColor: info.accent }}
      role="status"
      aria-live="polite"
      aria-busy="true"
    >
      <div className="flex items-center justify-between gap-2">
        <p className="card-section-title">Informe del analista</p>
        <span className="text-[11px] text-bcrp-dark-subtle flex items-center gap-1.5">
          <span className="inline-block w-1.5 h-1.5 rounded-full bg-bcrp-blue animate-pulse" />
          Generando informe…
        </span>
      </div>
      <div className="rounded-card border border-bcrp-dark-border/70 bg-bcrp-dark-elevated/20 px-3 py-3 space-y-2 animate-pulse">
        <div className="h-2.5 rounded bg-bcrp-dark-elevated/70 w-11/12" />
        <div className="h-2.5 rounded bg-bcrp-dark-elevated/70 w-full" />
        <div className="h-2.5 rounded bg-bcrp-dark-elevated/70 w-10/12" />
        <div className="h-2.5 rounded bg-bcrp-dark-elevated/70 w-7/12" />
      </div>
      <p className="text-[11px] text-bcrp-dark-subtle">
        Los gráficos y los datos ya están listos; el informe aparecerá aquí en unos segundos.
      </p>
    </div>
  )
}

/** El informe diferido no llegó (error o tiempo agotado): los gráficos siguen siendo válidos. */
export function AnalystReportUnavailable({ message }: { message?: string }) {
  return (
    <div className="card px-4 py-3 border-amber-900/50 bg-amber-950/20" role="status">
      <p className="card-section-title">Informe del analista</p>
      <p className="text-xs text-amber-100/90 mt-1 leading-relaxed">
        {message ?? 'No se pudo generar el informe. Los gráficos y los datos siguen siendo válidos.'}
      </p>
    </div>
  )
}
