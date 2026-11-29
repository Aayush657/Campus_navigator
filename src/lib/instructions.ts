import { bearing, compass, haversine, pointToSegment, turnAngle } from './geo'
import type { Route } from './router'
import type { LatLng, Network, Place, Tags } from './types'

export const DIRECTIONS = {
  /** A place whose outline or point is within this distance of the route counts as passed. */
  landmarkRadius: 30,
  /** A turn is described "near" a place within this distance of the turn. */
  turnLandmarkRadius: 45,
  /** Direction changes smaller than this at a junction are "continue straight", not mentioned. */
  minTurnDegrees: 35,
  /** Connectors shorter than this are not worth a sentence. */
  minConnectorMetres: 8,
  /** Turns closer together than this are merged ("turn right, then left"). */
  mergeTurnsMetres: 20,
}

export type StepKind = 'start' | 'turn' | 'pass' | 'arrive'

export interface Step {
  kind: StepKind
  text: string
  at: LatLng
  /** Metres from the start of the route. */
  distance: number
  placeId?: string
  /** True when the step relies on an estimated (not OSM-verified) connection. */
  estimated?: boolean
  turn?: 'left' | 'right' | 'slight-left' | 'slight-right' | 'sharp-left' | 'sharp-right'
}

export interface Landmark {
  place: Place
  distance: number
  side: 'left' | 'right'
  at: LatLng
}

interface Segment {
  a: LatLng
  b: LatLng
  start: number
  length: number
  tags?: Tags
}

export function describeWay(tags?: Tags): string {
  if (!tags) return 'path'
  if (tags.name) return tags.name
  switch (tags.highway) {
    case 'footway':
    case 'pedestrian':
      return 'footpath'
    case 'cycleway':
      return 'cycle path'
    case 'path':
      return 'path'
    case 'steps':
      return 'steps'
    case 'service':
      return tags.service === 'parking_aisle' ? 'parking lane' : tags.service === 'driveway' ? 'driveway' : 'campus road'
    default:
      return 'road'
  }
}

function segments(route: Route, net: Network): Segment[] {
  const segs: Segment[] = []
  let start = 0
  const push = (a: LatLng, b: LatLng, tags?: Tags) => {
    const length = haversine(a, b)
    segs.push({ a, b, start, length, tags })
    start += length
  }
  push(route.startConnector.from, route.startConnector.to)
  for (const e of route.edges) push(net.coords.get(e.from)!, net.coords.get(e.to)!, e.tags)
  push(route.endConnector.from, route.endConnector.to)
  return segs.filter((s) => s.length > 0)
}

/** Places within landmarkRadius of the route, in the order they are passed. */
export function findLandmarks(route: Route, net: Network): Landmark[] {
  const segs = segments(route, net)
  const found: Landmark[] = []
  for (const place of net.places) {
    if (place.id === route.start.id || place.id === route.end.id) continue
    const probes: LatLng[] = [[place.lat, place.lon], ...place.rings.flat()]
    let best: { d: number; pos: number; at: LatLng; side: number } | null = null
    for (const s of segs)
      for (const p of probes) {
        const hit = pointToSegment(p, s.a, s.b)
        if (!best || hit.distance < best.d) {
          const side = pointToSegment([place.lat, place.lon], s.a, s.b).side
          best = { d: hit.distance, pos: s.start + hit.t * s.length, at: hit.point, side }
        }
      }
    if (best && best.d <= DIRECTIONS.landmarkRadius)
      found.push({ place, distance: best.pos, side: best.side >= 0 ? 'right' : 'left', at: best.at })
  }
  return found.sort((x, y) => x.distance - y.distance)
}

const TURN_LABEL: Record<NonNullable<Step['turn']>, string> = {
  left: 'Turn left',
  right: 'Turn right',
  'slight-left': 'Bear left',
  'slight-right': 'Bear right',
  'sharp-left': 'Turn sharply left',
  'sharp-right': 'Turn sharply right',
}

function turnWord(angle: number): Step['turn'] {
  const side = angle > 0 ? 'right' : 'left'
  const a = Math.abs(angle)
  return a < 60 ? `slight-${side}` : a > 140 ? `sharp-${side}` : side
}

