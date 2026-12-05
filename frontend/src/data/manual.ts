import type { LatLng, Place, WayData } from '../lib/types'
import manual from './manual.json'

/**
 * Hand-added data that is NOT in OpenStreetMap. Everything here is shown as "estimated"
 * in the app (dashed on the map, flagged in directions). Prefer fixing OpenStreetMap and
 * re-exporting; use this for connections you have checked on the ground but not yet mapped.
 *
 * The data lives in manual.json so the Python backend reads exactly the same file.
 *
 * Node ids: reuse an OSM node id from src/data/campus.json to join an existing path,
 * or invent a new id (prefix "m:") and give its coordinates in "nodes". Examples:
 *   "nodes":  { "m:library-door": [30.35512, 76.36801] }
 *   "ways":   [{ "id": "m:lib-path", "nodes": ["3823651741", "m:library-door"], "tags": { "highway": "footway" } }]
 *   "places": [{ "id": "m:library", "name": "Central Library", "category": "library",
 *                "lat": 30.35512, "lon": 76.36801, "rings": [], "osm": "manual" }]
 */
export const manualNodes = manual.nodes as Record<string, LatLng>
export const manualWays = manual.ways as WayData[]
export const manualPlaces = manual.places as Place[]
