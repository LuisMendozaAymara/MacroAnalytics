'use client'

import dynamic from 'next/dynamic'
import { useMemo } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ParentSize } from '@visx/responsive'
import { Wordcloud } from '@visx/wordcloud'
import { Text } from '@visx/text'
import { scaleSqrt } from '@visx/scale'
import type { MetadataAnalytics } from '@/lib/adminApi'

const ResponsiveCirclePacking = dynamic(
  () => import('@nivo/circle-packing').then(m => m.ResponsiveCirclePacking),
  { ssr: false },
)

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
  coral: '#ff7b72',
  cyan: '#56d4dd',
}

const CHART_COLORS = [
  PALETTE.blue,
  PALETTE.teal,
  PALETTE.purple,
  PALETTE.amber,
  PALETTE.green,
  PALETTE.pink,
  PALETTE.coral,
  PALETTE.cyan,
  '#79c0ff',
  '#d2a8ff',
]

const WORD_COLORS = CHART_COLORS

const NIVO_THEME = {
  background: 'transparent',
  textColor: PALETTE.text,
  fontSize: 11,
  tooltip: {
    container: {
      background: PALETTE.bg,
      color: PALETTE.text,
      fontSize: 12,
      borderRadius: 8,
      border: `1px solid ${PALETTE.border}`,
      boxShadow: '0 10px 28px rgba(0,0,0,0.45)',
      padding: '8px 12px',
    },
  },
}

const TOOLTIP_STYLE = {
  contentStyle: {
    background: PALETTE.bg,
    border: `1px solid ${PALETTE.border}`,
    borderRadius: 8,
    fontSize: 12,
    color: PALETTE.text,
    boxShadow: '0 8px 24px rgba(0,0,0,0.35)',
  },
  labelStyle: { color: PALETTE.muted, marginBottom: 4 },
  itemStyle: { color: PALETTE.text },
  cursor: { fill: 'rgba(88,166,255,0.1)' },
}

function KpiTile({
  label,
  value,
  sub,
  accent,
}: {
  label: string
  value: string | number
  sub?: string
  accent: string
}) {
  return (
    <div
      className="rounded-xl border px-4 py-3 min-h-[92px] flex flex-col justify-between"
      style={{ background: PALETTE.panel, borderColor: PALETTE.border }}
    >
      <p className="text-[10px] uppercase tracking-[0.14em] font-semibold" style={{ color: PALETTE.muted }}>
        {label}
      </p>
      <p className="text-2xl font-semibold tabular-nums leading-none mt-2" style={{ color: accent }}>
        {value}
      </p>
      {sub && (
        <p className="text-[10px] mt-1 truncate" style={{ color: PALETTE.muted }}>
          {sub}
        </p>
      )}
    </div>
  )
}

function SectionHeader({ title, description }: { title: string; description: string }) {
  return (
    <div className="mb-3">
      <h2 className="text-base font-semibold tracking-tight" style={{ color: PALETTE.text }}>
        {title}
      </h2>
      <p className="text-xs mt-0.5 max-w-3xl" style={{ color: PALETTE.muted }}>
        {description}
      </p>
    </div>
  )
}

function ChartCard({
  title,
  subtitle,
  children,
  tall,
  className = '',
}: {
  title: string
  subtitle: string
  children: React.ReactNode
  tall?: boolean
  className?: string
}) {
  return (
    <section
      className={`rounded-xl border flex flex-col overflow-hidden ${tall ? 'min-h-[440px]' : 'min-h-[340px]'} ${className}`}
      style={{ background: PALETTE.panel, borderColor: PALETTE.border }}
    >
      <header className="px-4 pt-4 pb-3 border-b shrink-0" style={{ borderColor: `${PALETTE.border}88` }}>
        <h3 className="text-sm font-semibold" style={{ color: PALETTE.text }}>
          {title}
        </h3>
        <p className="text-[11px] mt-0.5 leading-snug" style={{ color: PALETTE.muted }}>
          {subtitle}
        </p>
      </header>
      <div className="flex-1 p-4 min-h-0">{children}</div>
    </section>
  )
}

function EmptyChart({ message }: { message: string }) {
  return (
    <div className="h-full min-h-[280px] flex items-center justify-center text-sm" style={{ color: PALETTE.muted }}>
      {message}
    </div>
  )
}

function truncateLabel(label: string, max = 24): string {
  return label.length > max ? `${label.slice(0, max - 1)}…` : label
}

