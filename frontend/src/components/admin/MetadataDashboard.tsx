'use client'

import { useMemo } from 'react'
import { barX, barY, defineChart, rect, text } from '@tanstack/charts'
import { scaleBand } from '@tanstack/charts/scales/band'
import type { ChartPoint } from '@tanstack/charts/types'
import { hierarchy, treemap as d3Treemap } from 'd3-hierarchy'
import { scaleLinear as d3ScaleLinear } from 'd3-scale'
import type { MetadataAnalytics, TermBubbleNode } from '@/lib/adminApi'
import {
  BAR_RADIUS,
  CHART_THEME,
  GRID,
  cleanAxis,
  formatNumber,
  seriesColor,
  styledTooltip,
  valueScale,
} from '@/lib/chartTheme'
import AnimatedChart from '@/components/charts/AnimatedChart'
import { ADMIN_PALETTE } from './theme'
import { ChartCard, EmptyChart, KpiTile, WordCloud } from './ui'

/** Opacidad de relleno de las celdas del treemap. */
const CELL_OPACITY = 0.85

function hexToRgb(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.replace('#', '').slice(0, 6), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

/**
 * Color de texto legible sobre una celda: mezcla el relleno semitransparente con
 * el fondo del panel y elige texto oscuro o blanco según la luminancia relativa.
 */
function labelColorFor(fill: string): string {
  const fg = hexToRgb(fill)
  const bg = hexToRgb(ADMIN_PALETTE.panel)
  const [r, g, b] = fg.map((c, i) => {
    const mixed = (c * CELL_OPACITY + bg[i] * (1 - CELL_OPACITY)) / 255
    return mixed <= 0.03928 ? mixed / 12.92 : ((mixed + 0.055) / 1.055) ** 2.4
  })
  const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
  return luminance > 0.35 ? '#0b1220' : '#ffffff'
}

function SectionHeader({ title, description }: { title: string; description: string }) {
  return (
    <div className="mb-3">
      <h2 className="text-base font-semibold tracking-tight" style={{ color: ADMIN_PALETTE.text }}>
        {title}
      </h2>
      <p className="text-xs mt-0.5 max-w-3xl" style={{ color: ADMIN_PALETTE.muted }}>
        {description}
      </p>
    </div>
  )
}

function truncateLabel(label: string, max = 24): string {
  return label.length > max ? `${label.slice(0, max - 1)}…` : label
}

interface TermCell {
  key: string
  label: string
  value: number
  color: string
  labelColor: string
  x0: number
  x1: number
  y0: number
  y1: number
}

/**
 * Layout del treemap con d3-hierarchy en píxeles del gráfico. No usamos el mark
 * `treemap` de TanStack Charts 1.1.0: su validación de límites rechaza errores
 * de coma flotante de d3 (x1 = ancho + 1e-13) y lanza en la mayoría de tamaños.
 */
function layoutTermCells(root: TermBubbleNode, width: number, height: number): TermCell[] {
  // Solo las hojas aportan área.
  const tree = hierarchy(root, node => node.children)
    .sum(node => (node.children?.length ? 0 : Math.max(0, node.value ?? 0)))
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0))
  const laidOut = d3Treemap<TermBubbleNode>()
    .size([Math.floor(width), Math.floor(height)])
    .paddingInner(3)
    .round(true)(tree)
  const branches = laidOut.children ?? []

  return laidOut.leaves()
    .filter(leaf => leaf !== laidOut && (leaf.value ?? 0) > 0)
    .map((leaf, i) => {
      // Cada rama de primer nivel tiene un color fijo de la paleta.
      const branch = leaf.ancestors().find(a => a.depth === 1) ?? leaf
      const color = seriesColor(Math.max(0, branches.indexOf(branch)))
      return {
        key: `${i}-${leaf.data.id}`,
        label: String(leaf.data.id),
        value: leaf.value ?? 0,
        color,
        labelColor: labelColorFor(color),
        x0: Math.max(0, leaf.x0),
        x1: Math.min(width, leaf.x1),
        y0: Math.max(0, leaf.y0),
        y1: Math.min(height, leaf.y1),
      }
    })
    // Con muchos términos pequeños el padding deja celdas sin área: se omiten.
    .filter(cell => cell.x1 - cell.x0 >= 1 && cell.y1 - cell.y0 >= 1)
}

