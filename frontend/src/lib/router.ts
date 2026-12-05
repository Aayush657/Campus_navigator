import { dijkstra, type PathResult } from './dijkstra'
import { haversine, pointToRing } from './geo'
import { edgeCost, MODES, travelSeconds, type ModeConfig } from './modes'
import type { Edge, LatLng, ModeId, Network, Place } from './types'

export const ROUTING = {
  /** A place further than this from any usable path is treated as unreachable in that mode. */
  maxSnapMetres: 150,
  /**
   * Besides the nearest path, a place without doors also tries other paths up to this much
   * further away (one point per path, at most `anchorChoices` in all). This stops a dead-end
   * path that happens to be nearest from forcing a long detour.
   */
  anchorSlackMetres: 20,
  anchorChoices: 3,
  /**
   * A cycle or skateboard route is refused when more than this share of it is a straight-line guess
   * (walking between buildings is fine, riding through them is not).
   */
  maxGuessShare: 0.5,
  /** Cost multiplier on the primary route's segments when searching for an alternative. */
  alternativePenalty: 3,
  /** An alternative is offered only if it is at most this much longer than the primary route... */
  alternativeMaxStretch: 1.5,
  /** ...and shares at most this fraction of the primary route's length. */
  alternativeMaxOverlap: 0.6,
}

/** The estimated straight link between a place and the nearest usable path node. */
export interface Connector {
  from: LatLng
  to: LatLng
  length: number
}

export interface Route {
  mode: ModeId
  start: Place
  end: Place
  nodes: string[]
  edges: Edge[]
  /** Full polyline: start connector, network path, end connector. */
  path: LatLng[]
  startConnector: Connector
  endConnector: Connector
  /** Real length in metres, connectors included. */
  distance: number
  /** Metres on connectors and hand-added edges, i.e. not verified by OpenStreetMap. */
  estimatedDistance: number
  seconds: number
}

export type RouteFailure = 'missing' | 'same' | 'no-access' | 'unreachable' | 'guess'

export type RouteOutcome =
  | { ok: true; route: Route; alternative: Route | null }
  | { ok: false; reason: RouteFailure; message: string }

const componentCache = new WeakMap<Network, Map<ModeId, Set<string>>>()

/** Nodes of the largest connected part of the network usable in this mode. */
export function mainComponent(net: Network, mode: ModeConfig): Set<string> {
  let byMode = componentCache.get(net)
  if (!byMode) componentCache.set(net, (byMode = new Map()))
  const cached = byMode.get(mode.id)
  if (cached) return cached

  // Treat an edge usable in either direction as a link, so oneway roads do not split the network.
  const links = new Map<string, string[]>()
  for (const edges of net.adj.values())
    for (const e of edges) {
      if (edgeCost(e, mode) === null) continue
      if (!links.has(e.from)) links.set(e.from, [])
      if (!links.has(e.to)) links.set(e.to, [])
      links.get(e.from)!.push(e.to)
      links.get(e.to)!.push(e.from)
    }
  let best = new Set<string>()
  const seen = new Set<string>()
  for (const s of links.keys()) {
    if (seen.has(s)) continue
    const comp = reach(s, (n) => links.get(n)!)
    for (const n of comp) seen.add(n)
    if (comp.size > best.size) best = comp
  }

  if (mode.obeysOneway) {
    // Oneway roads can leave nodes you can reach but not leave (or the reverse). Keep the strongly
    // connected core: nodes both reachable from and able to reach a seed. If one core holds more
    // than half the nodes it is the unique largest, so the first such seed finds it.
    const out = (n: string) => (net.adj.get(n) ?? []).filter((e) => edgeCost(e, mode) !== null).map((e) => e.to)
    const into = new Map<string, string[]>()
    for (const n of best) for (const m of out(n)) into.set(m, [...(into.get(m) ?? []), n])
    for (const seed of best) {
      const fwd = reach(seed, out)
      const core = new Set([...reach(seed, (n) => into.get(n) ?? [])].filter((n) => fwd.has(n)))
      if (core.size * 2 > best.size) {
        best = core
        break
      }
    }
  }
  byMode.set(mode.id, best)
  return best
}

function reach(start: string, next: (n: string) => string[]): Set<string> {
  const seen = new Set([start])
  const stack = [start]
  while (stack.length)
    for (const n of next(stack.pop()!))
      if (!seen.has(n)) {
        seen.add(n)
        stack.push(n)
      }
  return seen
}

type Anchor = { node: string; connector: Connector }

/**
 * Usable nodes nearest to a probe (which gives each node's distance and the point it is measured
 * from): the nearest one, then the nearest node of each other path within `slack` metres of it.
 */
