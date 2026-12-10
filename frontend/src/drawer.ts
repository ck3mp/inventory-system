// The drawer and the server's version, fetched and kept up to date with TanStack Query.
// Every screen reads the same cached drawer; nothing refetches it on navigation.

import { QueryClient, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useEffectEvent } from 'react'
import { getDrawer, getHealth, watchDrawer, type DrawerChanged, type DrawerView } from './api'

export type DrawerResult = Awaited<ReturnType<typeof getDrawer>>

export const queryKeys = {
  drawer: ['drawer'],
  health: ['health'],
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
  return event.summary.charAt(0).toUpperCase() + event.summary.slice(1)
}

function cachedEtag(client: QueryClient): string | undefined {
  const data = client.getQueryData<DrawerResult>(queryKeys.drawer)
  return data && 'view' in data ? data.view.etag : undefined
}

/**
 * Refetches the drawer when it changes, or when a lost live connection comes back, and
 * passes `notify` what changed. A change made in the app that this tab already has (the
 * same ETag) needs neither, so a tab isn't told about its own edits.
 */
export function useDrawerEvents(notify: (message: string) => void): void {
  const client = useQueryClient()
  const onChange = useEffectEvent((event: DrawerChanged | null) => {
    if (event?.source === 'app' && event.etag === cachedEtag(client)) return
    void client.invalidateQueries({ queryKey: queryKeys.drawer })
    if (event) notify(describeChange(event))
  })
  useEffect(() => watchDrawer((event) => onChange(event)), [])
}
