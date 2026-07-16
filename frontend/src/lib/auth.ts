const TOKEN_KEY = 'macroanalytics_auth_token'
const USER_KEY = 'macroanalytics_auth_user'
const EXP_KEY = 'macroanalytics_auth_exp'
const GUEST_KEY = 'macroanalytics_guest_mode'

export const AUTH_EXPIRED_EVENT = 'macroanalytics:auth-expired'

export interface AuthUser {
  username: string
  token: string
  /** Marca de tiempo (ms epoch) en que expira la sesión. */
  expiresAt?: number
  isAdmin?: boolean
}

export function getStoredAuth(): AuthUser | null {
  if (typeof window === 'undefined') return null
  const token = localStorage.getItem(TOKEN_KEY)
  const username = localStorage.getItem(USER_KEY)
  const expRaw = localStorage.getItem(EXP_KEY)
  if (!token || !username) return null

  const expiresAt = expRaw ? Number(expRaw) : undefined
  if (expiresAt && Date.now() >= expiresAt) {
    clearAuth()
    return null
  }
  return { token, username, expiresAt }
}

export function storeAuth(user: AuthUser): void {
  localStorage.setItem(TOKEN_KEY, user.token)
  localStorage.setItem(USER_KEY, user.username)
  if (user.expiresAt) {
    localStorage.setItem(EXP_KEY, String(user.expiresAt))
  } else {
    localStorage.removeItem(EXP_KEY)
  }
}

export function clearAuth(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
  localStorage.removeItem(EXP_KEY)
}

export function isGuestMode(): boolean {
  if (typeof window === 'undefined') return false
  return sessionStorage.getItem(GUEST_KEY) === '1'
}

export function setGuestMode(): void {
  sessionStorage.setItem(GUEST_KEY, '1')
}

export function clearGuestMode(): void {
  sessionStorage.removeItem(GUEST_KEY)
}

export function getAuthHeaders(): Record<string, string> {
  const auth = getStoredAuth()
  if (!auth) return {}
  return { Authorization: `Bearer ${auth.token}` }
}

/** Notifica a la app que la sesión expiró o fue rechazada (para cerrar sesión). */
export function notifyAuthExpired(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT))
  }
}
