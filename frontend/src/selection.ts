// The chosen bin is in the address (?bin=W2), so it survives a reload, can be shared,
// and Find on the iPhone can open the map on it.

import { useCallback, useEffect } from 'react'
import { useSearchParams } from 'react-router'

/** The chosen bin's code, and a function to choose another (or none). Replaces the history entry. */
export function useSelectedBin(): [string | null, (code: string | null) => void] {
  const [params, setParams] = useSearchParams()
  const select = useCallback(
    (code: string | null) =>
      setParams(
        (current) => {
          const next = new URLSearchParams(current)
          if (code) next.set('bin', code)
          else next.delete('bin')
          return next
        },
        { replace: true },
      ),
    [setParams],
  )
  return [params.get('bin'), select]
}

/** The address of another bin on the same screen, keeping the rest (filters, the level). */
export function useBinLink(): (code: string) => string {
  const [params] = useSearchParams()
  return (code) => {
    const next = new URLSearchParams(params)
    next.set('bin', code)
    return `?${next}`
  }
}

/** Calls `onEscape` when Escape is pressed, unless something else (such as a search box) used it. */
export function useEscape(onEscape: () => void, active = true) {
  useEffect(() => {
    if (!active) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) onEscape()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onEscape, active])
}

/** Puts the keyboard back on a bin's tile, e.g. after closing its details. Codes are letters and digits. */
export function focusTile(code: string) {
  document.querySelector<HTMLElement>(`button[data-code="${code}"]`)?.focus()
}
