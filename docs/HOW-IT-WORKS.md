# TIET Navigator: how it works

The full technical notes: data pipeline, graph building, routing, transport-mode rules, directions, survey data, tests and known limits. For a quick overview see the [README](../README.md).

> **Version 2 note.** This file describes the routing rules and the browser engine (`frontend/src/lib/`). Paths in this file are relative to the `frontend/` folder. Since version 2 the same rules are also implemented in Python (`backend/app/routing/`), and the app asks the FastAPI backend for routes first, using the browser engine only when the backend can't be reached. Where this file says "there is no backend", that is still true for the static Netlify build. The backend, database and API are described in the README.


An interactive map of Thapar Institute of Engineering and Technology (TIET), Patiala. Pick a start, a destination and a way to travel (walking, cycling or skateboarding), and the app finds the shortest suitable route. It shows the distance, the estimated time and directions told through the landmarks you pass. It uses no GPS or location tracking: you choose both places yourself.

- Real geography: every path, building and place comes from OpenStreetMap (OSM).
- Routing with Dijkstra's algorithm on a weighted graph built from the OSM path network.
- Each mode has its own rules: cyclists avoid footways tagged `bicycle=no` and obey one-way roads; skateboards avoid steps, unpaved surfaces and rough paths, but every cycle path counts as a good skateboard path.
- Directions are generated from the route itself, for example "After 75 m, pass Ira Hall (I Hostel) on your left". They come one step at a time: press Next when you reach a step, Previous to go back. A box shows the distance covered, to the next step and remaining.
- The map is drawn by the app itself from OSM shapes (no map tiles), turned 7.5° so the campus sits straight. Outside the campus is a plain colour. A north arrow shows the real north.
- Cycle and skateboard routes that would be mostly a straight-line guess (for example into the pedestrian market) are refused with a clear message, and walking is offered instead (`maxGuessShare` in `ROUTING`).
- When cycling or skateboarding would take longer than walking (for example when the bike has to go round a one-way loop for a 40 m trip), or is not possible at all, a box offers to switch to walking.
- Light and dark themes, a legend of place types, and a layout that works on phones (map on top, form below).
- Real survey data from campus (`src/data/edits.json`): building entrances, which paths are fine for cycling and skateboarding, missing places and paths, and corrected positions.

## Running it

Needs Node.js 20 or newer.

```powershell
npm install
```

```powershell
npm run dev
```

Then open http://localhost:5173.

| Command              | What it does                                                 |
| -------------------- | ------------------------------------------------------------ |
| `npm run dev`        | Development server with hot reload                           |
| `npm test`           | Unit tests (Vitest)                                          |
| `npm run build`      | Type-check and build a static site into `dist/`              |
| `npm run preview`    | Serve the built `dist/` locally                              |
| `npm run build:data` | Rebuild `src/data/campus.json` from `data/osm-raw.json`      |

There is no backend. Routing runs in the browser: the graph has about 850 nodes, and a route takes a few milliseconds. `dist/` can be hosted on any static host.

## Project layout

```
data/
  overpass-query.txt     Overpass query that downloads the campus from OSM
  osm-raw.json           Raw OSM download (input to the build script)
scripts/
  build-campus-data.mjs  Turns osm-raw.json into src/data/campus.json
src/
  data/
    campus.json          Generated dataset: path nodes, ways, gates, places, campus boundary, background shapes
    edits.json           Survey data: entrances, path verdicts, new places and paths, moved places
    manual.ts            Hand-added paths and places (shown as "estimated")
  text.ts                Every word the website shows, in one place
  lib/                   Logic, no React
    types.ts             Shared types
    geo.ts               Haversine distance, bearings, point-to-segment and polygon geometry
    network.ts           Builds the graph (adjacency list) from the dataset
    dijkstra.ts          Dijkstra's algorithm with a binary heap
    modes.ts             Per-mode rules and speeds (all assumptions live here)
    router.ts            Snaps places to the graph, runs Dijkstra, finds an alternative route
    instructions.ts      Landmark detection and step-by-step directions
    search.ts            Place search ranking
    projection.ts        Turns lat/lon into flat metres, rotated so the campus sits straight
    routing.test.ts      Unit tests
    survey.test.ts       Tests for how edits.json is applied
  components/
    MapView.tsx          Leaflet map: draws the campus, markers, route lines, popups
    Legend.tsx           Key to the marker colours and route lines
    ui.ts                Shared card and button styles
    PlaceSearch.tsx      Accessible search combobox (start and destination)
    ModeSelector.tsx     Walking / cycling / skateboarding selector
    RoutePanel.tsx       Distance, time and the one-step-at-a-time directions card
    icons.tsx            Category colours and icons, skateboard icon
  App.tsx                Layout and state
```

## Where the data comes from

