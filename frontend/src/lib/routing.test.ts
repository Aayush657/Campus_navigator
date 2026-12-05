import { describe, expect, it } from 'vitest'
import campus from '../data/campus.json'
import { dijkstra } from './dijkstra'
import { haversine } from './geo'
import { buildDirections } from './instructions'
import { edgeCost, MODES, travelSeconds } from './modes'
import { buildNetwork } from './network'
import { findRoute } from './router'
import { straighten } from './projection'
import { searchPlaces } from './search'
import type { CampusData, Edge, LatLng, ModeId, Place } from './types'

// A tiny synthetic campus: A-B-D is short but B-D is a no-bicycle footway; A-C-D is longer road.
//   A ---- B ---- D
//    \           /
//     ---- C ----
const toy: CampusData = {
  source: { attribution: 'test' },
  boundary: [],
  nodes: { A: [0, 0], B: [0, 0.001], D: [0, 0.002], C: [-0.001, 0.001], X: [0.01, 0.01], Y: [0.01, 0.011] },
  gates: {},
  ways: [
    { id: 1, nodes: ['A', 'B'], tags: { highway: 'service' } },
    { id: 2, nodes: ['B', 'D'], tags: { highway: 'footway', bicycle: 'no' } },
    { id: 3, nodes: ['A', 'C', 'D'], tags: { highway: 'service' } },
    { id: 4, nodes: ['X', 'Y'], tags: { highway: 'footway' } }, // island, unreachable from A
  ],
  places: [],
}
const pl = (id: string, lat: number, lon: number): Place => ({ id, name: id, category: 'landmark', lat, lon, rings: [], osm: 'test' })
const toyNet = buildNetwork(toy, {
  nodes: {},
  ways: [],
  places: [pl('pA', 0, -0.00005), pl('pD', 0, 0.00205), pl('pX', 0.01, 0.00995)],
})
const len = (e: Edge[]) => e.reduce((s, x) => s + x.length, 0)

describe('dijkstra', () => {
  const walk = (e: Edge) => edgeCost(e, MODES.walk)

  it('finds the shortest path and its length', () => {
    const r = dijkstra(toyNet.adj, 'A', 'D', walk)!
    expect(r.nodes).toEqual(['A', 'B', 'D'])
    expect(r.cost).toBeCloseTo(haversine([0, 0], [0, 0.002]), 6)
  })

  it('returns a zero-length path when source equals target', () => {
    expect(dijkstra(toyNet.adj, 'A', 'A', walk)).toEqual({ nodes: ['A'], edges: [], cost: 0 })
  })

  it('returns null for unreachable or unknown nodes', () => {
    expect(dijkstra(toyNet.adj, 'A', 'X', walk)).toBeNull()
    expect(dijkstra(toyNet.adj, 'A', 'nope', walk)).toBeNull()
  })

  it('matches brute-force shortest distances on the real campus graph', () => {
    const net = buildNetwork(campus as unknown as CampusData)
    const ids = [...net.adj.keys()]
    // Bellman-Ford as an independent reference implementation.
    const src = ids[0]
    const dist = new Map(ids.map((id) => [id, Infinity]))
    dist.set(src, 0)
    for (let i = 0; i < ids.length; i++) {
      let changed = false
      for (const edges of net.adj.values())
        for (const e of edges) {
          const c = edgeCost(e, MODES.walk)
          if (c !== null && dist.get(e.from)! + c < dist.get(e.to)! - 1e-9) {
            dist.set(e.to, dist.get(e.from)! + c)
            changed = true
          }
        }
      if (!changed) break
    }
    for (const target of ids.filter((_, i) => i % 37 === 0)) {
      const r = dijkstra(net.adj, src, target, (e) => edgeCost(e, MODES.walk))
      const ref = dist.get(target)!
      if (ref === Infinity) expect(r).toBeNull()
      else expect(r!.cost).toBeCloseTo(ref, 6)
    }
  })
})

