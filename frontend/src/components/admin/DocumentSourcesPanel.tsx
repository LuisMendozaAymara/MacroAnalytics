'use client'

import { useCallback, useEffect, useState } from 'react'
import {
  fetchDocIngestStatus,
  triggerDocIngest,
  type DocInboxStatus,
  type DocIngestStatus,
} from '@/lib/adminApi'
import { ADMIN_PALETTE } from './theme'
import { KpiTile } from './ui'

/** Cada cuánto se consulta el estado mientras hay una ingesta en curso. */
const POLL_MS = 5000

const ESTADO_FUENTE: Record<string, { label: string; color: string }> = {
  ok: { label: 'Al día', color: ADMIN_PALETTE.green },
  bloqueado: { label: 'Bloqueada', color: ADMIN_PALETTE.red },
  sin_resultados: { label: 'Sin enlaces', color: ADMIN_PALETTE.amber },
  error: { label: 'Error', color: ADMIN_PALETTE.red },
}

function fecha(iso: string | null | undefined): string {
  return iso ? iso.slice(0, 16).replace('T', ' ') : '—'
}

/** Carpeta de entrada: PDF descargados a mano que la ingesta procesa sola. */
function InboxSection({ inbox }: { inbox: DocInboxStatus }) {
  if (inbox.error) {
    return (
      <p className="text-xs" style={{ color: ADMIN_PALETTE.amber }}>
        Carpeta de entrada no disponible: {inbox.error}
      </p>
    )
  }
  const procesados = inbox.procesados_ultima ?? []
  const duplicados = inbox.duplicados_ultima ?? []
  return (
    <div className="rounded-md border p-3 space-y-2 text-xs" style={{ borderColor: ADMIN_PALETTE.border }}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-[10px] uppercase tracking-widest" style={{ color: ADMIN_PALETTE.muted }}>
          Carpeta de entrada (descarga manual)
        </p>
        <span className="font-mono text-[10px] break-all" style={{ color: ADMIN_PALETTE.muted }}>
          {inbox.directorio}
        </span>
      </div>
      <p style={{ color: ADMIN_PALETTE.muted }}>
        Deje ahí los PDF que el sistema no puede descargar (Reporte de Inflación, notas del Programa Monetario
        del BCRP). La próxima actualización los valida, clasifica e indexa; máximo {inbox.max_mb} MB por archivo.
      </p>
      <p style={{ color: ADMIN_PALETTE.text }}>
        Pendientes: <span className="tabular-nums">{inbox.pendientes.length}</span>
        {' · '}Procesados en la última ejecución: <span className="tabular-nums">{procesados.length}</span>
        {duplicados.length > 0 && ` (${duplicados.length} duplicados omitidos)`}
        {' · '}Rechazados: <span className="tabular-nums">{inbox.rechazados.length}</span>
      </p>
      {inbox.pendientes.length > 0 && (
        <p className="break-words" style={{ color: ADMIN_PALETTE.muted }}>
          En espera: {inbox.pendientes.slice(0, 10).join(', ')}
          {inbox.pendientes.length > 10 && '…'}
        </p>
      )}
      {procesados.length > 0 && (
        <ul className="space-y-0.5 list-disc pl-5 break-words" style={{ color: ADMIN_PALETTE.text }}>
          {procesados.map(p => (
            <li key={p.archivo}>
              {p.titulo || p.archivo}{' '}
              <span style={{ color: ADMIN_PALETTE.muted }}>
                ({p.doc_type}
                {p.periodo ? `, ${p.periodo}` : ''}, {p.fragmentos} fragmentos)
              </span>
            </li>
          ))}
        </ul>
      )}
      {inbox.rechazados.length > 0 && (
        <ul className="space-y-0.5 list-disc pl-5 break-words">
          {inbox.rechazados.slice(0, 20).map(r => (
            <li key={r.archivo}>
              <span style={{ color: ADMIN_PALETTE.red }}>{r.archivo}</span>
              <span style={{ color: ADMIN_PALETTE.muted }}> — {r.motivo}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * Documentos oficiales del informe (BCRP, INEI): estado de la ingesta automática, botón
 * para lanzarla ahora y resultado de la última ejecución (nuevos, errores y costo).
 */
export default function DocumentSourcesPanel() {
  const [status, setStatus] = useState<DocIngestStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  const load = useCallback(async () => {
    try {
      setStatus(await fetchDocIngestStatus())
      setError(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo leer el estado de las fuentes')
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!status?.en_curso) return
    const id = window.setInterval(load, POLL_MS)
    return () => window.clearInterval(id)
  }, [status?.en_curso, load])

  const run = async () => {
    setSending(true)
    try {
      const r = await triggerDocIngest()
      setStatus(r.estado)
      if (!r.started) setError('Ya hay una actualización en curso.')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo lanzar la actualización')
    } finally {
      setSending(false)
    }
  }

  const last = status?.ultima
  const fuentes = last?.fuentes ?? {}
  const manifestSources = status?.manifiesto.fuentes ?? {}
  const ids = Array.from(new Set([...Object.keys(manifestSources), ...Object.keys(fuentes)])).sort()

  return (
    <div
      className="rounded-lg border p-4 space-y-4"
      style={{ background: ADMIN_PALETTE.panel, borderColor: ADMIN_PALETTE.border }}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[10px] uppercase tracking-widest" style={{ color: ADMIN_PALETTE.muted }}>
            Fuentes documentales oficiales
          </p>
          <p className="text-xs mt-1" style={{ color: ADMIN_PALETTE.muted }}>
            Reporte de Inflación y notas del BCRP, informes técnicos del INEI. Se descubren en las páginas
            índice oficiales y solo se descargan e indexan los documentos nuevos o cambiados.
          </p>
        </div>
        <button
          type="button"
          onClick={run}
          disabled={sending || status?.en_curso}
          className="px-3 py-1.5 rounded-md text-xs font-medium border disabled:opacity-50"
          style={{ borderColor: ADMIN_PALETTE.blue, color: ADMIN_PALETTE.blue }}
        >
          {status?.en_curso ? 'Actualizando…' : 'Actualizar ahora'}
        </button>
      </div>

      {error && (
        <p className="text-xs" style={{ color: ADMIN_PALETTE.amber }}>
          {error}
        </p>
      )}

      {status && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <KpiTile
            label="Documentos indexados"
            value={status.manifiesto.por_estado.indexado ?? 0}
            sub={`${status.manifiesto.documentos} en el manifiesto`}
          />
          <KpiTile
            label="Última ejecución"
            value={last ? `${last.nuevos.length} nuevos` : '—'}
            sub={last ? `${fecha(last.fin)} · ${last.motivo}` : 'Aún no se ejecutó'}
            accent={last && !last.ok ? ADMIN_PALETTE.red : ADMIN_PALETTE.text}
          />
          <KpiTile
            label="Costo última ejecución"
            value={last ? `$${last.costo_usd.toFixed(4)}` : '—'}
            sub={`tope $${status.max_usd_por_ejecucion.toFixed(2)} por ejecución`}
            accent={last?.presupuesto_agotado ? ADMIN_PALETTE.amber : ADMIN_PALETTE.text}
          />
          <KpiTile
            label="Próxima ejecución"
            value={status.intervalo_horas > 0 ? fecha(status.proxima) : 'Desactivada'}
            sub={status.intervalo_horas > 0 ? `cada ${status.intervalo_horas} h` : 'DOC_INGEST_INTERVAL_HOURS = 0'}
          />
        </div>
      )}

      {ids.length > 0 && (
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-[10px] uppercase tracking-wider" style={{ color: ADMIN_PALETTE.muted }}>
              <th className="py-1.5 pr-3">Fuente</th>
              <th className="py-1.5 pr-3">Estado</th>
              <th className="py-1.5 pr-3">Candidatos</th>
              <th className="py-1.5 pr-3">Nuevos</th>
              <th className="py-1.5">Detalle</th>
            </tr>
          </thead>
          <tbody>
            {ids.map(id => {
              const run = fuentes[id]
              const estado = run?.estado ?? manifestSources[id]?.estado ?? '—'
              const tone = ESTADO_FUENTE[estado] ?? { label: estado, color: ADMIN_PALETTE.muted }
              return (
                <tr key={id} className="border-t align-top" style={{ borderColor: ADMIN_PALETTE.border }}>
                  <td className="py-1.5 pr-3 font-mono">{id}</td>
                  <td className="py-1.5 pr-3" style={{ color: tone.color }}>
                    {tone.label}
                  </td>
                  <td className="py-1.5 pr-3 tabular-nums">{run?.candidatos ?? manifestSources[id]?.candidatos ?? '—'}</td>
                  <td className="py-1.5 pr-3 tabular-nums">{run?.nuevos ?? '—'}</td>
                  <td className="py-1.5 break-words" style={{ color: ADMIN_PALETTE.muted }}>
                    {run?.detalle ?? manifestSources[id]?.detalle ?? ''}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}

      {status?.entrada && <InboxSection inbox={status.entrada} />}

      {last && last.errores.length > 0 && (
        <details className="text-xs" style={{ color: ADMIN_PALETTE.muted }}>
          <summary className="cursor-pointer" style={{ color: ADMIN_PALETTE.amber }}>
            {last.errores.length} errores en la última ejecución
          </summary>
          <ul className="mt-2 space-y-1 list-disc pl-5 break-words">
            {last.errores.slice(0, 30).map(e => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
