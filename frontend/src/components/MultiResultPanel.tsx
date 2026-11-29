'use client'

import { useMemo } from 'react'
import type { ChartConfig, QueryResponse, ReadingAlternative } from '@/types'
import { sanitizeUserText } from '@/lib/userText'
import DashboardHeader from './DashboardHeader'
import HeroChart from './HeroChart'
import ComparisonChart from './ComparisonChart'
import SecondaryViews from './SecondaryViews'
import PerceptionRating from './PerceptionRating'
import PerceptionGapPanel from './PerceptionGapPanel'
import AnalystReport, { AnalystReportPending, AnalystReportUnavailable } from './AnalystReport'
import FeaturedCharts from './FeaturedCharts'
import AnalysisMap, { type AnalysisMapItem } from './AnalysisMap'
import { extractAllSeries, extractMainSeries } from '@/lib/seriesAnalytics'
import { CHART_TYPE_LABELS, sortBySection, splitFeatured } from '@/lib/chartPickers'
import { useLearningProfile } from '@/context/LearningProfileContext'
import { useDeferredReport } from '@/lib/useDeferredReport'
import { CHART_COLORS, timeExtent, toTimeRows } from '@/lib/chartTheme'
import {
  COMPARISON_VIEW_ID,
  HERO_VIEW_ID,
  LinkedViewsProvider,
  chartViewId,
} from './charts/LinkedViewsContext'
import LinkedStatusBar from './charts/LinkedStatusBar'
import TimelineBrush from './charts/TimelineBrush'

interface Props {
  response: QueryResponse
  /** Abre otra lectura del término (consulta estructurada sobre esa serie). */
  onChooseAlternative?: (alt: ReadingAlternative, dateFrom?: string, dateTo?: string) => void
}