describe('transport modes', () => {
  it('cyclists avoid a bicycle=no footway that walkers use', () => {
    const walk = findRoute(toyNet, 'pA', 'pD', 'walk')
    const cycle = findRoute(toyNet, 'pA', 'pD', 'cycle')
    if (!walk.ok || !cycle.ok) throw new Error('expected routes')
    expect(walk.route.nodes).toEqual(['A', 'B', 'D'])
    expect(cycle.route.nodes).toEqual(['A', 'C', 'D'])
    expect(cycle.route.distance).toBeGreaterThan(walk.route.distance)
  })

  it('skateboards may not use steps or unpaved surfaces', () => {
    const e = (tags: Record<string, string>): Edge => ({ id: 'e', from: 'a', to: 'b', length: 10, wayId: 1, tags, estimated: false, againstOneway: false })
    expect(edgeCost(e({ highway: 'steps' }), MODES.skate)).toBeNull()
    expect(edgeCost(e({ highway: 'footway', surface: 'gravel' }), MODES.skate)).toBeNull()
    expect(edgeCost(e({ highway: 'footway', surface: 'paved' }), MODES.skate)).toBe(10)
    expect(edgeCost(e({ highway: 'steps' }), MODES.walk)).toBe(10)
  })

  it('cyclists obey oneway, walkers do not', () => {
    const e: Edge = { id: 'e', from: 'a', to: 'b', length: 10, wayId: 1, tags: { highway: 'service', oneway: 'yes' }, estimated: false, againstOneway: true }
    expect(edgeCost(e, MODES.cycle)).toBeNull()
    expect(edgeCost(e, MODES.walk)).toBe(10)
  })

  it('estimates time from distance and the configured speed', () => {
    expect(travelSeconds(1000, MODES.walk)).toBeCloseTo(720) // 1 km at 5 km/h = 12 min
    expect(travelSeconds(1000, MODES.cycle)).toBeCloseTo(240)
    expect(travelSeconds(1000, MODES.skate)).toBeCloseTo(360)
  })
})

describe('findRoute edge cases', () => {
  it('rejects same start and destination', () => {
    expect(findRoute(toyNet, 'pA', 'pA', 'walk')).toMatchObject({ ok: false, reason: 'same' })
  })
  it('rejects unknown places and modes', () => {
    expect(findRoute(toyNet, 'pA', 'ghost', 'walk')).toMatchObject({ ok: false, reason: 'missing' })
    expect(findRoute(toyNet, 'pA', 'pD', 'jetpack' as ModeId)).toMatchObject({ ok: false, reason: 'missing' })
  })
  it('reports a place only reachable from an island as having no access', () => {
    expect(findRoute(toyNet, 'pA', 'pX', 'walk')).toMatchObject({ ok: false, reason: 'no-access' })
  })
  it('includes the estimated connectors in the total distance', () => {
    const r = findRoute(toyNet, 'pA', 'pD', 'walk')
    if (!r.ok) throw new Error('expected route')
    expect(r.route.distance).toBeCloseTo(len(r.route.edges) + r.route.startConnector.length + r.route.endConnector.length, 6)
    expect(r.route.estimatedDistance).toBeCloseTo(r.route.startConnector.length + r.route.endConnector.length, 6)
  })
})

