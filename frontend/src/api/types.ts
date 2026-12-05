/** TypeScript mirrors of the backend's response models (backend/app/schemas). */
import type { LatLng, ModeId } from '../lib/types'

export type Algorithm = 'dijkstra' | 'astar'

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface ApiStep {
  kind: 'start' | 'turn' | 'pass' | 'arrive'
  text: string
  at: LatLng
  distance_m: number
  place_id: string | null
  estimated: boolean
  turn: string | null
}

export interface ApiConnector {
  start: LatLng
  end: LatLng
  length_m: number
}

export interface RouteOption {
  coordinates: LatLng[]
  nodes: string[]
  segments: string[]
  distance_m: number
  estimated_distance_m: number
  duration_s: number
  start_connector: ApiConnector
  end_connector: ApiConnector
  steps: ApiStep[]
  landmarks: { location_id: string; name: string; side: 'left' | 'right'; distance_m: number }[]
}

export interface RouteResponse {
  id: string
  created_at: string
  source: { id: string; name: string }
  destination: { id: string; name: string }
  transport_mode: ModeId
  algorithm: Algorithm
  route: RouteOption
  alternatives: RouteOption[]
  meta: { closures_applied: number; nodes_settled: number; compute_ms: number; speed_kmh: number }
}

export interface User {
  id: number
  email: string
  display_name: string
  role: 'user' | 'admin'
  created_at: string
}

export interface SavedRoute {
  id: number
  name: string
  source_id: string
  destination_id: string
  transport_mode: ModeId
  algorithm: Algorithm
  distance_m: number
  created_at: string
}

export type ReportCategory = 'blocked_path' | 'construction' | 'inaccessible_path' | 'incorrect_location' | 'incorrect_connection'
export type ReportStatus = 'pending' | 'approved' | 'rejected' | 'resolved'

export interface Report {
  id: number
  category: ReportCategory
  description: string
  location_id: string | null
  segment_id: string | null
  status: ReportStatus
  reporter_id: number | null
  created_at: string
  reviewed_at: string | null
  review_note: string | null
}

export interface ActiveClosure {
  id: number
  segment_id: string
  reason: string
  starts_at: string
  ends_at: string | null
  coordinates: LatLng[]
}
