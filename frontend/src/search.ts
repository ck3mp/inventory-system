// Find (F4): one box that matches codes, names, contents, keywords and previous codes,
// forgiving typos. Runs in the browser; the drawer is small.

import Fuse from 'fuse.js'
import { createContext, useContext, useMemo } from 'react'
import type { BinInfo, DrawerModel } from './model'

export type Search = (query: string) => BinInfo[]

export function makeSearch(bins: BinInfo[]): Search {
  const fuse = new Fuse(bins, {
    keys: [
      { name: 'code', weight: 3 },
      { name: 'bin.previous_codes', weight: 2 },
      { name: 'bin.name', weight: 2 },
      { name: 'bin.short_name', weight: 1.5 },
      { name: 'bin.keywords', weight: 1.5 },
      { name: 'bin.contents', weight: 1 },
      { name: 'category.name', weight: 0.7 },
    ],
    threshold: 0.34,
    ignoreLocation: true,
  })
  return (query) => {
    const q = query.trim()
    if (!q) return []
    // A code, current or previous, always comes first: labels in the drawer carry codes.
    const code = q.toUpperCase()
    const exact = bins.filter((b) => b.code === code || (b.bin.previous_codes ?? []).includes(code))
    return [...exact, ...fuse.search(q).map((r) => r.item).filter((b) => !exact.includes(b))]
  }
}

export function useBinSearch(model: DrawerModel | null): Search {
  return useMemo(() => (model ? makeSearch(model.bins) : () => []), [model])
}

/** The desktop's search box lives in the top bar; the map fades bins that don't match it. */
export const SearchQuery = createContext<{ query: string; setQuery: (query: string) => void }>({
  query: '',
  setQuery: () => {},
})

export function useSearchQuery() {
  return useContext(SearchQuery)
}
