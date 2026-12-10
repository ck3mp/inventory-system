import { useRef, useState, type PointerEvent, type ReactNode } from 'react'
import { useEscape } from '../selection'
import s from './BottomSheet.module.css'

// The iPhone's bottom sheet: half height, pulled up to full height, or pulled down to
// close. Dragging uses pointer events, which work on touch screens; a tap on the handle
// (or Enter on it) switches between half and full. The map above stays usable.

export default function BottomSheet({
  label,
  onClose,
  children,
}: {
  label: string
  onClose: () => void
  children: ReactNode
}) {
  const sheet = useRef<HTMLElement>(null)
  const drag = useRef<{ y: number; height: number } | null>(null)
  const [full, setFull] = useState(false)
  const [height, setHeight] = useState<number | null>(null) // while dragging

  useEscape(onClose)

  const down = (e: PointerEvent<HTMLButtonElement>) => {
    drag.current = { y: e.clientY, height: sheet.current?.getBoundingClientRect().height ?? 0 }
    e.currentTarget.setPointerCapture?.(e.pointerId)
  }
  const move = (e: PointerEvent) => {
    if (drag.current) setHeight(Math.max(64, drag.current.height + drag.current.y - e.clientY))
  }
  const up = (e: PointerEvent) => {
    const start = drag.current
    drag.current = null
    setHeight(null)
    if (!start) return
    const moved = start.y - e.clientY
    if (Math.abs(moved) < 6) return setFull((f) => !f) // a tap
    const ended = start.height + moved
    if (ended < window.innerHeight * 0.25) onClose()
    else setFull(ended > window.innerHeight * 0.6)
  }

  return (
    <section
      ref={sheet}
      className={s.sheet}
      data-full={full}
      data-dragging={height !== null}
      aria-label={label}
      style={height !== null ? { height } : undefined}
      // Typing in a field needs the room, above the keyboard.
      onFocus={(e) => e.target.matches('input, textarea, select') && setFull(true)}
    >
      <button
        type="button"
        className={s.handle}
        aria-label={full ? 'Show less' : 'Show more'}
        aria-expanded={full}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={() => {
          drag.current = null
          setHeight(null)
        }}
        // Pointer taps are handled on pointerup; a click with no pointer is the keyboard.
        onClick={(e) => e.detail === 0 && setFull((f) => !f)}
      >
        <span className={s.grip} />
      </button>
      <div className={s.body}>{children}</div>
    </section>
  )
}
