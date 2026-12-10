import { useMemo, useRef, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react'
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
//
// Placing a bin (Add, Move, Improve) draws marks over the map: numbered suggestions, the
// spot chosen, the bins it would cover and the squares nothing can go in. While placing by
// hand, a layer over the map turns taps, drags and arrow keys into points for the caller
// to snap to a valid spot (place/snap.ts).

type Rect = [col: number, row: number, width: number, depth: number]

export interface Mark {
  key: string
  rect: Rect
  /** option: a suggestion; chosen: where the bin would go */
  kind: 'option' | 'chosen'
  /** The suggestions' numbers: two can share a footprint (on top, or slid under). */
  numbers?: number[]
  /** A label in the middle, e.g. "U7 goes here". */
  label?: string
  onPick?: () => void
}

/** A point in squares from the front-left corner: x across, y towards the back. */
export type Point = [x: number, y: number]

export interface Placing {
  /** What the layer is for, for screen readers, with the keys to use. */
  label: string
  onPoint: (point: Point, phase: 'down' | 'move' | 'up') => void
  onKey: (e: KeyboardEvent<HTMLDivElement>) => void
}

/** Where a pointer is over the grid, in squares, the front being row 1. */
function pointAt(grid: HTMLElement, clientX: number, clientY: number, cols: number, rows: number): Point {
  const box = grid.getBoundingClientRect()
  const style = getComputedStyle(grid)
  const padX = parseFloat(style.paddingLeft) || 0
  const padY = parseFloat(style.paddingTop) || 0
  const gapX = parseFloat(style.columnGap) || 0
  const gapY = parseFloat(style.rowGap) || 0
  const pitchX = (box.width - 2 * padX + gapX) / cols
  const pitchY = (box.height - 2 * padY + gapY) / rows
  const clamp = (v: number, most: number) => Math.min(Math.max(v, 0), most - 0.001)
  const x = clamp((clientX - box.left - padX + gapX / 2) / pitchX, cols)
  const down = clamp((clientY - box.top - padY + gapY / 2) / pitchY, rows)
  return [x, rows - down]
}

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
  /** Choosing a bin; without it the bins can't be chosen (while placing one). */
  onPick?: (code: string) => void
  marks?: Mark[]
  /** Bins the chosen spot would cover. */
  covered?: Set<string> | null
  /** [col, row] of squares nothing can go in. */
  blocked?: [number, number][] | null
  /** Placing a bin by hand: taps, drags and keys go to the caller. */
  placing?: Placing | null
}

export default function DrawerMap({
  model,
  level,
  selected,
  matches,
  zoomable = false,
  axes = false,
  onPick,
  marks,
  covered,
  blocked,
  placing,
}: DrawerMapProps) {
  const { cols, rows } = model
  const tiles = useMemo(() => tilesFor(model, level), [model, level])
  const chosen = selected ? model.byCode.get(selected) : undefined
  const lift = new Set(chosen && isPlaced(chosen) ? chosen.facts.lift.flat() : [])
  // While placing, every bin stays clear: they're what the new spot is judged against.
  const focusing = (Boolean(chosen) || matches != null) && !marks?.length
  const viewport = useRef<HTMLDivElement>(null)
  const dragging = useRef(false)
  const { zoom, reset } = useZoom(viewport, zoomable && !placing, chosen?.code ?? null)
  const point = (e: PointerEvent<HTMLDivElement>) => pointAt(e.currentTarget.parentElement!, e.clientX, e.clientY, cols, rows)

  const place = ([c, r, w, d]: Rect): CSSProperties => ({
    gridColumn: `${c} / span ${w}`,
    gridRow: `${rows - (r + d - 1) + 1} / span ${d}`,
  })
  const stateOf = (code: string) =>
    code === chosen?.code
      ? 'selected'
      : covered?.has(code)
        ? 'covered'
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
                    onClick={onPick && (() => onPick(info.code))}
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
              const label = kind === 'pass' ? `${binLabel(info)}, coming up from level ${tile.from}` : binLabel(info)
              const common = {
                className: s.tile,
                'data-kind': kind,
                'data-state': state,
                'data-depth': fromAbove && levels ? model.levels - levels[1] : undefined,
                'data-code': info.code,
                'data-focus': state === 'selected' ? info.code : undefined,
                ...props,
              }
              const Tag = onPick ? 'button' : 'span'
              return (
                <Tag
                  key={`${info.code}-${kind}`}
                  {...common}
                  {...(onPick
                    ? { type: 'button' as const, 'aria-label': label, 'aria-pressed': state === 'selected', onClick: () => onPick(info.code) }
                    : { role: 'img', 'aria-label': label })}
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
                </Tag>
              )
            })}
            {chosen && ghostRect && (
              <span className={s.ghost} style={place(ghostRect)} data-focus={chosen.code} aria-hidden="true">
                <span className={s.ghostText}>{ghostText}</span>
              </span>
            )}
            {blocked?.map(([c, r]) => (
              <span key={`blocked-${c}-${r}`} className={s.blocked} style={place([c, r, 1, 1])} aria-hidden="true" />
            ))}
            {marks?.map((mark) => (
              <span
                key={mark.key}
                className={s.mark}
                data-kind={mark.kind}
                data-pickable={Boolean(mark.onPick)}
                data-focus={mark.kind === 'chosen' ? 'chosen' : undefined}
                style={place(mark.rect)}
                onClick={mark.onPick}
                aria-hidden="true"
              >
                {mark.numbers && mark.numbers.length > 0 && <span className={s.number}>{mark.numbers.join(' · ')}</span>}
                {mark.label && <span className={s.markText}>{mark.label}</span>}
              </span>
            ))}
            {placing && (
              <div
                className={s.placer}
                role="application"
                tabIndex={0}
                aria-label={placing.label}
                onKeyDown={placing.onKey}
                onPointerDown={(e) => {
                  dragging.current = true
                  e.currentTarget.setPointerCapture?.(e.pointerId)
                  placing.onPoint(point(e), 'down')
                }}
                onPointerMove={(e) => dragging.current && placing.onPoint(point(e), 'move')}
                onPointerUp={(e) => {
                  if (!dragging.current) return
                  dragging.current = false
                  placing.onPoint(point(e), 'up')
                }}
                onPointerCancel={() => {
                  dragging.current = false
                }}
              />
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
