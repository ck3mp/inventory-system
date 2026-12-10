import { useCallback, useId, useMemo, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'
import BinBadge from '../bins/BinBadge'
import BinDetail from '../bins/BinDetail'
import Renumber from '../bins/Renumber'
import { isBuried, reachLine, span, usageName } from '../describe'
import { useDrawer } from '../drawer'
import { plural } from '../format'
import Icon from '../Icon'
import { useIsPhone } from '../media'
import { findBin, isPlaced, useDrawerModel, type BinInfo, type DrawerModel } from '../model'
import { useEscape, useSelectedBin } from '../selection'
import b from '../ui/buttons.module.css'
import { Card, Screen, Skeleton } from './Screen'
import s from './BinsScreen.module.css'

// Every bin (F5): a sortable table on desktop with the chosen bin's details beside it,
// a compact list on the iPhone. Filters and sorting are in the address, so a filtered
// list can be bookmarked and Find's category links land on it.

const SHOW = [
  { id: 'all', label: 'All' },
  { id: 'top', label: 'On top' },
  { id: 'buried', label: 'Buried' },
  { id: 'none', label: 'No home' },
] as const
type Show = (typeof SHOW)[number]['id']

const COLUMNS = [
  { id: 'code', label: 'Code' },
  { id: 'name', label: 'Name' },
  { id: 'category', label: 'Category' },
  { id: 'usage', label: 'Usage' },
  { id: 'level', label: 'Level' },
  { id: 'reach', label: 'How to reach it' },
] as const
type Sort = (typeof COLUMNS)[number]['id']

const byCode = (a: BinInfo, b: BinInfo) => a.code.localeCompare(b.code, 'en', { numeric: true })
/** Things that don't apply (no home, an empty spare) sort last. */
const LAST = Number.MAX_SAFE_INTEGER

const ORDER: Record<Sort, (a: BinInfo, b: BinInfo) => number> = {
  code: byCode,
  name: (a, b) => a.bin.name.localeCompare(b.bin.name, 'en'),
  category: (a, b) => a.category.name.localeCompare(b.category.name, 'en'),
  usage: (a, b) => (a.tier?.tier ?? LAST) - (b.tier?.tier ?? LAST),
  level: (a, b) => (isPlaced(a) ? a.facts.level : LAST) - (isPlaced(b) ? b.facts.level : LAST),
  // The fewer bins to lift, the easier.
  reach: (a, b) =>
    (isPlaced(a) ? a.facts.lift.flat().length : LAST) - (isPlaced(b) ? b.facts.lift.flat().length : LAST),
}

interface Filters {
  show: Show
  cat: string
  usage: string
  level: string
  sort: Sort
  dir: 'asc' | 'desc'
}

function readFilters(params: URLSearchParams): Filters {
  const show = SHOW.find((o) => o.id === params.get('show'))?.id ?? 'all'
  const sort = COLUMNS.find((c) => c.id === params.get('sort'))?.id ?? 'code'
  return {
    show,
    cat: params.get('cat') ?? '',
    usage: params.get('usage') ?? '',
    level: params.get('level') ?? '',
    sort,
    dir: params.get('dir') === 'desc' ? 'desc' : 'asc',
  }
}

function matches(info: BinInfo, f: Filters): boolean {
  if (f.show === 'top' && !(isPlaced(info) && info.facts.on_top)) return false
  if (f.show === 'buried' && !isBuried(info)) return false
  if (f.show === 'none' && isPlaced(info)) return false
  if (f.cat && info.category.id !== f.cat) return false
  if (f.usage && (info.tier ? String(info.tier.tier) : 'spare') !== f.usage) return false
  if (f.level) {
    if (!isPlaced(info)) return false
    const [low, high] = info.facts.levels
    const level = Number(f.level)
    if (level < low || level > high) return false
  }
  return true
}

function sorted(bins: BinInfo[], f: Filters): BinInfo[] {
  const order = ORDER[f.sort]
  const list = bins.toSorted((a, b) => order(a, b) || byCode(a, b))
  return f.dir === 'desc' ? list.toReversed() : list
}

function Select({
  label,
  value,
  onChange,
  children,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  children: ReactNode
}) {
  const id = useId()
  return (
    <div className={s.select}>
      <label htmlFor={id} className={s.selectLabel}>
        {label}
      </label>
      <span className={s.selectBox}>
        <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
          {children}
        </select>
      </span>
    </div>
  )
}

function FilterBar({
  model,
  filters,
  set,
  phone,
}: {
  model: DrawerModel
  filters: Filters
  set: (key: keyof Filters, value: string) => void
  phone: boolean
}) {
  return (
    <div className={s.filters}>
      <div className={s.show} role="group" aria-label="Show">
        {SHOW.map((o) => (
          <button
            key={o.id}
            type="button"
            className={s.showButton}
            aria-pressed={filters.show === o.id}
            onClick={() => set('show', o.id)}
          >
            {o.label}
          </button>
        ))}
      </div>
      <div className={s.selects}>
        <Select label="Category" value={filters.cat} onChange={(v) => set('cat', v)}>
          <option value="">All</option>
          {model.categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </Select>
        <Select label="Usage" value={filters.usage} onChange={(v) => set('usage', v)}>
          <option value="">All</option>
          {model.tiers.map((t) => (
            <option key={t.tier} value={String(t.tier)}>
              {t.name}
            </option>
          ))}
          <option value="spare">Empty spare</option>
        </Select>
        <Select label="Level" value={filters.level} onChange={(v) => set('level', v)}>
          <option value="">All</option>
          {Array.from({ length: model.levels }, (_, i) => (
            <option key={i} value={String(i + 1)}>
              Level {i + 1}
            </option>
          ))}
        </Select>
        {phone && (
          <Select label="Sort by" value={filters.sort} onChange={(v) => set('sort', v)}>
            {COLUMNS.map((c) => (
              <option key={c.id} value={c.id}>
                {c.id === 'reach' ? 'Easiest to reach' : c.label}
              </option>
            ))}
          </Select>
        )}
      </div>
    </div>
  )
}

function Table({
  bins,
  filters,
  selected,
  onSort,
  onPick,
}: {
  bins: BinInfo[]
  filters: Filters
  selected: string | null
  onSort: (sort: Sort) => void
  onPick: (code: string) => void
}) {
  return (
    <div className={s.tableWrap}>
      <table className={s.table}>
        <thead>
          <tr>
            {COLUMNS.map((c) => {
              const current = filters.sort === c.id
              return (
                <th
                  key={c.id}
                  scope="col"
                  aria-sort={current ? (filters.dir === 'asc' ? 'ascending' : 'descending') : undefined}
                >
                  <button type="button" className={s.sort} onClick={() => onSort(c.id)}>
                    {c.label}
                    <span className={s.arrow} data-dir={current ? filters.dir : undefined} aria-hidden="true" />
                  </button>
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody>
          {bins.map((info) => (
            <tr key={info.code} aria-current={info.code === selected ? 'true' : undefined} onClick={() => onPick(info.code)}>
              <td>
                <BinBadge info={info} />
              </td>
              <td>
                <button
                  type="button"
                  className={s.pick}
                  aria-pressed={info.code === selected}
                  onClick={(e) => {
                    e.stopPropagation()
                    onPick(info.code)
                  }}
                >
                  {info.bin.name}
                </button>
              </td>
              <td>{info.category.name}</td>
              <td className={s.nowrap}>{usageName(info)}</td>
              <td className={`${s.num} ${s.nowrap}`}>{isPlaced(info) ? span(info.facts.levels) : '—'}</td>
              <td className={s.reach} data-buried={isBuried(info)}>
                {isPlaced(info) && info.facts.on_top ? 'On top' : reachLine(info)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function List({ bins }: { bins: BinInfo[] }) {
  return (
    <ul className={s.list} aria-label="Bins">
      {bins.map((info) => (
        <li key={info.code}>
          <Link to={`/map?bin=${info.code}`} className={s.row}>
            <BinBadge info={info} />
            <span className={s.text}>
              <span className={s.name}>{info.bin.name}</span>
              <span className={s.sub}>
                {info.category.name} · <span data-buried={isBuried(info)}>{reachLine(info)}</span>
              </span>
            </span>
            <Icon name="chevron" size={16} />
          </Link>
        </li>
      ))}
    </ul>
  )
}

export default function BinsScreen() {
  const phone = useIsPhone()
  const { isPending } = useDrawer()
  const model = useDrawerModel()
  const [params, setParams] = useSearchParams()
  const [selected, select] = useSelectedBin()
  const filters = useMemo(() => readFilters(params), [params])
  const shown = useMemo(
    () => (model ? sorted(model.bins.filter((info) => matches(info, filters)), filters) : []),
    [model, filters],
  )
  const info = selected && model ? findBin(model, selected) : undefined
  const close = useCallback(() => select(null), [select])
  useEscape(close, Boolean(info) && !phone)

  const set = (key: keyof Filters, value: string) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        const fallback = key === 'show' ? 'all' : key === 'sort' ? 'code' : ''
        if (!value || value === fallback) next.delete(key)
        else next.set(key, value)
        return next
      },
      { replace: true },
    )
  const onSort = (sort: Sort) => {
    const dir = filters.sort === sort && filters.dir === 'asc' ? 'desc' : 'asc'
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        next.set('sort', sort)
        next.set('dir', dir)
        return next
      },
      { replace: true },
    )
  }

  const total = model?.bins.length ?? 0
  const count = (
    <p className={s.count} role="status">
      {shown.length === total ? `Showing all ${plural(total, 'bin')}` : `Showing ${shown.length} of ${plural(total, 'bin')}`}
    </p>
  )
  const empty = (
    <div className={s.empty}>
      <p>No bins match these filters.</p>
      <Link to="/bins" replace>
        Clear the filters
      </Link>
    </div>
  )

  if (!model) {
    return (
      <Screen title="Bins">
        <Card>
          {isPending ? (
            <span className={s.loading} aria-busy="true" aria-label="Loading the drawer">
              <Skeleton height={36} radius={10} />
              <Skeleton height={240} radius={12} />
            </span>
          ) : (
            <p className={s.muted}>The bins appear here once the drawer file can be read.</p>
          )}
        </Card>
      </Screen>
    )
  }

  if (phone) {
    return (
      <Screen title="Bins" subtitle={plural(total, 'bin')}>
        <div className={s.tools}>
          <Link to="/improve" className={b.secondary}>
            <Icon name="improve" size={18} />
            Improve the layout
          </Link>
          <Renumber />
        </div>
        <FilterBar model={model} filters={filters} set={set} phone />
        {count}
        {shown.length ? <List bins={shown} /> : empty}
      </Screen>
    )
  }

  return (
    <Screen title="Bins">
      <div className={s.layout}>
        <div className={s.main}>
          <FilterBar model={model} filters={filters} set={set} phone={false} />
          <div className={s.countRow}>
            {count}
            <Renumber className={b.quiet} />
          </div>
          {shown.length ? (
            <Table bins={shown} filters={filters} selected={selected} onSort={onSort} onPick={(code) => select(code)} />
          ) : (
            empty
          )}
        </div>
        <aside className={s.aside} aria-label="Bin details">
          {info ? (
            <BinDetail info={info} model={model} onClose={close} mapLink />
          ) : (
            <p className={s.muted}>Choose a bin to see its details.</p>
          )}
        </aside>
      </div>
    </Screen>
  )
}
