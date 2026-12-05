import { useCallback, useEffect, useMemo, useRef } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import L from 'leaflet'
import { CircleMarker, MapContainer, Marker, Pane, Polygon, Polyline, Popup, Tooltip, useMap } from 'react-leaflet'
import { straighten, type Projection } from '../lib/projection'
import type { ActiveClosure } from '../api/types'
import type { Route } from '../lib/router'
import type { LatLng, Network, Place, Shape } from '../lib/types'
import { TEXT } from '../text'
import { CATEGORY } from './icons'

export interface Focus {
  at: LatLng
  key: number
  /** Open this place's popup after flying to it. */
  placeId?: string
}

interface Props {
  onReady: (map: L.Map) => void
  net: Network
  dark: boolean
  start: Place | null
  end: Place | null
  route: Route | null
  otherRoute: Route | null
  onSelectOther: () => void
  focus: Focus | null
  onSetStart: (p: Place) => void
  onSetEnd: (p: Place) => void
  /** Paths closed right now (from the backend), drawn in red. */
  closures?: ActiveClosure[]
  /** When set, every path is clickable and a click reports its segment id ("wayId:n"). */
  onPickSegment?: ((segment: string) => void) | null
  pickedSegment?: string | null
}

const COLORS = {
  light: {
    campus: '#f3efe4', edge: '#7c7c7c', building: '#d8cdbb', buildingEdge: '#b1a48e', green: '#cfe3bf', pitch: '#b5d8a5',
    water: '#a5cde6', parking: '#e2e0da', road: '#ffffff', roadEdge: '#b9b4a8', foot: '#8f8472', ring: '#ffffff',
  },
  dark: {
    campus: '#1c2027', edge: '#4b5563', building: '#343b47', buildingEdge: '#4b5565', green: '#1e3326', pitch: '#22402a',
    water: '#1c3552', parking: '#262b33', road: '#4a5260', roadEdge: '#121418', foot: '#7b8494', ring: '#111317',
  },
}
type Palette = (typeof COLORS)['light']

const SHAPE_ORDER: Shape['kind'][] = ['green', 'pitch', 'parking', 'water', 'building']
const shapeStyle = (k: Shape['kind'], c: Palette): L.PathOptions =>
  k === 'building' ? { color: c.buildingEdge, weight: 1, fillColor: c.building, fillOpacity: 1 } : { stroke: false, fillColor: c[k], fillOpacity: 1 }

/** Lowest zoom Leaflet may ever use; the real limit (whole campus in view) is set by FitCampus. */
const MIN_ZOOM = -5

const ROADS = ['service', 'residential', 'unclassified', 'tertiary', 'secondary', 'primary', 'living_street', 'road']

type Role = 'normal' | 'start' | 'end'
const iconCache = new Map<string, L.DivIcon>()

function placeIcon(place: Place, role: Role, ring: string): L.DivIcon {
  const key = `${place.category}:${role}:${ring}`
  const cached = iconCache.get(key)
  if (cached) return cached
  const c = CATEGORY[place.category]
  const size = role === 'normal' ? 24 : 32
  const border = role === 'start' ? '#059669' : role === 'end' ? '#e11d48' : ring
  const html = renderToStaticMarkup(
    <div
      style={{
        width: size,
        height: size,
        background: c.color,
        border: `${role === 'normal' ? 2 : 4}px solid ${border}`,
        borderRadius: '9999px',
        display: 'grid',
        placeItems: 'center',
        color: '#fff',
      }}
    >
      <c.Icon size={role === 'normal' ? 13 : 16} strokeWidth={2.25} />
    </div>,
  )
  const icon = L.divIcon({ html, className: 'place-icon', iconSize: [size, size], iconAnchor: [size / 2, size / 2] })
  iconCache.set(key, icon)
  return icon
}

