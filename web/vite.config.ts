import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development the page runs on 5173 and hands /api calls to the Python server on 8000
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: { chunkSizeWarningLimit: 900 },
})
