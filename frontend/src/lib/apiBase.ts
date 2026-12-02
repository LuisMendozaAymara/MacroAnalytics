/**
 * Dirección del backend.
 *
 * En el despliegue público el backend corre en el equipo del autor detrás de un túnel cuya URL
 * cambia en cada arranque. La URL vigente se consulta en /api/backend-url (ver
 * src/app/api/backend-url/route.ts); si no hay una publicada se usa NEXT_PUBLIC_API_URL.
 */
const FIJA = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

let pendiente: Promise<string> | null = null

async function resolver(): Promise<string> {
  if (typeof window === 'undefined') return FIJA
  try {
    const res = await fetch('/api/backend-url', { cache: 'no-store' })
    if (res.ok) {
      const { url } = (await res.json()) as { url?: string | null }
      if (url) return url.replace(/\/+$/, '')
    }
  } catch {
    // Sin la ruta (desarrollo local con otro servidor): se usa la dirección fija.
  }
  return FIJA
}

export function apiBase(): Promise<string> {
  if (!pendiente) pendiente = resolver()
  return pendiente
}

/** fetch contra el backend; si la red falla, vuelve a consultar la dirección una vez. */
export async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  const base = await apiBase()
  try {
    return await fetch(`${base}${path}`, init)
  } catch (err) {
    if (init?.signal?.aborted) throw err
    pendiente = null
    const nueva = await apiBase()
    if (nueva === base) throw err
    return fetch(`${nueva}${path}`, init)
  }
}
