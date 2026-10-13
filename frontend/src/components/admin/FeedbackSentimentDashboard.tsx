'use client'

import { useMemo } from 'react'
import { barX, barY, defineChart, stack } from '@tanstack/charts'
import { scaleBand } from '@tanstack/charts/scales/band'
import type { ChartPoint } from '@tanstack/charts/types'
import type { FeedbackSentimentAnalytics, SentimentKey } from '@/lib/adminApi'
import {
  BAR_RADIUS,
  CHART_COLORS,
  CHART_THEME,
  cleanAxis,
  formatDayMonth,
  formatNumber,
  parseSeriesDate,
  seriesColor,
  styledTooltip,
  valueScale,
} from '@/lib/chartTheme'
import AnimatedChart from '@/components/charts/AnimatedChart'
import ChartLegend, { type LegendItem } from '@/components/charts/ChartLegend'
import DonutChart from '@/components/charts/DonutChart'
import { ADMIN_PALETTE } from './theme'
import { ChartCard, EmptyChart, KpiTile, WordCloud } from './ui'

/**
 * Única tabla de sentimientos: orden de apilado (de la base hacia afuera),
 * etiqueta y color. Leyendas, escalas de color, dona e insignias se derivan de aquí.
 */
const SENTIMENT_SERIES = [
  { key: 'positive', label: 'Positivo', color: CHART_COLORS.green },
  { key: 'neutral', label: 'Neutral', color: CHART_COLORS.amber },
  { key: 'negative', label: 'Negativo', color: CHART_COLORS.red },
] as const satisfies readonly { key: SentimentKey; label: string; color: string }[]

type SentimentSeries = (typeof SENTIMENT_SERIES)[number]

const SENTIMENT_LABELS: readonly string[] = SENTIMENT_SERIES.map(s => s.label)

/** Escala de color compartida por los gráficos apilados de sentimiento. */
const SENTIMENT_COLOR = {
  domain: SENTIMENT_LABELS,
  range: SENTIMENT_SERIES.map(s => s.color),
}

const SENTIMENT_LEGEND: LegendItem[] = SENTIMENT_SERIES.map(s => ({ label: s.label, color: s.color, kind: 'box' }))

/** Sentimiento de una etiqueta de la API; el backend ya normaliza y lo desconocido cuenta como neutral. */
function sentimentOf(label: string): SentimentSeries {
  const key = label.toLowerCase()
  return SENTIMENT_SERIES.find(s => s.key === key) ?? SENTIMENT_SERIES[1]
}

interface SentimentCountRow {
  /** Categoría del eje (fecha o código de serie). */
  category: string
  label: string
  count: number
}

/** Pasa filas anchas (positive/neutral/negative) a filas largas, una por sentimiento. */
function toSentimentRows<T extends Record<SentimentKey, number>>(
  items: readonly T[],
  category: (item: T) => string,
): SentimentCountRow[] {
  return items.flatMap(item =>
    SENTIMENT_SERIES.map(s => ({ category: category(item), label: s.label, count: item[s.key] })),
  )
}

/** Tooltip agrupado de los gráficos apilados: filas en orden de apilado y total al final. */
function sentimentTooltip(title: (category: string) => string) {
  return styledTooltip(
    (points: readonly ChartPoint<SentimentCountRow>[]) => {
      const ordered = [...points].sort(
        (a, b) => SENTIMENT_LABELS.indexOf(a.datum.label) - SENTIMENT_LABELS.indexOf(b.datum.label),
      )
      const total = ordered.reduce((acc, p) => acc + p.datum.count, 0)
      return {
        title: title(points[0]?.datum.category ?? ''),
        rows: [
          ...ordered.map(p => ({ label: p.datum.label, value: formatNumber(p.datum.count, 0), color: p.color })),
          { label: 'Total', value: formatNumber(total, 0) },
        ],
      }
    },
    { grouped: true },
  )
}

/** "2025-03-14" → "14 mar"; deja intacto cualquier otro formato. */
function formatDayLabel(raw: string): string {
  const d = parseSeriesDate(raw)
  return d ? formatDayMonth(d) : raw
}

/** Eje de conteos: enteros, rejilla y escala "nice". */
const COUNT_SCALE = valueScale({ format: v => formatNumber(v, 0) })