`data/osm-raw.json` was downloaded from the Overpass API on 2026-11-28 using `data/overpass-query.txt`. The query takes the campus outline (OSM way 395256540, tagged `amenity=university`) and fetches, inside it:

- every `highway=*` way (roads, footways, cycleways, paths), which become the routing graph
- every named feature (buildings, grounds, shops, cafes), which become the selectable places
- gates and other barriers
- every building, grass area, pitch, water body and car park, which are only drawn on the map

`scripts/build-campus-data.mjs` then:

1. keeps the OSM tags that matter for routing (`highway`, `surface`, `access`, `foot`, `bicycle`, `oneway`, `service`)
2. sorts each named feature into a category (academic, hostel, food and so on) using its OSM tags
3. merges neighbouring features with identical names (the four "Tennis Court" pitches become one place)
4. labels the dormitories OSM calls "A Block" to "F Block" as "A Block (hostel)" and so on, so they are not confused with the academic "B-Block" or "C-Block". The suffix comes from their `building=dormitory` tag.

Current numbers: 850 path nodes, 177 ways, 6 gates, 83 places and 200 background shapes.

To refresh the data after OSM has been improved:

```powershell
curl.exe -s -A "campus-map-builder/1.0" --data-urlencode "data@data/overpass-query.txt" https://overpass-api.de/api/interpreter -o data/osm-raw.json
```

```powershell
npm run build:data
```

