// Changing the drawer. Every change goes to the API with the ETag of the drawer this page
// shows, so it can't overwrite a change made somewhere else, and the server checks it
// against the rules. Afterwards the drawer is fetched again, so every screen shows the
// result; the live update for this page's own change is ignored (see useDrawerEvents).

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiFailure, getImprove, type Change, type Issue } from './api'
import { cachedEtag, markOwnChange, queryKeys, useDrawerView } from './drawer'

/** Whether changes can be made: not while the file breaks the rules (read-only, F10). */
export function useCanEdit(): boolean {
  return useDrawerView()?.state === 'ok'
}

/**
 * A change to the drawer: `send` makes the request with the current ETag. The mutation
 * settles once the changed drawer has been fetched, so the screens already show it.
 */
export function useChange<V>(send: (vars: V, etag: string) => Promise<Change>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (vars: V) => {
      const etag = cachedEtag(client)
      if (!etag) throw new Error("The drawer hasn't loaded yet.")
      return send(vars, etag)
    },
    onSuccess: async (change) => {
      if (!change.saved) return
      markOwnChange(change.etag)
      void client.invalidateQueries({ queryKey: queryKeys.improve })
      await client.invalidateQueries({ queryKey: queryKeys.drawer })
    },
    onError: (error) => {
      // The drawer on screen is out of date, or can't be changed: show the latest.
      if (error instanceof ApiFailure && ['stale', 'read_only', 'unavailable'].includes(error.body.error)) {
        void client.invalidateQueries({ queryKey: queryKeys.drawer })
      }
    },
  })
}

/** The moves Improve suggests (F9), for the drawer as it is now. */
export function useImprove(enabled = true) {
  return useQuery({
    queryKey: queryKeys.improve,
    queryFn: ({ signal }) => getImprove(signal),
    staleTime: Infinity,
    enabled,
  })
}

export interface Problem {
  message: string
  /** What breaks the rules, for a change that would. */
  issues: Issue[]
}

/** What went wrong with a change, in words for the screen. */
export function describeProblem(error: unknown): Problem {
  if (error instanceof ApiFailure) {
    const { body } = error
    switch (body.error) {
      case 'stale':
        return {
          message: 'The drawer was changed somewhere else. This page now shows the latest version: check it and try again.',
          issues: [],
        }
      case 'read_only':
        return { message: "The drawer file has errors, so nothing can be changed until they're fixed.", issues: [] }
      default:
        return { message: body.detail, issues: body.issues ?? [] }
    }
  }
  if (error instanceof TypeError) return { message: "Can't reach the server. Check the connection and try again.", issues: [] }
  return { message: error instanceof Error ? error.message : String(error), issues: [] }
}