function SentimentTimeline({ timeline }: { timeline: FeedbackSentimentAnalytics['timeline'] }) {
  const definition = useMemo(() => {
    const rows = toSentimentRows(timeline, t => t.date)
    return defineChart({
      marks: [
        barY(rows, {
          x: 'category',
          y: 'count',
          color: 'label',
          layout: stack({ order: SENTIMENT_LABELS }),
          // Solo se redondea el extremo exterior de cada pila.
          radius: { end: BAR_RADIUS, stack: 'outer' },
          inset: 0.5,
          maxThickness: 36,
        }),
      ],
      scales: {
        x: {
          scale: () => scaleBand<string>().padding(0.25),
          axis: cleanAxis<string>({ format: formatDayLabel, rotate: -35, thin: true }),
        },
        y: COUNT_SCALE,
      },
      color: SENTIMENT_COLOR,
      focus: 'group-x',
      theme: CHART_THEME,
      tooltip: sentimentTooltip(formatDayLabel),
    })
  }, [timeline])

  return (
    <div className="text-bcrp-dark-muted">
      <AnimatedChart
        definition={definition}
        height={230}
        ariaLabel="Valoraciones por día y sentimiento"
        ariaDescription={`Barras apiladas de ${timeline.length} días: positivo, neutral y negativo`}
      />
      <ChartLegend align="center" items={SENTIMENT_LEGEND} />
    </div>
  )
}

function SeriesSentimentBars({ series }: { series: FeedbackSentimentAnalytics['by_series'] }) {
  const definition = useMemo(() => {
    const rows = toSentimentRows(series, s => s.series_code)
    return defineChart({
      marks: [
        barX(rows, {
          x: 'count',
          y: 'category',
          color: 'label',
          layout: stack({ order: SENTIMENT_LABELS }),
          radius: { end: BAR_RADIUS, stack: 'outer' },
          inset: 0.5,
          maxThickness: 22,
        }),
      ],
      scales: {
        x: COUNT_SCALE,
        y: {
          scale: () => scaleBand<string>().padding(0.3),
          axis: cleanAxis<string>({ fontSize: 10 }),
        },
      },
      color: SENTIMENT_COLOR,
      focus: 'group-y',
      theme: CHART_THEME,
      tooltip: sentimentTooltip(c => c),
    })
  }, [series])

  return (
    <div className="text-bcrp-dark-muted">
      <AnimatedChart
        definition={definition}
        height={250}
        ariaLabel="Series más valoradas por sentimiento"
        ariaDescription={`Barras horizontales apiladas para ${series.length} series BCRP`}
      />
      <ChartLegend align="center" items={SENTIMENT_LEGEND} />
    </div>
  )
}

type StarsRow = FeedbackSentimentAnalytics['distribution']['stars'][number]

function StarsBars({ stars }: { stars: readonly StarsRow[] }) {
  const definition = useMemo(
    () =>
      defineChart({
        marks: [
          barY(stars, {
            x: 'label',
            y: 'count',
            color: 'label',
            radius: { end: BAR_RADIUS },
            maxThickness: 48,
          }),
        ],
        scales: {
          x: { scale: () => scaleBand<string>().padding(0.3), axis: cleanAxis<string>() },
          y: COUNT_SCALE,
        },
        // Un color por barra, ciclando la paleta compartida de series.
        color: {
          domain: stars.map(s => s.label),
          range: stars.map((_, i) => seriesColor(i)),
        },
        theme: CHART_THEME,
        tooltip: styledTooltip(
          (points: readonly ChartPoint<StarsRow>[]) => ({
            title: points[0]?.datum.label ?? '',
            rows: points.map(p => ({ label: 'Valoraciones', value: formatNumber(p.datum.count, 0), color: p.color })),
          }),
          { grouped: true },
        ),
      }),
    [stars],
  )

  return (
    <div className="text-bcrp-dark-muted">
      <AnimatedChart
        definition={definition}
        height={280}
        ariaLabel="Distribución de estrellas"
        ariaDescription={stars.map(s => `${s.label}: ${s.count}`).join(', ')}
      />
    </div>
  )
}

function SentimentBadge({ label }: { label: string }) {
  const { label: text, color } = sentimentOf(label)
  return (
    <span
      className="text-[10px] uppercase tracking-wide px-2 py-0.5 rounded-full font-medium"
      style={{ color, background: `${color}22`, border: `1px solid ${color}55` }}
    >
      {text}
    </span>
  )
}

