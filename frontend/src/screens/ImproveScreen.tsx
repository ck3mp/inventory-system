import { Link } from 'react-router'
import { moveBin, type ImproveMove, type MoveBin } from '../api'
import BinBadge from '../bins/BinBadge'
import { useCanEdit, useChange, useImprove } from '../changes'
import { andList, withUsage } from '../describe'
import { useDrawer } from '../drawer'
import { plural } from '../format'
import DrawerMap from '../map/DrawerMap'
import { useIsPhone } from '../media'
import { useDrawerModel, type DrawerModel } from '../model'
import { sentence, useNotify } from '../notify'
import { footprint } from '../place/snap'
import { useSelectedBin } from '../selection'
import b from '../ui/buttons.module.css'
import ProblemNote from '../ui/ProblemNote'
import { Card, Screen, Skeleton } from './Screen'
import s from './ImproveScreen.module.css'

// Improve (F9): moves that would make the layout better, by the same scoring that ranks
// suggestions, biggest gain first. The chosen move is drawn on the map; applying it is an
// ordinary move, checked and saved like any other, and the list is worked out again.

function where(move: ImproveMove): MoveBin {
  const { spot } = move
  if (spot.kind === 'slide_under' && spot.lifts) return { slide_under: spot.lifts }
  return { placement: spot.placement }
}

function score(n: number) {
  return n.toFixed(1)
}

function MoveCard({
  move,
  model,
  onApply,
  pending,
  updating,
  error,
}: {
  move: ImproveMove
  model: DrawerModel
  onApply: () => void
  pending: boolean
  /** The list is being worked out again, as it is after any change: this move may not be in the new one. */
  updating: boolean
  error: unknown
}) {
  const canEdit = useCanEdit()
  const info = model.byCode.get(move.code)
  const covers = withUsage(move.spot.covers, model)
  return (
    <section className={s.chosen} aria-label={`Move ${move.code}`}>
      <h3 className={s.chosenLabel}>
        Move {move.code} {info?.bin.name}
      </h3>
      <p className={s.to}>To {move.spot.where}</p>
      <p>{sentence(move.spot.how)}</p>
      {move.why.length > 0 && <p className={s.why}>Better because it’s {andList(move.why)}.</p>}
      {covers.length > 0 && <p className={s.covers}>Covers {andList(covers)}.</p>}
      <ol className={s.steps} aria-label="In the drawer">
        {move.steps.map((step, i) => (
          <li key={i}>{step}</li>
        ))}
      </ol>
      <ProblemNote error={error} />
      <button type="button" className={b.primary} onClick={onApply} disabled={pending || updating || !canEdit}>
        {pending ? 'Moving…' : updating ? 'Updating the list…' : 'Apply this move'}
      </button>
    </section>
  )
}

