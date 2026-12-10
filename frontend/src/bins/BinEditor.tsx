import { useEffect, useRef, useState, type ReactNode } from 'react'
import { updateBin, type BinUpdate, type Change } from '../api'
import { useChange } from '../changes'
import { NO_USAGE, usageOptions } from '../describe'
import { SHORT_NAME_MAX, type BinInfo, type DrawerModel } from '../model'
import { sentence, useNotify } from '../notify'
import b from '../ui/buttons.module.css'
import Dialog from '../ui/Dialog'
import { Segments, SelectField, SizeField, TextField, type SizeText } from '../ui/Field'
import ProblemNote from '../ui/ProblemNote'
import BinBadge from './BinBadge'
import s from './BinEditor.module.css'

// Editing a bin (F3): each field is saved as soon as you leave it, and the server checks it
// like any other change. Saves go one at a time, so each sends the drawer's latest ETag.
// A field whose save was refused says why underneath, and goes on saying it until its
// value changes or is saved, whatever happens to the other fields.
// A new category gives the bin a new code, so that asks first and says what the code will be.

const WHOLE = /^\d+$/

type FieldName = keyof BinUpdate

/** A field with, under it, why its last save was refused. */
function Refusable({ problem, children }: { problem: unknown; children: ReactNode }) {
  return (
    <div className={s.part}>
      {children}
      <ProblemNote error={problem} />
    </div>
  )
}

