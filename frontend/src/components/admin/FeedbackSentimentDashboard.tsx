'use client'

import dynamic from 'next/dynamic'
import { useMemo } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ParentSize } from '@visx/responsive'
import { Wordcloud } from '@visx/wordcloud'
import { Text } from '@visx/text'
import { scaleSqrt } from '@visx/scale'
import type { FeedbackSentimentAnalytics } from '@/lib/adminApi'

const Plot = dynamic(() => import('react-plotly.js'), { ssr: false })

const PALETTE = {
  bg: '#0d1117',
  panel: '#161b22',
  border: '#30363d',
  text: '#e6edf3',
  muted: '#8b949e',
  blue: '#58a6ff',
  green: '#3fb950',
  amber: '#d29922',
  purple: '#a371f7',
  teal: '#39d353',
  pink: '#f778ba',
  red: '#f85149',
}

const SENTIMENT_COLORS: Record<string, string> = {
  positive: PALETTE.green,
  neutral: PALETTE.amber,
  negative: PALETTE.red,
}

const WORD_COLORS = [PALETTE.blue, PALETTE.teal, PALETTE.purple, PALETTE.amber, PALETTE.green, PALETTE.pink]

const TOOLTIP_STYLE = {
  contentStyle: {
    background: PALETTE.bg,
    border: `1px solid ${PALETTE.border}`,
    borderRadius: 8,
    fontSize: 12,
    color: PALETTE.text,
  },
  labelStyle: { color: PALETTE.muted },
  itemStyle: { color: PALETTE.text },
}

function KpiTile({ label, value, sub, accent }: { label: string; value: string | number; sub?: string; accent: string }) {
  return (
    <div className="rounded-xl border px-4 py-3 min-h-[92px] flex flex-col justify-between" style={{ background: PALETTE.panel, borderColor: PALETTE.border }}>
      <p className="text-[10px] uppercase tracking-[0.14em] font-semibold" style={{ color: PALETTE.muted }}>{label}</p>
      <p className="text-2xl font-semibold tabular-nums leading-none mt-2" style={{ color: accent }}>{value}</p>
      {sub && <p className="text-[10px] mt-1" style={{ color: PALETTE.muted }}>{sub}</p>}
    </div>
  )
}

function ChartCard({ title, subtitle, children, tall }: { title: string; subtitle: string; children: React.ReactNode; tall?: boolean }) {
  return (
    <section className={`rounded-xl border flex flex-col overflow-hidden ${tall ? 'min-h-[360px]' : 'min-h-[300px]'}`} style={{ background: PALETTE.panel, borderColor: PALETTE.border }}>
      <header className="px-4 pt-4 pb-3 border-b shrink-0" style={{ borderColor: `${PALETTE.border}88` }}>
        <h3 className="text-sm font-semibold" style={{ color: PALETTE.text }}>{title}</h3>
        <p className="text-[11px] mt-0.5" style={{ color: PALETTE.muted }}>{subtitle}</p>
      </header>
      <div className="flex-1 p-4 min-h-0">{children}</div>
    </section>
  )
}

function SentimentBadge({ label }: { label: string }) {
  const key = label.toLowerCase()
  const color = SENTIMENT_COLORS[key] ?? PALETTE.muted
  const text = key === 'positive' ? 'Positivo' : key === 'negative' ? 'Negativo' : 'Neutral'
  return (
    <span className="text-[10px] uppercase tracking-wide px-2 py-0.5 rounded-full font-medium" style={{ color, background: `${color}22`, border: `1px solid ${color}55` }}>
      {text}
    </span>
  )
}

