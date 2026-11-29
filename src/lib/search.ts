import type { Place } from './types'

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()

/** Ranks places by name match: exact, whole-name prefix, then every query word prefixing a name word, then substring. */
export function searchPlaces(places: Place[], query: string, limit = 8): Place[] {
  const q = norm(query)
  if (!q) return []
  const tokens = q.split(' ')
  const scored: [number, Place][] = []
  for (const p of places) {
    const n = norm(p.name)
    const words = n.split(' ')
    const score = n === q ? 0 : n.startsWith(q) ? 1 : tokens.every((t) => words.some((w) => w.startsWith(t))) ? 2 : n.includes(q) ? 3 : null
    if (score !== null) scored.push([score, p])
  }
  return scored.sort((a, b) => a[0] - b[0] || a[1].name.length - b[1].name.length || a[1].name.localeCompare(b[1].name)).slice(0, limit).map(([, p]) => p)
}
