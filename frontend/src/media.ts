import { useSyncExternalStore } from 'react'

/**
 * Phones, including phones turned sideways, get the tab bar; wider screens (iPad and
 * desktop) get the sidebar. This query is the only place that line is drawn.
 */
export const PHONE_QUERY = '(max-width: 767px), (max-height: 500px) and (pointer: coarse)'

function phoneQuery(): MediaQueryList | null {
  return typeof window.matchMedia === 'function' ? window.matchMedia(PHONE_QUERY) : null
}

function subscribe(onChange: () => void): () => void {
  const query = phoneQuery()
  query?.addEventListener('change', onChange)
  return () => query?.removeEventListener('change', onChange)
}

/** True when the phone layout applies; follows rotation and window resizing. */
export function useIsPhone(): boolean {
  return useSyncExternalStore(subscribe, () => phoneQuery()?.matches ?? false)
}
