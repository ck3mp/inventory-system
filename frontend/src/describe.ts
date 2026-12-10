// How bins are described in words: places, steps and labels. The facts themselves
// (what's above, what to lift) come from the server; this only phrases them.

import { isPlaced, type BinInfo, type PlacedBin } from './model'

/** "3" or "3–5". */
export function span([first, last]: [number, number]): string {
  return first === last ? String(first) : `${first}–${last}`
}

/** "W2", "W2 and W3", "W1, W2 and W3". */
export function andList(codes: string[]): string {
  if (codes.length < 2) return codes.join('')
  return `${codes.slice(0, -1).join(', ')} and ${codes[codes.length - 1]}`
}

/** The short name if it has one: what fits on the map. */
export function shortName(info: BinInfo): string {
  return info.bin.short_name || info.bin.name
}

export function usageName(info: BinInfo): string {
  return info.tier?.name ?? 'Empty spare'
}

/** "Cols 1–2 · rows 6–8 · level 3 · turned", or "No home yet". */
export function whereText(info: BinInfo): string {
  if (!isPlaced(info)) return 'No home yet'
  const { cols, rows, levels, rotated } = info.facts
  const where = `Cols ${span(cols)} · rows ${span(rows)} · level ${span(levels)}`
  return rotated ? `${where} · turned` : where
}

/** One line for lists: "On top · level 2", "Lift M4, then M3" or "No home yet". */
export function reachLine(info: BinInfo): string {
  if (!isPlaced(info)) return 'No home yet'
  return info.facts.on_top ? `On top · level ${info.facts.level}` : info.facts.reach
}

/** Whether getting to it means lifting something first. */
export function isBuried(info: BinInfo): info is PlacedBin {
  return isPlaced(info) && !info.facts.on_top
}

/** The steps to take it out and put everything back: lift, take out, put back in reverse. */
export function liftSteps(info: BinInfo): string[] {
  if (!isPlaced(info) || info.facts.lift.length === 0) return []
  const rounds = info.facts.lift
  return [
    ...rounds.map((round) => `Lift ${andList(round)}`),
    `Take out ${info.code}`,
    ...rounds.toReversed().map((round) => `Put back ${andList(round)}`),
  ]
}

/** What a screen reader says for a bin on the map, e.g. "W2 Wire assortment, on top, cols 12–14, rows 1–3, level 1". */
export function binLabel(info: BinInfo): string {
  if (!isPlaced(info)) return `${info.code} ${info.bin.name}, no home yet`
  const { cols, rows, level, on_top, reach } = info.facts
  const reachText = on_top ? 'on top' : `${reach.charAt(0).toLowerCase()}${reach.slice(1)} to reach it`
  return `${info.code} ${info.bin.name}, ${reachText}, cols ${span(cols)}, rows ${span(rows)}, level ${level}`
}

/**
 * The squares of a bin you can see from above, as rectangles [col, row, width, depth]:
 * a partly covered bin is drawn as its visible part. Rows run from the front.
 */
export function rectangles(cells: [number, number][]): [number, number, number, number][] {
  const left = new Set(cells.map(([c, r]) => `${c},${r}`))
  const has = (c: number, r: number) => left.has(`${c},${r}`)
  const sorted = cells.toSorted((a, b) => a[1] - b[1] || a[0] - b[0])
  const out: [number, number, number, number][] = []
  for (const [c, r] of sorted) {
    if (!has(c, r)) continue
    let w = 1
    while (has(c + w, r)) w++
    let d = 1
    while (Array.from({ length: w }, (_, i) => has(c + i, r + d)).every(Boolean)) d++
    for (let i = 0; i < w; i++) for (let j = 0; j < d; j++) left.delete(`${c + i},${r + j}`)
    out.push([c, r, w, d])
  }
  return out
}
