import { useQuery } from '@tanstack/react-query'
import { useMemo, useState, type KeyboardEvent, type ReactNode } from 'react'
import { addBin, moveBin, suggest, type AddBin, type Change, type MoveBin, type Size, type Spot, type SuggestRequest } from '../api'
import { useChange } from '../changes'
import { andList } from '../describe'
import { useDrawerView } from '../drawer'
import Icon from '../Icon'
import DrawerMap, { type Mark, type Point } from '../map/DrawerMap'
import { useIsPhone } from '../media'
import type { BinInfo, DrawerModel } from '../model'
import b from '../ui/buttons.module.css'
import { Segments } from '../ui/Field'
import ProblemNote from '../ui/ProblemNote'
import { blockedCells, centre, footprint, sameSpot, snap, spotKey, turns, type Rect } from './snap'
import s from './Placer.module.css'

// Finding a bin a spot (F6, F7): the best five suggestions, numbered on the map with their
// reasons, or placing it by hand. By hand, the map snaps to the nearest valid spot from the
// server's full list, so it answers at once without the rules being copied here. Choosing a
// spot asks the server for a dry run, which gives the steps to do in the real drawer.

export type Subject =
  | { kind: 'new'; bin: Omit<AddBin, 'placement' | 'slide_under'> }
  | { kind: 'move'; info: BinInfo }

type Mode = 'suggested' | 'hand'
const SHOWN = 5

function where(spot: Spot): MoveBin {
  if (spot.kind === 'slide_under' && spot.lifts) return { slide_under: spot.lifts }
  const { col, row, level, rotated } = spot.placement
  return { placement: { col, row, level, rotated } }
}

/** "cols 9–10, rows 1–2, level 2" and "On top of M1 Fuses & plug tops", from the server's reason. */
function splitReason(spot: Spot): [string, string] {
  const [place, ...rest] = spot.reason.split(': ')
  const what = rest.join(': ').replace(/; covers .*$/, '')
  return [place.charAt(0).toUpperCase() + place.slice(1), what.charAt(0).toUpperCase() + what.slice(1)]
}

function coversText(spot: Spot, model: DrawerModel): string | null {
  if (!spot.covers.length) return null
  const named = spot.covers.map((code) => {
    const tier = model.byCode.get(code)?.tier
    return tier ? `${code} (${tier.name.toLowerCase()})` : code
  })
  return `Covers ${andList(named)}`
}

/** The nearest other spot in a direction, for the arrow keys and buttons. */
function nudge(spots: Spot[], size: Size, from: Spot, [dx, dy]: [number, number]): Spot | null {
  const [x, y] = centre(from, size)
  const target: [number, number] = [x + dx, y + dy]
  let best: Spot | null = null
  let bestKey: [number, number] | null = null
  for (const spot of spots) {
    if (sameSpot(spot, from) || (turns(size) && spot.placement.rotated !== from.placement.rotated)) continue
    const [cx, cy] = centre(spot, size)
    if ((cx - x) * dx + (cy - y) * dy <= 0) continue // not that way
    const key: [number, number] = [Math.hypot(cx - target[0], cy - target[1]), spot.score]
    if (!bestKey || key[0] < bestKey[0] - 1e-9 || (Math.abs(key[0] - bestKey[0]) < 1e-9 && key[1] < bestKey[1])) {
      best = spot
      bestKey = key
    }
  }
  return best
}

const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, 1], // towards the back: the front is at the bottom of the map
  ArrowDown: [0, -1],
}

