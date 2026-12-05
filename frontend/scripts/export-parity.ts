/**
 * Writes ../backend/tests/fixtures/js_parity.json: routes computed by the TypeScript engine for a fixed
 * sample of place pairs in every mode. The Python test suite checks its own engine against it.
 * Run with `npm run parity:export` after changing routing rules or campus data.
 */
import { writeFileSync } from 'node:fs'
import { it } from 'vitest'
import campus from '../src/data/campus.json'
import edits from '../src/data/edits.json'
import { manualNodes, manualPlaces, manualWays } from '../src/data/manual'
import { buildDirections } from '../src/lib/instructions'
import { buildNetwork } from '../src/lib/network'
import { findRoute } from '../src/lib/router'
import type { CampusData, Edits, ModeId } from '../src/lib/types'

it('exports parity fixture', () => {
  const net = buildNetwork(campus as unknown as CampusData, { nodes: manualNodes, ways: manualWays, places: manualPlaces }, edits as unknown as Edits)
  const ids = net.places.map((p) => p.id)
  const cases = []
  // Deterministic sample: every place to the places 1, 7 and 31 positions after it (wrapping).
  for (let i = 0; i < ids.length; i++)
    for (const k of [1, 7, 31])
      for (const mode of ['walk', 'cycle', 'skate'] as ModeId[]) {
        const from = ids[i]
        const to = ids[(i + k) % ids.length]
        const out = findRoute(net, from, to, mode)
        if (!out.ok) {
          cases.push({ from, to, mode, ok: false, reason: out.reason, message: out.message })
          continue
        }
        const r = out.route
        cases.push({
          from, to, mode, ok: true,
          distance: r.distance,
          estimatedDistance: r.estimatedDistance,
          nodes: r.nodes,
          steps: buildDirections(r, net).steps.map((s) => s.text),
          alternative: out.alternative ? { distance: out.alternative.distance, nodes: out.alternative.nodes } : null,
        })
      }
  writeFileSync('../backend/tests/fixtures/js_parity.json', JSON.stringify({ places: ids.length, cases }))
})
