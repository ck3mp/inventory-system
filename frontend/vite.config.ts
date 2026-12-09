import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// During development the backend runs separately (`uv run inventory serve --reload`);
// Vite forwards /api to it so the browser only ever talks to one origin.
const backend = process.env.INVENTORY_BACKEND ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': { target: backend, changeOrigin: true } },
  },
  test: {
    environment: 'jsdom',
  },
})
