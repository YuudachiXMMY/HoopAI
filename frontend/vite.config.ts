import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"
import path from "node:path"

// import.meta.dirname (not __dirname) so this config stays valid under the
// native (non-CJS-bridged) config loader a future Vite major defaults to.

// Dev-only proxy target for the `/hoopai-api` prefix used by src/api.ts in
// development. Defaults to a local `uvicorn backend.main:app` (port 8000);
// override with HOOPAI_BACKEND_URL to point at the deployed API instead.
const devBackendUrl = process.env.HOOPAI_BACKEND_URL || "http://localhost:8000"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/hoopai-api": {
        target: devBackendUrl,
        changeOrigin: true,
        rewrite: (requestPath) => requestPath.replace(/^\/hoopai-api/, ""),
      },
    },
  },
})
