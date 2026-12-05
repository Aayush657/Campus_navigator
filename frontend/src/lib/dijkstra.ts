/**
 * Dijkstra's shortest-path algorithm over an adjacency list with a binary min-heap.
 * Generic over the edge type: the caller supplies cost(edge), returning null for edges
 * the current mode may not use. Costs must be non-negative.
 */
export interface GraphEdge {
  from: string
  to: string
}

export interface PathResult<E> {
  nodes: string[]
  edges: E[]
  cost: number
}

class MinHeap {
  private items: [number, string][] = []

  get size() {
    return this.items.length
  }

  push(priority: number, value: string) {
    const a = this.items
    a.push([priority, value])
    let i = a.length - 1
    while (i > 0) {
      const p = (i - 1) >> 1
      if (a[p][0] <= a[i][0]) break
      ;[a[p], a[i]] = [a[i], a[p]]
      i = p
    }
  }

  pop(): [number, string] {
    const a = this.items
    const top = a[0]
    const last = a.pop()!
    if (a.length > 0) {
      a[0] = last
      let i = 0
      for (;;) {
        const l = 2 * i + 1
        const r = l + 1
        let m = i
        if (l < a.length && a[l][0] < a[m][0]) m = l
        if (r < a.length && a[r][0] < a[m][0]) m = r
        if (m === i) break
        ;[a[m], a[i]] = [a[i], a[m]]
        i = m
      }
    }
    return top
  }
}

export function dijkstra<E extends GraphEdge>(
  adj: Map<string, E[]>,
  source: string,
  target: string,
  cost: (edge: E) => number | null,
): PathResult<E> | null {
  if (!adj.has(source) || !adj.has(target)) return null
  const dist = new Map<string, number>([[source, 0]])
  const via = new Map<string, E>() // the edge used to reach each node on its best path
  const done = new Set<string>()
  const heap = new MinHeap()
  heap.push(0, source)

  while (heap.size > 0) {
    const [d, u] = heap.pop()
    if (done.has(u)) continue // stale heap entry (lazy deletion instead of decrease-key)
    done.add(u)
    if (u === target) break
    for (const e of adj.get(u) ?? []) {
      const c = cost(e)
      if (c === null || done.has(e.to)) continue
      const nd = d + c
      if (nd < (dist.get(e.to) ?? Infinity)) {
        dist.set(e.to, nd)
        via.set(e.to, e)
        heap.push(nd, e.to)
      }
    }
  }

  if (!done.has(target)) return null
  const edges: E[] = []
  for (let n = target; n !== source; ) {
    const e = via.get(n)!
    edges.push(e)
    n = e.from
  }
  edges.reverse()
  return { nodes: [source, ...edges.map((e) => e.to)], edges, cost: dist.get(target)! }
}
