/**
 * Vite configuration: React plugin, dev proxy forwarding /api to the FastAPI backend, and Vitest settings.
 */
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: process.env.API_TARGET || 'http://127.0.0.1:8000',
        ws: true,
      },
    },
    // File-change events from Windows bind mounts do not reach the container.
    watch: { usePolling: true },
  },
  test: {
    environment: 'jsdom',
    globals: true,
  },
})
