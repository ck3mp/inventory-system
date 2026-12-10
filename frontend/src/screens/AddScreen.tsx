import { useState } from 'react'
import { Link } from 'react-router'
import { addBin, type AddBin, type Change } from '../api'
import { useCanEdit, useChange } from '../changes'
import { NO_USAGE, usageOptions } from '../describe'
import { useDrawer } from '../drawer'
import { useIsPhone } from '../media'
import { SHORT_NAME_MAX, useDrawerModel, type DrawerModel } from '../model'
import Placer from '../place/Placer'
import Saved from '../place/Saved'
import b from '../ui/buttons.module.css'
import { Segments, SelectField, SizeField, TextField, type SizeText } from '../ui/Field'
import ProblemNote from '../ui/ProblemNote'
import { Card, Screen, Skeleton } from './Screen'
import s from './AddScreen.module.css'

// Adding a bin (F6): what it is and its size, then the best spots for it on the map (or a
// spot chosen by hand, or no home yet), then the steps to put it in the real drawer.

interface Draft {
  name: string
  short_name: string
  category: string
  usage: string
  size: SizeText
  compartments: string
  contents: string
  keywords: string
  notes: string
}

type Errors = Partial<Record<'name' | 'category' | 'size' | 'compartments', string>>

const WHOLE = /^\d+$/

/** The usage a new bin starts with: "Regular", if the drawer has it. */
function usualUsage(model: DrawerModel): string {
  const regular = model.tiers.find((t) => t.tier === 2) ?? model.tiers[0]
  return regular ? String(regular.tier) : NO_USAGE
}

function blank(model: DrawerModel): Draft {
  return {
    name: '',
    short_name: '',
    category: '',
    usage: usualUsage(model),
    size: { width: '', depth: '', height: '' },
    compartments: '',
    contents: '',
    keywords: '',
    notes: '',
  }
}

function check(draft: Draft): Errors {
  const errors: Errors = {}
  if (!draft.name.trim()) errors.name = 'Give it a name.'
  if (!draft.category) errors.category = 'Choose a category.'
  const parts = [draft.size.width, draft.size.depth, draft.size.height].map((v) => v.trim())
  if (!parts.every((v) => WHOLE.test(v) && Number(v) > 0)) errors.size = 'Width, depth and height, each a whole number of grid units.'
  const compartments = draft.compartments.trim()
  if (compartments && !(WHOLE.test(compartments) && Number(compartments) > 0)) errors.compartments = 'A whole number, or leave it empty.'
  return errors
}

function toBin(draft: Draft): Omit<AddBin, 'placement' | 'slide_under'> {
  const [width, depth, height] = [draft.size.width, draft.size.depth, draft.size.height].map((v) => Number(v.trim()))
  return {
    name: draft.name.trim(),
    short_name: draft.short_name.trim() || null,
    category: draft.category,
    usage: draft.usage === NO_USAGE ? null : Number(draft.usage),
    size: { width, depth, height },
    compartments: draft.compartments.trim() ? Number(draft.compartments.trim()) : null,
    contents: draft.contents.trim(),
    keywords: draft.keywords
      .split(',')
      .map((k) => k.trim())
      .filter(Boolean),
    notes: draft.notes.trim(),
  }
}

/** Keeps the new bin with no home yet: it can be found a spot later. */
function SaveHomeless({ bin, onSaved }: { bin: Omit<AddBin, 'placement' | 'slide_under'>; onSaved: (change: Change) => void }) {
  const save = useChange((b: Omit<AddBin, 'placement' | 'slide_under'>, etag: string) => addBin(b, { etag }))
  return (
    <>
      <button
        type="button"
        className={b.quiet}
        disabled={save.isPending}
        onClick={() => void save.mutateAsync(bin).then(onSaved, () => null)}
      >
        Save with no home
      </button>
      <ProblemNote error={save.error} />
    </>
  )
}

