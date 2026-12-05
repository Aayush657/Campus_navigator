# TIET Navigator

A campus navigator for Thapar Institute of Engineering and Technology (TIET), Patiala. Pick a start and a destination, choose to walk, cycle or skateboard, and it guides you there one landmark at a time.

Version 2 adds a **Python backend**: a FastAPI REST API with its own graph routing engine (Dijkstra and A\*), PostgreSQL for accounts, saved trips and community obstacle reports, and an admin review flow that closes paths for routing. The original browser app still works on its own (offline or on a static host), using the TypeScript engine as a fallback.

**Live demo (frontend only for now; routes are worked out in the browser until the backend is deployed):** https://campus-navigator-iz10.netlify.app

| Plan a route | Report a blocked path | Admin approves → routes avoid it |
| --- | --- | --- |
| ![TIET Navigator](frontend/public/og-image.png) | ![Picking a path to report](docs/screenshots/report-pick-path.jpg) | ![Rerouted around a closure](docs/screenshots/rerouted-around-closure.jpg) |

## Contents

[Features](#features) · [Architecture](#architecture) · [Tech stack](#tech-stack) · [Backend structure](#backend-structure) · [Database](#database) · [API](#api) · [Authentication](#authentication) · [Routing](#routing-algorithms) · [Transport modes](#transport-modes) · [Obstacle reports](#obstacle-reporting-workflow) · [Running locally](#running-locally) · [Docker](#docker) · [Configuration](#configuration) · [Tests](#tests) · [Deployment](#deployment) · [Limitations](#known-limitations) · [Future work](#future-improvements)

Further reading: [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md) (data and routing rules in depth), [docs/AUDIT_AND_PLAN.md](docs/AUDIT_AND_PLAN.md) (the audit done before the backend was built).

## Features

- **Routes for three ways of travelling.** Walking, cycling and skateboarding each follow their own rules: bikes obey one-way roads and stay off footpaths marked no-cycling, skateboards avoid steps and unpaved ground, and every cycle path also counts as a skateboard path.
- **Directions by landmark**, such as "After 75 m, pass Ira Hall (I Hostel) on your left", one step at a time.
- **Two routing algorithms in Python**: Dijkstra and A\* with a heuristic that provably never overestimates for this cost model. Both return the same distances; A\* settles about a third as many nodes.
- **Alternative routes** that are genuinely different (overlap and length limits), up to 3 on request.
- **Accounts and saved trips.** A saved trip is recomputed when opened, and flags when today's route differs, for example because of a closure.
- **Community obstacle reports.** Users report a blocked path by clicking it on the map. Nothing changes until an administrator approves; approval closes that path segment for routing (optionally until a given time), and marking the report fixed reopens it.
- **Works without the backend.** If the API can't be reached, the app routes in the browser exactly as before and says so.
- **Real campus data** from OpenStreetMap, corrected by an on-campus survey. Light and dark themes; works on phones.

## Architecture

```mermaid
flowchart TB
    subgraph Browser
        UI["React + TypeScript UI<br/>(MapView, RoutePanel, AccountPanel...)"]
        TS["TypeScript routing engine<br/>offline fallback"]
        UI -- "frontend/src/api/client.ts" --> API
        UI -. "backend unreachable" .-> TS
    end

    subgraph Server["FastAPI (modular monolith)"]
        API["HTTP layer: app/api/v1<br/>validation (Pydantic), auth dependencies"]
        SVC["Services: routing, auth, saved routes,<br/>reports, closures"]
        ENG["Routing engine: app/routing<br/>graph, Dijkstra, A*, alternatives, directions"]
        API --> SVC
        SVC --> ENG
    end

    DATA[("frontend/src/data/*.json<br/>campus graph: version-controlled")]
    DB[("PostgreSQL<br/>users, saved routes, reports,<br/>closures, computed routes")]

    DATA -- "loaded once at startup" --> ENG
    DATA -- "bundled at build time" --> TS
    SVC -- "SQLAlchemy 2.0" --> DB
```

Design decisions, in short:

- **One source of truth for geography.** The campus graph stays in version-controlled JSON (`frontend/src/data/`), read by both the browser and the server. PostgreSQL stores only what changes at runtime. Copying the graph into tables would create two copies that drift apart.
- **The engine knows nothing about HTTP or SQL.** `app/routing` is plain Python with no FastAPI or SQLAlchemy imports, so it is tested in isolation and could be reused elsewhere.
- **Closures never edit the graph.** The graph is built once and is immutable. Each route request fetches the active closures (one indexed query) and passes them to the router as an extra restriction. Concurrent requests can't see a half-updated graph, and expired closures stop applying by themselves.
- **No Redis, Celery or microservices.** Nothing here needs them; see [Known limitations](#known-limitations) for when that would change.

## Tech stack

| Layer | Technology | Why |
| --- | --- | --- |
| Frontend | React 19, TypeScript, Vite, Tailwind, Leaflet | Existing app, kept as is |
| API | FastAPI, Pydantic v2 | Validation, serialisation and OpenAPI docs from type hints |
| Database | PostgreSQL 16, SQLAlchemy 2.0, Alembic, psycopg 3 | Real constraints and row locks; typed ORM; versioned migrations |
| Auth | Argon2id (`argon2-cffi`), JWT (`PyJWT`) | Memory-hard password hashing; stateless signed tokens |
| Quality | pytest, HTTPX (TestClient), Hypothesis, Ruff, mypy (strict), Vitest, oxlint | |
| Delivery | Docker, Docker Compose, nginx, GitHub Actions | |

## Project structure

```
frontend/                React app (Netlify builds this folder; see netlify.toml)
  src/                   components/, api/ (talks to the backend), lib/ (in-browser routing engine)
  src/data/              campus map JSON, shared with the backend
  e2e/                   Playwright end-to-end test (starts the backend too)
  Dockerfile, nginx.conf production image: built app served by nginx, /api forwarded to the backend
backend/                 FastAPI API (Render builds backend/Dockerfile from the repository root)
docs/                    how the data and routing rules work, the original audit
docker-compose.yml       full stack; docker-compose.dev.yml: PostgreSQL only, for development
```

### Backend

```
backend/
  app/
    main.py              create_app(): settings, DB engine, graph, middleware, routers
    cli.py               python -m app.cli seed | check
    core/                config (env vars), security (hashing, JWT), errors, middleware, rate limiter
    db/session.py        engine and per-request session
    models/              SQLAlchemy tables: user, route (saved + computed), report (+ history), closure
    schemas/             Pydantic request/response models
    services/            business logic: routing, auth, saved_routes, reports, closures
    api/deps.py          dependencies: DB session, current user, admin check, rate limits
    api/v1/              thin HTTP handlers: health, locations, routes, auth, saved_routes, reports, closures, admin
    routing/             the engine: geo, models, graph, restrictions, dijkstra, astar,
                         route_generator, directions, search
  alembic/               migrations
  tests/                 routing/ (engine + parity), api/, db/, test_security_config.py
  scripts/               benchmark.py, docker-entrypoint.sh, create-test-db.sql
```

## Database

```mermaid
erDiagram
    users ||--o{ saved_routes : "owns (cascade delete)"
    users ||--o{ computed_routes : "computed (set null)"
    users ||--o{ obstacle_reports : "reported (set null)"
    obstacle_reports ||--o{ report_status_history : "history (cascade)"
    obstacle_reports ||--o| edge_closures : "led to (unique, set null)"
    users ||--o{ edge_closures : "approved / lifted"

    users {
        int id PK
        varchar email UK "lower-case (CHECK)"
        varchar password_hash "Argon2id"
        varchar display_name
        varchar role "user | admin (CHECK)"
        bool is_active
        timestamptz created_at
        timestamptz updated_at
    }
    saved_routes {
        int id PK
        int user_id FK
        varchar name "UNIQUE per user"
        varchar source_id "place id (JSON graph)"
        varchar destination_id "CHECK differs from source"
        varchar transport_mode "CHECK"
        varchar algorithm "CHECK"
        float distance_m "when saved"
    }
    computed_routes {
        uuid id PK "random: share link"
        int user_id FK "nullable"
        varchar source_id
        varchar destination_id
        varchar transport_mode
        varchar algorithm
        float distance_m
        jsonb result "full response snapshot"
        timestamptz created_at
    }
    obstacle_reports {
        int id PK
        int reporter_id FK
        varchar category "CHECK"
        text description "5-1000 chars (CHECK)"
        varchar location_id "nullable"
        varchar segment_id "nullable, CHECK one of the two"
        varchar status "pending | approved | rejected | resolved"
        int reviewed_by_id FK
        timestamptz reviewed_at
        text review_note
    }
    report_status_history {
        int id PK
        int report_id FK
        varchar from_status
        varchar to_status
        int changed_by_id FK
        text note
        timestamptz changed_at
    }
    edge_closures {
        int id PK
        varchar segment_id "wayId:n"
        text reason
        timestamptz starts_at
        timestamptz ends_at "nullable, CHECK > starts_at"
        int report_id FK "UNIQUE, nullable"
        int approved_by_id FK
        timestamptz approved_at
        timestamptz lifted_at "nullable"
        int lifted_by_id FK
    }
```

Indexes cover every foreign key, `users.email` (unique), `obstacle_reports (status, created_at)` for the review queue, `edge_closures.segment_id`, and a **partial index** on `edge_closures (starts_at, ends_at) WHERE lifted_at IS NULL` for the per-request active-closures query.

`location_id` and `segment_id` can't be foreign keys because the graph lives in JSON. The services check them against the loaded graph and return 404 for unknown ids.

**Migrations** are managed by Alembic (`backend/alembic/versions/`). **Seeding** (`python -m app.cli seed`) creates the administrator from `ADMIN_EMAIL` / `ADMIN_PASSWORD` if missing, or promotes an existing account. It never deletes data or resets a password, so it runs on every container start.

## API

Interactive documentation: `/docs` (Swagger UI), generated from the code. All endpoints are under `/api/v1`. Errors always look like `{"error": {"code": "...", "message": "...", "details": ...}}`.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | - | API status, database status, version, graph size (503 if DB down) |
| GET | `/locations?q=&category=&limit=&offset=` | - | Paginated list with filters |
| GET | `/locations/search?q=&limit=` | - | Ranked search (same ranking as the place picker) |
| GET | `/locations/{id}` | - | One location |
| POST | `/routes` | optional | Plan a route; stored and returned with an id |
| GET | `/routes/{id}` | - | A stored route (the UUID acts as a share link) |
| POST | `/auth/register` | - | Create an account (rate limited) |
| POST | `/auth/login` | - | Get a JWT (rate limited) |
| GET | `/auth/me` | user | Current user |
| POST / GET | `/saved-routes` | user | Save a trip / list your trips |
| GET / DELETE | `/saved-routes/{id}` | owner | Trip with its route recomputed now / delete |
| POST / GET | `/reports` | user | Report a problem (rate limited) / list your reports |
| GET | `/reports/{id}` | owner or admin | Report with status history |
| GET | `/closures` | - | Paths closed now, with coordinates for the map |
| GET | `/admin/reports?status=` | admin | Review queue (default: pending) |
| POST | `/admin/reports/{id}/approve` | admin | Approve; closes the path for path categories |
| POST | `/admin/reports/{id}/reject` | admin | Reject |
| POST | `/admin/reports/{id}/resolve` | admin | Mark fixed; lifts its closure |
| GET / POST | `/admin/closures` | admin | List closures / close a segment directly |
| POST | `/admin/closures/{id}/lift` | admin | Reopen a segment |

### Example: planning a route

```http
POST /api/v1/routes
Content-Type: application/json

{"source_id": "s:mx1uf532", "destination_id": "w1028320602", "transport_mode": "walk", "algorithm": "astar", "alternatives": 1}
```

Response `201 Created` (a real response from the Docker stack, with lists shortened):

```json
{
  "id": "cd24d8d2-f100-4eef-b904-c78122b4c8a5",
  "created_at": "2026-11-29T20:38:30.436363Z",
  "source": { "id": "s:mx1uf532", "name": "Main Gate" },
  "destination": { "id": "w1028320602", "name": "Main Block" },
  "transport_mode": "walk",
  "algorithm": "astar",
  "route": {
    "coordinates": [[30.3520608, 76.3736407], [30.352063, 76.3736307], "..."],
    "nodes": ["12973592036", "14402377820", "12279021254", "..."],
    "segments": ["1582636921:1", "1582636921:2", "1582636921:3", "..."],
    "distance_m": 655.94,
    "estimated_distance_m": 21.34,
    "duration_s": 472.3,
    "start_connector": { "start": [30.3520608, 76.3736407], "end": [30.352063, 76.3736307], "length_m": 0.99 },
    "end_connector": { "start": [30.354062, 76.3695358], "end": [30.354245, 76.3695351], "length_m": 20.35 },
    "steps": [
      { "kind": "start", "text": "Start at Main Gate and head west along the campus road", "at": [30.3520608, 76.3736407], "distance_m": 0.0, "place_id": "s:mx1uf532", "estimated": false, "turn": null },
      { "kind": "turn", "text": "After 85 m, turn left onto the campus road", "at": [30.3520065, 76.3728065], "distance_m": 82.91, "place_id": null, "estimated": false, "turn": "left" },
      { "kind": "turn", "text": "After 240 m, turn right onto the campus road near Auditorium", "at": [30.3516866, 76.3703175], "distance_m": 325.21, "place_id": "w395118276", "estimated": false, "turn": "right" },
      "..."
    ],
    "landmarks": [
      { "location_id": "w395118276", "name": "Auditorium", "side": "right", "distance_m": 301.27 },
      { "location_id": "n12201826935", "name": "Stationery", "side": "left", "distance_m": 422.1 },
      "..."
    ]
  },
  "alternatives": ["... same shape as route ..."],
  "meta": { "closures_applied": 0, "nodes_settled": 1216, "compute_ms": 14.73, "speed_kmh": 5.0 }
}
```

Failures: unknown location → `404 location_not_found`; bad mode, algorithm or body → `422 validation_error`; too many alternatives → `422 too_many_alternatives`; no acceptable route → `422` with `no_access`, `unreachable` or `mostly_estimated`.

## Authentication

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI
    participant D as PostgreSQL
    B->>A: POST /auth/register {email, password, display_name}
    A->>D: INSERT user (password hashed with Argon2id)
    B->>A: POST /auth/login {email, password}
    A->>D: SELECT user by email
    A-->>B: {access_token (JWT, 60 min), token_type: "bearer"}
    B->>A: GET /saved-routes  (Authorization: Bearer <token>)
    A->>A: verify signature (HS256 only) and expiry
    A->>D: load user by id: must exist and be active
    A->>D: SELECT ... WHERE user_id = <that user>
    A-->>B: 200 your trips only
```

- Passwords are hashed with Argon2id; plaintext is never stored or logged.
- Tokens hold only the user id. Role and active status are read from the database on every request, so a disabled account stops working immediately.
- Unknown email and wrong password give the same 401 and take the same time.
- No refresh tokens: after 60 minutes the user signs in again (see future work).
- The browser keeps the token in `localStorage`. That is readable by any script on the page, so the app renders no user-supplied HTML; an httpOnly cookie would be the stronger option.

## Routing algorithms used

The engine (`backend/app/routing/`) is a Python port of the frontend engine, checked against it on **801 sampled routes** (every place to three others, in each mode). Node sequences, distances, direction text and alternatives all match exactly (`tests/routing/test_parity.py`).

- **Graph.** An adjacency list of 856 nodes and 1,934 directed edges (962 path segments, each stored once per direction so one-way rules apply per mode). Built once at startup, in about 30–130 ms on my laptop.
- **Cost vs distance.** The search minimises *cost* = length × mode preference factor. Reported distance is always the sum of physical lengths.
- **Dijkstra** uses `heapq` with lazy deletion (stale heap entries are skipped instead of decrease-key) and predecessor edges for path reconstruction. O((V + E) log V) time, O(V + E) space.
- **A\*** uses the same loop, ordered by `g + h` with h(n) = haversine(n, target) × *f_min*, where *f_min* is the mode's smallest cost factor (0.9 for cycling, 1 otherwise). Every edge costs at least *f_min* × its length, and a path is never shorter than the straight line, so h never overestimates (admissible). The triangle inequality makes it consistent too, so A\* returns the same optimal cost as Dijkstra. Tested on random graphs (Hypothesis), the real campus, and every edge for consistency.
- **Places are not nodes.** Each place joins the network through short estimated "connectors" to up to 3 nearby paths (or its surveyed doors), and every pair is searched.
- **Alternatives** use the penalty method: segments already offered cost 3×, search again, accept only if ≤ 1.5× as long and sharing ≤ 60% with each route already offered. Yen's k-shortest paths was considered and rejected: on a street grid its next-best paths differ by tiny detours, so it would need many more searches plus the same overlap filter.

**Measured performance** (`python backend/scripts/benchmark.py`, real campus, 178 place pairs per row, one laptop, two runs). Times include anchoring, all anchor-pair searches and one alternative.

| Mode | Algorithm | Median | Avg nodes settled |
| --- | --- | --- | --- |
| walk | Dijkstra | 18–46 ms | 2,995 |
| walk | A\* | 6–15 ms | 990 |
| cycle | Dijkstra | 23–48 ms | 2,889 |
| cycle | A\* | 7–19 ms | 1,155 |
| skate | Dijkstra | 37–52 ms | 3,094 |
| skate | A\* | 17–19 ms | 1,198 |

The node counts are deterministic. The times varied between runs because of other load on the machine, so run the script yourself rather than quoting these. The frontend asks for A\*.

## Transport modes

All rules live in one place per engine (`backend/app/routing/restrictions.py`, `frontend/src/lib/modes.ts`):

| Rule | Walking | Cycling | Skateboarding |
| --- | --- | --- | --- |
| Speed (time estimate) | 5 km/h | 15 km/h | 10 km/h |
| Access tag | `foot` | `bicycle` | `foot` |
| Obeys one-way | no | yes | no |
| Never uses | - | steps | steps, tracks, unpaved surfaces |
| Preference factors | none | footway/pedestrian 1.3, path 1.2, cycleway 0.9 | path 1.6, service 1.1, parking aisle/driveway ×1.2, unknown surface ×1.15 |

Survey verdicts (`frontend/src/data/edits.json`) override these per segment, and every cycle path counts as a good skateboard path. Approved closures block a segment for every mode. See [HOW-IT-WORKS](docs/HOW-IT-WORKS.md#transport-modes) for what is OSM data and what is an assumption.

## Obstacle reporting workflow

```mermaid
stateDiagram-v2
    [*] --> pending: user reports (path or place)
    pending --> approved: admin approves
    pending --> rejected: admin rejects
    approved --> resolved: admin marks fixed
    note right of approved: path categories create a closure,\nso routing avoids that segment
    note right of resolved: closure lifted
```

1. A signed-in user picks a category (blocked path, construction, inaccessible path, wrong place, wrong connection), clicks the path on the map (or picks a place), and describes it.
2. The API checks that the segment or place exists and stores the report as **pending**. Routing is unchanged.
3. An admin sees it under *Account → Review reports* and approves it (optionally with an end time) or rejects it.
4. Approving a path report creates a closure in the same transaction. The report row is locked while it changes, so two admins can't approve it twice.
5. New route requests avoid the segment; saved trips that used it show as changed; the map draws it in red.
6. When it's fixed, the admin marks the report **resolved** and the closure is lifted. A closure with an end time stops applying by itself.

Every status change is recorded in `report_status_history`.

## Running locally

Needs Node.js 20+, Python 3.11+ and Docker (for PostgreSQL).

```powershell
docker compose -f docker-compose.dev.yml up -d
```

That starts PostgreSQL on `127.0.0.1:5433` with an app database and a test database. Then the backend:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -e ".[dev]"
copy .env.example .env
alembic upgrade head
python -m app.cli seed
uvicorn app.main:create_app --factory --reload
```

The API is at http://127.0.0.1:8000 and its docs at http://127.0.0.1:8000/docs. In another terminal, the frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Vite forwards `/api` to the backend (set `VITE_API_PROXY` if it isn't on port 8000). Without the backend the app still works, routing in the browser.

| Command | What it does |
| --- | --- |
| `npm run dev` / `build` / `test` / `lint` (in `frontend/`) | Frontend dev server, production build, Vitest, oxlint |
| `npm run test:e2e` (in `frontend/`) | End-to-end test in Chromium (desktop and phone sizes) |
| `npm run build:data` (in `frontend/`) | Rebuild `src/data/campus.json` from `data/osm-raw.json` |
| `npm run parity:export` (in `frontend/`) | Re-export the TypeScript routes the Python parity test compares against |
| `pytest` (in `backend/`) | All backend tests |
| `ruff check .`, `ruff format .`, `mypy app` | Lint, format, type check |
| `python -m app.cli check` | Load the campus graph and print its size |
| `python scripts/benchmark.py` | Routing performance on the real campus |

## Docker

```powershell
copy .env.example .env
```

Edit `.env` and set real secrets, then:

```powershell
docker compose up --build
```

Open http://localhost:8080 (API docs at http://localhost:8080/docs). This starts:

- `db`: PostgreSQL 16 with a named volume (`pgdata`). It is **not** published to the host.
- `backend`: runs `alembic upgrade head` and the idempotent seed, then uvicorn with 2 workers as a non-root user. It has a health check on `/api/v1/health`.
- `frontend`: nginx serving the built app and forwarding `/api` and `/docs` to the backend, so the browser sees one origin.

Compose refuses to start if `POSTGRES_PASSWORD` or `JWT_SECRET` is missing. To reset everything, including data:

```powershell
docker compose down -v
```

## Configuration

Settings are environment variables (`backend/app/core/config.py`). Secrets have no defaults.

| Variable | Required | Default | Meaning |
| --- | --- | --- | --- |
| `DATABASE_URL` | yes | - | `postgresql+psycopg://user:pass@host:port/db` |
| `JWT_SECRET` | yes | - | At least 32 characters |
| `ENVIRONMENT` | | `development` | `development`, `test` or `production` |
| `ACCESS_TOKEN_MINUTES` | | 60 | Token lifetime |
| `CORS_ORIGINS` | | `["http://localhost:5173","http://localhost:8080"]` | JSON list; `*` is refused |
| `CAMPUS_DATA_DIR` | | `frontend/src/data` | Folder with `campus.json`, `edits.json`, `manual.json` |
| `MAX_ALTERNATIVES` | | 3 | Upper limit for `alternatives` |
| `LOGIN_RATE_LIMIT` / `REPORT_RATE_LIMIT` | | 10/min per IP, 20/hour per user | |
| `TRUST_PROXY_HEADERS` | | false | Read client IP from `X-Forwarded-For` (only behind your own proxy) |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | | - | Used by the seed command |
| `DOCS_ENABLED` | | true | Serve `/docs` |
| `VITE_API_URL` (frontend build) | | `/api/v1` | Where the browser sends API calls |

## Tests

| Suite | Count | What it covers |
| --- | --- | --- |
| Backend: routing engine | 55 | Dijkstra (hand-built graphs, Bellman-Ford reference), A\* agreement and admissibility (Hypothesis, real campus, every edge), one-way/access/steps/surface rules, survey edits, anchoring, alternatives, closures, directions, search, **parity with the TypeScript engine on 801 routes** |
| Backend: API | 82 | Health (incl. database down), locations and pagination, routing success and every validation error, persistence, auth (expired/forged/`alg:none` tokens, disabled users, rate limits), ownership, admin-only endpoints, the full report → approve → reroute → resolve flow, closure time windows, body size limit, CORS, security headers |
| Backend: database and security units | 20 | Unique/check/foreign-key constraints, cascades, migrations, idempotent seeding, hashing, token tampering, settings validation |
| Frontend: routing and map data | 29 | The in-browser engine and survey edits (from version 1) |
| Frontend: API code | 11 | The API client (tokens, error format, unreachable server), route planning with fallback to the device, waiting for a sleeping backend to wake |
| End-to-end (Playwright) | 2 | In a real browser, on desktop and phone sizes, against the real backend and database: register, plan, save a trip, report a path by clicking it on the map, approve as admin, check the route avoids it, mark it fixed |

Backend and end-to-end tests run against a real PostgreSQL (start it with `docker-compose.dev.yml`). The end-to-end test starts its own backend and frontend on ports 8766 and 5392 and resets the test database first; run it from `frontend/` with the backend's virtual environment active (`npx playwright install chromium` once). Each test runs inside a transaction that is rolled back, so tests don't affect each other. CI (`.github/workflows/ci.yml`) runs frontend lint, tests and build; backend ruff, format check, mypy and pytest against a PostgreSQL service; `alembic check`; the end-to-end test; and both Docker builds.

## Deployment

The full stack is verified to run locally with `docker compose up --build`: health checks pass, migrations and seeding run on start, and the page, API and docs are served through nginx. **The backend is not deployed anywhere public yet.** The Netlify demo runs the frontend on its own, planning routes in the browser, so accounts, saved trips and reports are hidden there. To deploy:

1. Any host that runs Docker Compose (a small VM) can run `docker-compose.yml` as is. Put HTTPS in front (Caddy, or a managed load balancer) and set `CORS_ORIGINS` to the real origin.
2. Or split it: a managed PostgreSQL, the backend image on a container platform (set `DATABASE_URL`, `JWT_SECRET`, `TRUST_PROXY_HEADERS` as appropriate), and the static frontend on Netlify with `VITE_API_URL` pointing at the API (add that origin to `CORS_ORIGINS`).
3. Run `alembic upgrade head` on each release (the container does this on start).

## Known limitations

- **Campus data is incomplete.** OpenStreetMap lacks some buildings (there is no library inside the campus outline in OSM), and only one gate is named. See [HOW-IT-WORKS](docs/HOW-IT-WORKS.md#known-limitations-and-assumptions).
- **Closures apply to all modes.** A path that is fine on foot but not by bike needs a survey verdict in `edits.json`, not a closure.
- **Admins can't add new paths or places through the API.** New geometry goes through `edits.json` (reviewed in version control), to keep one source of truth.
- **Rate limits are per process.** Each uvicorn worker counts separately and counts reset on restart. Several servers would need a shared store (Redis) or limits at the proxy.
- **`computed_routes` grows without limit.** Nothing deletes old rows yet; a scheduled `DELETE WHERE created_at < now() - interval '30 days'` would fix this.
- **The first request for a place in a mode is slower.** Anchors are computed lazily and then cached per (place, mode, closures).
- **Tokens live in `localStorage`** and there are no refresh tokens (see Authentication).
- **Some paths are mapped right beside another.** Where two paths run a metre or two apart, tapping picks whichever is on top, even zoomed in. The picked path is highlighted and named, so you can see which one you reported.
- **Times are averages** with no stops, crowds or slopes, and there is no indoor routing.

## Future improvements

- Refresh tokens in httpOnly cookies, and password reset by email.
- Closures for specific modes, and a "closed until" banner on affected saved trips.
- Admin editing of places and new paths, written back as `edits.json` changes for review.
- A cleanup job for old computed routes.
- Precomputing per-mode edge costs to speed up Dijkstra.
- Deploy the full stack with HTTPS.

## Credits

Built by [Aayush Sharma](https://github.com/Aayush657). Not an official university app.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the Open Database License. Code under the [MIT License](LICENSE).
