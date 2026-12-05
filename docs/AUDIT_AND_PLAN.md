# Repository audit and migration plan

Written before any code was changed. Every number here was checked against the code, not taken from the README.

## 1. What exists

| Area | Finding |
| --- | --- |
| Architecture | Static single-page app. React 19 + TypeScript + Vite + Tailwind + Leaflet (`CRS.Simple`, no tiles). No backend: graph building, routing and directions all run in the browser. Deployed to Netlify (`netlify.toml`). |
| Frontend structure | `src/App.tsx` holds all state (start, end, mode, alternative toggle, step). `components/` has `MapView`, `PlaceSearch`, `ModeSelector`, `RoutePanel`, `Legend`, `icons`, `ui`. All visible text is in `src/text.ts`. |
| Data | `src/data/campus.json` (generated from `data/osm-raw.json` by `scripts/build-campus-data.mjs`): **850 nodes, 177 ways, 6 gates, 83 places, 200 shapes, 39-point boundary**. `src/data/edits.json` (survey): 7 extra places, 1 entrance set, 0 path verdicts, 7 new paths, 22 moved places, 5 renames, 1 hidden. `src/data/manual.ts`: empty arrays. |
| Graph (`network.ts`) | Adjacency list `Map<nodeId, Edge[]>`. Each way segment gives two directed edges (`wayId:i:f` / `:b`), length by haversine, `againstOneway` flag, gate `barrier` tags, survey verdicts copied in as `survey:cycle` / `survey:skate` tags. Survey paths join existing nodes or split segments within 0.5 m; split pieces keep the parent segment id. |
| Routing (`dijkstra.ts`, `router.ts`) | Generic Dijkstra with a hand-written binary heap and lazy deletion. Places are not graph nodes: `anchors()` connects each place to up to 3 nearby nodes (or to each surveyed door) inside the mode's largest connected component (strongly connected for cycling). Every anchor pair is tried. Cycle/skate routes refused when >50% is estimated connector. |
| Mode rules (`modes.ts`) | Cost = length x factor, null = forbidden. Walk: factor 1 everywhere. Cycle: obeys oneway, no steps, `bicycle=no/private` blocked, footway/pedestrian 1.3, path 1.2, cycleway 0.9. Skate: foot access, no steps/track/unpaved, path 1.6, service 1.1, parking_aisle/driveway x1.2, unknown surface x1.15, cycle paths count as plain length. Survey `yes`/`no` override everything. |
| Alternative route | Penalty method: primary route's segments x3, search again. Accept if <=1.5x as long and shares <=60% of the primary's length. At most one alternative. |
| Directions (`instructions.ts`) | Landmarks: places within 30 m, side by cross product. Turns at junctions (degree >= 3) with >= 35 degree change; merges turns < 20 m apart; "near X" within 45 m. |
| Tests | Vitest, 29 tests (`routing.test.ts`, `survey.test.ts`), including Dijkstra vs Bellman-Ford on the real graph. All 29 pass on a clean clone; `npm run build` passes. |
| CI | `.github/workflows/ci.yml`: `npm ci`, `npm test`, `npm run build` on Node 24. |
| Deployment | Netlify static build of `dist/`. |

## 2. Missing backend capabilities

No server, no database, no accounts, no saved routes, no way to report an obstacle, no way for anyone to close a path without editing JSON and redeploying, no API for other clients, no Python anywhere.

## 3. Key decisions

1. **Canonical campus graph stays in version-controlled JSON** (`src/data/campus.json` + `edits.json` + `manual.json`). Both the browser and the Python backend read the same files, so there is one source of truth for geometry. PostgreSQL holds what changes at runtime: users, saved routes, computed routes, reports, report history and **closures** (dynamic restrictions keyed by the same `wayId:n` segment ids the survey already uses).
2. **Python routing engine is a port, not a wrapper**: same rules, same constants, same anchoring, verified against the TypeScript engine with an exported parity fixture.
3. **Closures never delete edges.** The in-memory graph is built once and never mutated. Each route request reads the set of active closures (one indexed query) and passes it to the router as an extra restriction. No shared mutable state, so concurrent requests can't see a half-updated graph, and expiry is automatic.
4. **Frontend keeps the TypeScript engine as an offline fallback.** It needs the local graph anyway to draw the paths. When the API is reachable, routes come from FastAPI; when it isn't (e.g. the existing Netlify deploy), the app still works and says it's routing offline. Account, report and saved-route features only appear when the API is reachable, so there are no dead buttons.
5. **Modular monolith, sync SQLAlchemy.** Routing is CPU-bound; sync endpoints run in FastAPI's thread pool. No Redis, Celery or queues: nothing needs them.

## 4. Risks

- Floating-point and tie-breaking differences between JS and Python could pick a different equal-cost path. Parity tests compare distances with a tolerance and node lists exactly, and report mismatches.
- Admin "manage edges" is limited to closures. Adding geometry through the API would create a second source of truth; new paths still go through `edits.json` review.
- JWT in `localStorage` is readable by XSS. Documented; the app renders no user HTML.

## 5. Phases

0. Audit (this file). 1. Backend foundation: config, app, DB, models, Alembic, health. 2. Routing engine + tests + parity. 3. Locations and routing API. 4. Auth, saved routes. 5. Reports, admin review, closures. 6. Frontend integration. 7. Docker, CI, docs, final verification.
