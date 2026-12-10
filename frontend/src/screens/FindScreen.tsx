import { useMemo } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import BinBadge from '../bins/BinBadge'
import { categoryProps } from '../categories'
import { isBuried, reachLine } from '../describe'
import { useDrawer } from '../drawer'
import { plural } from '../format'
import Icon from '../Icon'
import { useDrawerModel, type BinInfo } from '../model'
import { useBinSearch } from '../search'
import { Card, Screen, Skeleton } from './Screen'
import s from './FindScreen.module.css'

// Find (F4), the iPhone's home screen: one big search box. Choosing a result opens the
// map on that bin, with what to lift first. The query is in the address (?q=), so going
// back from the map returns to the same results.

function Results({ bins, label }: { bins: BinInfo[]; label: string }) {
  return (
    <ul className={s.results} aria-label={label}>
      {bins.map((info) => (
        <li key={info.code}>
          <Link to={`/map?bin=${info.code}`} className={s.result}>
            <BinBadge info={info} />
            <span className={s.text}>
              <span className={s.name}>{info.bin.name}</span>
              <span className={s.reach} data-buried={isBuried(info)}>
                {reachLine(info)}
              </span>
            </span>
            <Icon name="chevron" size={16} />
          </Link>
        </li>
      ))}
    </ul>
  )
}

export default function FindScreen() {
  const model = useDrawerModel()
  const { isPending } = useDrawer()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const query = params.get('q') ?? ''
  const search = useBinSearch(model)
  const results = useMemo(() => search(query), [search, query])
  const binsIn = useMemo(() => {
    const counts = new Map<string, number>()
    for (const info of model?.bins ?? []) counts.set(info.category.id, (counts.get(info.category.id) ?? 0) + 1)
    return counts
  }, [model])
  const mostUsed = model?.bins.filter((info) => info.tier?.tier === 1) ?? []

  return (
    <Screen title="Find" subtitle={model ? `${model.name} · ${plural(model.counts.bins, 'bin')}` : undefined}>
      <form
        role="search"
        className={s.form}
        onSubmit={(e) => {
          e.preventDefault()
          if (results[0]) navigate(`/map?bin=${results[0].code}`)
        }}
      >
        <label className={s.field}>
          <Icon name="find" size={20} />
          <input
            type="search"
            className={s.input}
            value={query}
            onChange={(e) => setParams(e.target.value ? { q: e.target.value } : {}, { replace: true })}
            placeholder="Name, contents, keyword or code"
            aria-label="Search the drawer"
            enterKeyHint="search"
            autoCapitalize="off"
            autoCorrect="off"
            spellCheck={false}
            disabled={!model}
          />
          {query && (
            <button
              type="button"
              className={s.clear}
              onClick={() => setParams({}, { replace: true })}
              aria-label="Clear the search"
            >
              <Icon name="close" size={16} />
            </button>
          )}
        </label>
      </form>

      {!model && isPending && (
        <Card>
          <span className={s.loading} aria-busy="true" aria-label="Loading the drawer">
            <Skeleton height={44} radius={12} />
            <Skeleton height={44} radius={12} />
            <Skeleton height={44} radius={12} />
          </span>
        </Card>
      )}

      {model && query.trim() && (
        <section className={s.section} aria-live="polite">
          <h2 className={s.heading}>
            {results.length ? plural(results.length, 'match', 'matches') : `Nothing matches “${query.trim()}”`}
          </h2>
          {results.length > 0 ? (
            <Results bins={results} label="Results" />
          ) : (
            <p className={s.muted}>Try part of a name, something it holds, or the code on its label.</p>
          )}
        </section>
      )}

      {model && !query.trim() && (
        <>
          {mostUsed.length > 0 && (
            <section className={s.section}>
              <h2 className={s.heading}>Most used</h2>
              <Results bins={mostUsed} label="Most used" />
            </section>
          )}
          <section className={s.section}>
            <h2 className={s.heading}>Categories</h2>
            <ul className={s.categories}>
              {model.categories
                .filter((category) => binsIn.has(category.id))
                .map((category) => (
                  <li key={category.id}>
                    <Link to={`/bins?cat=${category.id}`} className={s.category}>
                      <span className={s.dot} {...categoryProps(category)} />
                      {category.name}
                      <span className={s.count}>{binsIn.get(category.id)}</span>
                    </Link>
                  </li>
                ))}
            </ul>
          </section>
        </>
      )}
    </Screen>
  )
}
