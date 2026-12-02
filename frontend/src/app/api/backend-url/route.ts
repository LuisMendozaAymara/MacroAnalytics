/**
 * URL vigente del backend publicada en un gist (BACKEND_URL_GIST = "usuario/id").
 *
 * backend/start_publico.ps1 la escribe en el archivo backend.json del gist cada vez que abre el
 * túnel. Se lee primero por la API de GitHub, que refleja el cambio al instante, y si falla, por
 * la copia raw, que puede tardar unos minutos en actualizarse.
 */
const URL_VALIDA = /^https:\/\/[a-z0-9-]+(\.[a-z0-9-]+)+$/i

export const dynamic = 'force-dynamic'

function respuesta(url: string | null) {
  return Response.json({ url }, { headers: { 'Cache-Control': 'public, s-maxage=30, stale-while-revalidate=30' } })
}

function extraer(texto: string | undefined): string | null {
  try {
    const url = JSON.parse(texto ?? '').url
    return typeof url === 'string' && URL_VALIDA.test(url) ? url : null
  } catch {
    return null
  }
}

export async function GET() {
  const fija = process.env.NEXT_PUBLIC_API_URL ?? null
  const gist = process.env.BACKEND_URL_GIST
  if (!gist || !gist.includes('/')) return respuesta(fija)
  const [usuario, id] = gist.split('/')

  try {
    const res = await fetch(`https://api.github.com/gists/${id}`, {
      headers: { Accept: 'application/vnd.github+json' },
      next: { revalidate: 60 },
    })
    if (res.ok) {
      const datos = await res.json()
      const url = extraer(datos?.files?.['backend.json']?.content)
      if (url) return respuesta(url)
    }
  } catch {
    // Se intenta la copia raw.
  }
  try {
    const res = await fetch(`https://gist.githubusercontent.com/${usuario}/${id}/raw/backend.json`, {
      next: { revalidate: 60 },
    })
    if (res.ok) {
      const url = extraer(await res.text())
      if (url) return respuesta(url)
    }
  } catch {
    // Se usa la dirección fija.
  }
  return respuesta(fija)
}
