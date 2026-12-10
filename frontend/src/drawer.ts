// The drawer and the server's version, fetched and kept up to date with TanStack Query.
// Every screen reads the same cached drawer; nothing refetches it on navigation.

import { QueryClient, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useEffectEvent } from 'react'
import { getDrawer, getHealth, watchDrawer, type DrawerChanged, type DrawerView } from './api'
import { sentence } from './notify'

export type DrawerResult = Awaited<ReturnType<typeof getDrawer>>

export const queryKeys = {
  drawer: ['drawer'],
  health: ['health'],
  improve: ['improve'],
} as const

export function newQueryClient(): QueryClient {
  // One retry: on the home network a failure is rarely brief, and the banner should say so.
  return new QueryClient({ defaultOptions: { queries: { retry: 1 } } })
}

/**
 * The drawer, read once and then refetched only when it changes (useDrawerEvents) or
 * when the app comes back to the foreground: iOS drops the live connection in the
 * background, so changes made meanwhile would otherwise be missed.
 */
export function useDrawer() {
  return useQuery({
    queryKey: queryKeys.drawer,
    queryFn: ({ signal }) => getDrawer(signal),
    staleTime: Infinity,
    refetchOnWindowFocus: 'always',
    refetchOnReconnect: 'always',
  })
}

/** The drawer when the file could be read (even with errors), otherwise null. */
export function useDrawerView(): DrawerView | null {
  const { data } = useDrawer()
  return data && 'view' in data ? data.view : null
}

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => getHealth(signal),
    staleTime: Infinity,
  })
}

/** The notice for a change, e.g. "Added U5 USB-C cables at cols 9–10, rows 1–2, level 2". */
export function describeChange(event: DrawerChanged): string {
  if (!event.summary) return 'The drawer file was changed outside the app.'
  return sentence(event.summary)
}

/** The ETag of the drawer this page shows: changes send it, so they can't overwrite one it hasn't seen. */
export function cachedEtag(client: QueryClient): string | undefined {
  const data = client.getQueryData<DrawerResult>(queryKeys.drawer)
  return data && 'view' in data ? data.view.etag : undefined
}

/**
 * What tells this page's own saves from everyone else's. The server announces a change
 * before it answers the request that made it, so the live update for a save reaches the
 * page first, before the page knows which version it saved. Updates from the app are
 * therefore held while a change is being sent, and looked at once it's answered.
 */
interface OwnChanges {
  /** ETags of versions this page saved, until the live update for each arrives. */
  versions: Set<string>
  /** Changes sent and not yet answered. */
  sending: number
  /** Live updates that arrived meanwhile. */
  held: DrawerChanged[]
  /** Hands a held update to useDrawerEvents; null while nothing is listening. */
  deliver: ((event: DrawerChanged) => void) | null
}

/** One per QueryClient: the app has one, and each test its own. */
const ownChangesOf = new WeakMap<QueryClient, OwnChanges>()

function ownChanges(client: QueryClient): OwnChanges {
  let own = ownChangesOf.get(client)
  if (!own) {
    own = { versions: new Set(), sending: 0, held: [], deliver: null }
    ownChangesOf.set(client, own)
  }
  return own
}

/**
 * Call before sending a change, and call what it returns once the server has answered,
 * with the ETag of the version it saved, if it saved one. Live updates that arrived in
 * between are dealt with then, so the one for this change isn't announced back.
 */
export function sendingChange(client: QueryClient): (savedEtag?: string) => void {
  const own = ownChanges(client)
  own.sending++
  return (savedEtag) => {
    if (savedEtag) own.versions.add(savedEtag)
    own.sending--
    if (own.sending === 0) for (const event of own.held.splice(0)) own.deliver?.(event)
  }
}

/**
 * Refetches the drawer when it changes, or when a lost live connection comes back, and
 * passes `notify` what changed. A change this page made itself isn't announced or
 * fetched here (useChange fetches it), and neither is a version it already shows.
 */
export function useDrawerEvents(notify: (message: string) => void): void {
  const client = useQueryClient()
  const onChange = useEffectEvent((event: DrawerChanged | null) => {
    const own = ownChanges(client)
    if (event?.source === 'app' && event.etag) {
      if (own.versions.delete(event.etag)) return
      if (event.etag === cachedEtag(client)) return
    }
    // Reconnected: updates were missed, perhaps the ones for this page's own saves.
    if (!event) own.versions.clear()
    void client.invalidateQueries({ queryKey: queryKeys.drawer })
    void client.invalidateQueries({ queryKey: queryKeys.improve })
    if (event) notify(describeChange(event))
  })
  useEffect(() => {
    const own = ownChanges(client)
    own.deliver = (event) => onChange(event)
    const stop = watchDrawer((event) => {
      if (event?.source === 'app' && own.sending > 0) own.held.push(event)
      else onChange(event)
    })
    return () => {
      stop()
      own.deliver = null
    }
  }, [client])
}
