import { useEffect } from 'react'
import Icon from '../Icon'
import type { NoticeKind } from '../notify'
import s from './ChangeNotice.module.css'

export interface Notice {
  /** Changes with every notice, so a second change restarts the timer. */
  id: number
  text: string
  kind: NoticeKind
}

const SHOW_FOR_MS = 8000

/** Says what changed: from another device or tab, or by a change made here. */
export default function ChangeNotice({
  notice,
  onDismiss,
}: {
  notice: Notice | null
  onDismiss: () => void
}) {
  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(onDismiss, SHOW_FOR_MS)
    return () => clearTimeout(timer)
  }, [notice, onDismiss])

  // The live region stays in the page, so screen readers announce what appears in it.
  return (
    <div className={s.region} role="status" aria-live="polite">
      {notice && (
        <div className={s.toast} key={notice.id}>
          <Icon name={notice.kind === 'done' ? 'check' : 'refresh'} size={18} />
          <p className={s.text}>{notice.text}</p>
          <button className={s.close} onClick={onDismiss} aria-label="Dismiss">
            <Icon name="close" size={16} />
          </button>
        </div>
      )}
    </div>
  )
}
