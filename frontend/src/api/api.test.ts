import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import campus from '../data/campus.json'
import { buildNetwork } from '../lib/network'
import type { CampusData, LatLng } from '../lib/types'
import { api, ApiError, tokenStore } from './client'
import { planRoute } from './routing'
import { watchBackend } from './session'
import type { RouteOption, RouteResponse } from './types'

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
const apiError = (status: number, code: string, message: string) => json({ error: { code, message, details: null } }, status)

let fetchMock: ReturnType<typeof vi.fn>
beforeEach(() => {
  const store = new Map<string, string>()
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
    removeItem: (k: string) => void store.delete(k),
  })
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('api client', () => {
  it('sends JSON with the stored token and returns the parsed body', async () => {
    tokenStore.set('abc')
    fetchMock.mockResolvedValue(json({ id: 1 }))
    expect(await api('/saved-routes', { method: 'POST', body: { name: 'x' } })).toEqual({ id: 1 })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/saved-routes')
    expect(init.headers).toEqual({ 'Content-Type': 'application/json', Authorization: 'Bearer abc' })
    expect(init.body).toBe('{"name":"x"}')
  })

  it('turns the error envelope into an ApiError the caller can show', async () => {
    fetchMock.mockResolvedValue(apiError(409, 'email_taken', 'That email is already registered.'))
    const err = await api('/auth/register', { method: 'POST', body: {} }).catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 409, code: 'email_taken', message: 'That email is already registered.', unreachable: false })
  })

  it('forgets the token when the server says it is no longer valid', async () => {
    tokenStore.set('expired')
    fetchMock.mockResolvedValue(apiError(401, 'invalid_token', 'Please sign in again.'))
    await expect(api('/auth/me')).rejects.toThrow('Please sign in again.')
    expect(tokenStore.get()).toBeNull()
  })

  it('treats no answer, a server error or a non-API page as an unreachable backend', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    await expect(api('/health')).rejects.toMatchObject({ status: 0, unreachable: true })
    fetchMock.mockResolvedValueOnce(apiError(503, 'database_unavailable', 'Try again shortly.'))
    await expect(api('/health')).rejects.toMatchObject({ status: 503, unreachable: true })
    fetchMock.mockResolvedValueOnce(new Response('<html>Not found</html>', { status: 404, headers: { 'content-type': 'text/html' } }))
    await expect(api('/health')).rejects.toMatchObject({ code: 'no_backend', unreachable: true })
  })

  it('returns nothing for 204 No Content', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))
    expect(await api('/saved-routes/1', { method: 'DELETE' })).toBeUndefined()
  })
})

describe('planRoute', () => {
  const net = buildNetwork(campus as unknown as CampusData)
  const [a, b] = [net.places[0], net.places[6]]
  const [pa, pb]: LatLng[] = [[a.lat, a.lon], [b.lat, b.lon]]
  const option = (segments: string[], distance: number): RouteOption => ({
    coordinates: [pa, pb],
    nodes: ['n1', 'n2'],
    segments,
    distance_m: distance,
    estimated_distance_m: 0,
    duration_s: 60,
    start_connector: { start: pa, end: pa, length_m: 0 },
    end_connector: { start: pb, end: pb, length_m: 0 },
    steps: [{ kind: 'start', text: 'Head north', at: pa, distance_m: 0, place_id: a.id, estimated: false, turn: null }],
    landmarks: [],
  })
  const response: RouteResponse = {
    id: 'r1',
    created_at: '2026-12-02T00:00:00Z',
    source: { id: a.id, name: a.name },
    destination: { id: b.id, name: b.name },
    transport_mode: 'walk',
    algorithm: 'astar',
    route: option(['10:0', '10:1'], 420),
    alternatives: [option(['11:0'], 480)],
    meta: { closures_applied: 2, nodes_settled: 100, compute_ms: 5, speed_kmh: 5 },
  }

  it('uses the server route, its segments and the number of closures it avoided', async () => {
    fetchMock.mockResolvedValue(json(response, 201))
    const out = await planRoute(net, a.id, b.id, 'walk', true)
    if (!out.ok) throw new Error(out.message)
    expect(out.source).toBe('server')
    expect(out.closures).toBe(2)
    expect(out.primary.segments).toEqual(['10:0', '10:1'])
    expect(out.primary.route.distance).toBe(420)
    expect(out.primary.steps[0].text).toBe('Head north')
    expect(out.alternative?.route.distance).toBe(480)
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toMatchObject({ source_id: a.id, destination_id: b.id, algorithm: 'astar' })
  })

  it('shows the server’s reason when it refuses a route, without falling back', async () => {
    fetchMock.mockResolvedValue(apiError(422, 'unreachable', 'No path between these places.'))
    expect(await planRoute(net, a.id, b.id, 'walk', true)).toEqual({ ok: false, code: 'unreachable', message: 'No path between these places.' })
  })

  it('routes on the device when the server cannot be reached, or is not used at all', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    const fallback = await planRoute(net, a.id, b.id, 'walk', true)
    expect(fallback).toMatchObject({ ok: true, source: 'device', closures: 0 })
    if (fallback.ok) expect(fallback.primary.segments.length).toBeGreaterThan(0)

    fetchMock.mockClear()
    expect(await planRoute(net, a.id, b.id, 'walk', false)).toMatchObject({ ok: true, source: 'device' })
    expect(fetchMock).not.toHaveBeenCalled()
  })
})

describe('watchBackend', () => {
  it('reports the backend as up straight away when it answers', async () => {
    fetchMock.mockResolvedValue(json({ status: 'ok' }))
    const onUp = vi.fn()
    const onDown = vi.fn()
    watchBackend(onUp, onDown)
    await vi.waitFor(() => expect(onUp).toHaveBeenCalledOnce())
    expect(onDown).not.toHaveBeenCalled()
  })

  it('works offline while a sleeping backend wakes up, then switches to it', async () => {
    vi.useFakeTimers()
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch')).mockRejectedValueOnce(new TypeError('Failed to fetch')).mockResolvedValue(json({ status: 'ok' }))
    const onUp = vi.fn()
    const onDown = vi.fn()
    watchBackend(onUp, onDown, { delayMs: 5000 })
    await vi.advanceTimersByTimeAsync(0)
    expect(onDown).toHaveBeenCalledTimes(1)
    expect(onUp).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(10_000)
    expect(onUp).toHaveBeenCalledOnce()
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it('gives up after the last retry, and stops asking once stopped', async () => {
    vi.useFakeTimers()
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    watchBackend(vi.fn(), vi.fn(), { retries: 3, delayMs: 1000 })
    await vi.advanceTimersByTimeAsync(60_000)
    expect(fetchMock).toHaveBeenCalledTimes(3)

    fetchMock.mockClear()
    const stop = watchBackend(vi.fn(), vi.fn(), { retries: 10, delayMs: 1000 })
    await vi.advanceTimersByTimeAsync(0)
    stop()
    await vi.advanceTimersByTimeAsync(60_000)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
