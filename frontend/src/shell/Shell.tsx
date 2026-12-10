import { useCallback, useMemo, useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router'
import { useDrawerEvents, useDrawerView, useHealth } from '../drawer'
import { gridSize, percent } from '../format'
import Icon, { Logo, type IconName } from '../Icon'
import { useIsPhone } from '../media'
import { Notify, type NoticeKind } from '../notify'
import { SearchQuery } from '../search'
import ChangeNotice, { type Notice } from './ChangeNotice'
import SearchBox from './SearchBox'
import StatusBanner from './StatusBanner'
import s from './Shell.module.css'

// The frame around every screen: a sidebar and a top bar on desktop and iPad, a tab bar
// on the iPhone (see "Design and devices" in docs/SPEC.md).

interface NavItem {
  to: string
  label: string
  icon: IconName
  /** Other paths that count as this item, e.g. the levels belong to the phone's Map tab. */
  also?: string[]
}

const SIDEBAR: NavItem[] = [
  { to: '/map', label: 'Map', icon: 'map' },
  { to: '/levels', label: 'Levels', icon: 'levels' },
  { to: '/bins', label: 'Bins', icon: 'bins' },
  { to: '/add', label: 'Add', icon: 'add' },
  { to: '/improve', label: 'Improve', icon: 'improve' },
]

const TABS: NavItem[] = [
  { to: '/find', label: 'Find', icon: 'find' },
  { to: '/map', label: 'Map', icon: 'map', also: ['/levels'] },
  { to: '/bins', label: 'Bins', icon: 'bins' },
  { to: '/add', label: 'Add', icon: 'addCircle' },
]

function within(pathname: string, path: string) {
  return pathname === path || pathname.startsWith(`${path}/`)
}

function useCurrent(item: NavItem): boolean {
  const { pathname } = useLocation()
  return [item.to, ...(item.also ?? [])].some((path) => within(pathname, path))
}

function NavLinkItem({ item, className, iconSize }: { item: NavItem; className: string; iconSize: number }) {
  const current = useCurrent(item)
  return (
    <Link
      to={item.to}
      className={className}
      aria-current={current ? 'page' : undefined}
      viewTransition
    >
      <Icon name={item.icon} size={iconSize} />
      {item.label}
    </Link>
  )
}

function Sidebar() {
  const view = useDrawerView()
  const { data: health } = useHealth()
  const drawer = view?.derived?.drawer ?? view?.document.drawers?.[0]
  const grid = view?.summary?.grid
  return (
    <nav className={s.sidebar} aria-label="Main">
      <div className={s.brand}>
        <Logo />
        <div>
          <div className={s.brandName}>Inventory</div>
          {drawer && <div className={s.brandSub}>{drawer.name}</div>}
          {grid && <div className={s.brandSub}>{gridSize(grid)}</div>}
        </div>
      </div>
      {SIDEBAR.map((item) => (
        <NavLinkItem key={item.to} item={item} className={s.navItem} iconSize={18} />
      ))}
      <div className={s.sidebarFoot}>{health && `Version ${health.version}`}</div>
    </nav>
  )
}

function TopBar() {
  const view = useDrawerView()
  const counts = view?.derived?.counts
  const summary = view?.summary
  return (
    <header className={s.topbar}>
      <SearchBox />
      {counts && summary && (
        <p className={s.stats}>
          <span>
            <b>{counts.bins}</b> bins
          </span>
          <span>
            <b>{counts.on_top}</b> on top
          </span>
          <span>
            <b>{counts.buried}</b> buried
          </span>
          <span>
            <b>{percent(summary.volume_used, summary.volume_total)}%</b> of the space used
          </span>
        </p>
      )}
    </header>
  )
}

function TabBar() {
  return (
    <nav className={s.tabbar} aria-label="Main">
      {TABS.map((item) => (
        <NavLinkItem key={item.to} item={item} className={s.tab} iconSize={24} />
      ))}
    </nav>
  )
}

export default function Shell() {
  const phone = useIsPhone()
  const [notice, setNotice] = useState<Notice | null>(null)
  const notify = useCallback(
    (text: string, kind: NoticeKind = 'outside') => setNotice((last) => ({ id: (last?.id ?? 0) + 1, text, kind })),
    [],
  )
  useDrawerEvents(notify)
  const dismiss = useCallback(() => setNotice(null), [])
  const [query, setQuery] = useState('')
  const search = useMemo(() => ({ query, setQuery }), [query])

  return (
    <SearchQuery value={search}>
      <Notify value={notify}>
      <div className={phone ? s.phone : s.desktop} data-layout={phone ? 'phone' : 'desktop'}>
        <a className={s.skip} href="#content">
          Skip to content
        </a>
        {!phone && <Sidebar />}
        <div className={s.body}>
          {!phone && <TopBar />}
          <main id="content" className={s.main} tabIndex={-1}>
            <StatusBanner />
            <Outlet />
          </main>
        </div>
        {phone && <TabBar />}
        <ChangeNotice notice={notice} onDismiss={dismiss} />
      </div>
      </Notify>
    </SearchQuery>
  )
}