function MetadataWordCloud({ keywords }: { keywords: Array<{ term: string; count: number }> }) {
  const words = useMemo(
    () => keywords.slice(0, 70).map(k => ({ text: k.term, value: k.count })),
    [keywords],
  )

  const fontScale = useMemo(() => {
    if (words.length === 0) return () => 14
    const vals = words.map(w => w.value)
    return scaleSqrt({
      domain: [Math.min(...vals), Math.max(...vals)],
      range: [14, 48],
    })
  }, [words])

  if (words.length === 0) return <EmptyChart message="Sin términos para la nube" />

  return (
    <div className="h-[380px] w-full">
      <ParentSize debounceTime={10}>
        {({ width, height }) =>
          width > 0 && height > 0 ? (
            <svg width={width} height={height}>
              <Wordcloud
                words={words}
                width={width}
                height={height}
                fontSize={d => fontScale(d.value ?? 0)}
                font="Segoe UI, system-ui, sans-serif"
                padding={4}
                spiral="archimedean"
                rotate={0}
              >
                {cloudWords =>
                  cloudWords.map((w, i) => (
                    <Text
                      key={`${w.text}-${i}`}
                      fill={WORD_COLORS[i % WORD_COLORS.length]}
                      textAnchor="middle"
                      transform={`translate(${w.x ?? 0}, ${w.y ?? 0}) rotate(${w.rotate ?? 0})`}
                      fontSize={w.size}
                      fontFamily={w.font}
                      style={{ cursor: 'default' }}
                    >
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

/** Circle-packing (d3): burbujas apiladas dentro de un contenedor cuadrado, sin texto interno. */
function TermBubbleChart({ data }: { data: MetadataAnalytics['term_bubbles'] }) {
  const colorForId = useMemo(() => {
    const map = new Map<string, string>()
    ;(data.children ?? []).forEach((node, index) => {
      map.set(String(node.id), CHART_COLORS[index % CHART_COLORS.length])
    })
    return map
  }, [data])

  const hasChildren = (data.children?.length ?? 0) > 0
  if (!hasChildren) return <EmptyChart message="Sin términos para burbujas" />

  return (
    <div
      className="relative h-[380px] w-full rounded-xl overflow-hidden"
      style={{
        background: `radial-gradient(ellipse at 50% 45%, rgba(88,166,255,0.12) 0%, transparent 55%), ${PALETTE.panel}`,
      }}
    >
      <div
        className="pointer-events-none absolute inset-3 rounded-lg border"
        style={{ borderColor: `${PALETTE.border}`, boxShadow: 'inset 0 0 24px rgba(88,166,255,0.04)' }}
      />
      <div className="absolute inset-4">
        <ResponsiveCirclePacking
          data={data}
          id="id"
          value="value"
          margin={{ top: 4, right: 4, bottom: 4, left: 4 }}
          padding={6}
          enableLabels={false}
          labelsSkipRadius={999}
          leavesOnly
          colorBy="id"
          inheritColorFromParent={false}
          borderWidth={2}
          borderColor="rgba(13,17,23,0.65)"
          colors={node => colorForId.get(String(node.id)) ?? CHART_COLORS[0]}
          motionConfig="gentle"
          animate
          theme={NIVO_THEME}
          tooltip={({ id, value, color }) => (
            <div className="flex items-center gap-2.5">
              <span
                className="inline-block w-2.5 h-2.5 rounded-full shrink-0"
                style={{ background: color, boxShadow: `0 0 0 2px ${PALETTE.bg}` }}
              />
              <div>
                <div className="font-semibold text-[13px] leading-tight">{String(id)}</div>
                <div className="text-[11px] opacity-75 mt-0.5">
                  {typeof value === 'number' ? value.toLocaleString('es-PE') : value} ocurrencias
                </div>
              </div>
            </div>
          )}
        />
      </div>
    </div>
  )
}

function HorizontalBarChart({
  data,
  valueLabel = 'Series',
  height = 280,
}: {
  data: Array<{ label: string; count: number }>
  valueLabel?: string
  height?: number
}) {
  const chartData = useMemo(
    () =>
      [...data]
        .sort((a, b) => a.count - b.count)
        .map(d => ({
          name: truncateLabel(d.label, 30),
          fullName: d.label,
          count: d.count,
        })),
    [data],
  )

  if (chartData.length === 0) return <EmptyChart message="Sin datos" />

  return (
    <div style={{ height }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartData} layout="vertical" margin={{ top: 4, right: 16, left: 4, bottom: 4 }}>
          <CartesianGrid stroke={PALETTE.border} strokeDasharray="3 3" horizontal={false} opacity={0.6} />
          <XAxis
            type="number"
            stroke={PALETTE.muted}
            tick={{ fill: PALETTE.muted, fontSize: 10 }}
            axisLine={{ stroke: PALETTE.border }}
            tickLine={false}
            tickFormatter={v => Number(v).toLocaleString('es-PE')}
          />
          <YAxis
            type="category"
            dataKey="name"
            width={118}
            stroke={PALETTE.muted}
            tick={{ fill: PALETTE.muted, fontSize: 10 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            {...TOOLTIP_STYLE}
            formatter={value => [
              typeof value === 'number' ? value.toLocaleString('es-PE') : String(value ?? ''),
              valueLabel,
            ]}
            labelFormatter={(_, payload) =>
              payload?.[0]?.payload?.fullName ? String(payload[0].payload.fullName) : ''
            }
          />
          <Bar dataKey="count" radius={[0, 6, 6, 0]} maxBarSize={20}>
            {chartData.map((entry, i) => (
              <Cell
                key={entry.fullName}
                fill={CHART_COLORS[i % CHART_COLORS.length]}
                fillOpacity={0.88}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function FrequencyBarChart({ data }: { data: Array<{ label: string; count: number }> }) {
  const chartData = useMemo(
    () =>
      data.map(d => ({
        name: d.label.charAt(0).toUpperCase() + d.label.slice(1),
        count: d.count,
      })),
    [data],
  )

  if (chartData.length === 0) return <EmptyChart message="Sin datos" />

  return (
    <div className="h-[280px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
          <CartesianGrid stroke={PALETTE.border} strokeDasharray="3 3" vertical={false} opacity={0.6} />
          <XAxis
            dataKey="name"
            stroke={PALETTE.muted}
            tick={{ fill: PALETTE.muted, fontSize: 10 }}
            axisLine={{ stroke: PALETTE.border }}
            tickLine={false}
          />
          <YAxis
            stroke={PALETTE.muted}
            tick={{ fill: PALETTE.muted, fontSize: 10 }}
            axisLine={false}
            tickLine={false}
            width={48}
            tickFormatter={v => Number(v).toLocaleString('es-PE')}
          />
          <Tooltip
            {...TOOLTIP_STYLE}
            formatter={v => [
              typeof v === 'number' ? v.toLocaleString('es-PE') : String(v ?? ''),
              'Series',
            ]}
          />
          <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={56}>
            {chartData.map((entry, i) => (
              <Cell key={entry.name} fill={CHART_COLORS[i % CHART_COLORS.length]} fillOpacity={0.9} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export default function MetadataDashboard({ data }: { data: MetadataAnalytics }) {
  const { summary, distributions, keywords, term_bubbles, source } = data

  return (
    <div className="space-y-8">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <KpiTile
          label="Series en catálogo"
          value={summary.total_series.toLocaleString('es-PE')}
          sub={source}
          accent={PALETTE.blue}
        />
        <KpiTile label="Categorías" value={summary.categories} accent={PALETTE.purple} />
        <KpiTile label="Grupos BCRP" value={summary.groups.toLocaleString('es-PE')} accent={PALETTE.teal} />
        <KpiTile
          label="Palabras clave"
          value={summary.distinct_keywords.toLocaleString('es-PE')}
          accent={PALETTE.amber}
        />
      </div>

      <section>
        <SectionHeader
          title="Análisis de palabras clave"
          description="Términos frecuentes extraídos de nombres, grupos y categorías del catálogo BCRP."
        />
        <div className="grid xl:grid-cols-2 gap-4">
          <ChartCard
            title="Nube de palabras"
            subtitle="Tamaño del texto según frecuencia en los metadatos"
            tall
          >
            <MetadataWordCloud keywords={keywords} />
          </ChartCard>
          <ChartCard
            title="Gráfico de burbujas"
            subtitle="Cada burbuja es un término; pasa el cursor para ver el nombre y la cantidad"
            tall
          >
            <TermBubbleChart data={term_bubbles} />
          </ChartCard>
        </div>
      </section>

      <section>
        <SectionHeader
          title="Composición del catálogo"
          description="Distribución de series por categoría, periodicidad y unidad de medida."
        />
        <div className="grid lg:grid-cols-3 gap-4">
          <ChartCard title="Top categorías" subtitle="Series por categoría BCRP">
            <HorizontalBarChart data={distributions.categories} />
          </ChartCard>
          <ChartCard title="Por frecuencia" subtitle="Periodicidad de actualización">
            <FrequencyBarChart data={distributions.frequencies} />
          </ChartCard>
          <ChartCard title="Unidades frecuentes" subtitle="Unidades de medida más usadas">
            <HorizontalBarChart data={distributions.units} valueLabel="Series" />
          </ChartCard>
        </div>
      </section>
    </div>
  )
}
