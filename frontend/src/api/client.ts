/**
 * The one place that talks to the FastAPI backend. Every request goes through `api()`, which adds
 * the access token, parses the JSON error format ({"error": {"code", "message"}}) and turns network
 * problems into an ApiError with status 0, so callers can tell "server said no" from "no server".
 */

export const API_BASE: string = import.meta.env.VITE_API_URL ?? '/api/v1'

const TOKEN_KEY = 'tiet-token'

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
  /** No answer from the server (offline, backend down, or a static host without the API). */
  get unreachable() {
    return this.status === 0 || this.status >= 500
  }
}

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string | null) => (token ? localStorage.setItem(TOKEN_KEY, token) : localStorage.removeItem(TOKEN_KEY)),
}

interface Options {
  method?: 'GET' | 'POST' | 'DELETE'
  body?: unknown
  signal?: AbortSignal
}

export async function api<T>(path: string, { method = 'GET', body, signal }: Options = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const token = tokenStore.get()
  if (token) headers.Authorization = `Bearer ${token}`

  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal })
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e
    throw new ApiError(0, 'network_error', "Can't reach the server.")
  }

  if (res.status === 204) return undefined as T
  const isJson = res.headers.get('content-type')?.includes('application/json')
  const data: unknown = isJson ? await res.json().catch(() => null) : null
  if (res.ok && isJson) return data as T
  // Not our API at all (e.g. a static host's HTML 404 page): treat it as no backend.
  if (!isJson) throw new ApiError(0, 'no_backend', "Can't reach the server.")

  const err = (data as { error?: { code?: string; message?: string } } | null)?.error
  if (res.status === 401 && token) tokenStore.set(null) // expired or revoked session
  throw new ApiError(res.status, err?.code ?? 'error', err?.message ?? `Request failed (${res.status}).`)
}
