'use client'

import { useEffect, useState } from 'react'
import type { QueryResponse } from '@/types'
import { fetchDeferredReport, mergeDeferredReport } from '@/lib/api'

export type DeferredReportStatus = 'none' | 'pending' | 'ready' | 'error'

interface ReportState {
  queryId: string
  merged?: QueryResponse
  error?: string
}

/**
 * Informe del analista diferido: si la respuesta trae metadata.report pendiente, lo pide a
 * GET /query/{id}/report y devuelve la respuesta con el informe incorporado. Los gráficos no
 * esperan al informe. Se cancela al cambiar de consulta o desmontar el panel.
 */
export function useDeferredReport(response: QueryResponse): {
  response: QueryResponse
  status: DeferredReportStatus
  error?: string
} {
  const info = response.metadata.report
  const queryId =
    info?.mode === 'deferred' && info.status === 'pending' && !response.economist_analysis
      ? info.query_id
      : null
  const [state, setState] = useState<ReportState | null>(null)

  useEffect(() => {
    if (!queryId) return
    const ctrl = new AbortController()
    fetchDeferredReport(queryId, ctrl.signal)
      .then(report => {
        if (ctrl.signal.aborted) return
        if (report.status === 'ready') {
          setState({ queryId, merged: mergeDeferredReport(response, report) })
        } else {
          setState({
            queryId,
            error: report.error ?? 'No se pudo generar el informe. Los gráficos y los datos siguen siendo válidos.',
          })
        }
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return
        setState({
          queryId,
          error: e instanceof Error ? e.message : 'No se pudo obtener el informe del analista.',
        })
      })
    return () => ctrl.abort()
  }, [queryId, response])

  if (!queryId) {
    if (info?.mode === 'deferred' && info.status === 'error') {
      return { response, status: 'error', error: 'No se pudo generar el informe.' }
    }
    return { response, status: 'none' }
  }
  const current = state?.queryId === queryId ? state : null
  if (current?.merged) return { response: current.merged, status: 'ready' }
  if (current?.error) return { response, status: 'error', error: current.error }
  return { response, status: 'pending' }
}
