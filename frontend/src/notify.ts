// Notices at the bottom of the screen: what changed when the drawer changes elsewhere, and
// what a change made here did, e.g. "Moved U3 to cols 9–10, rows 1–2, level 2".

import { createContext, useContext } from 'react'

/** `outside`: changed on another device or tab; `done`: a change made here. */
export type NoticeKind = 'outside' | 'done'

export const Notify = createContext<(text: string, kind?: NoticeKind) => void>(() => {})

export function useNotify() {
  return useContext(Notify)
}

/** A change log line as a sentence: "moved U3 to …" becomes "Moved U3 to …". */
export function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}
