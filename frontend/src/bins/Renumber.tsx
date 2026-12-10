import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { renumber, type Change } from '../api'
import { useCanEdit, useChange } from '../changes'
import { useDrawerView } from '../drawer'
import { plural } from '../format'
import { useDrawerModel } from '../model'
import { sentence, useNotify } from '../notify'
import b from '../ui/buttons.module.css'
import Dialog from '../ui/Dialog'
import ProblemNote from '../ui/ProblemNote'
import s from './Renumber.module.css'

// Renumbering codes (F8): an explicit action, previewed first with a dry run. Afterwards it
// lists the bins whose code changed, so their labels can be updated. Old codes are kept, so
// an old label still finds its bin.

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
    notify(sentence(change.summary.split(':')[0]), 'done')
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
        <p>Their codes changed. The old codes are kept, so old labels still find them until you relabel.</p>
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
        Numbers each category from the front of the drawer to the back, so codes follow where bins are. Old codes are
        kept, so old labels still find their bins.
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
