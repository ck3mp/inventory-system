import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { renumber, type Change } from '../api'
import { useCanEdit, useChange } from '../changes'
import { useDrawerView } from '../drawer'
import { plural } from '../format'
import { useDrawerModel } from '../model'
import { useNotify } from '../notify'
import b from '../ui/buttons.module.css'
import Dialog from '../ui/Dialog'
import ProblemNote from '../ui/ProblemNote'
import s from './Renumber.module.css'

// Renumbering codes (F8): an explicit action, previewed first with a dry run. Afterwards it
// lists the bins whose code changed, so their labels can be updated. Each bin keeps its
// old code as a previous code, but a renumber can give that code to another bin, so an
// old label is no longer safe to go by.

function Mapping({ renamed, after }: { renamed: Record<string, string>; after: boolean }) {
  const model = useDrawerModel()
  return (
    <ul className={s.mapping} aria-label="Old code to new code">
      {Object.entries(renamed).map(([from, to]) => (
        <li key={from}>
          <span className={s.old}>{from}</span>
          <span aria-hidden="true">→</span>
          <span className={s.new}>{to}</span>
          <span className={s.name}>{model?.byCode.get(after ? to : from)?.bin.name}</span>
        </li>
      ))}
    </ul>
  )
}

function RenumberDialog({ onClose }: { onClose: () => void }) {
  const etag = useDrawerView()?.etag
  const notify = useNotify()
  const [done, setDone] = useState<Change | null>(null)
  const preview = useQuery({
    queryKey: ['renumber-preview', etag],
    queryFn: () => renumber({ dryRun: true }),
    staleTime: Infinity,
    retry: false,
    enabled: !done,
  })
  const apply = useChange((_: null, tag: string) => renumber({ etag: tag }))
  const count = Object.keys(preview.data?.renamed ?? {}).length

  const go = async () => {
    const change = await apply.mutateAsync(null).catch(() => null)
    if (!change) return
    setDone(change)
    notify(`Renumbered ${plural(Object.keys(change.renamed).length, 'bin')}`, 'done')
  }

  if (done) {
    return (
      <Dialog
        title="Relabel these bins"
        onClose={onClose}
        actions={
          <button type="button" className={b.primary} onClick={onClose}>
            Done
          </button>
        }
      >
        <p>
          Their codes changed. Relabel them now: an old label may show a code that another bin has since been given. Each
          bin’s details list the codes it had before.
        </p>
        <Mapping renamed={done.renamed} after />
      </Dialog>
    )
  }
  return (
    <Dialog
      title="Renumber codes"
      onClose={onClose}
      actions={
        <>
          <button type="button" className={b.secondary} onClick={onClose}>
            Cancel
          </button>
          <button type="button" className={b.primary} onClick={() => void go()} disabled={count === 0 || apply.isPending}>
            {count ? `Renumber ${plural(count, 'bin')}` : 'Renumber'}
          </button>
        </>
      }
    >
      <p>
        Numbers each category from the front of the drawer to the back, so codes follow where bins are. Every bin whose
        code changes needs a new label, because its old code may go to another bin.
      </p>
      {preview.isPending ? (
        <p className={s.muted}>Working out the new codes…</p>
      ) : preview.error ? (
        <ProblemNote error={preview.error} />
      ) : count === 0 ? (
        <p className={s.muted}>Every code is already in order.</p>
      ) : (
        <Mapping renamed={preview.data!.renamed} after={false} />
      )}
      <ProblemNote error={apply.error} />
    </Dialog>
  )
}

/** The button that opens it. */
export default function Renumber({ className = b.secondary }: { className?: string }) {
  const canEdit = useCanEdit()
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" className={className} onClick={() => setOpen(true)} disabled={!canEdit}>
        Renumber codes
      </button>
      {open && <RenumberDialog onClose={() => setOpen(false)} />}
    </>
  )
}
