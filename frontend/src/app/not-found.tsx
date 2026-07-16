import Link from 'next/link'

export default function NotFound() {
  return (
    <main className="min-h-screen flex items-center justify-center bg-bcrp-dark-bg text-bcrp-dark-text">
      <div className="text-center space-y-4">
        <h1 className="text-2xl font-semibold">Página no encontrada</h1>
        <p className="text-sm text-bcrp-dark-muted">La ruta solicitada no existe.</p>
        <Link
          href="/"
          className="inline-block text-sm text-bcrp-blue hover:underline border border-bcrp-blue/40 rounded-card px-4 py-2 transition-colors"
        >
          Volver al inicio
        </Link>
      </div>
    </main>
  )
}
