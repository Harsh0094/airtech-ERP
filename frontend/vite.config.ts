import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // API_PROXY_TARGET has no VITE_ prefix, so it stays out of the browser bundle.
  const env = loadEnv(mode, process.cwd(), '')
  const proxy = {
    // The UI calls /api/... on its own origin and Vite forwards it to the backend,
    // so LAN users only need to reach port 5173 and the browser never sees CORS.
    '/api': { target: env.API_PROXY_TARGET || 'http://127.0.0.1:8000', changeOrigin: true },
  }
  return {
    plugins: [react(), tailwindcss()],
    // host: true listens on every interface, so colleagues can open http://<your-ip>:5173.
    server: { port: 5173, strictPort: true, host: true, proxy },
    preview: { port: 4173, host: true, proxy },
  }
})