export default function ImproveScreen() {
  const phone = useIsPhone()
  const { isPending: loadingDrawer } = useDrawer()
  const model = useDrawerModel()
  const improve = useImprove(Boolean(model))
  const [selected, select] = useSelectedBin()
  const notify = useNotify()
  // A move is sent with the ETag of the drawer the list was worked out for, not the one
  // on screen, so the server refuses a move from a list the drawer has since moved on from.
  const apply = useChange(({ move, etag }: { move: ImproveMove; etag: string }) => moveBin(move.code, where(move), { etag }))

  const data = improve.data
  const moves = data?.moves ?? []
  const move = moves.find((m) => m.code === selected) ?? moves[0] ?? null
  const most = Math.max(...moves.map((m) => m.gain), 1)

  const doApply = async () => {
    if (!move || !data) return
    const change = await apply.mutateAsync({ move, etag: data.etag }).catch(() => null)
    if (!change) return
    notify(`${sentence(change.summary)}. Score ${score(data.total)} → ${score(move.total)}.`, 'done')
    select(null)
  }

  if (!model || improve.isPending) {
    return (
      <Screen title="Improve">
        <Card>
          {model || loadingDrawer ? (
            <span className={s.loading} aria-busy="true" aria-label="Working out better spots">
              <Skeleton width="50%" height={20} />
              <Skeleton height={200} radius={12} />
            </span>
          ) : (
            <p className={s.muted}>Moves appear here once the drawer file can be read.</p>
          )}
        </Card>
      </Screen>
    )
  }
  if (improve.error || !data) {
    return (
      <Screen title="Improve">
        <Card>
          <ProblemNote error={improve.error} />
        </Card>
      </Screen>
    )
  }

  const size = move && model.byCode.get(move.code)?.bin.size
  const map = (
    <DrawerMap
      model={model}
      level={null}
      selected={move?.code}
      axes={!phone}
      marks={move && size ? [{ key: 'to', rect: footprint(move.spot, size), kind: 'chosen', label: `${move.code} goes here` }] : []}
      covered={move ? new Set(move.spot.covers) : null}
    />
  )
  const intro = moves.length ? (
    <p className={s.muted}>
      {plural(moves.length, 'bin')} would sit better somewhere else, by the same scoring that ranks suggestions. Biggest gain
      first; the list is worked out again after each move.
    </p>
  ) : (
    <p className={s.muted}>
      Nothing to improve: each bin with nothing on top is in the best spot the scoring can find. Bins with others on top
      show up here once those move.
    </p>
  )
  const total = (
    <p className={s.total}>
      Drawer score <b>{score(data.total)}</b> <span className={s.muted}>· lower is better</span>
    </p>
  )
  const list = moves.length > 0 && (
    <ul className={s.moves} aria-label="Moves">
      {moves.map((m) => {
        const info = model.byCode.get(m.code)
        return (
          <li key={m.code}>
            <button type="button" className={s.move} aria-pressed={m === move} onClick={() => select(m.code)}>
              {info && <BinBadge info={info} />}
              <span className={s.moveText}>
                <span className={s.moveName}>{info?.bin.name ?? m.code}</span>
                <span className={s.moveWhy}>{sentence(m.why[0] ?? m.spot.where)}</span>
              </span>
              <span className={s.gain}>
                <span className={s.gainText}>−{score(m.gain)}</span>
                <span className={s.bar}>
                  <span style={{ width: `${Math.max(6, Math.round((m.gain / most) * 100))}%` }} />
                </span>
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
  const card = move && (
    <MoveCard
      move={move}
      model={model}
      onApply={() => void doApply()}
      pending={apply.isPending}
      updating={improve.isFetching}
      error={apply.error}
    />
  )
  const legend = move && (
    <ul className={s.legend} aria-label="Key">
      <li>
        <span className={s.swatch} data-swatch="selected" />
        Moves
      </li>
      <li>
        <span className={s.swatch} data-swatch="to" />
        Goes here
      </li>
      <li>
        <span className={s.swatch} data-swatch="covered" />
        Gets covered
      </li>
    </ul>
  )

  if (phone) {
    return (
      <Screen title="Improve" subtitle={`Drawer score ${score(data.total)} · lower is better`}>
        {moves.length > 0 && map}
        <Card>
          {intro}
          {card}
          {list}
          <Link to="/bins" className={b.quiet}>
            Back to the bins
          </Link>
        </Card>
      </Screen>
    )
  }
  return (
    <div className={s.layout}>
      <section className={s.mapCard} aria-labelledby="improve-map">
        <header>
          <h1 id="improve-map" className={s.title}>
            Improve
          </h1>
          <p className={s.muted}>{move ? `Where ${move.code} would go, and what it would cover` : 'The drawer from above'}</p>
        </header>
        {map}
        {legend}
      </section>
      <aside className={s.aside} aria-label="Better spots">
        <h2 className={s.asideTitle}>Better spots</h2>
        {total}
        {intro}
        {list}
        {card}
      </aside>
    </div>
  )
}