function ThemeWordCloud({ themes }: { themes: Array<{ term: string; count: number }> }) {
  const words = useMemo(() => themes.slice(0, 40).map(t => ({ text: t.term, value: t.count })), [themes])
  const fontScale = useMemo(() => {
    if (!words.length) return () => 14
    const vals = words.map(w => w.value)
    return scaleSqrt({ domain: [Math.min(...vals), Math.max(...vals)], range: [12, 36] })
  }, [words])

  if (!words.length) {
    return <div className="h-[260px] flex items-center justify-center text-sm" style={{ color: PALETTE.muted }}>Sin temas en comentarios</div>
  }

  return (
    <div className="h-[260px] w-full">
      <ParentSize debounceTime={10}>
        {({ width, height }) =>
          width > 0 && height > 0 ? (
            <svg width={width} height={height}>
              <Wordcloud words={words} width={width} height={height} fontSize={d => fontScale(d.value ?? 0)} font="Segoe UI, system-ui, sans-serif" padding={3} spiral="archimedean" rotate={0}>
                {cloudWords =>
                  cloudWords.map((w, i) => (
                    <Text key={`${w.text}-${i}`} fill={WORD_COLORS[i % WORD_COLORS.length]} textAnchor="middle" transform={`translate(${w.x ?? 0}, ${w.y ?? 0})`} fontSize={w.size} fontFamily={w.font}>
                      {w.text}
                    </Text>
                  ))
                }
              </Wordcloud>
            </svg>
          ) : null
        }
      </ParentSize>
    </div>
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

  const pieData = useMemo(
    () => distribution.sentiment.filter(d => d.count > 0).map(d => ({ name: d.label, value: d.count, key: d.key })),
    [distribution.sentiment],
  )

  const timelinePlot = useMemo(
    () => ({
      dates: timeline.map(t => t.date),
      positive: timeline.map(t => t.positive),
      neutral: timeline.map(t => t.neutral),
      negative: timeline.map(t => t.negative),
    }),
    [timeline],
  )

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="rounded-xl border px-4 py-3 flex-1 min-w-[240px]" style={{ background: `${PALETTE.purple}12`, borderColor: `${PALETTE.purple}44` }}>
          <p className="text-[10px] uppercase tracking-wider font-semibold mb-1" style={{ color: PALETTE.purple }}>
            Lectura GPT {openai_available ? '· activa' : '· modo local'}
          </p>
          <p className="text-sm leading-relaxed" style={{ color: PALETTE.text }}>{gpt_summary ?? 'Sin resumen disponible.'}</p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={refreshing}
          className="text-xs px-4 py-2 rounded-lg border shrink-0 disabled:opacity-50"
          style={{ color: PALETTE.blue, borderColor: PALETTE.border, background: PALETTE.panel }}
        >
          {refreshing ? 'Analizando…' : 'Actualizar análisis'}
        </button>
      </div>

      <div className="grid grid-cols-2 xl:grid-cols-5 gap-3">
        <KpiTile label="Valoraciones" value={summary.total_ratings} accent={PALETTE.blue} />
        <KpiTile label="Con comentario" value={summary.with_comments} accent={PALETTE.purple} />
        <KpiTile label="Positivas" value={`${summary.positive_pct}%`} accent={PALETTE.green} />
        <KpiTile label="Negativas" value={`${summary.negative_pct}%`} accent={PALETTE.red} />
        <KpiTile label="Promedio ★" value={summary.average_stars ?? '—'} sub={`Score ${summary.average_score}`} accent={PALETTE.amber} />
      </div>

      {analysis_meta.newly_analyzed > 0 && (
        <p className="text-xs" style={{ color: PALETTE.teal }}>
          {analysis_meta.newly_analyzed} valoraciones analizadas en esta actualización
          {analysis_meta.tokens ? ` · ${analysis_meta.tokens} tokens` : ''}
        </p>
      )}

      <div className="grid lg:grid-cols-3 gap-4">
        <ChartCard title="Distribución de sentimiento" subtitle="Clasificación positiva, neutral o negativa">
          <div className="h-[260px]">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={pieData} dataKey="value" nameKey="name" innerRadius={52} outerRadius={88} paddingAngle={3}>
                  {pieData.map(entry => (
                    <Cell key={entry.key} fill={SENTIMENT_COLORS[entry.key] ?? PALETTE.muted} stroke={PALETTE.bg} strokeWidth={2} />
                  ))}
                </Pie>
                <Tooltip {...TOOLTIP_STYLE} />
                <Legend wrapperStyle={{ fontSize: 11, color: PALETTE.muted }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard title="Tendencia reciente" subtitle="Valoraciones por día y sentimiento">
          <div className="h-[260px]">
            {timelinePlot.dates.length > 0 ? (
              <Plot
                data={[
                  { x: timelinePlot.dates, y: timelinePlot.positive, type: 'bar', name: 'Positivo', marker: { color: PALETTE.green } },
                  { x: timelinePlot.dates, y: timelinePlot.neutral, type: 'bar', name: 'Neutral', marker: { color: PALETTE.amber } },
                  { x: timelinePlot.dates, y: timelinePlot.negative, type: 'bar', name: 'Negativo', marker: { color: PALETTE.red } },
                ]}
                layout={{ barmode: 'stack', paper_bgcolor: 'transparent', plot_bgcolor: 'transparent', margin: { l: 36, r: 12, t: 8, b: 36 }, font: { color: PALETTE.muted, size: 10 }, xaxis: { tickangle: -35 }, yaxis: { gridcolor: PALETTE.border }, showlegend: true, legend: { font: { color: PALETTE.muted, size: 10 } } }}
                config={{ displayModeBar: false, responsive: true }}
                style={{ width: '100%', height: '100%' }}
                useResizeHandler
              />
            ) : (
              <div className="h-full flex items-center justify-center text-sm" style={{ color: PALETTE.muted }}>Sin historial temporal</div>
            )}
          </div>
        </ChartCard>

        <ChartCard title="Temas en comentarios" subtitle="Palabras recurrentes detectadas">
          <ThemeWordCloud themes={themes} />
        </ChartCard>
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <ChartCard title="Series más valoradas" subtitle="Volumen y sentimiento por código BCRP">
          <div className="h-[280px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={by_series.slice(0, 10)} layout="vertical" margin={{ top: 4, right: 16, left: 4, bottom: 4 }}>
                <CartesianGrid stroke={PALETTE.border} strokeDasharray="3 3" horizontal={false} opacity={0.5} />
                <XAxis type="number" stroke={PALETTE.muted} tick={{ fill: PALETTE.muted, fontSize: 10 }} />
                <YAxis type="category" dataKey="series_code" width={88} stroke={PALETTE.muted} tick={{ fill: PALETTE.muted, fontSize: 9 }} />
                <Tooltip {...TOOLTIP_STYLE} />
                <Bar dataKey="positive" stackId="a" fill={PALETTE.green} name="Positivo" />
                <Bar dataKey="neutral" stackId="a" fill={PALETTE.amber} name="Neutral" />
                <Bar dataKey="negative" stackId="a" fill={PALETTE.red} name="Negativo" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard title="Distribución de estrellas" subtitle="Percepción numérica agregada">
          <div className="h-[280px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={distribution.stars} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
                <CartesianGrid stroke={PALETTE.border} strokeDasharray="3 3" vertical={false} opacity={0.5} />
                <XAxis dataKey="label" stroke={PALETTE.muted} tick={{ fill: PALETTE.muted, fontSize: 10 }} />
                <YAxis stroke={PALETTE.muted} tick={{ fill: PALETTE.muted, fontSize: 10 }} width={36} />
                <Tooltip {...TOOLTIP_STYLE} />
                <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={48}>
                  {distribution.stars.map((_, i) => (
                    <Cell key={i} fill={WORD_COLORS[i % WORD_COLORS.length]} fillOpacity={0.9} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      <section className="rounded-xl border overflow-hidden" style={{ borderColor: PALETTE.border, background: PALETTE.panel }}>
        <header className="px-4 py-3 border-b" style={{ borderColor: PALETTE.border }}>
          <h3 className="text-sm font-semibold" style={{ color: PALETTE.text }}>Valoraciones recientes analizadas</h3>
        </header>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[10px] uppercase" style={{ color: PALETTE.muted, background: `${PALETTE.bg}88` }}>
                <th className="p-3">Serie</th>
                <th className="p-3">★</th>
                <th className="p-3">Sentimiento</th>
                <th className="p-3">Tema</th>
                <th className="p-3">Comentario</th>
              </tr>
            </thead>
            <tbody>
              {recent.map(row => (
                <tr key={String(row.id)} className="border-t" style={{ borderColor: PALETTE.border }}>
                  <td className="p-3 font-mono text-xs">{row.series_code}</td>
                  <td className="p-3">{row.stars}</td>
                  <td className="p-3"><SentimentBadge label={row.sentiment_label} /></td>
                  <td className="p-3 text-xs" style={{ color: PALETTE.muted }}>{row.sentiment_theme ?? '—'}</td>
                  <td className="p-3 max-w-md truncate" style={{ color: PALETTE.text }}>{row.comment ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