function FitCampus({ bounds }: { bounds: L.LatLngBounds }) {
  const map = useMap()
  const done = useRef(false)
  useEffect(() => {
    // Fit once, on first load (hot reloads must not move the view), and only once the map has a
    // size: a page opened in a hidden tab or pane can start at 0x0.
    const fit = () => {
      if (done.current || !map.getSize().x) return
      done.current = true
      map.fitBounds(bounds, { padding: [16, 16], animate: false })
    }
    // Leaflet only notices window resizes; this also catches layout changes of the map's box.
    const ro = new ResizeObserver(() => {
      map.invalidateSize()
      fit()
    })
    ro.observe(map.getContainer())
    map.invalidateSize()
    fit()
    return () => ro.disconnect()
  }, [map, bounds])
  useEffect(() => {
    // Never zoom out past the whole campus. Redone on resize, since that changes the fitting zoom.
    const lock = () => {
      if (!map.getSize().x) return
      // getBoundsZoom never answers below the current limit, so lift the limit first;
      // otherwise a smaller map (phone rotated, browser shrunk) keeps the old, too-high limit.
      map.setMinZoom(MIN_ZOOM)
      map.setMinZoom(map.getBoundsZoom(bounds, false, L.point(32, 32)))
    }
    lock()
    map.on('resize', lock)
    return () => {
      map.off('resize', lock)
    }
  }, [map, bounds])
  return null
}

/** Tags the container while zoomed out, so CSS can shrink the markers. */
function ZoomedOutClass() {
  const map = useMap()
  useEffect(() => {
    const update = () => map.getContainer().classList.toggle('zoomed-out', map.getZoom() < -0.5)
    update()
    map.on('zoomend', update)
    return () => {
      map.off('zoomend', update)
    }
  }, [map])
  return null
}

function FitRoute({ route, proj }: { route: Route | null; proj: Projection }) {
  const map = useMap()
  useEffect(() => {
    if (!route) return
    // Include both markers: the route itself stops at the building's edge or door.
    const pts: LatLng[] = [...route.path, [route.start.lat, route.start.lon], [route.end.lat, route.end.lon]]
    map.fitBounds(L.latLngBounds(pts.map(proj.toMap)), { padding: [30, 30], maxZoom: 1 })
  }, [route, map, proj])
  return null
}

function FlyTo({ focus, proj, onArrive }: { focus: Focus | null; proj: Projection; onArrive: (f: Focus) => void }) {
  const map = useMap()
  useEffect(() => {
    if (!focus) return
    map.once('moveend', () => onArrive(focus))
    map.flyTo(proj.toMap(focus.at), Math.max(map.getZoom(), 1), { duration: 0.6 })
  }, [focus, map, proj, onArrive])
  return null
}

/** One forward edge per way segment, for drawing segments. */
const segmentsOf = (net: Network) => [...net.adj.values()].flat().filter((e) => e.id.endsWith(':f'))
/** "wayId:n:f" -> "wayId:n", the id the backend uses for reports and closures. */
const segmentKey = (edgeId: string) => edgeId.slice(0, edgeId.lastIndexOf(':'))

