import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import type { Change } from '../api'
import BinBadge from '../bins/BinBadge'
import { useCanEdit } from '../changes'
import { whereText } from '../describe'
import { useDrawer } from '../drawer'
import { findBin, isPlaced, useDrawerModel } from '../model'
import Placer from '../place/Placer'
import Saved from '../place/Saved'
import b from '../ui/buttons.module.css'
import { Card, Screen, Skeleton } from './Screen'
import s from './MoveScreen.module.css'

// Moving a bin (F7): the same choices as adding one. A bin with others on top can't move
// until they do, so it says which and offers to move those first (?then= comes back here).

function lower(text: string) {
  return text.charAt(0).toLowerCase() + text.slice(1)
}

function Move({ code }: { code: string }) {
  const { isPending } = useDrawer()
  const model = useDrawerModel()
  const canEdit = useCanEdit()
  const [params] = useSearchParams()
  const then = params.get('then')
  const [saved, setSaved] = useState<Change | null>(null)

  if (saved) {
    return (
      <Screen title="Move">
        <Saved change={saved}>
          {then && model?.byCode.has(then) ? (
            <Link to={`/move/${then}`} className={b.primary}>
              Now move {then}
            </Link>
          ) : (
            <Link to={`/map?bin=${saved.code ?? code}`} className={b.primary}>
              Show on the map
            </Link>
          )}
        </Saved>
      </Screen>
    )
  }
  if (!model) {
    return (
      <Screen title="Move">
        <Card>
          {isPending ? <Skeleton height={240} radius={12} /> : <p className={s.muted}>The drawer file can’t be read.</p>}
        </Card>
      </Screen>
    )
  }
  const info = findBin(model, code)
  if (!info) {
    return (
      <Screen title="Move">
        <Card title={`There’s no bin ${code}`}>
          <p className={s.muted}>
            It may have been renumbered or deleted. <Link to="/bins">See every bin</Link>
          </p>
        </Card>
      </Screen>
    )
  }
  if (!canEdit) {
    return (
      <Screen title="Move">
        <Card title={`${info.code} can’t move just now`}>
          <p className={s.muted}>The drawer file has errors. Once they’re fixed, bins can be moved here.</p>
        </Card>
      </Screen>
    )
  }
  if (isPlaced(info) && info.facts.lift.length > 0) {
    const free = info.facts.lift[0]
    return (
      <Screen title={`Move ${info.code}`}>
        <Card>
          <div className={s.blocked}>
            <BinBadge info={info} size="large" />
            <div>
              <h2 className={s.title}>Bins are on top of {info.code}</h2>
              <p>
                To move {info.bin.name}, {lower(info.facts.reach)} first, and find them somewhere else to go.
              </p>
            </div>
          </div>
          <div className={b.row}>
            {free.map((top) => (
              <Link key={top} to={`/move/${top}?then=${info.code}`} className={b.primary}>
                Move {top} first
              </Link>
            ))}
            <Link to={`/map?bin=${info.code}`} className={b.secondary}>
              Cancel
            </Link>
          </div>
        </Card>
      </Screen>
    )
  }
  return (
    <Screen title={`Move ${info.code}`} compact>
      <Placer
        subject={{ kind: 'move', info }}
        model={model}
        title={isPlaced(info) ? `Move ${info.code} ${info.bin.name}` : `Find ${info.code} a home`}
        subtitle={isPlaced(info) ? `Now at ${lower(whereText(info))}` : info.bin.name}
        onSaved={setSaved}
        footer={
          <Link to={`/map?bin=${info.code}`} className={b.secondary}>
            Cancel
          </Link>
        }
      />
    </Screen>
  )
}

/** /move/W3: a fresh screen for each bin, so moving one after another starts clean. */
export default function MoveScreen() {
  const { code = '' } = useParams()
  return <Move key={code} code={code} />
}
