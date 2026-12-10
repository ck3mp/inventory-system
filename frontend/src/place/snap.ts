// Placing a bin by hand (F6, F7). The server sends every valid spot (/api/suggest with
// `all`); this only picks the one nearest to where you point. No rule is checked here:
// any spot in the list is valid, and the server checks the final save again.

import type { Size, Spot } from '../api'

/** [col, row, width, depth]: a footprint's front-left square and its size as placed. */
export type Rect = [col: number, row: number, width: number, depth: number]

export function footprint(spot: Spot, size: Size): Rect {
  const { col, row, rotated } = spot.placement
  return rotated ? [col, row, size.depth, size.width] : [col, row, size.width, size.depth]
}

export function sameSpot(a: Spot, b: Spot): boolean {
  return (
    a.kind === b.kind &&
    a.placement.col === b.placement.col &&
    a.placement.row === b.placement.row &&
    a.placement.level === b.placement.level &&
    a.placement.rotated === b.placement.rotated
  )
}

/** A spot as a key for lists and queries. */
export function spotKey(spot: Spot): string {
  const { col, row, level, rotated } = spot.placement
  return `${spot.kind}-${col}-${row}-${level}-${rotated ? 't' : 's'}`
}

/** Whether the bin can be turned to a different footprint at all. */
export function turns(size: Size): boolean {
  return size.width !== size.depth
}

/**
 * The spot nearest to a point, given in squares from the drawer's front-left corner
 * (x across, y back; the square at col 3, row 2 spans x 2–3, y 1–2). Spots covering the
 * point's square come first, then the nearest centre, then the best score. `rotated`
 * keeps to one way round, for a bin that can turn.
 */
export function snap(spots: Spot[], size: Size, [x, y]: [number, number], rotated: boolean): Spot | null {
  const way = turns(size) ? spots.filter((s) => s.placement.rotated === rotated) : spots
  const pool = way.length ? way : spots
  const col = Math.floor(x) + 1
  const row = Math.floor(y) + 1
  const rank = (spot: Spot): [number, number, number] => {
    const [c, r, w, d] = footprint(spot, size)
    const outside = col >= c && col < c + w && row >= r && row < r + d ? 0 : 1
    return [outside, Math.hypot(c - 1 + w / 2 - x, r - 1 + d / 2 - y), spot.score]
  }
  const before = (a: [number, number, number], b: [number, number, number]) =>
    a[0] - b[0] || (Math.abs(a[1] - b[1]) > 1e-9 ? a[1] - b[1] : 0) || a[2] - b[2]
  let best: Spot | null = null
  let bestRank: [number, number, number] | null = null
  for (const spot of pool) {
    const r = rank(spot)
    if (!bestRank || before(r, bestRank) < 0) {
      best = spot
      bestRank = r
    }
  }
  return best
}

/** The middle of a spot's footprint, as a point for snap(). */
export function centre(spot: Spot, size: Size): [number, number] {
  const [c, r, w, d] = footprint(spot, size)
  return [c - 1 + w / 2, r - 1 + d / 2]
}

/** Squares no valid spot covers, the bin turned the given way: nothing can go there. */
export function blockedCells(spots: Spot[], size: Size, rotated: boolean, cols: number, rows: number): [number, number][] {
  const way = turns(size) ? spots.filter((s) => s.placement.rotated === rotated) : spots
  const open = new Set<string>()
  for (const spot of way) {
    const [c, r, w, d] = footprint(spot, size)
    for (let i = 0; i < w; i++) for (let j = 0; j < d; j++) open.add(`${c + i},${r + j}`)
  }
  const out: [number, number][] = []
  for (let c = 1; c <= cols; c++) for (let r = 1; r <= rows; r++) if (!open.has(`${c},${r}`)) out.push([c, r])
  return out
}
