import { useEffect, useRef, useState } from 'react'
import { updateBin, type BinUpdate, type Change } from '../api'
import { useChange } from '../changes'
import type { BinInfo, DrawerModel } from '../model'
import { sentence, useNotify } from '../notify'
import b from '../ui/buttons.module.css'
import Dialog from '../ui/Dialog'
import { Segments, SelectField, SizeField, TextField, type SizeText } from '../ui/Field'
import ProblemNote from '../ui/ProblemNote'
import BinBadge from './BinBadge'
import s from './BinEditor.module.css'

// Editing a bin (F3): each field is saved as soon as you leave it, and the server checks it
// like any other change. Saves go one at a time, so each sends the drawer's latest ETag.
// A new category gives the bin a new code, so that asks first and says what the code will be.

const WHOLE = /^\d+$/

/** A text field that keeps what you type until it's saved, then shows the saved value. */
function DraftField({
  label,
  saved,
  onSave,
  check,
  hint,
  optional,
  multiline,
  numeric,
  maxLength,
}: {
  label: string
  saved: string
  onSave: (value: string) => Promise<boolean>
  /** What's wrong with a value before it's sent, if anything. */
  check?: (value: string) => string | null
  hint?: string
  optional?: boolean
  multiline?: boolean
  numeric?: boolean
  maxLength?: number
}) {
  const [draft, setDraft] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const commit = async () => {
    if (draft === null) return
    if (draft.trim() === saved.trim()) {
      setDraft(null)
      setError(null)
      return
    }
    const wrong = check?.(draft) ?? null
    setError(wrong)
    if (wrong) return
    if (await onSave(draft)) setDraft(null)
  }
  return (
    <TextField
      label={label}
      value={draft ?? saved}
      onChange={setDraft}
      onBlur={() => void commit()}
      onEscape={() => {
        setDraft(null)
        setError(null)
      }}
      error={error}
      hint={hint}
      optional={optional}
      multiline={multiline}
      numeric={numeric}
      maxLength={maxLength}
    />
  )
}

function sizeText(info: BinInfo): SizeText {
  const { width, depth, height } = info.bin.size
  return { width: String(width), depth: String(depth), height: String(height) }
}

