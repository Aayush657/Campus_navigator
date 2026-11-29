import type { LatLng, Place, WayData } from '../lib/types'

/**
 * Hand-added data that is NOT in OpenStreetMap. Everything here is shown as "estimated"
 * in the app (dashed on the map, flagged in directions). Prefer fixing OpenStreetMap and
 * re-exporting; use this file for connections you have checked on the ground but not yet mapped.
 *
 * Node ids: reuse an OSM node id from src/data/campus.json to join an existing path,
 * or invent a new id (prefix "m:") and give its coordinates in manualNodes.
 */
export const manualNodes: Record<string, LatLng> = {
  // 'm:library-door': [30.35512, 76.36801],
}

export const manualWays: WayData[] = [
  // {
  //   id: 'm:lib-path',
  //   nodes: ['3823651741', 'm:library-door'],
  //   tags: { highway: 'footway', note: 'Seen on site 2026-11; not yet in OSM' },
  // },
]

export const manualPlaces: Place[] = [
  // {
  //   id: 'm:library', name: 'Central Library', category: 'library',
  //   lat: 30.35512, lon: 76.36801, rings: [], osm: 'manual',
  // },
]
