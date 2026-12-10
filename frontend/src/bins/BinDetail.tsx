import { Fragment, useId, useState } from 'react'
import { Link } from 'react-router'
import { useCanEdit } from '../changes'
import { andList, isBuried, liftSteps, shortName, usageName, whereText } from '../describe'
import Icon from '../Icon'
import { isPlaced, type BinInfo, type DrawerModel } from '../model'
import { useBinLink, useSelectedBin } from '../selection'
import BinActions from './BinActions'
import BinBadge from './BinBadge'
import BinEditor from './BinEditor'
import s from './BinDetail.module.css'

// Everything about one bin (F3): a side panel on desktop, a bottom sheet on the iPhone.
// Codes it mentions are links that choose that bin. Edit turns it into a form whose fields
// save as you go; the actions under it move, remove or delete the bin.

function Codes({ codes, model, names = false }: { codes: string[]; model: DrawerModel; names?: boolean }) {
  const binLink = useBinLink()
  return codes.map((code, i) => {
    const info = model.byCode.get(code)
    return (
      <Fragment key={code}>
        {i > 0 && ', '}
        <Link to={{ search: binLink(code) }} replace className={s.code}>
          {code}
        </Link>
        {names && info && ` ${shortName(info)}`}
      </Fragment>
    )
  })
}

export default function BinDetail({
  info,
  model,
  onClose,
  mapLink = false,
}: {
  info: BinInfo
  model: DrawerModel
  onClose?: () => void
  /** Off the map, a link to see it there. */
  mapLink?: boolean
}) {
  const id = useId()
  const canEdit = useCanEdit()
  const [, select] = useSelectedBin()
  // The bin being edited, by the code it had when editing began. A new category gives it
  // a new code and keeps that one as a previous code, which no other bin then has, so
  // editing carries on. Choosing another bin ends it.
  const [editing, setEditing] = useState<string | null>(null)
  const { bin } = info
  const steps = liftSteps(info)
  const facts = isPlaced(info) ? info.facts : null
  const reach = !facts ? 'No home yet' : facts.on_top ? 'On top: just lift it out' : facts.reach

  const recoded = editing !== null && !model.byCode.has(editing) && Boolean(bin.previous_codes?.includes(editing))
  const isEditing = editing !== null && (editing === info.code || recoded)
  // Another bin was chosen: forget the edit, so coming back to this one shows its details.
  if (editing !== null && !isEditing) setEditing(null)

  if (isEditing && canEdit) {
    return (
      <article className={s.detail} aria-label={`Editing ${info.code}`}>
        <BinEditor
          info={info}
          model={model}
          onRenamed={select}
          onDone={() => setEditing(null)}
        />
      </article>
    )
  }

  return (
    <article className={s.detail} aria-labelledby={id}>
      <header className={s.head}>
        <BinBadge info={info} size="large" />
        <div className={s.titles}>
          <h2 id={id} className={s.name}>
            {bin.name}
          </h2>
          <p className={s.sub}>
            {info.category.name} · {usageName(info)}
          </p>
        </div>
        {canEdit && (
          <button type="button" className={s.close} onClick={() => setEditing(info.code)} aria-label={`Edit ${info.code}`}>
            <Icon name="edit" size={18} />
          </button>
        )}
        {onClose && (
          <button type="button" className={s.close} onClick={onClose} aria-label="Close">
            <Icon name="close" size={18} />
          </button>
        )}
      </header>

      <section className={s.reach} data-buried={isBuried(info)} aria-label="How to reach it">
        <h3 className={s.label}>How to reach it</h3>
        <p className={s.reachText}>{reach}</p>
        {steps.length > 0 && (
          <ol className={s.steps}>
            {steps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ol>
        )}
      </section>

      <dl className={s.facts}>
        <dt>Where</dt>
        <dd>
          {whereText(info)
            .split(' · ')
            .map((part, i) => (
              <Fragment key={part}>
                {i > 0 && ' · '}
                <span className={s.nowrap}>{part}</span>
              </Fragment>
            ))}
        </dd>
        {facts && (
          <>
            <dt>Sits on</dt>
            <dd>{facts.sits_on.length ? <Codes codes={facts.sits_on} model={model} names /> : 'The drawer floor'}</dd>
            <dt>Under it</dt>
            <dd>{facts.below.length ? <Codes codes={facts.below} model={model} /> : 'Nothing'}</dd>
            <dt>On top of it</dt>
            <dd>{facts.above.length ? <Codes codes={facts.above} model={model} /> : 'Nothing'}</dd>
          </>
        )}
        <dt>Size</dt>
        <dd>
          {bin.size.width} × {bin.size.depth} × {bin.size.height}
          <span className={s.hint}> (width × depth × height)</span>
        </dd>
        <dt>Compartments</dt>
        <dd>{bin.compartments ?? '—'}</dd>
      </dl>

      <section className={s.contents} aria-label="Contents">
        <h3 className={s.label}>Contents</h3>
        <p>{bin.contents || 'Nothing written down yet.'}</p>
        {(bin.keywords ?? []).length > 0 && (
          <ul className={s.keywords} aria-label="Keywords">
            {bin.keywords!.map((k) => (
              <li key={k}>{k}</li>
            ))}
          </ul>
        )}
        {bin.notes && <p className={s.muted}>{bin.notes}</p>}
        {(bin.previous_codes ?? []).length > 0 && (
          <p className={s.muted}>Previously {andList(bin.previous_codes!)}</p>
        )}
      </section>

      {mapLink && (
        <Link to={`/map?bin=${info.code}`} className={s.mapLink}>
          Show on the map
          <Icon name="chevron" size={16} />
        </Link>
      )}

      <BinActions info={info} onDeleted={() => select(null)} />
    </article>
  )
}
