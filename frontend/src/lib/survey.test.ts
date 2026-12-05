import { describe, expect, it } from 'vitest'
import { buildNetwork, NO_EDITS } from './network'
import type { CampusData, LatLng } from './types'

// A-B-C along the equator, one way with two segments.
const toy: CampusData = {
  source: { attribution: 'test' },
  boundary: [],
  nodes: { A: [0, 0], B: [0, 0.001], C: [0, 0.002] },
  gates: {},
  ways: [{ id: 7, nodes: ['A', 'B', 'C'], tags: { highway: 'footway' } }],
  places: [{ id: 'p', name: 'P', category: 'landmark', lat: 0.0005, lon: 0.0005, rings: [[[0, 0], [0, 1], [1, 1]]], osm: 'test' }],
}

describe('survey data (edits.json)', () => {
  it('a new path joins mid-segment by splitting it, and a second one joins the first at its end', () => {
    const newPaths = [
      { id: 'p:1', points: [[0, 0.0005], [0.001, 0.0005]] as LatLng[], tags: { highway: 'footway' } },
      { id: 'p:2', points: [[0.001, 0.0005], [0.001, 0.001]] as LatLng[], tags: { highway: 'cycleway' } },
    ]
    const n = buildNetwork(toy, undefined, { ...NO_EDITS, newPaths })
    const out = (id: string) => n.adj.get(id)!.map((e) => e.to).sort()
    expect(out('p:1:0')).toEqual(['A', 'B', 'p:1:1'])
    expect(out('A')).toEqual(['p:1:0'])
    expect(out('p:1:1')).toEqual(['p:1:0', 'p:2:1'])
    // The split pieces keep the original segment id, so verdicts on 7:1 still apply to both.
    expect(n.adj.get('A')![0].id).toBe('7:1:f')
  })

  it('a moved OSM place gets its new spot and drops its outline', () => {
    const moved = buildNetwork(toy, undefined, { ...NO_EDITS, moved: { p: [0.0002, 0.0003] } }).placeById.get('p')!
    expect([moved.lat, moved.lon, moved.rings]).toEqual([0.0002, 0.0003, []])
  })

  it('renames and hides places', () => {
    const twin = { ...toy.places[0], id: 'twin', name: 'Twin' }
    const n = buildNetwork({ ...toy, places: [toy.places[0], twin] }, undefined, { ...NO_EDITS, renamed: { p: 'Fixed name' }, hidden: ['twin'] })
    expect(n.places.map((q) => q.name)).toEqual(['Fixed name'])
    expect(n.placeById.has('twin')).toBe(false)
  })
})