/** Treemap: cada rectángulo es un término; su área es proporcional a las ocurrencias. */
function TermBubbleChart({ data }: { data: MetadataAnalytics['term_bubbles'] }) {
  const definition = useMemo(
    () =>
      defineChart({
        chart: ({ width, height }) => {
          const cells = layoutTermCells(data, width, height)
          const colors = Array.from(new Set(cells.map(c => c.color)))
          // Etiqueta solo si el texto cabe en el rectángulo.
          const labeled = cells.filter(c => c.x1 - c.x0 > c.label.length * 6.5 + 10 && c.y1 - c.y0 > 20)

          return {
            marks: [
              // Un mark por color de rama (el relleno de `rect` es fijo por mark).
              // Celdas redondeadas; la separación de 3 px la da paddingInner.
              ...colors.map((color, i) =>
                rect(cells.filter(c => c.color === color), {
                  id: `terminos-${i}`,
                  key: 'key',
                  x1: 'x0',
                  x2: 'x1',
                  y1: 'y0',
                  y2: 'y1',
                  fill: color,
                  fillOpacity: CELL_OPACITY,
                  radius: 6,
                }),
              ),
              text(labeled, {
                id: 'etiquetas',
                key: 'key',
                x: c => (c.x0 + c.x1) / 2,
                y: c => (c.y0 + c.y1) / 2,
                text: 'label',
                fill: c => c.labelColor,
                fontSize: 11,
                fontWeight: 600,
              }),
            ],
            // Escalas identidad en píxeles; y invertida para que 0 quede arriba.
            scales: {
              x: { scale: d3ScaleLinear().domain([0, width]), axis: false },
              y: { scale: d3ScaleLinear().domain([height, 0]), axis: false },
            },
            guides: false,
            margin: 0,
            theme: CHART_THEME,
          }
        },
        tooltip: styledTooltip((points: readonly ChartPoint<TermCell>[]) => {
          const cell = points[0]?.datum
          return {
            title: cell?.label ?? '',
            rows: cell ? [{ label: 'Ocurrencias', value: formatNumber(cell.value, 0), color: cell.color }] : [],
          }
        }),
      }),
    [data],
  )

  const hasChildren = (data.children?.length ?? 0) > 0
  if (!hasChildren) return <EmptyChart message="Sin términos para el mapa" minHeight={280} />

  return (
    <div
      className="relative h-[380px] w-full rounded-xl overflow-hidden"
      style={{
        background: `radial-gradient(ellipse at 50% 45%, ${ADMIN_PALETTE.blue}1f 0%, transparent 55%), ${ADMIN_PALETTE.panel}`,
      }}
    >
      <div
        className="pointer-events-none absolute inset-3 rounded-lg border"
        style={{ borderColor: ADMIN_PALETTE.border, boxShadow: `inset 0 0 24px ${ADMIN_PALETTE.blue}0a` }}
      />
      <div className="absolute inset-4 text-bcrp-dark-text">
        <AnimatedChart
          definition={definition}
          height={348}
          ariaLabel="Mapa de términos frecuentes en los metadatos"
          ariaDescription={`${data.children?.length ?? 0} términos; área proporcional a las ocurrencias`}
        />
      </div>
    </div>
  )
}

interface BarRow {
  name: string
  fullName: string
  count: number
  color: string
}

