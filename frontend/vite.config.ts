import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // In development the page calls /api/v1/... and Vite forwards it to the FastAPI server,
    // so the browser sees one origin (no CORS needed). Override with VITE_API_PROXY.
    proxy: { '/api': process.env.VITE_API_PROXY ?? 'http://127.0.0.1:8000' },
  },
})
