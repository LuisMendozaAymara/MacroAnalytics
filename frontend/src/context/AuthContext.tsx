'use client'

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import {
  AUTH_EXPIRED_EVENT,
  clearAuth,
  clearGuestMode,
  getStoredAuth,
  isGuestMode,
  setGuestMode,
  storeAuth,
  type AuthUser,
} from '@/lib/auth'
import { loginUser, logoutServer, registerUser, fetchAuthMe, AuthVerificationError } from '@/lib/api'

export type AuthMode = 'guest' | 'authenticated'

interface AuthContextValue {
  ready: boolean
  mode: AuthMode
  user: AuthUser | null
  isAuthenticated: boolean
  isGuest: boolean
  isAdmin: boolean
  login: (username: string, password: string) => Promise<void>
  register: (username: string, password: string) => Promise<void>
  enterGuest: () => void
  exitGuestToAuth: () => void
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false)
  const [user, setUser] = useState<AuthUser | null>(null)
  const [mode, setMode] = useState<AuthMode>('guest')
  const [guestSession, setGuestSession] = useState(false)

  useEffect(() => {
    let cancelled = false

    async function bootstrap() {
      const stored = getStoredAuth()
      if (!stored) {
        if (isGuestMode()) {
          if (!cancelled) {
            setGuestSession(true)
            setMode('guest')
          }
        }
        if (!cancelled) setReady(true)
        return
      }

      try {
        const me = await fetchAuthMe()
        const auth: AuthUser = {
          ...stored,
          username: me.username,
          isAdmin: me.isAdmin,
        }
        storeAuth(auth)
        if (!cancelled) {
          setUser(auth)
          setMode('authenticated')
        }
      } catch (err) {
        if (err instanceof AuthVerificationError && err.status === 401) {
          clearAuth()
          if (!cancelled) {
            setUser(null)
            setMode('guest')
          }
        } else if (stored) {
          if (!cancelled) {
            setUser(stored)
            setMode('authenticated')
          }
        } else {
          clearAuth()
          if (!cancelled) {
            setUser(null)
            setMode('guest')
          }
        }
      } finally {
        if (!cancelled) setReady(true)
      }
    }

    void bootstrap()
    return () => {
      cancelled = true
    }
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    const auth = await loginUser(username, password)
    clearGuestMode()
    setGuestSession(false)
    storeAuth(auth)
    setUser(auth)
    setMode('authenticated')
  }, [])

  const register = useCallback(async (username: string, password: string) => {
    const auth = await registerUser(username, password)
    clearGuestMode()
    setGuestSession(false)
    storeAuth(auth)
    setUser(auth)
    setMode('authenticated')
  }, [])

  const enterGuest = useCallback(() => {
    clearAuth()
    setGuestMode()
    setGuestSession(true)
    setUser(null)
    setMode('guest')
  }, [])

  const exitGuestToAuth = useCallback(() => {
    clearGuestMode()
    setGuestSession(false)
    setUser(null)
    setMode('guest')
  }, [])

  const logout = useCallback(() => {
    void logoutServer()
    clearAuth()
    clearGuestMode()
    setGuestSession(false)
    setUser(null)
    setMode('guest')
  }, [])

  useEffect(() => {
    function handleExpired() {
      clearAuth()
      clearGuestMode()
      setGuestSession(false)
      setUser(null)
      setMode('guest')
    }
    window.addEventListener(AUTH_EXPIRED_EVENT, handleExpired)
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, handleExpired)
  }, [])

  useEffect(() => {
    if (!user?.expiresAt) return
    const ms = user.expiresAt - Date.now()
    if (ms <= 0) {
      clearAuth()
      setUser(null)
      setMode('guest')
      return
    }
    const timer = setTimeout(() => {
      clearAuth()
      setUser(null)
      setMode('guest')
    }, ms)
    return () => clearTimeout(timer)
  }, [user?.expiresAt])

  const value = useMemo(
    () => ({
      ready,
      mode,
      user,
      isAuthenticated: mode === 'authenticated' && user !== null,
      isGuest: guestSession && user === null,
      isAdmin: Boolean(user?.isAdmin),
      login,
      register,
      enterGuest,
      exitGuestToAuth,
      logout,
    }),
    [ready, mode, user, guestSession, login, register, enterGuest, exitGuestToAuth, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth debe usarse dentro de AuthProvider')
  }
  return ctx
}
