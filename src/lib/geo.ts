import type { LatLng } from './types'

const R = 6371008.8 // mean Earth radius in metres
const rad = (d: number) => (d * Math.PI) / 180

/** Great-circle distance in metres. */
export function haversine(a: LatLng, b: LatLng): number {
  const dLat = rad(b[0] - a[0])
  const dLon = rad(b[1] - a[1])
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a[0])) * Math.cos(rad(b[0])) * Math.sin(dLon / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(h))
}

/** Initial compass bearing from a to b, 0-360 degrees clockwise from north. */
export function bearing(a: LatLng, b: LatLng): number {
  const y = Math.sin(rad(b[1] - a[1])) * Math.cos(rad(b[0]))
  const x = Math.cos(rad(a[0])) * Math.sin(rad(b[0])) - Math.sin(rad(a[0])) * Math.cos(rad(b[0])) * Math.cos(rad(b[1] - a[1]))
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360
}

/** Signed turn angle in degrees, -180..180; positive is a right turn. */
export function turnAngle(inBearing: number, outBearing: number): number {
  return ((outBearing - inBearing + 540) % 360) - 180
}

export function compass(b: number): string {
  return ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west'][Math.round(b / 45) % 8]
}

// Flat local projection: accurate to well under 1% over a campus. Larger areas would need a geodesic library.
function toXY(p: LatLng, lat0: number): [number, number] {
  return [rad(p[1]) * R * Math.cos(rad(lat0)), rad(p[0]) * R]
}

export interface SegmentHit {
  distance: number
  /** 0..1 position of the closest point along the segment. */
  t: number
  point: LatLng
  /** Positive when p lies to the right of the direction a -> b. */
  side: number
}

export function pointToSegment(p: LatLng, a: LatLng, b: LatLng): SegmentHit {
  const lat0 = a[0]
  const [px, py] = toXY(p, lat0)
  const [ax, ay] = toXY(a, lat0)
  const [bx, by] = toXY(b, lat0)
  const dx = bx - ax
  const dy = by - ay
  const len2 = dx * dx + dy * dy
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len2))
  const cx = ax + t * dx
  const cy = ay + t * dy
  return {
    distance: Math.hypot(px - cx, py - cy),
    t,
    point: [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])],
    side: -(dx * (py - ay) - dy * (px - ax)),
  }
}

/** Ray-casting point-in-polygon test. */
export function insideRing(p: LatLng, ring: LatLng[]): boolean {
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [yi, xi] = ring[i]
    const [yj, xj] = ring[j]
    if (yi > p[0] !== yj > p[0] && p[1] < ((xj - xi) * (p[0] - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

/** Distance in metres from p to a polygon outline (0 when inside) and the nearest point on it. */
export function pointToRing(p: LatLng, ring: LatLng[]): { distance: number; point: LatLng } {
  let best = { distance: Infinity, point: p }
  for (let i = 1; i < ring.length; i++) {
    const hit = pointToSegment(p, ring[i - 1], ring[i])
    if (hit.distance < best.distance) best = { distance: hit.distance, point: hit.point }
  }
  return insideRing(p, ring) ? { distance: 0, point: best.point } : best
}
