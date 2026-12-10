import { useState } from 'react'
import { Link } from 'react-router'
import { deleteBin, unplaceBin } from '../api'
import { useCanEdit, useChange } from '../changes'
import { isPlaced, type BinInfo } from '../model'
import { sentence, useNotify } from '../notify'
import b from '../ui/buttons.module.css'
import Dialog from '../ui/Dialog'
import ProblemNote from '../ui/ProblemNote'
import s from './BinDetail.module.css'

// What can be done with a bin (F3): move it, take it out of the drawer but keep it, or
// delete it. A bin with others on top can't come out until they do, so the dialogs say
// what to lift first rather than offering something the server would refuse.

type Asking = 'remove' | 'delete' | null

function lower(text: string) {
  return text.charAt(0).toLowerCase() + text.slice(1)
}

export default function BinActions({ info, onDeleted }: { info: BinInfo; onDeleted: () => void }) {
  const canEdit = useCanEdit()
  const notify = useNotify()
  const [asking, setAsking] = useState<Asking>(null)
  const remove = useChange((code: string, etag: string) => unplaceBin(code, { etag }))
  const drop = useChange((code: string, etag: string) => deleteBin(code, { etag }))
  const placed = isPlaced(info)
  const blocked = placed && info.facts.lift.length > 0 ? `${lower(info.facts.reach)} first` : null
  const close = () => {
    setAsking(null)
    remove.reset()
    drop.reset()
  }

  const doRemove = async () => {
    const change = await remove.mutateAsync(info.code).catch(() => null)
    if (!change) return
    setAsking(null)
    notify(sentence(change.summary), 'done')
  }
  const doDelete = async () => {
    const change = await drop.mutateAsync(info.code).catch(() => null)
    if (!change) return
    setAsking(null)
    notify(sentence(change.summary), 'done')
    onDeleted()
  }

  return (
    <>
      <div className={`${b.row} ${s.actions}`}>
        {canEdit ? (
          <Link to={`/move/${info.code}`} className={b.primary}>
            {placed ? 'Move' : 'Find it a home'}
          </Link>
        ) : (
          <button type="button" className={b.primary} disabled>
            {placed ? 'Move' : 'Find it a home'}
          </button>
        )}
        {placed && (
          <button type="button" className={b.secondary} onClick={() => setAsking('remove')} disabled={!canEdit}>
            Remove from drawer
          </button>
        )}
        <button type="button" className={b.danger} onClick={() => setAsking('delete')} disabled={!canEdit}>
          Delete
        </button>
      </div>

      {asking === 'remove' && (
        <Dialog
          title={`Take ${info.code} out of the drawer?`}
          onClose={close}
          actions={
            <>
              <button type="button" className={b.secondary} onClick={close}>
                Cancel
              </button>
              <button
                type="button"
                className={b.primary}
                onClick={() => void doRemove()}
                disabled={Boolean(blocked) || remove.isPending}
              >
                Remove from drawer
              </button>
            </>
          }
        >
          {blocked ? (
            <p>
              Bins are on top of it: {blocked}, or move them somewhere else.
            </p>
          ) : (
            <p>It stays on the list with no home, so you can find it a spot later.</p>
          )}
          <ProblemNote error={remove.error} />
        </Dialog>
      )}

      {asking === 'delete' && (
        <Dialog
          title={`Delete ${info.code} ${info.bin.name}?`}
          onClose={close}
          actions={
            <>
              <button type="button" className={b.secondary} onClick={close}>
                Cancel
              </button>
              <button
                type="button"
                className={b.destroy}
                onClick={() => void doDelete()}
                disabled={Boolean(blocked) || drop.isPending}
              >
                Delete
              </button>
            </>
          }
        >
          {blocked ? (
            <p>Bins are on top of it: {blocked}, or move them somewhere else.</p>
          ) : (
            <p>
              It comes off the list for good. The backup taken before every change still has it, if you need it
              back.
            </p>
          )}
          <ProblemNote error={drop.error} />
        </Dialog>
      )}
    </>
  )
}
