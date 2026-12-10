import { useMemo, useRef, type CSSProperties } from 'react'
import { categoryProps } from '../categories'
import { binLabel, rectangles, shortName } from '../describe'
import Icon from '../Icon'
import { isPlaced, type BinInfo, type DrawerModel } from '../model'
import { useZoom } from './zoom'
import s from './DrawerMap.module.css'

// The drawer drawn as a CSS grid: from above (F1) or one level (F2). The front of the
// drawer is at the bottom, and the grid's size always comes from the data. Each bin is a
// button; choosing one calls onPick.
//
// From above is what you see looking down: each square shows the highest bin there,
// whatever its level. So that a bin at the bottom of a deep gap doesn't look as if it
// floats at the top, tiles are shaded darker the deeper their top is, and carry the level
// they sit on.

type Rect = [col: number, row: number, width: number, depth: number]

interface Tile {
  info: BinInfo
  rect: Rect
  /** top: the visible part that carries the label; part: more of a partly covered bin;
   * start: a bin whose base is on this level; pass: a taller bin coming up from below. */
  kind: 'top' | 'part' | 'start' | 'pass'
  from?: number
}

function footprint(info: BinInfo): Rect | null {
  if (!isPlaced(info)) return null
  const { cols, rows } = info.facts
  return [cols[0], rows[0], cols[1] - cols[0] + 1, rows[1] - rows[0] + 1]
}

/** In reading order, back row first, so the keyboard moves through the map as it looks. */
function readingOrder(model: DrawerModel, tiles: Tile[]): Tile[] {
  const top = ([, r, , d]: Rect) => model.rows - (r + d - 1)
  return tiles.toSorted((a, b) => top(a.rect) - top(b.rect) || a.rect[0] - b.rect[0])
}

function tilesFor(model: DrawerModel, level: number | null): Tile[] {
  const tiles: Tile[] = []
  if (level === null) {
    for (const info of model.bins) {
      if (!isPlaced(info) || info.facts.visible_cells.length === 0) continue
      const parts = rectangles(info.facts.visible_cells)
      const label = parts.reduce((a, b) => (b[2] * b[3] > a[2] * a[3] ? b : a))
      for (const rect of parts) tiles.push({ info, rect, kind: rect === label ? 'top' : 'part' })
    }
    return readingOrder(model, tiles)
  }
  const view = model.levelViews.find((v) => v.level === level)
  for (const code of view?.start ?? []) {
    const info = model.byCode.get(code)
    const rect = info && footprint(info)
    if (info && rect) tiles.push({ info, rect, kind: 'start' })
  }
  for (const pass of view?.pass ?? []) {
    const info = model.byCode.get(pass.code)
    const rect = info && footprint(info)
    if (info && rect) tiles.push({ info, rect, kind: 'pass', from: pass.from })
  }
  return readingOrder(model, tiles)
}

/** How far down you look to see a bin from above: 0 at the top level, 1 on the floor. */
function depthOf(model: DrawerModel, info: BinInfo): number {
  if (!isPlaced(info) || model.levels < 2) return 0
  return (model.levels - info.facts.levels[1]) / (model.levels - 1)
}

export interface DrawerMapProps {
  model: DrawerModel
  /** null for the view from above */
  level: number | null
  selected?: string | null
  /** While searching, bins that don't match fade. */
  matches?: Set<string> | null
  /** The phone: pinch to zoom, and zoom to the chosen bin. */
  zoomable?: boolean
  /** Row and column numbers along the edges. */
  axes?: boolean
  onPick: (code: string) => void
}

