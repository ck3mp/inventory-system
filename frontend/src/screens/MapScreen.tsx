import type { DrawerView } from '../api'
import { categoryProps } from '../categories'
import { useDrawer, useDrawerView } from '../drawer'
import { gridSize, percent, plural } from '../format'
import { useIsPhone } from '../media'
import { Card, ComingSoon, Screen, Skeleton } from './Screen'
import s from './MapScreen.module.css'

// The Map screen. Until the map itself is built (F1 and F2), it shows the drawer's
// numbers and its categories in their colours.

type Summary = NonNullable<DrawerView['summary']>

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className={s.stat}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

function Totals({ view, summary }: { view: DrawerView; summary: Summary }) {
  const counts = view.derived?.counts
  const used = percent(summary.volume_used, summary.volume_total)
  return (
    <Card title="The drawer">
      <dl className={s.stats}>
        <Stat label="Bins" value={summary.bins} />
        {counts && <Stat label="On top" value={counts.on_top} />}
        {counts && <Stat label="Buried" value={counts.buried} />}
        <Stat label="No home" value={summary.unplaced} />
        <Stat label="Free squares" value={summary.free_cells} />
      </dl>
      <div className={s.meter}>
        <p className={s.meterLabel}>
          <span>Space used</span>
          <b>{used}%</b>
        </p>
        <span className={s.track} aria-hidden="true">
          <span className={s.fill} style={{ width: `${used}%` }} />
        </span>
      </div>
    </Card>
  )
}

function Categories({ view }: { view: DrawerView }) {
  const binsIn = new Map<string, number>()
  for (const bin of view.document.bins ?? []) binsIn.set(bin.category, (binsIn.get(bin.category) ?? 0) + 1)
  return (
    <Card title="Categories">
      <ul className={s.categories}>
        {(view.document.categories ?? []).map((category) => (
          <li key={category.id} className={s.category}>
            <span className={s.badge} {...categoryProps(category)}>
              {category.id}
            </span>
            <span className={s.name}>{category.name}</span>
            <span className={s.count}>{plural(binsIn.get(category.id) ?? 0, 'bin')}</span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function Loading() {
  return (
    <Card>
      <span className={s.column} aria-busy="true" aria-label="Loading the drawer">
        <Skeleton width="40%" height={18} />
        <Skeleton height={56} radius={12} />
        <Skeleton width="70%" />
      </span>
    </Card>
  )
}

export default function MapScreen() {
  const phone = useIsPhone()
  const { isPending } = useDrawer()
  const view = useDrawerView()
  const drawer = view?.derived?.drawer ?? view?.document.drawers?.[0]
  const summary = view?.summary
  // On desktop the sidebar already names the drawer.
  const subtitle = phone && drawer && summary ? `${drawer.name} · ${gridSize(summary.grid)}` : undefined

  return (
    <Screen title="Map" subtitle={subtitle}>
      <div className={s.cards}>
        <div className={s.column}>
          {isPending && <Loading />}
          {view && summary && <Totals view={view} summary={summary} />}
          {!isPending && !summary && (
            <Card title="Nothing to show yet">
              <p className={s.muted}>The drawer appears here once its file can be read.</p>
            </Card>
          )}
          <ComingSoon icon="map" title="The drawer map">
            Every bin where it sits, seen from above or level by level, with what's under it and
            what to lift first.
          </ComingSoon>
        </div>
        {view && summary && <Categories view={view} />}
      </div>
    </Screen>
  )
}
