import { useEffect, useId, useRef, type ReactNode } from 'react'
import s from './Dialog.module.css'

// A modal dialog: the browser's own <dialog>, which keeps the keyboard inside it and the
// page behind it out of reach. It's shown while mounted; Escape or a click outside it
// calls onClose. Where showModal is missing it falls back to a plain open dialog.

export default function Dialog({
  title,
  children,
  actions,
  onClose,
}: {
  title: string
  children?: ReactNode
  actions: ReactNode
  onClose: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()

  useEffect(() => {
    const dialog = ref.current
    if (!dialog || dialog.open) return
    if (typeof dialog.showModal === 'function') dialog.showModal()
    else dialog.setAttribute('open', '')
    return () => {
      if (typeof dialog.close === 'function') dialog.close()
    }
  }, [])

  return (
    <dialog
      ref={ref}
      className={s.dialog}
      aria-labelledby={id}
      // Escape is used here, so screens behind (which close a panel on Escape) leave it.
      onKeyDown={(e) => {
        if (e.key === 'Escape') {
          e.preventDefault()
          onClose()
        }
      }}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className={s.body}>
        <h2 id={id} className={s.title}>
          {title}
        </h2>
        {children}
        <div className={s.actions}>{actions}</div>
      </div>
    </dialog>
  )
}
