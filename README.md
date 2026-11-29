# TIET Navigator

[![CI](https://github.com/Aayush657/Campus_navigator/actions/workflows/ci.yml/badge.svg)](https://github.com/Aayush657/Campus_navigator/actions/workflows/ci.yml)

A campus map for Thapar Institute of Engineering and Technology (TIET), Patiala. Pick where you are and where you want to go, choose to walk, cycle or skateboard, and it guides you there one landmark at a time. No GPS, no tracking, no backend.

**Live demo:** (https://campus-navigator-iz10.netlify.app)

![TIET Navigator](public/og-image.png)

## Features

- **Routes for three ways of travelling.** Walking, cycling and skateboarding each follow their own rules: bikes obey one-way roads and stay off footpaths marked no-cycling, skateboards avoid steps and unpaved ground, and every cycle path also counts as a skateboard path.
- **Directions by landmark.** Instead of "go 120 m north-east", you get "After 75 m, pass Ira Hall (I Hostel) on your left". Press Next as you reach each one.
- **Honest about what it doesn't know.** Links from a building to the nearest path are marked as estimates. Bike routes that would mostly cut straight through buildings are refused, and walking is offered instead. When walking is simply quicker, it says so.
- **Real campus data.** The map is drawn from OpenStreetMap, then corrected by hand from an on-campus survey: building entrances, missing paths and places, which paths are fine for cycling and skateboarding, and fixed names and positions.
- **Map drawn by the app itself.** No map tiles: buildings, paths and green areas are drawn from OpenStreetMap shapes, turned so the campus sits straight on screen.
- Light and dark themes, a fold-away legend, and a layout that works on phones.

## How it works

1. **Data.** A script downloads the campus paths, buildings and places from OpenStreetMap and turns them into one JSON file. Survey corrections in `src/data/edits.json` are applied on top.
2. **Graph.** Every path becomes edges between points, with real lengths in metres. Places join the nearest few paths, so a dead-end path can't force a detour.
3. **Routing.** Dijkstra's algorithm finds the cheapest route. Each mode gives every path a cost: the real length, made higher for paths that mode should avoid, or ruled out entirely. A second, different route is found by making the first one more expensive and searching again.
4. **Directions.** The route is turned into steps by looking for turns and the landmarks you pass on each side.

The full technical notes are in [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

## Tech stack

React 19, TypeScript, Vite, Tailwind CSS, Leaflet (react-leaflet), Vitest. OpenStreetMap data via the Overpass API.

## Running it locally

Needs Node.js 20 or newer.

```bash
npm install
npm run dev
```

Then open http://localhost:5173.

| Command              | What it does                                             |
| -------------------- | -------------------------------------------------------- |
| `npm run dev`        | Development server with hot reload                       |
| `npm test`           | Unit tests                                               |
| `npm run build`      | Type-check and build the static site into `dist/`        |
| `npm run preview`    | Serve the built site locally                             |
| `npm run build:data` | Rebuild `src/data/campus.json` from `data/osm-raw.json` |

## Project structure

```
src/
  lib/          routing: graph building, Dijkstra, mode rules, directions, search, map projection
  components/   map, place search, mode picker, route card, legend
  data/         campus.json (from OpenStreetMap), edits.json (survey corrections)
  text.ts       every word shown on the site
scripts/        turns the raw OpenStreetMap download into campus.json
data/           the raw OpenStreetMap download and the query used to fetch it
docs/           technical notes
```

## Tests

29 unit tests cover Dijkstra (checked against a brute-force reference on the real campus graph), the rules for each mode, routing between every pair of a sample of places, direction generation, place search, the map projection and how the survey data is applied. They run on every push with GitHub Actions.

## Credits

Built by [Aayush Sharma](https://github.com/Aayush657). Not an official university app.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the Open Database License. Code under the [MIT License](LICENSE).
