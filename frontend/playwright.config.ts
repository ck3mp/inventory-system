import { defineConfig, devices } from '@playwright/test'
import { BACKUPS, DATA_DIR, DRAWER, FIXTURE, FRONTEND, PORT, REPO } from './e2e/drawer.ts'

// End-to-end tests for the definition of done (docs/SPEC.md): the real backend serving the
// built app (`npm run e2e` builds it first) on a copy of the made-up sample drawer, in
// desktop Chromium and in WebKit as an iPhone, with one test as an iPad as well. There is
// one server and one drawer file, so the tests run one at a time.

export default defineConfig({
  testDir: 'e2e',
  testMatch: '*.e2e.ts',
  outputDir: 'e2e/.results',
  workers: 1,
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['list']] : 'list',
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } },
    { name: 'iphone', use: { ...devices['iPhone 15'] } },
    // The desktop layout under a finger: only the test of sizes on a touch screen.
    { name: 'ipad', use: { ...devices['iPad Pro 11'] }, testMatch: 'touch.e2e.ts' },
  ],
  webServer: {
    command: `rm -rf "${DATA_DIR}" && mkdir -p "${DATA_DIR}" && cp "${FIXTURE}" "${DRAWER}" && exec uv run --project "${REPO}" inventory serve`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    env: {
      DRAWER_FILE: DRAWER,
      DATA_DIR,
      BACKUP_DIR: BACKUPS,
      LOG_DIR: `${DATA_DIR}/logs`,
      STATIC_DIR: `${FRONTEND}/dist`,
      HOST: '127.0.0.1',
      PORT: String(PORT),
      ALLOWED_HOSTS: '',
    },
    stdout: 'ignore',
    stderr: 'pipe',
  },
})
