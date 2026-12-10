import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { useLocation, useNavigate } from 'react-router'
import BinBadge from '../bins/BinBadge'
import { isBuried, reachLine } from '../describe'
import Icon from '../Icon'
import { useDrawerModel } from '../model'
import { useBinSearch, useSearchQuery } from '../search'
import s from './SearchBox.module.css'

// Find (F4) on desktop: a search box in the top bar, focused with ⌘K (Ctrl+K) or "/".
// While typing, the map fades the bins that don't match; choosing a result shows that
// bin on the map. Arrow keys move through the results, Enter chooses, Escape clears.

const MAX_RESULTS = 8
const MAC = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.userAgent)

function typingIn(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))
  )
}

export default function SearchBox() {
  const { query, setQuery } = useSearchQuery()
  const model = useDrawerModel()
  const search = useBinSearch(model)
  const results = useMemo(() => search(query).slice(0, MAX_RESULTS), [search, query])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const id = useId()
  const showing = open && query.trim() !== ''

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      const shortcut = e.key.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey)
      if (shortcut || (e.key === '/' && !typingIn(e.target))) {
        e.preventDefault()
        input.current?.focus()
        input.current?.select()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const choose = (code: string) => {
    setQuery('')
    setOpen(false)
    input.current?.blur()
    // Stay on the level being looked at; from anywhere else, go to the map from above.
    const onMap = pathname === '/map' || pathname.startsWith('/levels')
    navigate({ pathname: onMap ? pathname : '/map', search: `?bin=${code}` })
  }

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      setOpen(true)
      const step = e.key === 'ArrowDown' ? 1 : -1
      setActive((a) => Math.min(Math.max(a + step, 0), Math.max(results.length - 1, 0)))
    } else if (e.key === 'Enter') {
      const chosen = results[active]
      if (chosen) {
        e.preventDefault()
        choose(chosen.code)
      }
    } else if (e.key === 'Escape') {
      e.preventDefault() // so the map doesn't close the chosen bin too
      if (query) setQuery('')
      else input.current?.blur()
      setOpen(false)
    }
  }

  const optionId = (code: string) => `${id}-${code}`

  return (
    <div className={s.search} role="search">
      <label className={s.field}>
        <Icon name="find" size={17} />
        <input
          ref={input}
          className={s.input}
          type="text"
          role="combobox"
          aria-label="Search the drawer"
          aria-expanded={showing}
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          aria-activedescendant={showing && results[active] ? optionId(results[active].code) : undefined}
          placeholder="Search bins"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value)
            setActive(0)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={onKeyDown}
          autoComplete="off"
          spellCheck={false}
          disabled={!model}
        />
        <kbd className={s.key} aria-hidden="true">
          {MAC ? '⌘K' : 'Ctrl K'}
        </kbd>
      </label>
      <div className={s.popup} hidden={!showing}>
        <ul id={`${id}-list`} role="listbox" aria-label="Bins found" className={s.list}>
          {results.map((info, i) => (
            <li
              key={info.code}
              id={optionId(info.code)}
              role="option"
              aria-selected={i === active}
              className={s.option}
              onMouseDown={(e) => e.preventDefault()} // keep the focus in the box
              onMouseMove={() => setActive(i)}
              onClick={() => choose(info.code)}
            >
              <BinBadge info={info} />
              <span className={s.text}>
                <span className={s.name}>{info.bin.name}</span>
                <span className={s.reach} data-buried={isBuried(info)}>
                  {reachLine(info)}
                </span>
              </span>
            </li>
          ))}
        </ul>
        {results.length === 0 && <p className={s.none}>No bins match “{query.trim()}”</p>}
      </div>
    </div>
  )
}
