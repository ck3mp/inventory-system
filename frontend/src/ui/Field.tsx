import { useId, type KeyboardEvent, type ReactNode } from 'react'
import s from './Field.module.css'

// Labelled form controls. Each control is described by its hint, or by what's wrong with
// it, so screen readers read both.

interface FieldProps {
  label: string
  optional?: boolean
  hint?: ReactNode
  error?: string | null
}

function Frame({ id, label, optional, hint, error, children }: FieldProps & { id: string; children: ReactNode }) {
  return (
    <div className={s.field}>
      <label htmlFor={id} className={s.label}>
        {label}
        {optional && <span className={s.optional}> (optional)</span>}
      </label>
      {children}
      {error ? (
        <p id={`${id}-note`} className={s.error}>
          {error}
        </p>
      ) : (
        hint && (
          <p id={`${id}-note`} className={s.hint}>
            {hint}
          </p>
        )
      )}
    </div>
  )
}

export function TextField({
  label,
  optional,
  hint,
  error,
  value,
  onChange,
  onBlur,
  onEscape,
  multiline = false,
  disabled,
  maxLength,
  placeholder,
  numeric = false,
}: FieldProps & {
  value: string
  onChange: (value: string) => void
  onBlur?: () => void
  /** Escape puts back what was there; the field keeps Escape from closing the panel. */
  onEscape?: () => void
  multiline?: boolean
  disabled?: boolean
  maxLength?: number
  placeholder?: string
  /** Whole numbers: the iPhone shows its number pad. */
  numeric?: boolean
}) {
  const id = useId()
  const common = {
    id,
    className: s.control,
    value,
    disabled,
    maxLength,
    placeholder,
    onBlur,
    onKeyDown: (e: KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      if (e.key === 'Escape' && onEscape) {
        e.preventDefault()
        onEscape()
      } else if (e.key === 'Enter' && !multiline) {
        e.currentTarget.blur() // Enter saves a one-line field, as leaving it does
      }
    },
    'aria-invalid': error ? true : undefined,
    'aria-describedby': error || hint ? `${id}-note` : undefined,
  }
  return (
    <Frame id={id} label={label} optional={optional} hint={hint} error={error}>
      {multiline ? (
        <textarea {...common} rows={3} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <input
          {...common}
          type="text"
          inputMode={numeric ? 'numeric' : undefined}
          pattern={numeric ? '[0-9]*' : undefined}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
    </Frame>
  )
}

export function SelectField({
  label,
  hint,
  error,
  value,
  onChange,
  disabled,
  children,
}: FieldProps & {
  value: string
  onChange: (value: string) => void
  disabled?: boolean
  children: ReactNode
}) {
  const id = useId()
  return (
    <Frame id={id} label={label} hint={hint} error={error}>
      <span className={s.selectBox}>
        <select
          id={id}
          className={s.control}
          value={value}
          disabled={disabled}
          aria-describedby={error || hint ? `${id}-note` : undefined}
          onChange={(e) => onChange(e.target.value)}
        >
          {children}
        </select>
      </span>
    </Frame>
  )
}

export type SizeText = { width: string; depth: string; height: string }
const DIMENSIONS = [
  ['width', 'Width'],
  ['depth', 'Depth'],
  ['height', 'Height'],
] as const

/** Width, depth and height in grid units, typed as text and checked by the caller. */
export function SizeField({
  label,
  hint,
  error,
  value,
  onChange,
  onBlur,
  onEscape,
  disabled,
}: FieldProps & {
  value: SizeText
  onChange: (value: SizeText) => void
  onBlur?: () => void
  /** Escape puts back what was there; the field keeps Escape from closing the panel. */
  onEscape?: () => void
  disabled?: boolean
}) {
  const id = useId()
  return (
    <fieldset
      className={s.fieldset}
      aria-describedby={error || hint ? `${id}-note` : undefined}
      // Saved once the keyboard leaves all three, not between them.
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) onBlur?.()
      }}
    >
      <legend className={s.label}>{label}</legend>
      <div className={s.size}>
        {DIMENSIONS.map(([key, name]) => (
          <label key={key} className={s.sizePart}>
            <input
              className={s.control}
              type="text"
              inputMode="numeric"
              pattern="[0-9]*"
              value={value[key]}
              disabled={disabled}
              aria-invalid={error ? true : undefined}
              onChange={(e) => onChange({ ...value, [key]: e.target.value })}
              onKeyDown={(e) => {
                if (e.key === 'Escape' && onEscape) {
                  e.preventDefault()
                  onEscape()
                } else if (e.key === 'Enter') {
                  e.currentTarget.blur()
                }
              }}
            />
            {name}
          </label>
        ))}
      </div>
      {error ? (
        <p id={`${id}-note`} className={s.error}>
          {error}
        </p>
      ) : (
        hint && (
          <p id={`${id}-note`} className={s.hint}>
            {hint}
          </p>
        )
      )}
    </fieldset>
  )
}

/**
 * One of a few choices, as a segmented control (a radio group). Arrow keys move to the
 * next option and choose it, as in any radio group. Where each choice is saved at once,
 * pass `arrowsChoose={false}`: the arrows then only move between the options, and Space,
 * Enter or a tap chooses, so passing over an option doesn't save it.
 */
export function Segments<T extends string>({
  label,
  options,
  value,
  onChange,
  arrowsChoose = true,
  disabled,
}: {
  label: string
  options: { value: T; label: string }[]
  value: T
  onChange: (value: T) => void
  arrowsChoose?: boolean
  disabled?: boolean
}) {
  const id = useId()
  const at = options.findIndex((o) => o.value === value)
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    // from the option with the focus: the chosen one, unless the arrows have moved on
    const from = options.findIndex((o) => o.value === (e.target as HTMLElement).dataset.value)
    const next = options[(Math.max(from, 0) + step + options.length) % options.length]
    if (arrowsChoose) onChange(next.value)
    e.currentTarget.querySelector<HTMLElement>(`[data-value="${next.value}"]`)?.focus()
  }
  return (
    <div className={s.field}>
      <span id={id} className={s.label}>
        {label}
      </span>
      <div className={s.segments} role="radiogroup" aria-labelledby={id} onKeyDown={onKey}>
        {options.map((o, i) => (
          <button
            key={o.value}
            type="button"
            role="radio"
            className={s.segment}
            data-value={o.value}
            aria-checked={o.value === value}
            tabIndex={o.value === value || (at < 0 && i === 0) ? 0 : -1}
            disabled={disabled}
            onClick={() => onChange(o.value)}
          >
            {o.label}
          </button>
        ))}
      </div>
    </div>
  )
}