export default function Placer({
  subject,
  model,
  title,
  subtitle,
  onSaved,
  footer,
}: {
  subject: Subject
  model: DrawerModel
  title: string
  subtitle?: ReactNode
  onSaved: (change: Change) => void
  /** More buttons under the panel, e.g. back to the form. */
  footer?: ReactNode
}) {
  const phone = useIsPhone()
  const etag = useDrawerView()?.etag
  const size: Size = subject.kind === 'new' ? subject.bin.size : subject.info.bin.size
  const code = subject.kind === 'move' ? subject.info.code : null
  const request: SuggestRequest =
    subject.kind === 'new'
      ? { size, usage: subject.bin.usage, category: subject.bin.category, all: true }
      : { move: subject.info.code, all: true }
  const requestKey = JSON.stringify(request)
  const spots = useQuery({
    queryKey: ['spots', requestKey, etag],
    queryFn: () => suggest(request),
    staleTime: Infinity,
    retry: false,
  })
  // A bin being moved isn't offered the spot it's in.
  const here = subject.kind === 'move' && subject.info.facts.placed ? subject.info.facts : null
  const all = useMemo(
    () =>
      (spots.data?.spots ?? []).filter((spot) => {
        if (!here || spot.kind !== 'place') return true
        const [c, r, w, d] = footprint(spot, size)
        return !(c === here.col && r === here.row && spot.placement.level === here.level && w === here.width && d === here.depth)
      }),
    [spots.data, here, size],
  )
  const top = all.slice(0, SHOWN)

  const [mode, setMode] = useState<Mode>('suggested')
  const [pick, setPick] = useState<Spot | null>(null)
  const [rotated, setRotated] = useState(false)
  // A choice from before the drawer changed may not be valid any more.
  const picked = pick && all.find((spot) => sameSpot(spot, pick))
  const chosen = picked ?? (mode === 'suggested' ? (top[0] ?? null) : null)

  const send = (spot: Spot, how: { etag: string } | { dryRun: true }): Promise<Change> =>
    subject.kind === 'new'
      ? addBin({ ...subject.bin, ...where(spot) }, how)
      : moveBin(subject.info.code, where(spot), how)
  const dry = useQuery({
    queryKey: ['dry-run', requestKey, chosen && spotKey(chosen), etag],
    queryFn: () => send(chosen!, { dryRun: true }),
    enabled: Boolean(chosen),
    staleTime: Infinity,
    retry: false,
  })
  const save = useChange((spot: Spot, tag: string) => send(spot, { etag: tag }))
  const commit = async () => {
    if (!chosen) return
    const change = await save.mutateAsync(chosen).catch(() => null)
    if (change) onSaved(change)
  }

  const choose = (spot: Spot | null) => {
    setPick(spot)
    save.reset()
  }
  const startHand = () => {
    setMode('hand')
    if (chosen) {
      setPick(chosen)
      setRotated(chosen.placement.rotated)
    }
  }
  const turn = () => {
    const next = !rotated
    setRotated(next)
    const from = chosen ? centre(chosen, size) : ([model.cols / 2, model.rows / 2] as Point)
    choose(snap(all, size, from, next))
  }
  const move = (step: [number, number]) => {
    if (!chosen) return choose(snap(all, size, [model.cols / 2, model.rows / 2], rotated))
    const next = nudge(all, size, chosen, step)
    if (next) choose(next)
  }
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = ARROWS[e.key]
    if (step) {
      e.preventDefault()
      move(step)
    } else if ((e.key === 'r' || e.key === 'R') && turns(size)) {
      e.preventDefault()
      turn()
    } else if (e.key === 'Enter' && chosen) {
      e.preventDefault()
      void commit()
    }
  }

  // Marks: the numbered suggestions (two can share a footprint), or the spot placed by hand.
  const goes = code ? `${code} goes here` : 'Goes here'
  const marks: Mark[] = []
  if (mode === 'suggested') {
    const byRect = new Map<string, { rect: Rect; numbers: number[]; spot: Spot; chosen: boolean }>()
    top.forEach((spot, i) => {
      const rect = footprint(spot, size)
      const key = rect.join()
      const entry = byRect.get(key) ?? { rect, numbers: [], spot, chosen: false }
      entry.numbers.push(i + 1)
      entry.chosen ||= Boolean(chosen && sameSpot(spot, chosen))
      byRect.set(key, entry)
    })
    for (const [key, entry] of byRect) {
      marks.push({
        key,
        rect: entry.rect,
        kind: entry.chosen ? 'chosen' : 'option',
        numbers: entry.numbers,
        label: entry.chosen ? goes : undefined,
        onPick: () => choose(entry.spot),
      })
    }
  } else if (chosen) {
    marks.push({ key: 'chosen', rect: footprint(chosen, size), kind: 'chosen', label: goes })
  }
  const blocked = mode === 'hand' ? blockedCells(all, size, rotated, model.cols, model.rows) : null
  const covered = chosen ? new Set(chosen.covers) : null

  const map = (
    <DrawerMap
      model={model}
      level={null}
      selected={code}
      axes={!phone}
      marks={marks}
      covered={covered}
      blocked={blocked}
      placing={
        mode === 'hand' && all.length > 0
          ? {
              label: `Place ${code ?? 'the bin'}: arrow keys move it, R turns it, Enter puts it there`,
              onPoint: (point) => choose(snap(all, size, point, rotated)),
              onKey,
            }
          : null
      }
    />
  )

  const chosenCard = chosen && (
    <section className={s.chosen} aria-label="In the drawer">
      <h2 className={s.label}>In the drawer</h2>
      {dry.data ? (
        <ol className={s.steps}>
          {dry.data.steps.map((step, i) => (
            <li key={i}>{step}</li>
          ))}
        </ol>
      ) : dry.error ? (
        <ProblemNote error={dry.error} />
      ) : (
        <p className={s.muted}>Checking…</p>
      )}
      <ProblemNote error={save.error} />
      <button
        type="button"
        className={b.primary}
        onClick={() => void commit()}
        disabled={save.isPending || Boolean(dry.error)}
      >
        {save.isPending ? 'Saving…' : code ? `Move ${code} here` : 'Put it here'}
      </button>
    </section>
  )

  const panel = (
    <div className={s.panel}>
      <header className={s.head}>
        <h1 className={s.title}>{title}</h1>
        {subtitle && <p className={s.sub}>{subtitle}</p>}
      </header>

      {spots.isPending ? (
        <p className={s.muted} aria-busy="true">
          Finding the best spots…
        </p>
      ) : spots.error ? (
        <ProblemNote error={spots.error} />
      ) : all.length === 0 ? (
        <p className={s.empty}>Nothing fits a bin this size at the moment. Make room first, or try another size.</p>
      ) : (
        <>
          <Segments<Mode>
            label="How to choose"
            options={[
              { value: 'suggested', label: 'Best spots' },
              { value: 'hand', label: 'Place it myself' },
            ]}
            value={mode}
            onChange={(m) => (m === 'hand' ? startHand() : setMode('suggested'))}
          />

          {phone && chosenCard}

          {mode === 'suggested' ? (
            <ol className={s.options} aria-label="Best spots">
              {top.map((spot, i) => {
                const [place, what] = splitReason(spot)
                const covers = coversText(spot, model)
                return (
                  <li key={spotKey(spot)}>
                    <button
                      type="button"
                      className={s.option}
                      aria-pressed={Boolean(chosen && sameSpot(spot, chosen))}
                      onClick={() => choose(spot)}
                    >
                      <span className={s.number} aria-hidden="true">
                        {i + 1}
                      </span>
                      <span className={s.optionText}>
                        <span className={s.place}>{place}</span>
                        <span>{what}</span>
                        {covers && <span className={s.covers}>{covers}</span>}
                      </span>
                    </button>
                  </li>
                )
              })}
            </ol>
          ) : (
            <div className={s.hand}>
              <p className={s.muted}>
                {phone ? 'Tap or drag on the map' : 'Click or drag on the map'}: it snaps to the nearest spot where the bin
                fits. Hatched squares can’t take it{turns(size) ? ' this way round' : ''}.
                {!phone && ' Arrow keys move it, R turns it.'}
              </p>
              <div className={s.controls}>
                {turns(size) && (
                  <button type="button" className={b.secondary} onClick={turn}>
                    <Icon name="turn" size={18} />
                    Turn it
                  </button>
                )}
                <div className={s.pad} role="group" aria-label="Move it">
                  <button type="button" className={b.secondary} onClick={() => move([-1, 0])} aria-label="Left">
                    ←
                  </button>
                  <button type="button" className={b.secondary} onClick={() => move([0, 1])} aria-label="Towards the back">
                    ↑
                  </button>
                  <button type="button" className={b.secondary} onClick={() => move([0, -1])} aria-label="Towards the front">
                    ↓
                  </button>
                  <button type="button" className={b.secondary} onClick={() => move([1, 0])} aria-label="Right">
                    →
                  </button>
                </div>
              </div>
              {chosen && (
                <p className={s.handChoice}>
                  <span className={s.place}>{splitReason(chosen)[0]}</span> {splitReason(chosen)[1]}
                  {coversText(chosen, model) && <span className={s.covers}> · {coversText(chosen, model)}</span>}
                </p>
              )}
            </div>
          )}

          {!phone && chosenCard}
        </>
      )}
      {footer && <div className={b.row}>{footer}</div>}
    </div>
  )

  if (phone) {
    return (
      <div className={s.phone}>
        {map}
        <div className={s.card}>{panel}</div>
      </div>
    )
  }
  return (
    <div className={s.layout}>
      <section className={s.mapCard} aria-label="Drawer map">
        {map}
      </section>
      <aside className={s.aside}>{panel}</aside>
    </div>
  )
}
