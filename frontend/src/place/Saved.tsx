import { useId, type ReactNode } from 'react'
import type { Change } from '../api'
import Icon from '../Icon'
import { sentence } from '../notify'
import b from '../ui/buttons.module.css'
import s from './Saved.module.css'

/** After a bin is added or moved: what changed, and the steps to do in the real drawer. */
export default function Saved({ change, children }: { change: Change; children?: ReactNode }) {
  const id = useId()
  return (
    <section className={s.saved} aria-labelledby={id}>
      <span className={s.icon}>
        <Icon name="check" size={22} />
      </span>
      <h2 id={id} className={s.title}>
        {change.code ? `${change.code} is saved` : 'Saved'}
      </h2>
      <p>{sentence(change.summary)}.</p>
      {change.steps.length > 0 && (
        <>
          <h3 className={s.label}>Now, in the drawer</h3>
          <ol className={s.steps}>
            {change.steps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ol>
        </>
      )}
      {children && <div className={b.row}>{children}</div>}
    </section>
  )
}
