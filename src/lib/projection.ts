import type { LatLng } from './types'

const R = 6371008.8
const RAD = Math.PI / 180

export interface Projection {
  /** Geographic [lat, lon] to map [y, x] in metres, for Leaflet's flat CRS.Simple. */
  toMap: (p: LatLng) => LatLng
  /** Inverse of toMap. */
  fromMap: (p: LatLng) => LatLng
  /** How far the map is turned anticlockwise from north-up, in degrees. */
  degrees: number
}

/**
 * A flat map in metres around the campus centre, turned so the campus outline's smallest
 * bounding box sits straight on screen. Over 1-2 km the flat-earth error is a few centimetres.
 */
export function straighten(boundary: LatLng[]): Projection {
  const lat0 = boundary.reduce((s, p) => s + p[0], 0) / boundary.length
  const lon0 = boundary.reduce((s, p) => s + p[1], 0) / boundary.length
  const k = Math.cos(lat0 * RAD)
  const local = ([lat, lon]: LatLng) => [(lon - lon0) * RAD * R * k, (lat - lat0) * RAD * R]
  const pts = boundary.map(local)

  let best = 0
  let bestArea = Infinity
  for (let deg = -45; deg < 45; deg += 0.25) {
    const c = Math.cos(deg * RAD)
    const s = Math.sin(deg * RAD)
    let [x0, x1, y0, y1] = [Infinity, -Infinity, Infinity, -Infinity]
    for (const [x, y] of pts) {
      const xr = x * c - y * s
      const yr = x * s + y * c
      ;[x0, x1, y0, y1] = [Math.min(x0, xr), Math.max(x1, xr), Math.min(y0, yr), Math.max(y1, yr)]
    }
    const area = (x1 - x0) * (y1 - y0)
    if (area < bestArea - 1e-6) [best, bestArea] = [deg, area]
  }

  const c = Math.cos(best * RAD)
  const s = Math.sin(best * RAD)
  return {
    degrees: best,
    toMap: (p) => {
      const [x, y] = local(p)
      return [x * s + y * c, x * c - y * s]
    },
    fromMap: ([yr, xr]) => {
      const x = xr * c + yr * s
      const y = -xr * s + yr * c
      return [y / (RAD * R) + lat0, x / (RAD * R * k) + lon0]
    },
  }
}
