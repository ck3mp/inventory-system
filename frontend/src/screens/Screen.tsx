import { useId, type CSSProperties, type ReactNode } from 'react'
import Icon, { type IconName } from '../Icon'
import s from './Screen.module.css'

/**
 * A screen's frame: its title (large on the iPhone), an optional line under it, then its
 * content. A compact screen keeps its title for screen readers only.
 */
export function Screen({
  title,
  subtitle,
  compact = false,
  children,
}: {
  title: string
  subtitle?: ReactNode
  compact?: boolean
  children: ReactNode
}) {
  const id = useId()
  return (
    <section className={s.screen} aria-labelledby={id}>
      <header className={compact ? s.hidden : s.header}>
        <h1 id={id} className={s.title}>
          {title}
        </h1>
        {subtitle && <p className={s.subtitle}>{subtitle}</p>}
      </header>
      {children}
    </section>
  )
}

/** A white card, the main surface on every screen. */
export function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <div className={s.card}>
      {title && <h2 className={s.cardTitle}>{title}</h2>}
      {children}
    </div>
  )
}

/** A screen that isn't built yet: what it will do. */
export function ComingSoon({
  icon,
  title,
  children,
}: {
  icon: IconName
  title: string
  children: ReactNode
}) {
  return (
    <div className={s.soon}>
      <span className={s.soonIcon}>
        <Icon name={icon} size={22} />
      </span>
      <h2 className={s.cardTitle}>{title}</h2>
      <p className={s.soonText}>{children}</p>
      <span className={s.tag}>Coming soon</span>
    </div>
  )
}

/** A loading placeholder in the shape of what's coming, instead of a spinner. */
export function Skeleton({ width = '100%', height = 16, radius }: { width?: CSSProperties['width']; height?: number; radius?: number }) {
  return <span className={s.skeleton} style={{ width, height, borderRadius: radius }} aria-hidden="true" />
}
