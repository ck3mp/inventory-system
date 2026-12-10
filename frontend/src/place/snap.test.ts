import { describe, expect, it } from 'vitest'
import { spot } from '../test/helpers'
import { blockedCells, centre, footprint, snap } from './snap'

// Placing by hand only picks from the server's valid spots: the nearest to the pointer.

const size = { width: 2, depth: 1, height: 1 }
const at = (col: number, row: number, rotated = false, score = 1) => spot({ placement: { col, row, level: 1, rotated }, score })

describe('placing by hand', () => {
  it('works out a footprint, turned or not', () => {
    expect(footprint(at(3, 2), size)).toEqual([3, 2, 2, 1])
    expect(footprint(at(3, 2, true), size)).toEqual([3, 2, 1, 2])
    expect(centre(at(3, 2), size)).toEqual([3, 1.5])
  })

  it('snaps to the spot under the pointer whose middle is nearest', () => {
    const spots = [at(1, 1), at(2, 1), at(3, 1)]
    // the square at col 3, row 1 is covered by spots at col 2 and col 3; the pointer is
    // on its right half, nearer the middle of the spot at col 3
    expect(snap(spots, size, [2.9, 0.5], false)?.placement.col).toBe(3)
    expect(snap(spots, size, [2.1, 0.5], false)?.placement.col).toBe(2)
  })

  it('falls back to the nearest spot when none covers the pointer, and keeps to the way it is turned', () => {
    const spots = [at(1, 1), at(5, 4, true)]
    expect(snap(spots, size, [6, 7], false)?.placement.col).toBe(1)
    expect(snap(spots, size, [0, 0], true)?.placement.col).toBe(5)
  })

  it('breaks ties on the score', () => {
    const square = { width: 1, depth: 1, height: 1 }
    const spots = [at(2, 2, false, 5), spot({ kind: 'slide_under', lifts: 'A1', placement: { col: 2, row: 2, level: 1, rotated: false }, score: 2 })]
    expect(snap(spots, square, [1.5, 1.5], false)?.kind).toBe('slide_under')
  })

  it('hatches the squares no spot covers', () => {
    expect(blockedCells([at(1, 1)], size, false, 3, 2)).toEqual([
      [1, 2],
      [2, 2],
      [3, 1],
      [3, 2],
    ])
  })
})