describe('real campus', () => {
  const net = buildNetwork(campus as unknown as CampusData)
  const byName = (n: string) => net.places.find((p) => p.name === n)!.id

  it('routes between every pair of a sample of places in every mode', () => {
    const sample = net.places.filter((_, i) => i % 6 === 0)
    for (const mode of ['walk', 'cycle', 'skate'] as ModeId[])
      for (const a of sample)
        for (const b of sample) {
          if (a === b) continue
          const r = findRoute(net, a.id, b.id, mode)
          // Bikes and skateboards may refuse a trip that would be mostly straight-line guess; walking never does.
          if (!r.ok && r.reason === 'guess' && mode !== 'walk') continue
          if (!r.ok) throw new Error(`${mode} ${a.name} -> ${b.name}: ${r.message}`)
          expect(r.route.distance).toBeGreaterThan(0)
          expect(r.route.distance).toBeLessThan(5000)
        }
  }, 60_000) // hundreds of routes: can pass 5 s on a slow or busy machine

  it('gives a different route for cycling than walking where bicycle=no footways exist', () => {
    let differs = 0
    const ids = net.places.map((p) => p.id)
    for (let i = 0; i < ids.length; i += 3)
      for (let j = i + 1; j < ids.length; j += 5) {
        const w = findRoute(net, ids[i], ids[j], 'walk')
        const c = findRoute(net, ids[i], ids[j], 'cycle')
        if (w.ok && c.ok && w.route.nodes.join() !== c.route.nodes.join()) differs++
      }
    expect(differs).toBeGreaterThan(0)
  }, 60_000) // hundreds of routes: can pass 5 s on a slow or busy machine

  it('builds directions that start, arrive and list landmarks in route order', () => {
    const r = findRoute(net, byName('Main Block'), byName('Cricket Ground'), 'walk')
    if (!r.ok) throw new Error(r.message)
    const { steps, landmarks } = buildDirections(r.route, net)
    expect(steps[0].kind).toBe('start')
    expect(steps.at(-1)!.kind).toBe('arrive')
    expect(steps.at(-1)!.text).toContain('Cricket Ground')
    for (let i = 1; i < steps.length; i++) expect(steps[i].distance).toBeGreaterThanOrEqual(steps[i - 1].distance)
    for (let i = 1; i < landmarks.length; i++) expect(landmarks[i].distance).toBeGreaterThanOrEqual(landmarks[i - 1].distance)
    expect(landmarks.every((l) => l.place.id !== r.route.start.id && l.place.id !== r.route.end.id)).toBe(true)
  })
})

describe('search', () => {
  const places = buildNetwork(campus as unknown as CampusData).places
  it('ranks an exact name first and ignores punctuation', () => {
    expect(searchPlaces(places, 'c-block')[0].name).toBe('C-Block')
    expect(searchPlaces(places, 'hostel j')[0].name).toBe('Tejas Hall (J Hostel)')
  })
  it('returns nothing for no match or an empty query', () => {
    expect(searchPlaces(places, 'zzz')).toEqual([])
    expect(searchPlaces(places, '  ')).toEqual([])
  })
})

describe('survey edits', () => {
  const doorPlace = (entrances?: LatLng[]): Place => ({ ...pl('pB', -0.0004, 0.001), entrances })

  it('a "no" verdict blocks a path for that mode only; "yes" lifts the guessed rules', () => {
    const net = buildNetwork(toy, undefined, { places: [], entrances: {}, paths: { '3': { cycle: 'no' } } })
    const e = net.adj.get('A')!.find((x) => x.wayId === 3)!
    expect(edgeCost(e, MODES.cycle)).toBeNull()
    expect(edgeCost(e, MODES.walk)).toBe(e.length)
    const steps: Edge = { id: 'e', from: 'a', to: 'b', length: 10, wayId: 1, tags: { highway: 'steps', 'survey:skate': 'yes' }, estimated: false, againstOneway: false }
    expect(edgeCost(steps, MODES.skate)).toBe(10)
  })

  it('cycle paths count as skateboard paths, unless you marked them "no" for skateboarding', () => {
    const edge = (tags: Record<string, string>): Edge => ({ id: 'e', from: 'a', to: 'b', length: 10, wayId: 1, tags, estimated: false, againstOneway: false })
    expect(edgeCost(edge({ highway: 'cycleway', surface: 'gravel' }), MODES.skate)).toBe(10)
    expect(edgeCost(edge({ highway: 'track', 'survey:cycle': 'yes' }), MODES.skate)).toBe(10)
    expect(edgeCost(edge({ highway: 'cycleway', 'survey:skate': 'no' }), MODES.skate)).toBeNull()
    expect(edgeCost(edge({ highway: 'track', surface: 'gravel' }), MODES.skate)).toBeNull()
  })

  it('a segment verdict wins over a whole-way verdict', () => {
    const net = buildNetwork(toy, undefined, { places: [], entrances: {}, paths: { '3': { cycle: 'no' }, '3:2': { cycle: 'yes' } } })
    const seg = (i: number) => [...net.adj.values()].flat().find((x) => x.id === `3:${i}:f`)!
    expect(seg(1).tags['survey:cycle']).toBe('no')
    expect(seg(2).tags['survey:cycle']).toBe('yes')
  })

  it('routes leave from the surveyed entrance, not the nearest outline point', () => {
    // pB sits between B (north) and C (south); with a door next to C the route must use C.
    const near = (e?: LatLng[]) => buildNetwork(toy, { nodes: {}, ways: [], places: [doorPlace(e), pl('pD', 0, 0.00205)] }, { places: [], entrances: e ? { pB: e } : {}, paths: {} })
    const viaDoor = findRoute(near([[-0.00095, 0.001]]), 'pB', 'pD', 'walk')
    if (!viaDoor.ok) throw new Error(viaDoor.message)
    expect(viaDoor.route.nodes[0]).toBe('C')
    expect(viaDoor.route.path[0]).toEqual([-0.00095, 0.001])
  })

  it('picks the best of several entrances', () => {
    const net = buildNetwork(toy, { nodes: {}, ways: [], places: [doorPlace(), pl('pD', 0, 0.00205)] }, { places: [], entrances: { pB: [[-0.00095, 0.001], [-0.00005, 0.0019]] }, paths: {} })
    const r = findRoute(net, 'pB', 'pD', 'walk')
    if (!r.ok) throw new Error(r.message)
    expect(r.route.path[0]).toEqual([-0.00005, 0.0019])
  })
})