export function MapView(props: Props) {
  const { onReady, net, dark, start, end, route, otherRoute, onSelectOther, focus, onSetStart, onSetEnd, closures = [], onPickSegment, pickedSegment } = props
  const data = net.data
  const c = dark ? COLORS.dark : COLORS.light
  const proj = useMemo(() => straighten(data.boundary), [data.boundary])
  const m = proj.toMap
  const campusBounds = useMemo(() => L.latLngBounds(data.boundary.map(proj.toMap)), [data.boundary, proj])
  const shapes = useMemo(() => [...(data.shapes ?? [])].sort((a, b) => SHAPE_ORDER.indexOf(a.kind) - SHAPE_ORDER.indexOf(b.kind)), [data.shapes])
  const segments = useMemo(() => segmentsOf(net), [net])
  const markerRefs = useRef(new Map<string, L.Marker>())
  const openPopup = useCallback((f: Focus) => {
    if (f.placeId) markerRefs.current.get(f.placeId)?.openPopup()
  }, [])
  const doors = [start, end].filter((p) => p !== null)

  return (
    <div className="relative h-full w-full">
      <MapContainer
        crs={L.CRS.Simple}
        center={campusBounds.getCenter()}
        zoom={0}
        minZoom={MIN_ZOOM}
        // Panning stops a little past the campus edge.
        maxBounds={campusBounds.pad(0.1)}
        maxBoundsViscosity={1}
        maxZoom={2.5}
        zoomSnap={0.25}
        className="h-full w-full"
        ref={(map) => {
          if (map) onReady(map)
        }}
        attributionControl={false}
      >
        {/* The campus itself: ground, then green areas, pitches, water, buildings. */}
        <Polygon positions={data.boundary.map(m)} pathOptions={{ color: c.edge, weight: 2, fillColor: c.campus, fillOpacity: 1 }} interactive={false} />
        {shapes.map((s, i) => (
          <Polygon key={i} positions={s.ring.map(m)} pathOptions={shapeStyle(s.kind, c)} interactive={false} />
        ))}
        {data.ways
          .filter((w) => ROADS.includes(w.tags.highway))
          .map((w) => (
            <Polyline key={`c${w.id}`} positions={w.nodes.map((n) => m(net.coords.get(n)!))} pathOptions={{ color: c.roadEdge, weight: 8 }} interactive={false} />
          ))}
        {data.ways.map((w) => {
          const road = ROADS.includes(w.tags.highway)
          return (
            <Polyline
              key={w.id}
              positions={w.nodes.map((n) => m(net.coords.get(n)!))}
              pathOptions={road ? { color: c.road, weight: 6 } : { color: c.foot, weight: 2, dashArray: w.tags.highway === 'footway' ? undefined : '4 4' }}
              interactive={false}
            />
          )
        })}
        {/* Paths from your survey (newPaths in edits.json). */}
        {segments
          .filter((e) => String(e.wayId).startsWith('p:'))
          .map((e) => (
            <Polyline
              key={`p${e.id}${e.from}`}
              positions={[m(net.coords.get(e.from)!), m(net.coords.get(e.to)!)]}
              pathOptions={ROADS.includes(e.tags.highway) ? { color: c.road, weight: 6 } : { color: c.foot, weight: 2, dashArray: e.tags.highway === 'footway' ? undefined : '4 4' }}
              interactive={false}
            />
          ))}
        {segments
          .filter((e) => e.estimated)
          .map((e) => (
            <Polyline key={e.id + e.from} positions={[m(net.coords.get(e.from)!), m(net.coords.get(e.to)!)]} pathOptions={{ color: '#d97706', weight: 3, dashArray: '6 6' }} interactive={false} />
          ))}

        {closures.map((cl) => (
          <Polyline key={`closed${cl.id}`} positions={cl.coordinates.map(m)} pathOptions={{ color: '#dc2626', weight: 7, dashArray: '8 6' }}>
            <Tooltip sticky>
              {TEXT.legendClosed}: {cl.reason}
            </Tooltip>
          </Polyline>
        ))}
        {/* Picking a path for a report: wide invisible lines make thin footpaths easy to tap. Their own
            pane sits above buildings and markers (z 600), so a tap next to a building picks the path. */}
        {onPickSegment && (
          <Pane name="pick" style={{ zIndex: 640 }}>
            {segments.map((e) => {
              const seg = segmentKey(e.id)
              return (
                <Polyline
                  key={`pick${e.id}${e.from}`}
                  positions={[m(net.coords.get(e.from)!), m(net.coords.get(e.to)!)]}
                  // The class names the segment, so the end-to-end test can click a known path.
                  pathOptions={{ className: `pick-${seg.replaceAll(':', '-')}`, ...(seg === pickedSegment ? { color: '#dc2626', weight: 8, opacity: 0.9 } : { color: '#dc2626', weight: 18, opacity: 0.01 }) }}
                  eventHandlers={{ click: () => onPickSegment(seg) }}
                />
              )
            })}
          </Pane>
        )}
        {!onPickSegment && pickedSegment && (
          <Polyline positions={segments.filter((e) => segmentKey(e.id) === pickedSegment).flatMap((e) => [m(net.coords.get(e.from)!), m(net.coords.get(e.to)!)])} pathOptions={{ color: '#dc2626', weight: 8, opacity: 0.9 }} interactive={false} />
        )}

        {otherRoute && (
          <Polyline positions={otherRoute.path.map(m)} pathOptions={{ color: '#6b7280', weight: 6, opacity: 0.6 }} eventHandlers={{ click: onSelectOther }}>
            <Tooltip sticky>{TEXT.legendOther}</Tooltip>
          </Polyline>
        )}
        {route && (
          <>
            <Polyline positions={route.path.slice(1, -1).map(m)} pathOptions={{ color: '#2563eb', weight: 6 }} interactive={false} />
            {[route.startConnector, route.endConnector].map((k, i) => (
              <Polyline key={i} positions={[m(k.from), m(k.to)]} pathOptions={{ color: '#2563eb', weight: 4, dashArray: '2 8', lineCap: 'round' }}>
                <Tooltip sticky>{TEXT.legendGuess}</Tooltip>
              </Polyline>
            ))}
          </>
        )}

        {doors.flatMap((p) =>
          (p.entrances ?? []).map((d, i) => (
            <CircleMarker
              key={`${p.id}-door-${i}`}
              center={m(d)}
              radius={4}
              pathOptions={{ color: dark ? '#f9fafb' : '#111827', weight: 2, fillColor: '#facc15', fillOpacity: 1 }}
              interactive={false}
            />
          )),
        )}

        {net.places.map((p) => {
          const role: Role = p.id === start?.id ? 'start' : p.id === end?.id ? 'end' : 'normal'
          const cat = CATEGORY[p.category]
          return (
            <Marker
              key={p.id}
              position={m([p.lat, p.lon])}
              icon={placeIcon(p, role, c.ring)}
              zIndexOffset={role === 'normal' ? 0 : 1000}
              ref={(mk) => {
                if (mk) markerRefs.current.set(p.id, mk)
              }}
            >
              <Tooltip direction="top" offset={[0, -12]}>
                {p.name}
              </Tooltip>
              <Popup closeButton={false} offset={[0, -6]}>
                <div className="min-w-44">
                  <p className="text-xs" style={{ color: cat.color }}>
                    {cat.label}
                  </p>
                  <p className="text-sm font-bold">{p.name}</p>
                  <div className="mt-2 flex gap-1.5">
                    {[
                      { label: TEXT.startHere, cls: 'bg-emerald-600 hover:bg-emerald-700', go: onSetStart },
                      { label: TEXT.goHere, cls: 'bg-rose-600 hover:bg-rose-700', go: onSetEnd },
                    ].map((b) => (
                      <button
                        key={b.label}
                        type="button"
                        className={`flex-1 rounded px-2 py-1 text-xs text-white ${b.cls}`}
                        onClick={() => {
                          b.go(p)
                          markerRefs.current.get(p.id)?.closePopup()
                        }}
                      >
                        {b.label}
                      </button>
                    ))}
                  </div>
                  <p className="mt-1.5 text-[10px] opacity-60">
                    {p.osm === 'survey' ? TEXT.sourceSurvey : p.osm === 'manual' ? TEXT.sourceManual : TEXT.sourceOsm}
                  </p>
                </div>
              </Popup>
            </Marker>
          )
        })}

        {focus && <CircleMarker key={focus.key} center={m(focus.at)} radius={14} pathOptions={{ color: '#2563eb', weight: 3, fillOpacity: 0.15 }} className="focus-pulse" />}
        <ZoomedOutClass />
        <FitCampus bounds={campusBounds} />
        <FitRoute route={route} proj={proj} />
        <FlyTo focus={focus} proj={proj} onArrive={openPopup} />
      </MapContainer>

      {/* The map is turned to sit straight, so north is not straight up. */}
      <div
        className="pointer-events-none absolute right-2 top-2 z-[500] grid size-10 place-items-center rounded-full border border-gray-400 bg-white text-gray-800 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
        title={`North (map turned ${Math.abs(proj.degrees)}°)`}
      >
        <div className="flex flex-col items-center leading-none" style={{ transform: `rotate(${-proj.degrees}deg)` }}>
          <span className="text-[10px] font-bold">{TEXT.north}</span>
          <span className="text-sm">▲</span>
        </div>
      </div>
      <p className="absolute bottom-0 right-0 z-[500] bg-white/80 px-1.5 text-[11px] text-gray-600 dark:bg-black/60 dark:text-gray-400">
        <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="underline">
          {TEXT.mapCredit}
        </a>
      </p>
    </div>
  )
}

/** Fits the whole campus into view; used by the "Whole campus" button. */
export function showWholeCampus(map: L.Map, net: Network) {
  const proj = straighten(net.data.boundary)
  map.flyToBounds(L.latLngBounds(net.data.boundary.map(proj.toMap)), { padding: [16, 16], duration: 0.6 })
}
