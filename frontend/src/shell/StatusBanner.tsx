import type { ReactNode } from 'react'
import { useDrawer } from '../drawer'
import { plural } from '../format'
import Icon from '../Icon'
import s from './StatusBanner.module.css'

// Says when the drawer can't be shown as normal: the server is out of reach, or the file
// is missing, unreadable or breaks the rules (F10). Says nothing when all is well. A file
// that breaks the rules can still be looked at, but not changed until it's fixed, so the
// banner lists what's wrong.

function Banner({
  tone,
  title,
  children,
  action,
}: {
  tone: 'warn' | 'danger'
  title: string
  children?: ReactNode
  action?: ReactNode
}) {
  return (
    <section className={`${s.banner} ${s[tone]}`} role={tone === 'danger' ? 'alert' : 'status'}>
      <Icon name="alert" />
      <div className={s.text}>
        <h2 className={s.title}>{title}</h2>
        {children}
      </div>
      {action}
    </section>
  )
}

export default function StatusBanner() {
  const { data, error, refetch, isFetching } = useDrawer()

  if (error) {
    return (
      <Banner
        tone="danger"
        title="Can't reach the server"
        action={
          <button className={s.action} onClick={() => void refetch()} disabled={isFetching}>
            Try again
          </button>
        }
      >
        {data && <p>Showing the drawer as it was last loaded.</p>}
        <p className={s.detail}>{error.message}</p>
      </Banner>
    )
  }
  if (!data) return null

  if ('unavailable' in data) {
    const { state, detail } = data.unavailable
    return (
      <Banner
        tone={state === 'missing' ? 'warn' : 'danger'}
        title={state === 'missing' ? 'No drawer file yet' : "Drawer file can't be read"}
      >
        {detail && <p className={s.detail}>{detail}</p>}
      </Banner>
    )
  }

  const { state, detail, issues } = data.view
  if (state !== 'invalid') return null
  const errors = issues.filter((issue) => issue.level === 'error')
  return (
    <Banner tone="warn" title="Drawer file has errors">
      <p>
        {plural(errors.length, 'error')} found. You can look around, but nothing can be changed until the file is
        fixed: restore a backup, or correct it by hand.
      </p>
      {detail && <p className={s.detail}>{detail}</p>}
      {errors.length > 0 && (
        <details className={s.more} open={errors.length <= 3}>
          <summary>{errors.length <= 3 ? 'The errors' : `Show the ${errors.length} errors`}</summary>
          <ul className={s.issues} aria-label="Errors in the drawer file">
            {errors.map((issue, i) => (
              <li key={i}>
                <b>{issue.code}</b>: {issue.message}
              </li>
            ))}
          </ul>
        </details>
      )}
    </Banner>
  )
}