export default function FeedbackSentimentDashboard({
  data,
  onRefresh,
  refreshing,
}: {
  data: FeedbackSentimentAnalytics
  onRefresh: () => void
  refreshing?: boolean
}) {
  const { summary, distribution, by_series, themes, timeline, recent, gpt_summary, openai_available, analysis_meta } = data

  const slices = useMemo(
    () =>
      SENTIMENT_SERIES.map(s => ({
        label: s.label,
        color: s.color,
        value: distribution.sentiment.find(d => d.key === s.key)?.count ?? 0,
      })),
    [distribution.sentiment],
  )

  const topSeries = useMemo(() => by_series.slice(0, 10), [by_series])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div
          className="rounded-xl border px-4 py-3 flex-1 min-w-[240px]"
          style={{ background: `${ADMIN_PALETTE.purple}12`, borderColor: `${ADMIN_PALETTE.purple}44` }}
        >
          <p className="text-[10px] uppercase tracking-wider font-semibold mb-1" style={{ color: ADMIN_PALETTE.purple }}>
            Lectura GPT {openai_available ? '· activa' : '· modo local'}
          </p>
          <p className="text-sm leading-relaxed" style={{ color: ADMIN_PALETTE.text }}>
            {gpt_summary ?? 'Sin resumen disponible.'}
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={refreshing}
          className="text-xs px-4 py-2 rounded-lg border shrink-0 disabled:opacity-50"
          style={{ color: ADMIN_PALETTE.blue, borderColor: ADMIN_PALETTE.border, background: ADMIN_PALETTE.panel }}
        >
          {refreshing ? 'Analizando…' : 'Actualizar análisis'}
        </button>
      </div>

      <div className="grid grid-cols-2 xl:grid-cols-5 gap-3">
        <KpiTile label="Valoraciones" value={summary.total_ratings} accent={ADMIN_PALETTE.blue} />
        <KpiTile label="Con comentario" value={summary.with_comments} accent={ADMIN_PALETTE.purple} />
        <KpiTile label="Positivas" value={`${summary.positive_pct}%`} accent={ADMIN_PALETTE.green} />
        <KpiTile label="Negativas" value={`${summary.negative_pct}%`} accent={ADMIN_PALETTE.red} />
        <KpiTile
          label="Promedio ★"
          value={summary.average_stars ?? '—'}
          sub={`Score ${summary.average_score}`}
          accent={ADMIN_PALETTE.amber}
        />
      </div>

      {analysis_meta.newly_analyzed > 0 && (
        <p className="text-xs" style={{ color: ADMIN_PALETTE.teal }}>
          {analysis_meta.newly_analyzed} valoraciones analizadas en esta actualización
          {analysis_meta.tokens ? ` · ${analysis_meta.tokens} tokens` : ''}
        </p>
      )}

      <div className="grid lg:grid-cols-3 gap-4">
        <ChartCard title="Distribución de sentimiento" subtitle="Clasificación positiva, neutral o negativa">
          <DonutChart
            slices={slices}
            centerLabel="Valoraciones"
            valueLabel="Valoraciones"
            height={220}
            ariaLabel="Distribución de sentimiento"
            digits={0}
          />
        </ChartCard>

        <ChartCard title="Tendencia reciente" subtitle="Valoraciones por día y sentimiento">
          <div className="h-[260px]">
            {timeline.length > 0 ? (
              <SentimentTimeline timeline={timeline} />
            ) : (
              <EmptyChart message="Sin historial temporal" />
            )}
          </div>
        </ChartCard>

        <ChartCard title="Temas en comentarios" subtitle="Palabras recurrentes detectadas">
          <WordCloud
            terms={themes}
            maxWords={40}
            fontRange={[12, 36]}
            height={260}
            emptyMessage="Sin temas en comentarios"
          />
        </ChartCard>
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <ChartCard title="Series más valoradas" subtitle="Volumen y sentimiento por código BCRP">
          <div className="h-[280px]">
            <SeriesSentimentBars series={topSeries} />
          </div>
        </ChartCard>

        <ChartCard title="Distribución de estrellas" subtitle="Percepción numérica agregada">
          <div className="h-[280px]">
            <StarsBars stars={distribution.stars} />
          </div>
        </ChartCard>
      </div>

      <section
        className="rounded-xl border overflow-hidden"
        style={{ borderColor: ADMIN_PALETTE.border, background: ADMIN_PALETTE.panel }}
      >
        <header className="px-4 py-3 border-b" style={{ borderColor: ADMIN_PALETTE.border }}>
          <h3 className="text-sm font-semibold" style={{ color: ADMIN_PALETTE.text }}>
            Valoraciones recientes analizadas
          </h3>
        </header>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr
                className="text-left text-[10px] uppercase"
                style={{ color: ADMIN_PALETTE.muted, background: `${ADMIN_PALETTE.bg}88` }}
              >
                <th className="p-3">Serie</th>
                <th className="p-3">★</th>
                <th className="p-3">Sentimiento</th>
                <th className="p-3">Tema</th>
                <th className="p-3">Comentario</th>
              </tr>
            </thead>
            <tbody>
              {recent.map(row => (
                <tr key={String(row.id)} className="border-t" style={{ borderColor: ADMIN_PALETTE.border }}>
                  <td className="p-3 font-mono text-xs">{row.series_code}</td>
                  <td className="p-3">{row.stars}</td>
                  <td className="p-3">
                    <SentimentBadge label={row.sentiment_label} />
                  </td>
                  <td className="p-3 text-xs" style={{ color: ADMIN_PALETTE.muted }}>
                    {row.sentiment_theme ?? '—'}
                  </td>
                  <td className="p-3 max-w-md truncate" style={{ color: ADMIN_PALETTE.text }}>
                    {row.comment ?? '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
