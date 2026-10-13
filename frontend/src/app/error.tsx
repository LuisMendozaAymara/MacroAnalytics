'use client'

import { useEffect } from 'react'

/**
 * Límite de errores de la app: si un componente (p. ej. un gráfico) lanza al
 * renderizar, se muestra esto en vez de desmontar toda la página.
 */
export default function AppError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error)
  }, [error])

  return (
    <div className="min-h-[60vh] flex items-center justify-center p-6">
      <div className="card max-w-md w-full px-6 py-5 space-y-3 text-center">
        <p className="card-section-title">Algo salió mal</p>
        <p className="text-sm text-bcrp-dark-muted">
          No pudimos mostrar esta vista. Puedes reintentar; si el problema continúa, cambia la consulta o el
          período.
        </p>
        <button type="button" onClick={reset} className="btn-primary">
          Reintentar
        </button>
      </div>
    </div>
  )
}