/** A text field that keeps what you type until it's saved, then shows the saved value. */
function DraftField({
  label,
  saved,
  onSave,
  problem,
  onEdit,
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
  /** Why the server refused its last save, if it did. */
  problem: unknown
  /** The value changed or was put back, so what was refused is no longer in the field. */
  onEdit: () => void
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
  const putBack = () => {
    setDraft(null)
    setError(null)
    onEdit()
  }
  const commit = async () => {
    if (draft === null) return
    if (draft.trim() === saved.trim()) return putBack()
    const wrong = check?.(draft) ?? null
    setError(wrong)
    if (wrong) return
    if (await onSave(draft)) setDraft(null)
  }
  return (
    <Refusable problem={problem}>
      <TextField
        label={label}
        value={draft ?? saved}
        onChange={(value) => {
          setDraft(value)
          onEdit()
        }}
        onBlur={() => void commit()}
        onEscape={putBack}
        error={error}
        hint={hint}
        optional={optional}
        multiline={multiline}
        numeric={numeric}
        maxLength={maxLength}
      />
    </Refusable>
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
  // Why each field's last save was refused, for the fields where that still stands.
  const [refused, setRefused] = useState<Partial<Record<FieldName, unknown>>>({})
  const [size, setSize] = useState<SizeText | null>(null)
  const [sizeError, setSizeError] = useState<string | null>(null)
  const [recode, setRecode] = useState<{ category: string; to: string } | null>(null)
  const [asking, setAsking] = useState<unknown>(null)

  const settle = (field: FieldName, problem?: unknown) =>
    setRefused((all) => (all[field] === problem ? all : { ...all, [field]: problem }))
  /** What a field needs to show its refusal, and to drop it once its value changes. */
  const refusal = (field: FieldName) => ({ problem: refused[field], onEdit: () => settle(field) })

  /** Saves one field, after any save already under way. Null if it was refused. */
  const save = <K extends FieldName>(field: K, value: BinUpdate[K]): Promise<Change | null> => {
    const run = queue.current
      .then(() => change.mutateAsync({ [field]: value } as BinUpdate))
      .then(
        (done) => {
          settle(field)
          return done
        },
        (problem: unknown) => {
          settle(field, problem)
          return null
        },
      )
    queue.current = run
    return run
  }
  const saved = async <K extends FieldName>(field: K, value: BinUpdate[K]) => (await save(field, value)) !== null
  const putSizeBack = () => {
    setSize(null)
    setSizeError(null)
    settle('size')
  }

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
    const done = await save('category', recode.category)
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
    if (parts.join() === [current.width, current.depth, current.height].join()) return putSizeBack()
    if (!parts.every((v) => WHOLE.test(v) && Number(v) > 0)) {
      setSizeError('Each one a whole number of grid units, 1 or more.')
      return
    }
    setSizeError(null)
    const [width, depth, height] = parts.map(Number)
    if (await saved('size', { width, depth, height })) setSize(null)
  }

  const usage = bin.usage == null ? NO_USAGE : String(bin.usage)
  const notSaved = Object.values(refused).some((problem) => problem !== undefined)
  const status = change.isPending ? 'Saving…' : notSaved ? 'Not saved' : change.isSuccess ? 'Saved' : 'Changes save as you go'
  const nameCategory = (id: string) => model.categories.find((c) => c.id === id)?.name ?? id

  return (
    <div className={s.editor}>
      <header className={s.head}>
        <BinBadge info={info} size="large" />
        <div className={s.titles}>
          <h2 className={s.title}>Editing {info.code}</h2>
          <p className={s.status} role="status" data-state={notSaved ? 'error' : undefined}>
            {status}
          </p>
        </div>
        <button type="button" className={b.primary} onClick={onDone}>
          Done
        </button>
      </header>

      <DraftField
        label="Name"
        saved={bin.name}
        onSave={(name) => saved('name', name.trim())}
        check={(v) => (v.trim() ? null : 'A bin needs a name.')}
        {...refusal('name')}
      />
      <DraftField
        label="Short name"
        optional
        hint="Shown on the map: about 15 characters. Leave it empty to use the start of the name."
        saved={bin.short_name ?? ''}
        onSave={(short) => saved('short_name', short.trim())}
        maxLength={SHORT_NAME_MAX}
        {...refusal('short_name')}
      />
      <Refusable problem={asking ?? refused.category}>
        <SelectField label="Category" value={bin.category} onChange={(c) => void askCategory(c)} hint="A new category gives the bin a new code.">
          {model.categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </SelectField>
      </Refusable>
      <Refusable problem={refused.usage}>
        {/* Each choice is saved at once, so the arrow keys only move between them. */}
        <Segments
          label="How often it's used"
          options={usageOptions(model, bin.category)}
          value={usage}
          onChange={(v) => void save('usage', v === NO_USAGE ? null : Number(v))}
          arrowsChoose={false}
        />
      </Refusable>
      <Refusable problem={refused.size}>
        <SizeField
          label="Size in grid units"
          hint={info.facts.placed ? 'Checked against the bins around it before it’s saved.' : undefined}
          value={size ?? sizeText(info)}
          onChange={(value) => {
            setSize(value)
            settle('size')
          }}
          onBlur={() => void commitSize()}
          onEscape={putSizeBack}
          error={sizeError}
        />
      </Refusable>
      <DraftField
        label="Compartments"
        optional
        numeric
        saved={bin.compartments == null ? '' : String(bin.compartments)}
        onSave={(v) => saved('compartments', v.trim() ? Number(v) : null)}
        check={(v) => (!v.trim() || (WHOLE.test(v.trim()) && Number(v) > 0) ? null : 'A whole number, or leave it empty.')}
        {...refusal('compartments')}
      />
      <DraftField
        label="Contents"
        optional
        multiline
        saved={bin.contents ?? ''}
        onSave={(v) => saved('contents', v.trim())}
        {...refusal('contents')}
      />
      <DraftField
        label="Keywords"
        optional
        hint="Words that should find it in a search, separated by commas."
        saved={(bin.keywords ?? []).join(', ')}
        onSave={(v) =>
          saved(
            'keywords',
            v
              .split(',')
              .map((k) => k.trim())
              .filter(Boolean),
          )
        }
        {...refusal('keywords')}
      />
      <DraftField label="Notes" optional multiline saved={bin.notes ?? ''} onSave={(v) => saved('notes', v.trim())} {...refusal('notes')} />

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

