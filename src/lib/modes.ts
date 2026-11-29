import type { Edge, ModeId, Tags } from './types'

/**
 * Per-mode routing rules. Every number and list here is an assumption you can change:
 * OpenStreetMap tells us the path type, some access tags and a few surfaces, but not
 * kerbs, slopes or surface quality on most campus paths.
 *
 * Route cost = edge length x preference factor. A factor of 1 means "pure shortest distance";
 * a factor above 1 makes the router accept a slightly longer route to avoid that edge.
 * Reported distance is always the real length, never the cost.
 */
export interface ModeConfig {
  id: ModeId
  label: string
  /** Average speed used only for the time estimate. */
  speedKmh: number
  /** Value of the OSM access key for this mode ("foot", "bicycle"); null when OSM has none. */
  accessKey: 'foot' | 'bicycle' | null
  /** Whether this mode must follow oneway tags. */
  obeysOneway: boolean
  /** highway=* values this mode may never use. */
  forbiddenHighways: string[]
  /** surface=* values this mode may never use. */
  forbiddenSurfaces: string[]
  /** Preference factor per highway=* value; missing values use 1. */
  highwayFactor: Record<string, number>
  /** Preference factor per service=* value (driveway, parking_aisle); missing values use 1. */
  serviceFactor: Record<string, number>
  /** Extra factor applied when an edge has no surface tag (unknown surface). */
  unknownSurfaceFactor: number
  /** Treat every cycle path (highway=cycleway, or one you marked good for cycling) as good for this mode too. */
  usesCyclePaths: boolean
}

const UNPAVED = ['unpaved', 'gravel', 'fine_gravel', 'dirt', 'earth', 'ground', 'grass', 'sand', 'mud', 'compacted', 'pebblestone']

export const MODES: Record<ModeId, ModeConfig> = {
  walk: {
    id: 'walk',
    label: 'Walking',
    speedKmh: 5,
    accessKey: 'foot',
    obeysOneway: false,
    forbiddenHighways: [],
    forbiddenSurfaces: [],
    highwayFactor: {},
    serviceFactor: {},
    unknownSurfaceFactor: 1,
    usesCyclePaths: false,
  },
  cycle: {
    id: 'cycle',
    label: 'Cycling',
    speedKmh: 15,
    accessKey: 'bicycle',
    obeysOneway: true,
    forbiddenHighways: ['steps'],
    forbiddenSurfaces: [],
    // Assumption: footways are allowed unless tagged bicycle=no, but roads and cycle paths are preferred.
    highwayFactor: { footway: 1.3, pedestrian: 1.3, path: 1.2, cycleway: 0.9 },
    serviceFactor: {},
    unknownSurfaceFactor: 1,
    usesCyclePaths: false,
  },
  skate: {
    id: 'skate',
    label: 'Skateboarding',
    speedKmh: 10,
    // Assumption: OSM has no skateboard access key, so skaters follow pedestrian access.
    accessKey: 'foot',
    obeysOneway: false,
    forbiddenHighways: ['steps', 'track'],
    forbiddenSurfaces: UNPAVED,
    // Assumption: footways are smoother and free of traffic, highway=path is often rough,
    // and parking aisles and driveways have cars pulling in and out.
    highwayFactor: { footway: 1, path: 1.6, service: 1.1 },
    serviceFactor: { parking_aisle: 1.2, driveway: 1.2 },
    // Assumption: an untagged surface might be rough, so tagged paved surfaces are preferred.
    unknownSurfaceFactor: 1.15,
    // From the campus survey: every cycle path is fine for skateboards too.
    usesCyclePaths: true,
  },
}

const NO = ['no', 'private']

const blocked = (t: Tags | undefined, mode: ModeConfig) => {
  if (!t) return false
  // A specific tag (foot=yes) overrides a general one (access=private), as in OSM.
  const specific = mode.accessKey ? t[mode.accessKey] : undefined
  return specific ? NO.includes(specific) : NO.includes(t.access)
}

/** Cost of using edge e in this mode, or null when the mode may not use it. */
export function edgeCost(e: Edge, mode: ModeConfig): number | null {
  const t = e.tags
  if (mode.obeysOneway && e.againstOneway) return null
  if (blocked(e.barrier, mode)) return null
  // Your own survey (edits.json) beats OSM tags and the guesses below: "yes" costs the plain length.
  const isCyclePath = t.highway === 'cycleway' || t['survey:cycle'] === 'yes'
  // Your own "no" for this mode still wins over the cycle-path rule.
  const survey = t[`survey:${mode.id}`] ?? (mode.usesCyclePaths && isCyclePath ? 'yes' : undefined)
  if (survey === 'no') return null
  if (survey === 'yes') return e.length

  if (mode.forbiddenHighways.includes(t.highway)) return null
  if (t.surface && mode.forbiddenSurfaces.includes(t.surface)) return null
  if (blocked(t, mode)) return null

  let factor = mode.highwayFactor[t.highway] ?? 1
  factor *= mode.serviceFactor[t.service] ?? 1
  if (!t.surface) factor *= mode.unknownSurfaceFactor
  return e.length * factor
}

/** Travel time in seconds for a real distance in metres. */
export function travelSeconds(metres: number, mode: ModeConfig): number {
  return metres / (mode.speedKmh / 3.6)
}