function Form({
  model,
  draft,
  setDraft,
  onPlace,
  onSaved,
}: {
  model: DrawerModel
  draft: Draft
  setDraft: (draft: Draft) => void
  onPlace: () => void
  onSaved: (change: Change) => void
}) {
  const [errors, setErrors] = useState<Errors>({})
  const homeless = useChange((bin: Omit<AddBin, 'placement' | 'slide_under'>, etag: string) => addBin(bin, { etag }))
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft({ ...draft, [key]: value })
  const usages = usageOptions(model, draft.category)
  // "Empty spare" is only for the spares category: leaving it puts the usual usage back.
  const setCategory = (category: string) => {
    const kept = usageOptions(model, category).some((o) => o.value === draft.usage)
    setDraft({ ...draft, category, usage: kept ? draft.usage : usualUsage(model) })
  }
  const go = (then: () => void) => {
    const found = check(draft)
    setErrors(found)
    if (Object.keys(found).length === 0) then()
  }
  const saveHomeless = async () => {
    const change = await homeless.mutateAsync(toBin(draft)).catch(() => null)
    if (change) onSaved(change)
  }

  return (
    <form
      className={s.form}
      noValidate
      onSubmit={(e) => {
        e.preventDefault()
        go(onPlace)
      }}
    >
      <div className={s.wide}>
        <TextField label="Name" value={draft.name} onChange={(v) => set('name', v)} error={errors.name} placeholder="e.g. USB-C cables" />
      </div>
      <TextField
        label="Short name"
        optional
        hint="Shown on the map: about 15 characters."
        value={draft.short_name}
        onChange={(v) => set('short_name', v)}
        maxLength={SHORT_NAME_MAX}
      />
      <SelectField label="Category" value={draft.category} onChange={setCategory} error={errors.category}>
        <option value="" disabled>
          Choose…
        </option>
        {model.categories.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </SelectField>
      <div className={s.wide}>
        <Segments label="How often it's used" options={usages} value={draft.usage} onChange={(v) => set('usage', v)} />
      </div>
      <SizeField
        label="Size in grid units"
        hint={`The drawer is ${model.cols} × ${model.rows}, ${model.levels} levels deep.`}
        value={draft.size}
        onChange={(v) => set('size', v)}
        error={errors.size}
      />
      <TextField
        label="Compartments"
        optional
        numeric
        value={draft.compartments}
        onChange={(v) => set('compartments', v)}
        error={errors.compartments}
      />
      <div className={s.wide}>
        <TextField label="Contents" optional multiline value={draft.contents} onChange={(v) => set('contents', v)} />
      </div>
      <div className={s.wide}>
        <TextField
          label="Keywords"
          optional
          hint="Words that should find it in a search, separated by commas."
          value={draft.keywords}
          onChange={(v) => set('keywords', v)}
        />
      </div>
      <div className={s.wide}>
        <TextField label="Notes" optional multiline value={draft.notes} onChange={(v) => set('notes', v)} />
      </div>
      <div className={s.wide}>
        <ProblemNote error={homeless.error} />
      </div>
      <div className={`${b.row} ${s.wide}`}>
        <button type="submit" className={b.primary}>
          Find a spot
        </button>
        <button type="button" className={b.secondary} onClick={() => go(() => void saveHomeless())} disabled={homeless.isPending}>
          Save with no home
        </button>
      </div>
    </form>
  )
}

export default function AddScreen() {
  const phone = useIsPhone()
  const { isPending } = useDrawer()
  const model = useDrawerModel()
  const canEdit = useCanEdit()
  const [draft, setDraft] = useState<Draft | null>(null)
  const [step, setStep] = useState<'form' | 'place'>('form')
  const [saved, setSaved] = useState<Change | null>(null)
  const title = phone ? 'Add' : 'Add a bin'

  if (!model) {
    return (
      <Screen title={title}>
        <Card>
          {isPending ? (
            <span className={s.loading} aria-busy="true" aria-label="Loading the drawer">
              <Skeleton height={44} radius={12} />
              <Skeleton height={44} radius={12} />
            </span>
          ) : (
            <p className={s.muted}>Bins can be added once the drawer file can be read.</p>
          )}
        </Card>
      </Screen>
    )
  }
  if (!canEdit) {
    return (
      <Screen title={title}>
        <Card title="Bins can’t be added just now">
          <p className={s.muted}>The drawer file has errors. Once they’re fixed, new bins can be added here.</p>
        </Card>
      </Screen>
    )
  }

  const current = draft ?? blank(model)
  const again = () => {
    setSaved(null)
    setDraft(null)
    setStep('form')
  }

  if (saved) {
    return (
      <Screen title={title}>
        <Saved change={saved}>
          {saved.code && (
            <Link to={`/map?bin=${saved.code}`} className={b.primary}>
              Show on the map
            </Link>
          )}
          <button type="button" className={b.secondary} onClick={again}>
            Add another
          </button>
        </Saved>
      </Screen>
    )
  }

  if (step === 'place') {
    const bin = toBin(current)
    const category = model.categories.find((c) => c.id === bin.category)?.name ?? bin.category
    return (
      <Screen title={title} compact>
        <Placer
          subject={{ kind: 'new', bin }}
          model={model}
          title={`Where should ${bin.name} go?`}
          subtitle={`${category} · ${bin.size.width} × ${bin.size.depth} × ${bin.size.height}`}
          onSaved={setSaved}
          footer={
            <>
              <button type="button" className={b.secondary} onClick={() => setStep('form')}>
                Back to the details
              </button>
              <SaveHomeless bin={bin} onSaved={setSaved} />
            </>
          }
        />
      </Screen>
    )
  }

  return (
    <Screen title={title} subtitle="What it is and how big, then the best spots for it.">
      <Card>
        <Form model={model} draft={current} setDraft={setDraft} onPlace={() => setStep('place')} onSaved={setSaved} />
      </Card>
    </Screen>
  )
}
