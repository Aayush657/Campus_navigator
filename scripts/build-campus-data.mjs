// Converts the raw Overpass export (data/osm-raw.json) into the compact dataset the app loads
// (src/data/campus.json). Run: npm run build:data
// The script only extracts and classifies; graph construction happens in src/lib/network.ts.
import { readFileSync, writeFileSync } from 'node:fs'

const CAMPUS_WAY_ID = 395256540
const raw = JSON.parse(readFileSync(new URL('../data/osm-raw.json', import.meta.url), 'utf8'))

const round = (x) => Math.round(x * 1e7) / 1e7
const pt = (g) => [round(g.lat), round(g.lon)]

const WAY_TAGS = ['highway', 'name', 'surface', 'access', 'foot', 'bicycle', 'oneway', 'service', 'footway', 'layer']
const GATE_TAGS = ['barrier', 'name', 'access', 'foot', 'bicycle']
const pick = (tags, keys) => Object.fromEntries(keys.filter((k) => tags[k] !== undefined).map((k) => [k, tags[k]]))

const nodes = {}
const ways = []
const gates = {}
const places = []
const shapes = []
let boundary = []

// Background areas drawn under everything else. Order matters: later kinds draw on top.
function shapeKind(t) {
  if (t.building) return 'building'
  if (t.natural === 'water' || t.leisure === 'swimming_pool') return 'water'
  if (['pitch', 'track', 'stadium'].includes(t.leisure)) return 'pitch'
  if (['grass', 'meadow', 'forest', 'recreation_ground'].includes(t.landuse) || ['park', 'garden'].includes(t.leisure) || ['wood', 'scrub', 'grassland'].includes(t.natural)) return 'green'
  if (['parking', 'motorcycle_parking', 'bicycle_parking'].includes(t.amenity)) return 'parking'
  return null
}

function category(t) {
  const n = (t.name || '').toLowerCase()
  if (t.barrier === 'gate' || t.entrance) return 'gate'
  if (/library/.test(n) || t.amenity === 'library') return 'library'
  if (t.amenity === 'theatre' || /auditorium|theatre/.test(n)) return 'auditorium'
  if (['restaurant', 'cafe', 'fast_food', 'ice_cream'].includes(t.amenity) || /canteen|cafe|kravings/.test(n)) return 'food'
  if (t.building === 'dormitory' || /hostel|\bhall\b/.test(n)) return 'hostel'
  if (t.leisure === 'park') return 'landmark'
  if (t.leisure || /sports|badminton/.test(n)) return 'sports'
  if (t.building === 'apartments' || t.landuse === 'residential' || /residential|quarters/.test(n)) return 'residential'
  if (t.shop || ['bank', 'marketplace'].includes(t.amenity) || t.building === 'commercial' || /health/.test(n)) return 'services'
  if (['university', 'school'].includes(t.building) || /block|department|lab|workshop|directorate/.test(n)) return 'academic'
  return 'landmark'
}

for (const e of raw.elements) {
  const t = e.tags || {}
  if (e.type === 'way' && e.id === CAMPUS_WAY_ID) {
    boundary = e.geometry.map(pt)
    continue
  }
  if (e.type === 'way' && t.highway) {
    e.nodes.forEach((id, i) => (nodes[id] = pt(e.geometry[i])))
    ways.push({ id: e.id, nodes: e.nodes.map(String), tags: pick(t, WAY_TAGS) })
  }
  if (e.type === 'node' && t.barrier) gates[e.id] = pick(t, GATE_TAGS)
  const kind = !t.highway && e.type === 'way' && shapeKind(t)
  if (kind) shapes.push({ kind, ring: e.geometry.map(pt) })

  // Named features become selectable places. Named highways are paths, not places.
  if (!t.name || t.highway) continue
  let ring = null
  if (e.type === 'way') ring = e.geometry.map(pt)
  if (e.type === 'relation') {
    const outer = e.members.find((m) => m.role === 'outer' && m.geometry)
    if (!outer) continue
    ring = outer.geometry.map(pt)
  }
  const [lat, lon] = ring
    ? [ring.reduce((s, p) => s + p[0], 0) / ring.length, ring.reduce((s, p) => s + p[1], 0) / ring.length]
    : [e.lat, e.lon]
  places.push({
    id: `${e.type[0]}${e.id}`,
    // OSM tags "A Block".."F Block" as dormitories, which reads like the academic "B-Block"; the suffix
    // comes from the building=dormitory tag, so it adds no unverified information.
    name: t.name.trim().replace(/\s+/g, ' ') + (t.building === 'dormitory' && /^[A-Z] Block$/.test(t.name.trim()) ? ' (hostel)' : ''),
    category: category(t),
    lat: round(lat),
    lon: round(lon),
    ...(ring ? { ring } : {}),
    osm: `${e.type}/${e.id}`,
  })
}

// Adjacent features with the same name (four "Tennis Court" pitches) become one place.
const merged = []
for (const p of places) {
  const twin = merged.find(
    (q) => q.name === p.name && q.category === p.category && Math.hypot(q.lat - p.lat, q.lon - p.lon) < 0.0012,
  )
  if (!twin) merged.push({ ...p, rings: p.ring ? [p.ring] : [] })
  else {
    twin.rings.push(...(p.ring ? [p.ring] : []))
    twin.osm += `,${p.osm}`
    twin.lat = round((twin.lat + p.lat) / 2)
    twin.lon = round((twin.lon + p.lon) / 2)
  }
}
for (const p of merged) delete p.ring

const out = {
  source: {
    attribution: 'Map data (c) OpenStreetMap contributors, ODbL',
    osmTimestamp: raw.osm3s?.timestamp_osm_base,
  },
  boundary,
  shapes,
  nodes,
  gates,
  ways,
  places: merged.sort((a, b) => a.name.localeCompare(b.name)),
}
writeFileSync(new URL('../src/data/campus.json', import.meta.url), JSON.stringify(out))
console.log(`shapes ${shapes.length}, nodes ${Object.keys(nodes).length}, ways ${ways.length}, gates ${Object.keys(gates).length}, places ${merged.length}`)
const byCat = {}
for (const p of merged) byCat[p.category] = (byCat[p.category] || 0) + 1
console.log(byCat)
