import { getAuthHeaders } from '@/lib/auth'

const BASE = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

/** Resumen de un proveedor en una corrida de actualización de catálogos. */
export interface FuenteCorridaProveedor {
  ok?: boolean
  incluidos?: number
  previos?: number
  nuevos?: number
  cambiados?: number
  eliminados?: number
  conservado?: boolean
  errores?: string[]
  ms?: number
  stats?: Record<string, unknown>
}

export interface FuentesCorrida {
  inicio: string
  fin?: string
  disparador: string
  ok?: boolean
  ms?: number
  errores?: string[]
  por_proveedor?: Record<string, number>
  costo_usd?: { embeddings?: number; llm?: number; total?: number }
  proveedores?: Record<string, FuenteCorridaProveedor>
  indice_denso?: Record<string, unknown>
}

/** Cuerpo de GET /admin/fuentes-datos/estado. */
export interface FuentesDatosEstado {
  en_curso: boolean
  en_curso_desde?: string | null
  intervalo_horas: number
  programada: boolean
  proxima_corrida?: string | null
  tope_embeddings_usd: number
  catalogo: {
    indicadores: number
    por_proveedor: Record<string, number>
    paises: number
    generado: Record<string, string>
  }
  ultima_corrida?: FuentesCorrida | null
  historial: FuentesCorrida[]
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...getAuthHeaders(), ...init?.headers },
    cache: 'no-store',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error de administración' }))
    throw new Error(typeof err.detail === 'string' ? err.detail : 'Acceso denegado o error del servidor')
  }
  return res.json()
}

export function fetchFuentesDatosEstado(): Promise<FuentesDatosEstado> {
  return call('/admin/fuentes-datos/estado')
}

export function actualizarFuentesDatos(
  proveedores?: string[],
): Promise<{ ok: boolean; lanzada: boolean; motivo?: string; mensaje?: string }> {
  return call('/admin/fuentes-datos/actualizar', {
    method: 'POST',
    body: JSON.stringify(proveedores && proveedores.length ? { proveedores } : {}),
  })
}