export default function BinEditor({
  info,
  model,
  onRenamed,
  onDone,
}: {
  info: BinInfo
  model: DrawerModel
  /** After a new category gave the bin a new code. */
  onRenamed: (code: string) => void
  onDone: () => void
}) {
  const { bin } = info
  const notify = useNotify()
  // The code to send: a new category changes it while saves may still be queued.
  const code = useRef(info.code)
  useEffect(() => {
    code.current = info.code
  }, [info.code])
  const change = useChange((changes: BinUpdate, etag: string) => updateBin(code.current, changes, { etag }))
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const [size, setSize] = useState<SizeText | null>(null)
  const [sizeError, setSizeError] = useState<string | null>(null)
  const [recode, setRecode] = useState<{ category: string; to: string } | null>(null)
  const [asking, setAsking] = useState<unknown>(null)

  /** Saves after any save already under way; true if it was saved. */
  const save = (changes: BinUpdate): Promise<Change | null> => {
    const run = queue.current.then(() => change.mutateAsync(changes)).then(
      (c) => c,
      () => null,
    )
    queue.current = run
    return run
  }
  const saved = async (changes: BinUpdate) => (await save(changes)) !== null

  const askCategory = async (category: string) => {
    if (category === bin.category) return
    setAsking(null)
    try {
      const preview = await updateBin(info.code, { category }, { dryRun: true })
      setRecode({ category, to: preview.renamed[info.code] ?? preview.code ?? '' })
    } catch (error) {
      setAsking(error)
    }
  }
  const confirmCategory = async () => {
    if (!recode) return
    const done = await save({ category: recode.category })
    setRecode(null)
    if (done?.code && done.code !== info.code) {
      code.current = done.code // before any save queued behind this one
      onRenamed(done.code)
      notify(`${sentence(done.summary)}. Relabel the bin ${done.code}.`, 'done')
    }
  }

  const commitSize = async () => {
    if (!size) return
    const parts = [size.width, size.depth, size.height].map((v) => v.trim())
    const current = sizeText(info)
    if (parts.join() === [current.width, current.depth, current.height].join()) {
      setSize(null)
      setSizeError(null)
      return
    }
    if (!parts.every((v) => WHOLE.test(v) && Number(v) > 0)) {
      setSizeError('Each one a whole number of grid units, 1 or more.')
      return
    }
    setSizeError(null)
    const [width, depth, height] = parts.map(Number)
    if (await saved({ size: { width, depth, height } })) setSize(null)
  }

  const usage = bin.usage == null ? 'none' : String(bin.usage)
  const status = change.isPending ? 'Saving…' : change.isError ? 'Not saved' : change.isSuccess ? 'Saved' : 'Changes save as you go'
  const nameCategory = (id: string) => model.categories.find((c) => c.id === id)?.name ?? id

  return (
    <div className={s.editor}>
      <header className={s.head}>
        <BinBadge info={info} size="large" />
        <div className={s.titles}>
          <h2 className={s.title}>Editing {info.code}</h2>
          <p className={s.status} role="status" data-state={change.isError ? 'error' : undefined}>
            {status}
          </p>
        </div>
        <button type="button" className={b.primary} onClick={onDone}>
          Done
        </button>
      </header>

      <ProblemNote error={change.error ?? asking} />

      <DraftField
        label="Name"
        saved={bin.name}
        onSave={(name) => saved({ name: name.trim() })}
        check={(v) => (v.trim() ? null : 'A bin needs a name.')}
      />
      <DraftField
        label="Short name"
        optional
        hint="Shown on the map: about 15 characters. Leave it empty to use the start of the name."
        saved={bin.short_name ?? ''}
        onSave={(short) => saved({ short_name: short.trim() })}
        maxLength={24}
      />
      <SelectField label="Category" value={bin.category} onChange={(c) => void askCategory(c)} hint="A new category gives the bin a new code.">
        {model.categories.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </SelectField>
      <Segments
        label="How often it's used"
        options={[
          ...model.tiers.map((t) => ({ value: String(t.tier), label: t.name })),
          { value: 'none', label: 'Empty spare' },
        ]}
        value={usage}
        onChange={(v) => void save({ usage: v === 'none' ? null : Number(v) })}
      />
      <SizeField
        label="Size in grid units"
        hint={info.facts.placed ? 'Checked against the bins around it before it’s saved.' : undefined}
        value={size ?? sizeText(info)}
        onChange={setSize}
        onBlur={() => void commitSize()}
        error={sizeError}
      />
      <DraftField
        label="Compartments"
        optional
        numeric
        saved={bin.compartments == null ? '' : String(bin.compartments)}
        onSave={(v) => saved({ compartments: v.trim() ? Number(v) : null })}
        check={(v) => (!v.trim() || (WHOLE.test(v.trim()) && Number(v) > 0) ? null : 'A whole number, or leave it empty.')}
      />
      <DraftField label="Contents" optional multiline saved={bin.contents ?? ''} onSave={(v) => saved({ contents: v.trim() })} />
      <DraftField
        label="Keywords"
        optional
        hint="Words that should find it in a search, separated by commas."
        saved={(bin.keywords ?? []).join(', ')}
        onSave={(v) =>
          saved({
            keywords: v
              .split(',')
              .map((k) => k.trim())
              .filter(Boolean),
          })
        }
      />
      <DraftField label="Notes" optional multiline saved={bin.notes ?? ''} onSave={(v) => saved({ notes: v.trim() })} />

      <button type="button" className={b.secondary} onClick={onDone}>
        Done
      </button>

      {recode && (
        <Dialog
          title={`Move ${info.code} to ${nameCategory(recode.category)}?`}
          onClose={() => setRecode(null)}
          actions={
            <>
              <button type="button" className={b.secondary} onClick={() => setRecode(null)}>
                Cancel
              </button>
              <button type="button" className={b.primary} onClick={() => void confirmCategory()} disabled={change.isPending}>
                Change to {recode.to}
              </button>
            </>
          }
        >
          <p>
            Its code becomes <b>{recode.to}</b>, the next one in {nameCategory(recode.category)}. {info.code} is kept as a
            previous code, so the old label still finds it, but relabel the bin.
          </p>
        </Dialog>
      )}
    </div>
  )
}

