export type LatLng = [number, number]

export type ModeId = 'walk' | 'cycle' | 'skate'

export type Category =
  | 'academic'
  | 'hostel'
  | 'library'
  | 'food'
  | 'auditorium'
  | 'sports'
  | 'gate'
  | 'residential'
  | 'services'
  | 'landmark'

export type Tags = Record<string, string>

export interface Place {
  id: string
  name: string
  category: Category
  lat: number
  lon: number
  /** Building or area outlines; empty for point features. */
  rings: LatLng[][]
  /** OSM reference such as "way/123", "manual" for manual.ts, or "survey" for places from your survey (edits.json). */
  osm: string
  /** Real door positions. When set, routes start and end only at these. */
  entrances?: LatLng[]
}

export interface Shape {
  kind: 'building' | 'green' | 'pitch' | 'water' | 'parking'
  ring: LatLng[]
}

export type SurveyValue = 'yes' | 'no'

/** Your own survey data, in src/data/edits.json. */
export interface Edits {
  /** Places missing from OpenStreetMap. */
  places: Place[]
  /** Door positions per place id. */
  entrances: Record<string, LatLng[]>
  /**
   * Your verdict per path piece. Key "wayId:n" is the n-th segment (1-based) of a way;
   * key "wayId" covers the whole way. A segment key wins over a whole-way key.
   */
  paths: Record<string, Partial<Record<'cycle' | 'skate', SurveyValue>>>
  /**
   * Paths missing from OpenStreetMap. A point that sits on an existing
   * path node, or on an existing path, joins that path there.
   */
  newPaths?: SurveyWay[]
  /** New positions for places from OpenStreetMap (places you added are moved in `places` itself). */
  moved?: Record<string, LatLng>
  /** Corrected names, per place id (fixes typos copied from OpenStreetMap). */
  renamed?: Record<string, string>
  /** Place ids to leave out, e.g. a duplicate of another place. */
  hidden?: string[]
}

export interface SurveyWay {
  id: string
  points: LatLng[]
  /** highway=*, optional name, and your verdicts as survey:cycle / survey:skate. */
  tags: Tags
}

export interface WayData {
  id: number | string
  nodes: string[]
  tags: Tags
}

export interface CampusData {
  source: { attribution: string; osmTimestamp?: string }
  boundary: LatLng[]
  /** Background areas (buildings, grass, water...) drawn on the map; not used for routing. */
  shapes?: Shape[]
  nodes: Record<string, LatLng>
  gates: Record<string, Tags>
  ways: WayData[]
  places: Place[]
}

/** One direction of travel along one segment of a way. */
export interface Edge {
  id: string
  from: string
  to: string
  /** Metres, from the haversine formula. */
  length: number
  wayId: number | string
  tags: Tags
  /** Tags of a barrier (gate) at either end of the segment. */
  barrier?: Tags
  /** True for hand-added connections that are not in OpenStreetMap. */
  estimated: boolean
  /** True when this direction goes against a oneway tag. */
  againstOneway: boolean
}

export interface Network {
  coords: Map<string, LatLng>
  adj: Map<string, Edge[]>
  places: Place[]
  placeById: Map<string, Place>
  data: CampusData
}