const metres = (m: number) => (m < 1000 ? `${Math.round(m / 5) * 5 || Math.round(m)} m` : `${(m / 1000).toFixed(2)} km`)

/** Builds landmark-based directions from a computed route. Nothing here is hard-coded per route. */
export function buildDirections(route: Route, net: Network): { steps: Step[]; landmarks: Landmark[] } {
  const landmarks = findLandmarks(route, net)
  const events: Step[] = []
  const nearest = (p: LatLng): Place | null => {
    let best: { place: Place; d: number } | null = null
    for (const l of landmarks) {
      const d = haversine(p, l.at)
      if (d <= DIRECTIONS.turnLandmarkRadius && (!best || d < best.d)) best = { place: l.place, d }
    }
    return best?.place ?? null
  }

  // Turns happen at junctions: route nodes where three or more path segments meet.
  let along = route.startConnector.length
  for (let i = 0; i < route.edges.length; i++) {
    const inE = route.edges[i - 1]
    const outE = route.edges[i]
    if (inE) {
      const node = outE.from
      const degree = new Set((net.adj.get(node) ?? []).map((e) => e.to)).size
      const c = (id: string) => net.coords.get(id)!
      const angle = turnAngle(bearing(c(inE.from), c(node)), bearing(c(node), c(outE.to)))
      if (degree >= 3 && Math.abs(angle) >= DIRECTIONS.minTurnDegrees) {
        const turn = turnWord(angle)!
        const near = nearest(c(node))
        // Two turns a few metres apart (a jog in the road) read better as one instruction.
        const last = events.at(-1)
        const prev = last && along - last.distance < DIRECTIONS.mergeTurnsMetres ? events.pop()! : null
        const label = prev ? `${prev.text.split(' onto ')[0]}, then ${TURN_LABEL[turn].toLowerCase().replace(/^turn /, '')}` : TURN_LABEL[turn]
        events.push({
          kind: 'turn',
          turn,
          at: prev?.at ?? c(node),
          distance: prev?.distance ?? along,
          placeId: near?.id ?? prev?.placeId,
          estimated: outE.estimated,
          text: `${label} onto the ${describeWay(outE.tags)}${near ? ` near ${near.name}` : ''}`,
        })
      }
    }
    along += outE.length
  }

  for (const l of landmarks) {
    // Skip a "pass" that would repeat the landmark a nearby turn already names.
    if (events.some((e) => e.kind === 'turn' && e.placeId === l.place.id && Math.abs(e.distance - l.distance) < 40)) continue
    events.push({ kind: 'pass', at: l.at, distance: l.distance, placeId: l.place.id, text: `Pass ${l.place.name} on your ${l.side}` })
  }
  events.sort((x, y) => x.distance - y.distance)

  const first = route.edges[0]
  const startAt: LatLng = route.path[0]
  const head = first ? ` and head ${compass(bearing(net.coords.get(first.from)!, net.coords.get(first.to)!))} along the ${describeWay(first.tags)}` : ''
  const steps: Step[] = [
    {
      kind: 'start',
      at: startAt,
      distance: 0,
      placeId: route.start.id,
      estimated: route.startConnector.length >= DIRECTIONS.minConnectorMetres,
      text:
        route.startConnector.length >= DIRECTIONS.minConnectorMetres
          ? `Start at ${route.start.name}, go about ${metres(route.startConnector.length)} to the nearest ${describeWay(first?.tags)}${head}`
          : `Start at ${route.start.name}${head}`,
    },
  ]
  let last = 0
  for (const e of events) {
    const gap = e.distance - last
    steps.push({ ...e, text: gap >= 10 ? `After ${metres(gap)}, ${e.text[0].toLowerCase()}${e.text.slice(1)}` : e.text })
    last = e.distance
  }
  const gap = route.distance - last
  steps.push({
    kind: 'arrive',
    at: route.path.at(-1)!,
    distance: route.distance,
    placeId: route.end.id,
    estimated: route.endConnector.length >= DIRECTIONS.minConnectorMetres,
    text: `${gap >= 10 ? `After ${metres(gap)}, arrive` : 'Arrive'} at ${route.end.name}`,
  })
  return { steps, landmarks }
}

export { metres as formatDistance }