Map data © OpenStreetMap contributors, under the [ODbL](https://www.openstreetmap.org/copyright). The app loads no map tiles: `MapView.tsx` draws the boundary, shapes and paths itself on a flat Leaflet map (`CRS.Simple`), using `src/lib/projection.ts` to turn latitude and longitude into metres and rotate them. The rotation angle is the one that gives the campus outline the smallest bounding box.

## How the campus graph is built

The graph is an adjacency list, `Map<nodeId, Edge[]>`, built in `src/lib/network.ts`:

- **Nodes** are OSM nodes on path ways: junctions, bends and the ends of paths. Each has a latitude and longitude.
- **Edges** are the segments between consecutive nodes on a way. Each segment becomes two directed edges, one for each direction, because one-way rules depend on the mode. An edge stores:
  - `length`: metres, from the haversine (great-circle) formula
  - `tags`: the way's OSM tags (`highway`, `surface`, `access`, `bicycle`, `oneway` and so on)
  - `barrier`: the tags of a gate at either end, if there is one
  - `againstOneway`: true if this direction goes against a `oneway` tag
  - `estimated`: true for hand-added edges from `manual.ts`

**Places are not graph nodes.** Buildings in OSM are outlines, not points on a path. At routing time, `anchors()` in `router.ts` connects each place to the nearest graph node that the chosen mode can use, measuring to the building's outline rather than its centre. It also tries the nearest point of up to two other paths within 20 m of that, and keeps whichever gives the shortest whole route, so a dead-end path that happens to be closest cannot force a detour (`anchorSlackMetres` and `anchorChoices` in `ROUTING`). If a building has surveyed doors (see the survey data section below), it connects each door instead, and the router tries every door pair and keeps the shortest route. That short link (the **connector**) is the one part of every route that is not mapped. It is drawn as a dotted line, counted in the distance, and reported as "estimated" in the panel. Places further than 150 m from any usable path are reported as unreachable rather than joined by a long invented line.

Snapping only considers the largest connected part of the network for that mode. For cycling it is the strongly connected part: nodes you can both reach and leave without riding the wrong way down a one-way road. Without this, a place could snap onto a one-way stub near a gate and become impossible to route to.

## How Dijkstra's algorithm works here

`src/lib/dijkstra.ts` is a standard Dijkstra with a binary min-heap:

1. Set the start node's distance to 0 and every other node's to infinity, and push the start onto the heap.
2. Pop the node `u` with the smallest known distance. Skip it if it was already settled: the heap can hold stale copies, because a node is pushed again whenever a shorter distance is found ("lazy deletion" instead of a decrease-key operation).
3. Mark `u` settled. If `u` is the destination, stop: its distance can no longer improve, because all edge costs are non-negative.
4. For each edge `u -> v`, ask the mode for the edge's cost. If the mode may not use the edge, the cost is `null` and the edge is skipped. If `dist(u) + cost` beats `v`'s best distance so far, record it, remember the edge used to reach `v`, and push `v`.
5. When the destination is settled, follow the remembered edges back to the start to rebuild the path.

This runs in O((V + E) log V). The function is generic: it knows nothing about campuses or modes, only nodes, edges and a cost function.

**Cost and distance are kept separate.** The cost Dijkstra minimises is `edge length × preference factor` for the mode. With every factor at 1 (as for walking), the result is the pure shortest distance. Factors slightly above 1 let a mode accept a slightly longer route to avoid, say, a footway on a bicycle. The distance shown to the user is always the real length in metres, never the cost. The time shown is `distance ÷ speed` for the mode.

**Alternative route.** After the shortest route is found, its segments are made three times as expensive and Dijkstra runs again. The result is offered as an alternative only if it is at most 1.5 times as long and shares at most 60% of its length with the first route. These limits are in `ROUTING` in `router.ts`.

## Transport modes

All rules and numbers are in `src/lib/modes.ts`, one object per mode:

| Rule                                    | Walking       | Cycling                          | Skateboarding                                   |
| --------------------------------------- | ------------- | -------------------------------- | ----------------------------------------------- |
| Speed for the time estimate             | 5 km/h        | 15 km/h                          | 10 km/h                                         |
| OSM access tag used                     | `foot`        | `bicycle`                        | `foot` (OSM has no skateboard tag)              |
| Obeys `oneway`                          | no            | yes                              | no                                              |
| Never uses                              | -             | steps                            | steps, tracks, unpaved surfaces                 |
| Preference factors (above 1 = avoid)    | none          | footway 1.3, path 1.2, cycleway 0.9 | path 1.6, campus road 1.1, driveway and parking lane 1.2, unknown surface 1.15 |
| Cycle paths                             | -             | preferred (0.9)                  | always good (plain length), like your own "Good" verdict |

What is real data and what is an assumption:

- **From OSM:** 21 ways (mostly footways) and the Back Gate are tagged `bicycle=no`; 19 roads are one-way; some ways are tagged `access=private`; 56 ways have `surface=paved`.
- **From your survey:** every cycle path is fine for skateboards. A cycle path here is a `highway=cycleway` or any path you marked Good for cycling. This is `usesCyclePaths` in `modes.ts`; a "Not OK" you set for skateboarding still wins.
- **Assumed:** that cyclists may use footways not tagged `bicycle=no` but prefer roads; that skaters follow pedestrian access; that an untagged surface may be rough; that `highway=path` is usually rough. No steps are mapped on campus yet, so the "no steps" rule is ready for when they are.

With these rules, the three modes give different routes for 87% of place pairs.

## How the directions are generated

`src/lib/instructions.ts` works only from the computed route and the place data. Nothing is written per route.

- **Landmarks:** a place counts as passed if its outline (or point) comes within 30 m of the route. Its position along the route orders the list, and the cross product of the route direction with the direction to the place gives "on your left" or "on your right".
- **Turns:** at each junction on the route (a node where three or more segments meet), the change in compass bearing is measured. Changes under 35° are ignored, 35 to 60° are "bear left/right", and larger changes are "turn". A turn is described "near" the closest landmark within 45 m. Two turns less than 20 m apart become one instruction ("turn right, then left").
- **Steps:** start, turns and landmarks in route order, each with the distance since the previous step, then arrival. Steps that use an estimated connector are flagged.

All thresholds are in `DIRECTIONS` at the top of the file.

## Survey data (edits.json)

Everything checked on the ground is in `src/data/edits.json`, which the app reads on top of the OpenStreetMap data. It is plain JSON, edited by hand:

- `places`: places missing from OSM.
- `entrances`: door positions per place id. Routes start and end only at those doors.
- `paths`: your verdict per path piece for cycling and skateboarding. "no" blocks that piece for that mode; "yes" allows it at its plain length, overriding the guesses in `modes.ts`. Walking is never affected.
- `newPaths`: paths missing from OSM, as a list of points with OSM-style tags.
- `moved`: new positions for OSM places. A moved place loses its OSM outline, so routes go to the new spot (or to its doors).
- `renamed`: corrected names per place id, for typos copied from OSM.
- `hidden`: place ids to leave out, such as a duplicate of another place.

```json
{
  "places": [{ "id": "s:abc", "name": "Central Library", "category": "library", "lat": 30.3551, "lon": 76.368, "rings": [], "osm": "survey" }],
  "entrances": { "w123456": [[30.35512, 76.36801]] },
  "paths": { "395256515:12": { "skate": "no" }, "395256520": { "cycle": "yes" } },
  "newPaths": [{ "id": "p:abc", "points": [[30.3551, 76.368], [30.3553, 76.3684]], "tags": { "highway": "cycleway", "survey:cycle": "yes" } }],
  "moved": { "w1028320602": [30.354245, 76.3695351] },
  "renamed": { "w1582733211": "ELC Building" },
  "hidden": ["n12201826937"]
}
```

A `paths` key is either `wayId:n`, the n-th segment of a way counting from 1, or just `wayId` for the whole way. A segment key wins over a whole-way key. Place ids are the ones in `src/data/campus.json` (`w` plus the OSM way id, `n` plus the node id), so they survive a data refresh as long as OSM keeps the same feature. A `newPaths` point joins the network when it lies within 0.5 m of a path node or path; new paths are stored as coordinates, not node ids, so they survive a data refresh too.

## Changing the wording

All visible text is in `src/text.ts`: titles, labels, buttons, legend entries and category names. The direction sentences are built in `src/lib/instructions.ts`, and route error messages are in `src/lib/router.ts`.

## Adding buildings and paths

**Best option: fix OpenStreetMap.** Add the building or path at [openstreetmap.org](https://www.openstreetmap.org) (Edit opens the iD editor; join new paths to existing ones at shared points), wait a few minutes, then re-download and run `npm run build:data` (see above). The app then treats it as verified data.

**For data not in OSM yet**, edit `src/data/manual.ts`. Everything there is marked "estimated" in the app.

Add a place:

```ts
export const manualPlaces: Place[] = [
  { id: 'm:library', name: 'Central Library', category: 'library', lat: 30.35512, lon: 76.36801, rings: [], osm: 'manual' },
]
```

`lat` and `lon` must be measured, for example by right-clicking the building on openstreetmap.org and choosing "Show address". `rings` can hold the building outline as `[[lat, lon], ...]` for better snapping and landmark detection.

Add a path:

```ts
export const manualNodes: Record<string, LatLng> = {
  'm:library-door': [30.35512, 76.36801],
}

export const manualWays: WayData[] = [
  { id: 'm:lib-path', nodes: ['3823651741', 'm:library-door'], tags: { highway: 'footway' } },
]
```

A way's `nodes` can mix existing OSM node ids (find them in `src/data/campus.json`, or click a node on openstreetmap.org) with new `m:` nodes that you list in `manualNodes`. Tags follow OSM conventions, so `bicycle: 'no'`, `oneway: 'yes'` and `surface: 'gravel'` work the same way as in OSM data. Hand-added paths are drawn dashed orange on the map.

To change a mode's behaviour, edit its entry in `modes.ts`. To add a mode, add an entry there, add its id to `ModeId` in `types.ts`, and give it an icon in `icons.tsx`.

## Tests

`npm test` runs 29 tests in `src/lib/routing.test.ts` and `src/lib/survey.test.ts`:

- Dijkstra on a hand-built graph: the correct path and length, start equal to destination, unreachable and unknown nodes
- Dijkstra against an independent Bellman-Ford implementation on the real campus graph
- Mode rules: cyclists avoid a `bicycle=no` footway that walkers use, skateboards refuse steps and gravel, cyclists obey one-way roads, travel time from speed
- Edge cases: same start and destination, unknown places and modes, a place with no usable path nearby, connector lengths included in the distance
- Real campus: routes exist between sampled place pairs in every mode, cycling differs from walking somewhere, and directions start, arrive and list landmarks in order
- Search ranking
- Survey edits: "no" blocks a path for one mode only, "yes" lifts the guessed rules, segment verdicts beat whole-way verdicts, routes leave from a surveyed door, and the best of several doors is chosen
- The straightened map: coordinates round-trip, and distances on the map match real distances
- Survey data: a new path splits the path it joins and two new paths join each other; a moved place gets its new spot; places can be renamed and hidden
- Mostly-guessed routes: a cycle route that would be mostly straight-line guess is refused, while walking still works

Checked by hand in the browser at desktop and phone sizes: light and dark themes, choosing places, route drawing and fitting, the alternative route, stepping through directions, the walking suggestion and the Whole campus button.

## Known limitations and assumptions

- **The OSM map of the campus is incomplete.** Some buildings are missing. Notably, there is no library in the OSM data inside the campus outline, so the Library category is currently empty. The app does not invent one: add it to OSM or `manual.ts` with measured coordinates. A few names are as OSM has them, including typos such as "ELC Buildingm" and duplicates such as "SBI BanK" next to "State Bank of India".
- **Only one gate is named in OSM** (Back Gate). The other five gates are used for routing but are not selectable places.
- **Building entrances are not in OSM.** Until a building's doors are added to `edits.json`, routes start and end at the point on the outline nearest a path, which may not be the door. The link from a door or outline to the path is a straight line, marked "estimated".
- **North is not straight up.** The map is turned 7.5° so the campus sits straight. Directions like "head north" use real compass directions, so check the north arrow.
- **Surface, kerbs, slopes and steps are mostly untagged.** The skateboard and cycling preferences are reasonable guesses, set out in `modes.ts`. They are not survey data.
- **Path access can differ on the ground**: closed gates, restricted hours, construction. The app reflects OSM as of 2026-11-27.
- **Times are averages** with no stops, crowds or waiting at gates.
- **Landmark radius:** a large ground or building more than 30 m from the route is not mentioned, even if visible. Change `landmarkRadius` to tune this.
- **Indoor routing** (floors, stairs inside buildings) is not modelled.
