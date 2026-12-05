import { haversine, pointToSegment } from './geo'
import type { CampusData, Edge, Edits, LatLng, Network, Place, Tags, WayData } from './types'

export interface ManualData {
  nodes: Record<string, LatLng>
  ways: WayData[]
  places: Place[]
}

export const NO_EDITS: Edits = { places: [], entrances: {}, paths: {} }

/** Survey verdicts become "survey:cycle" / "survey:skate" tags, read by edgeCost in modes.ts. */
function surveyTags(edits: Edits, wayId: WayData['id'], segment: number, tags: Tags): Tags {
  const v = { ...edits.paths[String(wayId)], ...edits.paths[`${wayId}:${segment}`] }
  const keys = Object.keys(v) as (keyof typeof v)[]
  return keys.length ? { ...tags, ...Object.fromEntries(keys.map((k) => [`survey:${k}`, v[k]!])) } : tags
}

/** A surveyed path point this close (metres) to a node or a path joins it there. */
const JOIN_METRES = 0.5

type BuildWay = { w: WayData; estimated: boolean; splits: Map<number, { node: string; t: number }[]> }

/**
 * Turns the surveyed paths (newPaths in edits.json) into ways. Each point reuses an existing node, or
 * splits the existing path it sits on, or becomes a new node.
 */
function addSurveyWays(ways: BuildWay[], coords: Map<string, LatLng>, drawn: Edits['newPaths'] = []) {
  for (const d of drawn) {
    const nodes = d.points.map((pt, k) => {
      for (const [id, c] of coords) if (haversine(c, pt) <= JOIN_METRES) return id
      const id = `${d.id}:${k}`
      coords.set(id, pt)
      for (const b of ways)
        for (let i = 1; i < b.w.nodes.length; i++) {
          const hit = pointToSegment(pt, coords.get(b.w.nodes[i - 1])!, coords.get(b.w.nodes[i])!)
          if (hit.distance <= JOIN_METRES) {
            b.splits.set(i, [...(b.splits.get(i) ?? []), { node: id, t: hit.t }].sort((x, y) => x.t - y.t))
            return id
          }
        }
      return id
    })
    ways.push({ w: { id: d.id, nodes, tags: d.tags }, estimated: false, splits: new Map() })
  }
}

/**
 * Builds the routing graph: every pair of consecutive nodes on a way becomes two directed edges
 * (one per direction), stored in an adjacency list keyed by node id.
 */
export function buildNetwork(data: CampusData, manual: ManualData = { nodes: {}, ways: [], places: [] }, edits: Edits = NO_EDITS): Network {
  const coords = new Map<string, LatLng>(Object.entries({ ...data.nodes, ...manual.nodes }))
  const adj = new Map<string, Edge[]>()
  const add = (e: Edge) => {
    if (!adj.has(e.from)) adj.set(e.from, [])
    if (!adj.has(e.to)) adj.set(e.to, [])
    adj.get(e.from)!.push(e)
  }

  const ways: BuildWay[] = [...data.ways.map((w) => ({ w, estimated: false })), ...manual.ways.map((w) => ({ w, estimated: true }))].map((b) => ({ ...b, splits: new Map() }))
  for (const { w } of ways) for (const n of w.nodes) if (!coords.has(n)) throw new Error(`Way ${w.id} uses node ${n} with no coordinates`)
  addSurveyWays(ways, coords, edits.newPaths)

  for (const { w, estimated, splits } of ways) {
    // oneway=-1 means the allowed direction is against the order of the nodes.
    const oneway = w.tags.oneway === 'yes' ? 1 : w.tags.oneway === '-1' ? -1 : 0
    for (let i = 1; i < w.nodes.length; i++) {
      // A drawn path joining mid-segment splits it; the pieces keep the segment's id and verdicts.
      const chain = [w.nodes[i - 1], ...(splits.get(i) ?? []).map((s) => s.node), w.nodes[i]]
      for (let k = 1; k < chain.length; k++) {
        const a = chain[k - 1]
        const b = chain[k]
        const length = haversine(coords.get(a)!, coords.get(b)!)
        const barrier = data.gates[a] ?? data.gates[b]
        const base = { length, wayId: w.id, tags: surveyTags(edits, w.id, i, w.tags), estimated, ...(barrier ? { barrier } : {}) }
        add({ ...base, id: `${w.id}:${i}:f`, from: a, to: b, againstOneway: oneway === -1 })
        add({ ...base, id: `${w.id}:${i}:b`, from: b, to: a, againstOneway: oneway === 1 })
      }
    }
  }

  const hidden = new Set(edits.hidden)
  const places = [...data.places, ...manual.places, ...edits.places]
    .filter((p) => !hidden.has(p.id))
    .map((p) => {
      const at = edits.moved?.[p.id]
      // A moved place drops its OSM outline, so routes use the new spot (or its doors).
      let q = at ? { ...p, lat: at[0], lon: at[1], rings: [] } : p
      if (edits.renamed?.[p.id]) q = { ...q, name: edits.renamed[p.id] }
      return edits.entrances[p.id]?.length ? { ...q, entrances: edits.entrances[p.id] } : q
    })
  return { coords, adj, places, placeById: new Map(places.map((p) => [p.id, p])), data }
}
