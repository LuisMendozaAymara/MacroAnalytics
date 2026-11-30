'use client'

import { useState } from 'react'
import { useAuth } from '@/context/AuthContext'
import { friendlyApiError } from '@/lib/userText'

type Tab = 'login' | 'register'

export default function AuthScreen() {
  const { login, register, enterGuest } = useAuth()
  const [tab, setTab] = useState<Tab>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      if (tab === 'login') {
        await login(username, password)
      } else {
        await register(username, password)
      }
    } catch (err: unknown) {
      setError(friendlyApiError(err instanceof Error ? err.message : 'No se pudo completar la operación'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex flex-col items-center justify-center overflow-hidden bg-bcrp-dark-bg">
      <div className="absolute inset-0 flex items-center justify-center pointer-events-none" aria-hidden>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="/logo.png"
          alt=""
          className="w-[min(92vw,720px)] h-[min(75vh,620px)] object-contain opacity-[0.14] select-none"
        />
      </div>

      <div className="absolute inset-0 bg-gradient-to-b from-bcrp-dark-bg/40 via-bcrp-dark-bg/75 to-bcrp-dark-bg pointer-events-none" />

      <div className="relative z-10 w-full max-w-md px-6 pointer-events-auto">
        <div className="text-center mb-8">
          <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-bcrp-dark-muted">
            Proyecto académico · no oficial
          </p>
          <h1 className="font-display text-2xl sm:text-3xl font-semibold text-bcrp-blue mt-4 leading-tight tracking-tight">
            MacroAnalytics
          </h1>
          <p className="text-sm text-bcrp-dark-muted mt-3 leading-relaxed">
            Consulta, visualiza e interpreta datos oficiales del BCRP
          </p>
          <p className="text-[11px] text-bcrp-dark-subtle mt-2 leading-relaxed">
            Tesis de Ingeniería de Sistemas (UNMSM). No es un producto del Banco Central de Reserva del Perú.
          </p>
        </div>

        <div className="card p-6 space-y-5 relative z-10">
          <div className="flex rounded-card border border-bcrp-dark-border overflow-hidden">
            <button
              type="button"
              onClick={() => {
                setTab('login')
                setUsername('')
                setPassword('')
              }}
              className={`flex-1 py-2 text-sm font-medium transition-colors ${
                tab === 'login'
                  ? 'bg-bcrp-blue text-white'
                  : 'bg-bcrp-dark-elevated text-bcrp-dark-muted hover:text-bcrp-dark-text'
              }`}
            >
              Iniciar sesión
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('register')
                setUsername('')
                setPassword('')
              }}
              className={`flex-1 py-2 text-sm font-medium transition-colors ${
                tab === 'register'
                  ? 'bg-bcrp-blue text-white'
                  : 'bg-bcrp-dark-elevated text-bcrp-dark-muted hover:text-bcrp-dark-text'
              }`}
            >
              Registrarse
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="username" className="label-field">
                Usuario
              </label>
              <input
                id="username"
                type="text"
                value={username}
                onChange={e => setUsername(e.target.value)}
                autoComplete="username"
                required
                className="input-field"
              />
            </div>

            <div>
              <label htmlFor="password" className="label-field">
                Contraseña
              </label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                autoComplete={tab === 'login' ? 'current-password' : 'new-password'}
                required
                className="input-field"
              />
            </div>

            {error && (
              <p
                className="text-xs text-red-300 bg-red-950/30 border border-red-900/50 rounded-card px-3 py-2"
                role="alert"
              >
                {friendlyApiError(error)}
              </p>
            )}

            <button type="submit" disabled={loading} className="btn-primary">
              {loading ? 'Procesando…' : tab === 'login' ? 'Entrar' : 'Crear cuenta'}
            </button>
          </form>

          <div className="relative flex items-center gap-3 py-1">
            <div className="flex-1 h-px bg-bcrp-dark-border" />
            <span className="text-[10px] text-bcrp-dark-subtle uppercase tracking-wider">o</span>
            <div className="flex-1 h-px bg-bcrp-dark-border" />
          </div>

          <button
            type="button"
            onClick={enterGuest}
            className="w-full py-2.5 text-sm font-medium rounded-card border border-bcrp-dark-border text-bcrp-dark-muted hover:text-bcrp-dark-text hover:border-bcrp-blue/50 transition-colors"
          >
            Entrar como invitado
          </button>

          <p className="text-[10px] text-bcrp-dark-subtle text-center leading-relaxed">
            {tab === 'login'
              ? 'Inicia sesión para consultas en lenguaje natural, historial y biblioteca.'
              : 'Crea una cuenta para desbloquear todas las funciones de la plataforma.'}
          </p>
          <p className="text-[10px] text-bcrp-dark-subtle text-center leading-relaxed">
            Modo invitado: consulta guiada de indicadores sin registro.
          </p>
        </div>
      </div>
    </div>
  )
}