export default function MultiResultPanel({ response, onChooseAlternative }: Props) {
  const { charts, metadata } = response
  // Informe diferido: los gráficos se pintan ya y el informe se incorpora al llegar. Solo el
  // panel del informe usa la respuesta enriquecida (el resto conserva su identidad y no se
  // reinicia la interacción con los gráficos cuando llega el texto).
  const deferred = useDeferredReport(response)
  const { economist_analysis } = deferred.response
  // Memoizadas por respuesta: evitan recalcular (y dar nuevas identidades a) las
  // series en cada render, lo que reiniciaría los useMemo de los gráficos hijos.
  const main = useMemo(() => extractMainSeries(response), [response])
  const allSeries = useMemo(() => extractAllSeries(response), [response])
  // Destacados (marcados por el backend) y el resto, sin repetir gráficos.
  const { featured, rest } = useMemo(() => splitFeatured(response.charts ?? []), [response.charts])
  const { layout } = useLearningProfile().info
  const canCompare = allSeries.length >= 2
  // Extensión de la serie principal: acota la ventana temporal compartida.
  const extent = useMemo(
    () => (main && main.dates.length > 0 ? timeExtent(toTimeRows(main.dates, main.values)) : null),
    [main],
  )

  // "Mapa del análisis": todas las vistas en el orden en que aparecen en la página.
  const mapItems = useMemo<AnalysisMapItem[]>(() => {
    const all = response.charts ?? []
    const chartItem = (config: ChartConfig, group: string, color: string): AnalysisMapItem => ({
      id: chartViewId(all.indexOf(config)),
      label: config.title,
      kind: CHART_TYPE_LABELS[config.chart_type] ?? config.chart_type,
      group,
      color,
    })
    return [
      ...featured.map(c => chartItem(c, 'Destacado', CHART_COLORS.violet)),
      ...(main
        ? [{ id: HERO_VIEW_ID, label: main.name, kind: 'Principal', group: 'Gráfico principal', color: CHART_COLORS.blue }]
        : []),
      ...(canCompare
        ? [{ id: COMPARISON_VIEW_ID, label: 'Comparación', kind: `${allSeries.length} series`, group: 'Comparación', color: CHART_COLORS.teal }]
        : []),
      ...sortBySection(rest).map(c => chartItem(c, c.metadata.section_title || 'Análisis', CHART_COLORS.gray)),
    ]
  }, [response.charts, featured, rest, main, canCompare, allSeries.length])

  if (!charts?.length) {
    return (
      <div className="card p-4 text-xs text-amber-200/90 border-amber-900/50 bg-amber-950/30">
        No pudimos generar visualizaciones para esta consulta. Prueba con otro indicador o un rango de fechas distinto.
      </div>
    )
  }

  // Encabezado ejecutivo (contexto + KPIs del perfil) e informe adaptado al nivel.
  const header = main ? <DashboardHeader response={response} main={main} layout={layout} /> : null
  const report = economist_analysis ? (
    <AnalystReport response={deferred.response} main={main} />
  ) : deferred.status === 'pending' ? (
    <AnalystReportPending />
  ) : deferred.status === 'error' ? (
    <AnalystReportUnavailable message={deferred.error} />
  ) : null
  const isOverview = metadata.overview === true
  const isComparison = metadata.analysis_type === 'comparison' || (canCompare && !isOverview)

  return (
    <LinkedViewsProvider charts={charts} extent={extent} resetToken={response}>
      <div className="space-y-4">
        {metadata.planner_explanation && (
          <div className="rounded-card border border-bcrp-blue/30 bg-bcrp-blue/10 px-4 py-3">
            <p className="text-xs text-bcrp-dark-text leading-relaxed">
              {sanitizeUserText(metadata.planner_explanation)}
            </p>
          </div>
        )}

        {metadata.period_note && (
          <div className="rounded-card border border-amber-500/30 bg-amber-500/10 px-4 py-3">
            <p className="text-xs text-amber-100/90 leading-relaxed">{metadata.period_note}</p>
          </div>
        )}

        {onChooseAlternative && metadata.alternativas && metadata.alternativas.length > 0 && (
          <div className="rounded-card border border-bcrp-blue/30 bg-bcrp-blue/5 px-4 py-3">
            <p className="text-xs text-bcrp-dark-text/80 leading-relaxed">
              Tu consulta admite varias lecturas. Mostramos la principal; también puedes ver:
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {metadata.alternativas.map(alt => (
                <button
                  key={alt.series[0]}
                  type="button"
                  title={alt.description}
                  onClick={() => onChooseAlternative(alt, metadata.date_from, metadata.date_to)}
                  className="rounded-full border border-bcrp-blue/40 px-3 py-1 text-xs text-bcrp-dark-text hover:bg-bcrp-blue/20 transition-colors"
                >
                  {alt.label}
                </button>
              ))}
            </div>
          </div>
        )}

        {isOverview && (
          <div className="rounded-card border border-bcrp-teal/40 bg-bcrp-teal/10 px-4 py-3">
            <p className="text-xs uppercase tracking-wider text-bcrp-teal font-semibold">
              Vista con varios indicadores
            </p>
            <p className="text-sm text-bcrp-dark-text mt-1 leading-relaxed">
              {allSeries.length} indicadores en pantalla. Explora cada uno en las pestañas y compáralos en el
              gráfico de comparación.
            </p>
          </div>
        )}

        {isComparison && !isOverview && canCompare && (
          <div className="rounded-card border border-bcrp-violet/40 bg-bcrp-violet/10 px-4 py-3">
            <p className="text-xs uppercase tracking-wider text-bcrp-violet font-semibold">
              Comparación de indicadores
            </p>
            <p className="text-sm text-bcrp-dark-text mt-1 leading-relaxed">
              {allSeries.map(s => s.name).join(' · ')}
            </p>
          </div>
        )}

        {/* Ciudadano: primero el informe en palabras simples, luego los KPIs */}
        {layout.reportFirst ? (
          <>
            {report}
            {header}
          </>
        ) : (
          <>
            {header}
            {report}
          </>
        )}

        {/* Explorador: mapa de vistas + línea de tiempo (el periodo filtra todos los gráficos de tiempo) */}
        {(mapItems.length > 1 || (main && main.dates.length >= 3)) && (
          <div className="card px-3 py-2.5 space-y-2.5">
            <AnalysisMap items={mapItems} />
            {main && <TimelineBrush main={main} />}
          </div>
        )}

        <FeaturedCharts charts={featured} />

        {/* Gráfico principal interactivo (serie con más detalle) */}
        {main && <HeroChart main={main} controls={layout.heroControls} />}

        {/* Comparación multi-serie (cuando hay varias series) */}
        {canCompare && <ComparisonChart series={allSeries} />}

        {/* Panel comparativo de brechas percepción-realidad */}
        {canCompare && <PerceptionGapPanel series={allSeries} />}

        {/* Vistas complementarias en pestañas (solo gráficos no destacados) */}
        <SecondaryViews charts={rest} resetKey={response.query_text} />

        {/* Valoración de percepción ciudadana + brecha percepción-realidad */}
        {main && (
          <PerceptionRating
            seriesCode={main.code}
            seriesName={main.name}
            main={main}
            category={metadata.category_label ?? metadata.category}
          />
        )}

        {/* Estado vinculado (periodo / fecha fijada), siempre visible al desplazarse */}
        <LinkedStatusBar />
      </div>
    </LinkedViewsProvider>
  )
}
