import { useEffect, useState } from 'react'
import { getDrawer, getHealth, watchDrawer, type DrawerState, type DrawerStatus, type Health } from './api'
import './App.css'

// A placeholder that proves the deployment end to end: the server is up, it can
// read the drawer file, the frontend is served, and live updates arrive. The real
// screens replace it. The drawer comes from /api/drawer, which checks the file, so a
// reload shows a restored backup; /api/health gives the version without touching it.

const STATE_TITLE: Record<DrawerState, string> = {
  ok: 'Drawer file loaded',
  invalid: 'Drawer file has errors',
  missing: 'No drawer file yet',
  unreadable: "Drawer file can't be read",
}

function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? '' : 's'}`
}

type Status = Pick<DrawerStatus, 'state' | 'detail' | 'errors' | 'summary'>

function statusOf(result: Awaited<ReturnType<typeof getDrawer>>): Status {
  if ('unavailable' in result) return result.unavailable
  const { state, detail, summary, issues } = result.view
  return { state, detail, summary, errors: issues.filter((i) => i.level === 'error').length }
}

export default function App() {
  const [drawer, setDrawer] = useState<Status | null>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lastChange, setLastChange] = useState<string | null>(null)

  useEffect(() => {
    let controller = new AbortController()
    const load = () => {
      controller.abort()
      controller = new AbortController()
      const { signal } = controller
      Promise.all([getDrawer(signal), getHealth(signal)])
        .then(([result, h]) => {
          setDrawer(statusOf(result))
          setHealth(h)
          setError(null)
        })
        .catch((e: unknown) => {
          if (!signal.aborted) setError(e instanceof Error ? e.message : String(e))
        })
    }
    load()
    const stop = watchDrawer((event) => {
      if (event) setLastChange(event.summary ?? 'The drawer file was changed outside the app.')
      load()
    })
    // iOS drops live connections in the background, so check again on coming back.
    const onShow = () => {
      if (document.visibilityState === 'visible') load()
    }
    document.addEventListener('visibilitychange', onShow)
    return () => {
      stop()
      document.removeEventListener('visibilitychange', onShow)
      controller.abort()
    }
  }, [])

  const summary = drawer?.summary

  return (
    <main className="page">
      <header>
        <h1>Inventory</h1>
        <p className="lede">Where everything is in the Gridfinity drawer, and what to lift to get it.</p>
      </header>

      <section className={`card state-${drawer?.state ?? (error ? 'error' : 'loading')}`} aria-live="polite">
        {error && (
          <>
            <h2>Can't reach the server</h2>
            <p>{error}</p>
          </>
        )}
        {!error && !drawer && <h2>Checking the drawer…</h2>}
        {drawer && (
          <>
            <h2>{STATE_TITLE[drawer.state]}</h2>
            {summary && (
              <dl className="stats">
                <div>
                  <dt>Bins</dt>
                  <dd>{summary.bins}</dd>
                </div>
                <div>
                  <dt>Free squares</dt>
                  <dd>{summary.free_cells}</dd>
                </div>
                <div>
                  <dt>Space used</dt>
                  <dd>
                    {summary.volume_used}/{summary.volume_total}
                  </dd>
                </div>
                <div>
                  <dt>Grid</dt>
                  <dd>
                    {summary.grid.cols} × {summary.grid.rows} × {summary.grid.levels}
                  </dd>
                </div>
              </dl>
            )}
            {drawer.state === 'ok' && summary && summary.unplaced > 0 && (
              <p>{plural(summary.unplaced, 'bin')} with no home yet.</p>
            )}
            {drawer.state === 'invalid' && (
              <p>
                {plural(drawer.errors, 'error')} found. The app stays read-only until they're fixed.
              </p>
            )}
            {drawer.detail && <p className="detail">{drawer.detail}</p>}
            {lastChange && <p className="detail">Last change: {lastChange}</p>}
            {health && <p className="path">{health.drawer.path}</p>}
          </>
        )}
      </section>

      <footer>{health ? `Version ${health.version}` : ' '}</footer>
    </main>
  )
}
