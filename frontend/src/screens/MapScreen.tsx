import { useCallback, useMemo, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import BinBadge from '../bins/BinBadge'
import BinDetail from '../bins/BinDetail'
import { useDrawer } from '../drawer'
import { gridSize, plural } from '../format'
import Icon from '../Icon'
import DrawerMap from '../map/DrawerMap'
import { useIsPhone } from '../media'
import { findBin, isPlaced, useDrawerModel, type DrawerModel } from '../model'
import { useBinSearch, useSearchQuery } from '../search'
import { focusTile, useEscape, useSelectedBin } from '../selection'
import BottomSheet from '../shell/BottomSheet'
import { Card, Screen, Skeleton } from './Screen'
import s from './MapScreen.module.css'

// The drawer map (F1) and the level view (F2): /map is the drawer from above (what you
// see looking down, at every level), /levels/2 is level 2 on its own. Choosing a bin puts it in the address (?bin=W2) and shows its details (F3) beside
// the map on desktop, or in a bottom sheet on the iPhone.

/** "11 start here, 20 pass through". */
function levelCounts(model: DrawerModel, level: number): string {
  const view = model.levelViews.find((v) => v.level === level)
  const start = view?.start.length ?? 0
  const pass = view?.pass.length ?? 0
  return `${start} ${start === 1 ? 'starts' : 'start'} here, ${pass} ${pass === 1 ? 'passes' : 'pass'} through`
}

/** Links to the view from above and each level, keeping the chosen bin. */
function ViewSwitch({
  model,
  level,
  selected,
  compact,
}: {
  model: DrawerModel
  level: number | null
  selected: string | null
  compact: boolean
}) {
  const search = selected ? `?bin=${selected}` : ''
  const views = [
    { to: '/map', label: compact ? 'Above' : 'From above', name: 'From above', current: level === null },
    ...Array.from({ length: model.levels }, (_, i) => ({
      to: `/levels/${i + 1}`,
      label: compact ? String(i + 1) : `Level ${i + 1}`,
      name: `Level ${i + 1}`,
      current: level === i + 1,
    })),
  ]
  return (
    <nav className={s.switch} data-compact={compact} aria-label="Views">
      {views.map((view) => (
        <Link
          key={view.to}
          to={{ pathname: view.to, search }}
          className={s.view}
          aria-label={view.label === view.name ? undefined : view.name}
          aria-current={view.current ? 'page' : undefined}
          viewTransition
        >
          {view.label}
        </Link>
      ))}
    </nav>
  )
}

function Legend({ level }: { level: number | null }) {
  return (
    <ul className={s.legend} aria-label="Key">
      <li>
        <span className={s.swatch} data-swatch="selected" />
        Selected
      </li>
      <li>
        <span className={s.swatch} data-swatch="lift" />
        Lift first
      </li>
      {level === null ? (
        <>
          <li>
            <span className={s.swatch} data-swatch="free" />
            Free floor
          </li>
          <li>
            <span className={s.swatch} data-swatch="depth" />
            Darker is deeper
          </li>
          <li>
            <span className={s.levelKey}>L1</span>
            The level it sits on
          </li>
        </>
      ) : (
        <li>
          <span className={s.swatch} data-swatch="pass" />
          From a lower level
        </li>
      )}
    </ul>
  )
}

/** Bins with no home aren't on the map, so they're listed under it. */
function Homeless({ model, selected }: { model: DrawerModel; selected: string | null }) {
  const unplaced = model.bins.filter((info) => !isPlaced(info))
  if (unplaced.length === 0) return null
  return (
    <div className={s.homeless}>
      <h2 className={s.homelessTitle}>No home yet</h2>
      <ul className={s.chips}>
        {unplaced.map((info) => (
          <li key={info.code}>
            <Link
              to={{ search: `?bin=${info.code}` }}
              replace
              className={s.chip}
              aria-current={info.code === selected ? 'true' : undefined}
            >
              <BinBadge info={info} />
              {info.bin.short_name || info.bin.name}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Loading({ phone }: { phone: boolean }) {
  const map = (
    <span className={s.loading} aria-busy="true" aria-label="Loading the drawer">
      <Skeleton width="40%" height={20} />
      <Skeleton height={phone ? 180 : 360} radius={16} />
    </span>
  )
  return phone ? (
    <Screen title="Map">{map}</Screen>
  ) : (
    <div className={s.layout}>
      <Card>{map}</Card>
    </div>
  )
}

function Unavailable({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Screen title="Map">
      <Card title={title}>
        <p className={s.muted}>{children}</p>
      </Card>
    </Screen>
  )
}

export default function MapScreen({ levels = false }: { levels?: boolean }) {
  const phone = useIsPhone()
  const { isPending } = useDrawer()
  const model = useDrawerModel()
  const { level: raw } = useParams()
  const [selected, select] = useSelectedBin()
  const { query } = useSearchQuery()
  const search = useBinSearch(model)
  const matches = useMemo(
    () => (!phone && query.trim() ? new Set(search(query).map((info) => info.code)) : null),
    [phone, query, search],
  )

  const info = selected && model ? findBin(model, selected) : undefined
  const close = useCallback(() => {
    select(null)
    if (selected) focusTile(selected)
  }, [select, selected])
  useEscape(close, Boolean(info) && !phone) // the sheet handles its own
  const pick = (code: string) => select(code === selected ? null : code)

  if (!model) {
    if (isPending) return <Loading phone={phone} />
    return (
      <Unavailable title="The map can't be drawn">
        The drawer appears here once its file can be read.
      </Unavailable>
    )
  }

  const level = levels ? Number(raw ?? 1) : null
  if (level !== null && !(Number.isInteger(level) && level >= 1 && level <= model.levels)) {
    return (
      <Unavailable title={`There's no level ${raw}`}>
        This drawer has {plural(model.levels, 'level')}. <Link to="/levels/1">Go to level 1</Link>
      </Unavailable>
    )
  }

  const title = level === null ? 'From above' : `Level ${level} of ${model.levels}`
  const about =
    level === null
      ? 'What you see looking down: each square shows the highest bin there, at whatever level'
      : levelCounts(model, level)
  const map = (
    <DrawerMap
      model={model}
      level={level}
      selected={info?.code}
      matches={matches}
      zoomable={phone}
      axes={!phone}
      onPick={pick}
    />
  )

  if (phone) {
    return (
      // No large title: the map needs the room, above the sheet.
      <Screen title="Map" subtitle={`${title} · ${gridSize(model)}`} compact>
        <div className={s.phoneMap} data-sheet={Boolean(info)}>
          <ViewSwitch model={model} level={level} selected={selected} compact />
          {map}
        </div>
        {info ? (
          <BottomSheet label={`${info.code} ${info.bin.name}`} onClose={close}>
            <BinDetail info={info} model={model} onClose={close} />
          </BottomSheet>
        ) : (
          <Card>
            <p className={s.hint}>
              {level === null ? "Tap a bin to see what's in it and how to reach it." : `${about}.`} Pinch to
              zoom.
            </p>
            <Legend level={level} />
            <Homeless model={model} selected={selected} />
          </Card>
        )}
      </Screen>
    )
  }

  return (
    <div className={s.layout}>
      <section className={s.mapCard} aria-labelledby="map-title">
        <header className={s.mapHead}>
          <div>
            <h1 id="map-title" className={s.title}>
              {title}
            </h1>
            <p className={s.about}>{about}</p>
          </div>
          <ViewSwitch model={model} level={level} selected={selected} compact={false} />
        </header>
        {map}
        <footer className={s.mapFoot}>
          <Legend level={level} />
          <Homeless model={model} selected={selected} />
        </footer>
      </section>
      <aside className={s.aside} aria-label="Bin details">
        {info ? (
          <BinDetail info={info} model={model} onClose={close} />
        ) : (
          <div className={s.empty}>
            <span className={s.emptyIcon}>
              <Icon name="map" size={22} />
            </span>
            <h2 className={s.emptyTitle}>Pick a bin on the map</h2>
            <p className={s.muted}>Its contents, where it sits and what to lift first appear here.</p>
          </div>
        )}
      </aside>
    </div>
  )
}