function nearestNodes(net: Network, mode: ModeConfig, probe: (p: LatLng) => { d: number; at: LatLng }, slack = 0, max = 1): Anchor[] {
  const all: Anchor[] = []
  for (const id of mainComponent(net, mode)) {
    const p = net.coords.get(id)!
    const { d, at } = probe(p)
    if (d <= ROUTING.maxSnapMetres) all.push({ node: id, connector: { from: at, to: p, length: d } })
  }
  all.sort((a, b) => a.connector.length - b.connector.length)
  const picked: Anchor[] = []
  const ways = new Set<string>()
  for (const a of all) {
    if (picked.length >= max || (picked.length && a.connector.length > picked[0].connector.length + slack)) break
    const own = (net.adj.get(a.node) ?? []).map((e) => String(e.wayId))
    if (own.every((w) => ways.has(w))) continue
    own.forEach((w) => ways.add(w))
    picked.push(a)
  }
  return picked
}

/**
 * Where a place joins the path network: one link per surveyed entrance, or else links from the
 * nearest point of its outline (its centre if it has none) to the few nearest paths.
 */
export function anchors(net: Network, place: Place, mode: ModeConfig): Anchor[] {
  if (place.entrances?.length)
    return place.entrances.flatMap((door) => nearestNodes(net, mode, (p) => ({ d: haversine(p, door), at: door })))
  const centre: LatLng = [place.lat, place.lon]
  return nearestNodes(net, mode, (p) => {
    let d = haversine(p, centre)
    let at = centre
    for (const ring of place.rings) {
      const hit = pointToRing(p, ring)
      if (hit.distance < d) {
        d = hit.distance
        at = hit.distance === 0 ? p : hit.point
      }
    }
    return { d, at }
  }, ROUTING.anchorSlackMetres, ROUTING.anchorChoices)
}

function buildRoute(net: Network, start: Place, end: Place, mode: ModeConfig, s: Connector, t: Connector, nodes: string[], edges: Edge[]): Route {
  const networkLength = edges.reduce((sum, e) => sum + e.length, 0)
  const distance = s.length + networkLength + t.length
  const estimatedDistance = s.length + t.length + edges.filter((e) => e.estimated).reduce((sum, e) => sum + e.length, 0)
  return {
    mode: mode.id,
    start,
    end,
    nodes,
    edges,
    path: [s.from, ...nodes.map((n) => net.coords.get(n)!), t.from],
    startConnector: s,
    endConnector: { from: t.to, to: t.from, length: t.length },
    distance,
    estimatedDistance,
    seconds: travelSeconds(distance, mode),
  }
}

const segmentKey = (e: Edge) => e.id.slice(0, e.id.lastIndexOf(':'))

export function findRoute(net: Network, startId: string, endId: string, modeId: ModeId): RouteOutcome {
  const mode = MODES[modeId]
  const start = net.placeById.get(startId)
  const end = net.placeById.get(endId)
  if (!start || !end || !mode) return { ok: false, reason: 'missing', message: 'Choose a valid start, destination and mode.' }
  if (start.id === end.id) return { ok: false, reason: 'same', message: 'Start and destination are the same place.' }

  const starts = anchors(net, start, mode)
  const ends = anchors(net, end, mode)
  if (!starts.length || !ends.length) {
    const which = !starts.length ? start.name : end.name
    return { ok: false, reason: 'no-access', message: `${which} is not near any path usable for ${mode.label.toLowerCase()}.` }
  }

  const cost = (e: Edge) => edgeCost(e, mode)
  // Try every entrance pair (a handful at most) and keep the cheapest, door links included.
  let pick: { a: Anchor; b: Anchor; best: PathResult<Edge>; total: number } | null = null
  for (const a of starts)
    for (const b of ends) {
      const best = dijkstra(net.adj, a.node, b.node, cost)
      const total = best ? best.cost + a.connector.length + b.connector.length : Infinity
      if (best && (!pick || total < pick.total)) pick = { a, b, best, total }
    }
  if (!pick) return { ok: false, reason: 'unreachable', message: `No ${mode.label.toLowerCase()} route connects these places.` }
  const { a, b, best } = pick
  const route = buildRoute(net, start, end, mode, a.connector, b.connector, best.nodes, best.edges)
  if (mode.id !== 'walk' && route.estimatedDistance > route.distance * ROUTING.maxGuessShare)
    return { ok: false, reason: 'guess', message: `There's no proper ${mode.label.toLowerCase()} path between these places.` }

  // Alternative route by the penalty method: make the primary route's segments expensive and search again.
  const used = new Set(best.edges.map(segmentKey))
  const altPath = dijkstra(net.adj, a.node, b.node, (e) => {
    const c = cost(e)
    return c === null ? null : used.has(segmentKey(e)) ? c * ROUTING.alternativePenalty : c
  })
  let alternative: Route | null = null
  if (altPath && best.edges.length > 0) {
    const alt = buildRoute(net, start, end, mode, a.connector, b.connector, altPath.nodes, altPath.edges)
    const primaryNet = best.edges.reduce((s, e) => s + e.length, 0)
    const shared = altPath.edges.filter((e) => used.has(segmentKey(e))).reduce((s, e) => s + e.length, 0)
    if (alt.distance <= route.distance * ROUTING.alternativeMaxStretch && shared <= primaryNet * ROUTING.alternativeMaxOverlap)
      alternative = alt
  }
  return { ok: true, route, alternative }
}
