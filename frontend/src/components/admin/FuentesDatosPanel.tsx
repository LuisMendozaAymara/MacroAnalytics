'use client'

import { useCallback, useEffect, useState } from 'react'
import {
  actualizarFuentesDatos,
  fetchFuentesDatosEstado,
  type FuentesDatosEstado,
} from '@/lib/fuentesDatosApi'
import { ADMIN_PALETTE } from './theme'
import { KpiTile } from './ui'

const PROVEEDORES: { id: string; label: string }[] = [
  { id: 'WB', label: 'Banco Mundial' },
  { id: 'IMF', label: 'FMI' },
  { id: 'MEF', label: 'MEF' },
  { id: 'INEI', label: 'INEI' },
]

function fecha(iso?: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString('es-PE', { dateStyle: 'medium', timeStyle: 'short' })
}

function usd(v?: number): string {
  return v == null ? '—' : `$${v.toFixed(4)}`
}

/**
 * Panel «Fuentes de datos»: catálogos del Banco Mundial, el FMI, el MEF y el INEI
 * (actualización automática programada), con la última corrida, conteos, errores, costo y
 * la próxima corrida; permite lanzar una actualización ahora. Componente aparte del panel
 * de documentos para no mezclar cambios.
 */
export default function FuentesDatosPanel() {
  const [estado, setEstado] = useState<FuentesDatosEstado | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  const cargar = useCallback(async () => {
    try {
      setEstado(await fetchFuentesDatosEstado())
      setError(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo leer el estado')
    }
  }, [])

  useEffect(() => {
    cargar()
  }, [cargar])

  // Mientras hay una corrida en curso, se consulta el estado cada 5 s.
  useEffect(() => {
    if (!estado?.en_curso) return
    const id = setInterval(cargar, 5000)
    return () => clearInterval(id)
  }, [estado?.en_curso, cargar])

  const actualizar = async (proveedores?: string[]) => {
    setEnviando(true)
    setAviso(null)
    try {
      const r = await actualizarFuentesDatos(proveedores)
      setAviso(r.lanzada ? 'Actualización en curso…' : r.motivo ?? 'No se lanzó la actualización.')
      await cargar()
    } catch (e) {
      setAviso(e instanceof Error ? e.message : 'Error al lanzar la actualización')
    } finally {
      setEnviando(false)
    }
  }

  if (error) {
    return <p className="text-sm" style={{ color: ADMIN_PALETTE.red }}>{error}</p>
  }
  if (!estado) {
    return <p className="text-sm" style={{ color: ADMIN_PALETTE.muted }}>Cargando estado de las fuentes…</p>
  }

  const ultima = estado.ultima_corrida
  const porProveedor = estado.catalogo.por_proveedor ?? {}

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={enviando || estado.en_curso}
          onClick={() => actualizar()}
          className="px-3 py-1.5 rounded text-xs font-medium disabled:opacity-50"
          style={{ background: `${ADMIN_PALETTE.blue}22`, color: ADMIN_PALETTE.blue, border: `1px solid ${ADMIN_PALETTE.blue}55` }}
        >
          {estado.en_curso ? 'Actualizando…' : 'Actualizar todo ahora'}
        </button>
        {PROVEEDORES.map(p => (
          <button
            key={p.id}
            type="button"
            disabled={enviando || estado.en_curso}
            onClick={() => actualizar([p.id])}
            className="px-2 py-1 rounded text-[11px] disabled:opacity-50"
            style={{ color: ADMIN_PALETTE.muted, border: `1px solid ${ADMIN_PALETTE.border}` }}
          >
            {p.label}
          </button>
        ))}
        {aviso && <span className="text-xs" style={{ color: ADMIN_PALETTE.amber }}>{aviso}</span>}
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <KpiTile label="Indicadores en catálogo" value={estado.catalogo.indicadores} sub={`${estado.catalogo.paises} países`} accent={ADMIN_PALETTE.blue} />
        <KpiTile
          label="Actualización programada"
          value={estado.programada ? `cada ${estado.intervalo_horas} h` : 'desactivada'}
          sub={`Próxima: ${fecha(estado.proxima_corrida)}`}
          accent={ADMIN_PALETTE.teal}
        />
        <KpiTile
          label="Última corrida"
          value={ultima ? (ultima.ok ? 'correcta' : 'con errores') : '—'}
          sub={ultima ? `${fecha(ultima.fin ?? ultima.inicio)} · ${ultima.disparador}` : 'sin corridas'}
          accent={ultima?.ok ? ADMIN_PALETTE.green : ADMIN_PALETTE.amber}
        />
        <KpiTile
          label="Costo última corrida"
          value={usd(ultima?.costo_usd?.total)}
          sub={`Tope embeddings ${usd(estado.tope_embeddings_usd)}`}
          accent={ADMIN_PALETTE.purple}
        />
      </div>

      <div className="rounded-lg border overflow-hidden" style={{ borderColor: ADMIN_PALETTE.border }}>
        <table className="w-full text-xs">
          <thead style={{ background: ADMIN_PALETTE.panel }}>
            <tr className="text-left uppercase" style={{ color: ADMIN_PALETTE.muted }}>
              <th className="p-2">Proveedor</th>
              <th className="p-2">Indicadores</th>
              <th className="p-2">Nuevos</th>
              <th className="p-2">Cambiados</th>
              <th className="p-2">Eliminados</th>
              <th className="p-2">Catálogo generado</th>
              <th className="p-2">Errores / motivo</th>
            </tr>
          </thead>
          <tbody>
            {PROVEEDORES.map(p => {
              const run = ultima?.proveedores?.[p.id]
              const motivo = (run?.stats?.motivo as string | undefined) || ''
              const errores = run?.errores ?? []
              return (
                <tr key={p.id} className="border-t" style={{ borderColor: ADMIN_PALETTE.border }}>
                  <td className="p-2 font-medium">{p.label}</td>
                  <td className="p-2 tabular-nums">{porProveedor[p.id] ?? 0}</td>
                  <td className="p-2 tabular-nums">{run?.nuevos ?? '—'}</td>
                  <td className="p-2 tabular-nums">{run?.cambiados ?? '—'}</td>
                  <td className="p-2 tabular-nums">{run?.eliminados ?? '—'}</td>
                  <td className="p-2 whitespace-nowrap">{fecha(estado.catalogo.generado?.[p.id])}</td>
                  <td className="p-2 max-w-[360px]" style={{ color: errores.length ? ADMIN_PALETTE.red : ADMIN_PALETTE.muted }}>
                    {errores.length ? errores.slice(0, 2).join(' · ') : run?.conservado ? 'catálogo anterior conservado' : motivo || '—'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {estado.historial.length > 0 && (
        <div className="rounded-lg border overflow-hidden" style={{ borderColor: ADMIN_PALETTE.border }}>
          <p className="p-3 text-[10px] uppercase tracking-widest border-b" style={{ borderColor: ADMIN_PALETTE.border, color: ADMIN_PALETTE.muted }}>
            Historial de corridas
          </p>
          <table className="w-full text-xs">
            <tbody>
              {estado.historial.map(h => (
                <tr key={h.inicio} className="border-t" style={{ borderColor: ADMIN_PALETTE.border }}>
                  <td className="p-2 whitespace-nowrap" style={{ color: ADMIN_PALETTE.muted }}>{fecha(h.inicio)}</td>
                  <td className="p-2">{h.disparador}</td>
                  <td className="p-2" style={{ color: h.ok ? ADMIN_PALETTE.green : ADMIN_PALETTE.amber }}>{h.ok ? 'correcta' : 'con errores'}</td>
                  <td className="p-2 tabular-nums">
                    {Object.entries(h.por_proveedor ?? {}).map(([k, v]) => `${k} ${v}`).join(' · ')}
                  </td>
                  <td className="p-2 tabular-nums">{usd(h.costo_usd?.total)}</td>
                  <td className="p-2 tabular-nums">{h.ms != null ? `${(h.ms / 1000).toFixed(1)} s` : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
