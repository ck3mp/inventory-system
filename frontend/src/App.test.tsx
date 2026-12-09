import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { Health } from './api'

function health(drawer: Partial<Health['drawer']>): Health {
  return {
    status: 'ok',
    version: '9.9.9',
    drawer: {
      path: '/data/drawer.json',
      state: 'ok',
      detail: null,
      errors: 0,
      warnings: 0,
      summary: {
        bins: 36,
        placed: 35,
        unplaced: 1,
        volume_used: 201,
        volume_total: 384,
        free_cells: 2,
        grid: { cols: 12, rows: 8, levels: 4 },
      },
      read_at: '2026-12-09T12:00:00+00:00',
      ...drawer,
    },
  }
}

function serve(body: unknown, status = 200) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(body), { status })),
  )
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('placeholder page', () => {
  it('shows the drawer summary and the version', async () => {
    serve(health({}))
    render(<App />)
    expect(await screen.findByText('Drawer file loaded')).toBeTruthy()
    expect(screen.getByText('36')).toBeTruthy()
    expect(screen.getByText('12 × 8 × 4')).toBeTruthy()
    expect(screen.getByText('1 bin with no home yet.')).toBeTruthy()
    expect(screen.getByText('Version 9.9.9')).toBeTruthy()
  })

  it('explains a missing drawer file', async () => {
    serve(health({ state: 'missing', summary: null, detail: 'No drawer file at /data/drawer.json' }))
    render(<App />)
    expect(await screen.findByText('No drawer file yet')).toBeTruthy()
    expect(screen.getByText('No drawer file at /data/drawer.json')).toBeTruthy()
  })

  it('says when the drawer is read-only because of errors', async () => {
    serve(health({ state: 'invalid', errors: 2 }))
    render(<App />)
    expect(await screen.findByText('Drawer file has errors')).toBeTruthy()
    expect(screen.getByText("2 errors found. The app stays read-only until they're fixed.")).toBeTruthy()
  })

  it('says when the server cannot be reached', async () => {
    serve({}, 502)
    render(<App />)
    expect(await screen.findByText("Can't reach the server")).toBeTruthy()
    expect(screen.getByText('The server answered 502')).toBeTruthy()
  })
})