describe('mostly-guessed routes', () => {
  it('refuses a cycle route that is mostly straight-line guess, but still walks it', () => {
    // pE sits beside the B-D footway, which bikes may not use: by bike only straight lines reach it.
    const net = buildNetwork(toy, { nodes: {}, ways: [], places: [pl('pE', 0.0001, 0.0015), pl('pF', 0.0001, 0.0019)] })
    const bike = findRoute(net, 'pE', 'pF', 'cycle')
    expect(bike.ok ? 'ok' : bike.reason).toBe('guess')
    expect(findRoute(net, 'pE', 'pF', 'walk').ok).toBe(true)
  })
})

describe('joining a place to the paths', () => {
  it('does not route via a dead-end path just because its loose end is nearest', () => {
    // Road A-N-B; a spur from B comes back to S, a loose end 6 m from place p. The road at N is 22 m from p.
    const net = buildNetwork(
      {
        source: { attribution: 'test' },
        boundary: [],
        nodes: { A: [0, 0], N: [0, 0.0005], B: [0, 0.002], S: [0.00015, 0.0005] },
        gates: {},
        ways: [
          { id: 1, nodes: ['A', 'N', 'B'], tags: { highway: 'service' } },
          { id: 2, nodes: ['B', 'S'], tags: { highway: 'footway' } },
        ],
        places: [pl('q', 0, -0.00005), pl('p', 0.0002, 0.0005)],
      },
    )
    const r = findRoute(net, 'q', 'p', 'walk')
    if (!r.ok) throw new Error(r.message)
    expect(r.route.nodes.at(-1)).toBe('N')
    expect(r.route.distance).toBeLessThan(100)
  })
})

describe('straightened map', () => {
  const proj = straighten(campus.boundary as LatLng[])
  it('round-trips coordinates', () => {
    for (const p of (campus.boundary as LatLng[]).slice(0, 20)) {
      const back = proj.fromMap(proj.toMap(p))
      expect(back[0]).toBeCloseTo(p[0], 9)
      expect(back[1]).toBeCloseTo(p[1], 9)
    }
  })
  it('keeps real distances', () => {
    const [a, b] = [campus.boundary[0], campus.boundary[5]] as LatLng[]
    const [ma, mb] = [proj.toMap(a), proj.toMap(b)]
    expect(Math.hypot(ma[0] - mb[0], ma[1] - mb[1])).toBeCloseTo(haversine(a, b), 0)
  })
})