export default function DrawerMap({ model, level, selected, matches, zoomable = false, axes = false, onPick }: DrawerMapProps) {
  const { cols, rows } = model
  const tiles = useMemo(() => tilesFor(model, level), [model, level])
  const chosen = selected ? model.byCode.get(selected) : undefined
  const lift = new Set(chosen && isPlaced(chosen) ? chosen.facts.lift.flat() : [])
  const focusing = Boolean(chosen) || matches != null
  const viewport = useRef<HTMLDivElement>(null)
  const { zoom, reset } = useZoom(viewport, zoomable, chosen?.code ?? null)

  const place = ([c, r, w, d]: Rect): CSSProperties => ({
    gridColumn: `${c} / span ${w}`,
    gridRow: `${rows - (r + d - 1) + 1} / span ${d}`,
  })
  const stateOf = (code: string) =>
    code === chosen?.code
      ? 'selected'
      : lift.has(code)
        ? 'lift'
        : focusing && !matches?.has(code)
          ? 'faded'
          : undefined

  // The chosen bin can't be seen here: outline where it is.
  const shown = tiles.some((t) => t.info.code === chosen?.code)
  const ghostRect = chosen && !shown ? footprint(chosen) : null
  const ghostText =
    chosen && isPlaced(chosen)
      ? level === null
        ? `${chosen.code} is under here`
        : `${chosen.code} is on level ${chosen.facts.level}`
      : ''

  const lines = { gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`, gridTemplateRows: `repeat(${rows}, minmax(0, 1fr))` }

  return (
    <div className={s.map} data-axes={axes} data-compact={zoomable}>
      {axes && (
        <div className={s.rowNumbers} style={{ gridTemplateRows: lines.gridTemplateRows }} aria-hidden="true">
          {Array.from({ length: rows }, (_, i) => (
            <span key={i}>{rows - i}</span>
          ))}
        </div>
      )}
      <div className={s.frame}>
        <div
          ref={viewport}
          className={s.viewport}
          data-zoomable={zoomable}
          style={{ aspectRatio: `${cols} / ${rows}` }}
        >
          <div
            className={s.grid}
            role="group"
            aria-label={level === null ? 'Drawer map from above' : `Drawer map, level ${level}`}
            style={{ ...lines, aspectRatio: `${cols} / ${rows}`, width: `${zoom * 100}%` }}
          >
            {level === null &&
              model.free.map(([c, r]) => <span key={`free-${c}-${r}`} className={s.free} style={place([c, r, 1, 1])} />)}
            {tiles.map((tile) => {
              const { info, rect, kind } = tile
              const fromAbove = kind === 'top' || kind === 'part'
              const depth = fromAbove ? depthOf(model, info) : 0
              const props = categoryProps(info.category, { ...place(rect), '--depth': depth } as CSSProperties)
              const state = stateOf(info.code)
              const levels = isPlaced(info) ? info.facts.levels : null
              if (kind === 'part') {
                // The rest of a partly covered bin: its labelled part is the button.
                return (
                  <span
                    key={`${info.code}-${rect.join()}`}
                    className={s.tile}
                    data-kind={kind}
                    data-state={state}
                    onClick={() => onPick(info.code)}
                    aria-hidden="true"
                    {...props}
                  >
                    <span className={s.inner}>
                      <span className={s.head}>
                        <span className={s.code}>{info.code}</span>
                      </span>
                    </span>
                  </span>
                )
              }
              const below = isPlaced(info) ? info.facts.below : []
              return (
                <button
                  key={`${info.code}-${kind}`}
                  type="button"
                  className={s.tile}
                  data-kind={kind}
                  data-state={state}
                  data-depth={fromAbove && levels ? model.levels - levels[1] : undefined}
                  data-code={info.code}
                  data-focus={state === 'selected' ? info.code : undefined}
                  aria-label={kind === 'pass' ? `${binLabel(info)}, coming up from level ${tile.from}` : binLabel(info)}
                  aria-pressed={state === 'selected'}
                  onClick={() => onPick(info.code)}
                  {...props}
                >
                  <span className={s.inner}>
                    <span className={s.head}>
                      <span className={s.code}>{info.code}</span>
                      {kind === 'top' && levels && (
                        <span className={s.level} aria-hidden="true">
                          L{levels[0]}
                        </span>
                      )}
                    </span>
                    {kind !== 'pass' && <span className={s.name}>{shortName(info)}</span>}
                    {kind === 'top' && below.length > 0 && <span className={s.note}>under: {below.join(', ')}</span>}
                    {kind === 'pass' && <span className={s.note}>from level {tile.from}</span>}
                  </span>
                </button>
              )
            })}
            {chosen && ghostRect && (
              <span className={s.ghost} style={place(ghostRect)} data-focus={chosen.code} aria-hidden="true">
                <span className={s.ghostText}>{ghostText}</span>
              </span>
            )}
          </div>
        </div>
        {zoom > 1 && (
          <button type="button" className={s.fit} onClick={reset} aria-label="Show the whole drawer">
            <Icon name="fit" size={18} />
          </button>
        )}
      </div>
      {axes && <span />}
      {axes && (
        <div className={s.colNumbers} style={{ gridTemplateColumns: lines.gridTemplateColumns }} aria-hidden="true">
          {Array.from({ length: cols }, (_, i) => (
            <span key={i}>{i + 1}</span>
          ))}
        </div>
      )}
      {axes && <span />}
      <p className={s.front}>
        <span aria-hidden="true" />
        Front of drawer
        <span aria-hidden="true" />
      </p>
    </div>
  )
}
