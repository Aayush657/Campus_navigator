import { useCallback, useEffect, useState } from 'react'
import { api, ApiError, tokenStore } from './client'
import type { User } from './types'

export type BackendStatus = 'checking' | 'online' | 'offline'

/**
 * Asks /health until the backend answers. Free hosting puts the backend to sleep and it can take a
 * minute to wake, so after a failed check the app works offline (onDown) and keeps asking every few
 * seconds; when an answer comes, onUp switches it to the server. Returns a function that stops asking.
 */
export function watchBackend(onUp: () => unknown, onDown: () => void, { retries = 24, delayMs = 5000, timeoutMs = 5000 } = {}) {
  let stopped = false
  let timer: ReturnType<typeof setTimeout> | undefined
  const check = async (attempt: number) => {
    try {
      await api('/health', { signal: AbortSignal.timeout(timeoutMs) })
    } catch {
      if (stopped) return
      onDown()
      if (attempt < retries) timer = setTimeout(() => void check(attempt + 1), delayMs)
      return
    }
    if (!stopped) await onUp()
  }
  void check(1)
  return () => {
    stopped = true
    clearTimeout(timer)
  }
}

/**
 * Whether the backend is reachable, and who is signed in. Account features are only shown when the
 * backend is online, so there are never buttons that can't work.
 */
export function useSession() {
  const [status, setStatus] = useState<BackendStatus>('checking')
  const [user, setUser] = useState<User | null>(null)

  const loadUser = useCallback(async () => {
    if (!tokenStore.get()) return setUser(null)
    try {
      setUser(await api<User>('/auth/me'))
    } catch {
      setUser(null) // expired token: client.ts already forgot it
    }
  }, [])

  useEffect(() => {
    let active = true
    const stop = watchBackend(
      async () => {
        await loadUser() // before "online", so the first route request already knows who is signed in
        if (active) setStatus('online')
      },
      () => setStatus('offline'),
    )
    return () => {
      active = false
      stop()
    }
  }, [loadUser])

  const login = async (email: string, password: string) => {
    const t = await api<{ access_token: string }>('/auth/login', { method: 'POST', body: { email, password } })
    tokenStore.set(t.access_token)
    await loadUser()
  }
  const register = async (email: string, password: string, displayName: string) => {
    await api<User>('/auth/register', { method: 'POST', body: { email, password, display_name: displayName } })
    await login(email, password)
  }
  const logout = () => {
    tokenStore.set(null)
    setUser(null)
  }
  /** Call after a 401 from any request: the session has ended. */
  const handleError = useCallback((e: unknown): string => {
    if (e instanceof ApiError && e.status === 401) setUser(null)
    return e instanceof Error ? e.message : 'Something went wrong.'
  }, [])

  return { status, user, login, register, logout, handleError }
}

export type Session = ReturnType<typeof useSession>
