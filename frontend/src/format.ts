// Small pieces of wording shared by the screens.

/** "1 bin", "3 bins". */
export function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? '' : 's'}`
}

/** A whole percentage, 0 when there is nothing to divide by. */
export function percent(part: number, whole: number): number {
  return whole > 0 ? Math.round((part / whole) * 100) : 0
}

/** "12 × 8 × 4": columns, rows and levels. */
export function gridSize(grid: { cols: number; rows: number; levels: number }): string {
  return `${grid.cols} × ${grid.rows} × ${grid.levels}`
}
