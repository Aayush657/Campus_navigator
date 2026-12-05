/**
 * Route planning: asks the backend first, and falls back to the in-browser engine when the backend
 * can't be reached, so the map keeps working offline and on a static host. Both paths return the
 * same shape, so the rest of the app doesn't care where a route came from.
 */
import { buildDirections, type Step } from '../lib/instructions'
import { findRoute, type Route } from '../lib/router'
import type { ModeId, Network } from '../lib/types'
import { api, ApiError } from './client'
import type { RouteOption, RouteResponse } from './types'

export interface PlannedOption {
  route: Route
  steps: Step[]
  /** Path segment ids ("wayId:n") in travel order. */
  segments: string[]
}

export type Planned =
  | { ok: true; primary: PlannedOption; alternative: PlannedOption | null; source: 'server' | 'device'; closures: number }
  | { ok: false; message: string; code: string }

/** Backend route -> the frontend's Route type (what MapView and RoutePanel already draw). */
function fromServer(net: Network, res: RouteResponse, o: RouteOption): PlannedOption {
  const start = net.placeById.get(res.source.id)
  const end = net.placeById.get(res.destination.id)
  if (!start || !end) throw new Error('The server and this page have different campus data. Reload the page.')
  const route: Route = {
    mode: res.transport_mode,
    start,
    end,
    nodes: o.nodes,
    edges: [], // not needed: directions come from the server
    path: o.coordinates,
    startConnector: { from: o.start_connector.start, to: o.start_connector.end, length: o.start_connector.length_m },
    endConnector: { from: o.end_connector.start, to: o.end_connector.end, length: o.end_connector.length_m },
    distance: o.distance_m,
    estimatedDistance: o.estimated_distance_m,
    seconds: o.duration_s,
  }
  const steps: Step[] = o.steps.map((s) => ({
    kind: s.kind,
    text: s.text,
    at: s.at,
    distance: s.distance_m,
    placeId: s.place_id ?? undefined,
    estimated: s.estimated,
    turn: (s.turn ?? undefined) as Step['turn'],
  }))
  return { route, steps, segments: o.segments }
}

const segmentKey = (id: string) => id.slice(0, id.lastIndexOf(':'))

function onDevice(net: Network, startId: string, endId: string, mode: ModeId): Planned {
  const out = findRoute(net, startId, endId, mode)
  if (!out.ok) return { ok: false, message: out.message, code: out.reason }
  const wrap = (route: Route): PlannedOption => ({
    route,
    steps: buildDirections(route, net).steps,
    segments: [...new Set(route.edges.map((e) => segmentKey(e.id)))],
  })
  return { ok: true, primary: wrap(out.route), alternative: out.alternative && wrap(out.alternative), source: 'device', closures: 0 }
}

export async function planRoute(net: Network, startId: string, endId: string, mode: ModeId, useServer: boolean, signal?: AbortSignal): Promise<Planned> {
  if (!useServer) return onDevice(net, startId, endId, mode)
  try {
    const res = await api<RouteResponse>('/routes', {
      method: 'POST',
      body: { source_id: startId, destination_id: endId, transport_mode: mode, algorithm: 'astar', alternatives: 1 },
      signal,
    })
    return {
      ok: true,
      primary: fromServer(net, res, res.route),
      alternative: res.alternatives[0] ? fromServer(net, res, res.alternatives[0]) : null,
      source: 'server',
      closures: res.meta.closures_applied,
    }
  } catch (e) {
    if (e instanceof ApiError && !e.unreachable) return { ok: false, message: e.message, code: e.code }
    if (e instanceof ApiError) return onDevice(net, startId, endId, mode) // server down: route on this device
    throw e
  }
}
