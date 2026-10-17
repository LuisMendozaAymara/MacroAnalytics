'use client'

import { useMemo } from 'react'
import { QueryResponse } from '@/types'
import { sanitizeUserText } from '@/lib/userText'
import DashboardHeader from './DashboardHeader'
import HeroChart from './HeroChart'
import ComparisonChart from './ComparisonChart'
import SecondaryViews from './SecondaryViews'
import PerceptionRating from './PerceptionRating'
import PerceptionGapPanel from './PerceptionGapPanel'
import AnalystReport from './AnalystReport'
import FeaturedCharts from './FeaturedCharts'
import { extractAllSeries, extractMainSeries } from '@/lib/seriesAnalytics'
import { splitFeatured } from '@/lib/chartPickers'
import { useLearningProfile } from '@/context/LearningProfileContext'
import { timeExtent, toTimeRows } from '@/lib/chartTheme'
import { LinkedViewsProvider } from './charts/LinkedViewsContext'
import LinkedStatusBar from './charts/LinkedStatusBar'
import TimelineBrush from './charts/TimelineBrush'

interface Props {
  response: QueryResponse
}

export default function MultiResultPanel({ response }: Props) {
  const { charts, economist_analysis, metadata } = response
  // Memoizadas por respuesta: evitan recalcular (y dar nuevas identidades a) las
  // series en cada render, lo que reiniciaría los useMemo de los gráficos hijos.
  const main = useMemo(() => extractMainSeries(response), [response])
  const allSeries = useMemo(() => extractAllSeries(response), [response])
  // Destacados (marcados por el backend) y el resto, sin repetir gráficos.
  const { featured, rest } = useMemo(() => splitFeatured(response.charts ?? []), [response.charts])
  const { layout } = useLearningProfile().info
  // Extensión de la serie principal: acota la ventana temporal compartida.
  const extent = useMemo(
    () => (main && main.dates.length > 0 ? timeExtent(toTimeRows(main.dates, main.values)) : null),
    [main],
  )

  if (!charts?.length) {
    return (
      <div className="card p-4 text-xs text-amber-200/90 border-amber-900/50 bg-amber-950/30">
        No pudimos generar visualizaciones para esta consulta. Prueba con otro indicador o un rango de fechas distinto.
      </div>
    )
  }

  const canCompare = allSeries.length >= 2

  // Encabezado ejecutivo (contexto + KPIs del perfil) e informe adaptado al nivel.
  const header = main ? <DashboardHeader response={response} main={main} layout={layout} /> : null
  const report = economist_analysis ? <AnalystReport response={response} main={main} /> : null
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

      {/* Línea de tiempo: el periodo elegido filtra todos los gráficos de tiempo */}
      {main && (
        <div className="card px-3 py-2.5">
          <TimelineBrush main={main} />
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

      {/* Estado vinculado (periodo / fecha fijada), siempre visible */}
      <LinkedStatusBar />
    </div>
    </LinkedViewsProvider>
  )
}