function barTooltip(seriesLabel: string) {
  return styledTooltip((points: readonly ChartPoint<BarRow>[]) => {
    const row = points[0]?.datum
    return {
      title: row?.fullName ?? '',
      rows: row ? [{ label: seriesLabel, value: formatNumber(row.count, 0), color: row.color }] : [],
    }
  })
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
  const chartData = useMemo<BarRow[]>(
    () =>
      [...data]
        .sort((a, b) => a.count - b.count)
        .map((d, i) => ({
          name: truncateLabel(d.label, 30),
          fullName: d.label,
          count: d.count,
          // La barra más larga recibe el primer color de la paleta.
          color: seriesColor(data.length - 1 - i),
        })),
    [data],
  )

  const definition = useMemo(() => {
    // Holgura a la derecha para que el valor quepa tras la barra más larga.
    const max = Math.max(1, ...chartData.map(d => d.count))
    return defineChart({
      marks: [
        barX(chartData, {
          id: 'conteo',
          x: 'count',
          y: 'fullName',
          fill: d => d.color,
          fillOpacity: 0.9,
          radius: { end: BAR_RADIUS },
          maxThickness: 24,
        }),
        // Valor al final de cada barra.
        text(chartData, {
          id: 'valores',
          x: 'count',
          y: 'fullName',
          text: d => formatNumber(d.count, 0),
          anchor: 'start',
          dx: 6,
          fill: ADMIN_PALETTE.muted,
          fontSize: 10,
          fontWeight: 600,
        }),
      ],
      scales: {
        x: {
          scale: d3ScaleLinear().domain([0, max * 1.15]).nice(),
          grid: GRID,
          axis: cleanAxis<number>({ format: v => formatNumber(v, 0) }),
        },
        y: {
          // Mismo orden que el ranking: de menor (arriba) a mayor (abajo).
          scale: () =>
            scaleBand<string>()
              .domain(chartData.map(d => d.fullName))
              .paddingInner(0.28)
              .paddingOuter(0.12),
          axis: cleanAxis<string>({ thin: true, format: v => truncateLabel(v, 30) }),
        },
      },
      focus: 'nearest-y',
      theme: CHART_THEME,
      tooltip: barTooltip(valueLabel),
    })
  }, [chartData, valueLabel])

  if (chartData.length === 0) return <EmptyChart message="Sin datos" minHeight={280} />

  return (
    <div className="w-full text-bcrp-dark-text">
      <AnimatedChart
        definition={definition}
        height={height}
        ariaLabel={`Ranking de ${valueLabel.toLowerCase()}`}
        ariaDescription={`${chartData.length} categorías ordenadas por cantidad`}
      />
    </div>
  )
}

function FrequencyBarChart({ data }: { data: Array<{ label: string; count: number }> }) {
  const chartData = useMemo<BarRow[]>(
    () =>
      data.map((d, i) => {
        const name = d.label.charAt(0).toUpperCase() + d.label.slice(1)
        return { name, fullName: name, count: d.count, color: seriesColor(i) }
      }),
    [data],
  )

  const definition = useMemo(
    () =>
      defineChart({
        marks: [
          barY(chartData, {
            id: 'conteo',
            x: 'name',
            y: 'count',
            fill: d => d.color,
            fillOpacity: 0.9,
            radius: { end: BAR_RADIUS },
            maxThickness: 64,
          }),
        ],
        scales: {
          x: {
            scale: () =>
              scaleBand<string>()
                .domain(chartData.map(d => d.name))
                .paddingInner(0.28)
                .paddingOuter(0.12),
            axis: cleanAxis<string>({ thin: true }),
          },
          y: valueScale({ format: v => formatNumber(v, 0) }),
        },
        focus: 'nearest-x',
        theme: CHART_THEME,
        tooltip: barTooltip('Series'),
      }),
    [chartData],
  )

  if (chartData.length === 0) return <EmptyChart message="Sin datos" minHeight={280} />

  return (
    <div className="w-full text-bcrp-dark-text">
      <AnimatedChart
        definition={definition}
        height={280}
        ariaLabel="Series por frecuencia de actualización"
        ariaDescription={`${chartData.length} periodicidades`}
      />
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
          value={formatNumber(summary.total_series, 0)}
          sub={source}
          accent={ADMIN_PALETTE.blue}
        />
        <KpiTile label="Categorías" value={summary.categories} accent={ADMIN_PALETTE.purple} />
        <KpiTile label="Grupos BCRP" value={formatNumber(summary.groups, 0)} accent={ADMIN_PALETTE.teal} />
        <KpiTile label="Palabras clave" value={formatNumber(summary.distinct_keywords, 0)} accent={ADMIN_PALETTE.amber} />
      </div>

      <section>
        <SectionHeader
          title="Análisis de palabras clave"
          description="Términos frecuentes extraídos de nombres, grupos y categorías del catálogo BCRP."
        />
        <div className="grid xl:grid-cols-2 gap-4">
          <ChartCard title="Nube de palabras" subtitle="Tamaño del texto según frecuencia en los metadatos" tall>
            <WordCloud
              terms={keywords}
              maxWords={70}
              fontRange={[14, 48]}
              height={380}
              padding={4}
              emptyMessage="Sin términos para la nube"
            />
          </ChartCard>
          <ChartCard
            title="Mapa de términos"
            subtitle="Cada rectángulo es un término y su área refleja la frecuencia; pasa el cursor para ver el nombre y la cantidad"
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
