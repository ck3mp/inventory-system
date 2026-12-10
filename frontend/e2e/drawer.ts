// The drawer the end-to-end tests run against: a copy of the made-up sample drawer in a
// git-ignored folder, served by the real backend (see playwright.config.ts). Each test
// starts from the sample again; the app notices the replaced file on its next request,
// as it would a restored backup.

import { execFileSync } from 'node:child_process'
import { copyFileSync, readdirSync, readFileSync, statSync } from 'node:fs'
import path from 'node:path'
import type { Document as DrawerDocument } from '../src/api-types.ts'

export const PORT = 8765
export const FRONTEND = path.resolve(import.meta.dirname, '..')
export const REPO = path.resolve(FRONTEND, '..')
export const FIXTURE = path.join(REPO, 'tests', 'fixtures', 'sample-drawer.json')
export const DATA_DIR = path.join(FRONTEND, 'e2e', '.data')
export const DRAWER = path.join(DATA_DIR, 'drawer.json')
export const BACKUPS = path.join(DATA_DIR, 'backups')

/** Puts the sample drawer back. */
export function reset(): void {
  copyFileSync(FIXTURE, DRAWER)
}

/** The drawer file's text, as the app saved it. */
export function rawDrawer(): string {
  return readFileSync(DRAWER, 'utf8')
}

export function readDrawer(): DrawerDocument {
  return JSON.parse(rawDrawer()) as DrawerDocument
}

export function sample(): string {
  return readFileSync(FIXTURE, 'utf8')
}

/** `inventory validate` on the drawer file: throws, with its report, if it finds errors. */
export function validate(): string {
  return execFileSync('uv', ['run', '--project', REPO, 'inventory', 'validate', DRAWER], { encoding: 'utf8' })
}

/** The newest backup the app has taken. */
export function newestBackup(): string {
  const files = readdirSync(BACKUPS).map((name) => path.join(BACKUPS, name))
  return files.reduce((a, b) => (statSync(b).mtimeMs > statSync(a).mtimeMs ? b : a))
}
