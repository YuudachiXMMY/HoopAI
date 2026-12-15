import { defineConfig, type Plugin } from "vite"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"
import path from "node:path"

// import.meta.dirname (not __dirname) so this config stays valid under the
// native (non-CJS-bridged) config loader a future Vite major defaults to.

// Dev-only proxy target for the `/hoopai-api` prefix used by src/api.ts in
// development. Defaults to a local `uvicorn backend.main:app` (port 8000);
// override with HOOPAI_BACKEND_URL to point at the deployed API instead.
const devBackendUrl = process.env.HOOPAI_BACKEND_URL || "http://localhost:8000"

// Content-Security-Policy, injected into index.html for the production build
// only (`apply: "build"`). It cannot also run in dev: @vitejs/plugin-react
// injects its Fast Refresh preamble as an inline `<script type="module">` via
// its own transformIndexHtml hook, and a strict script-src with no
// 'unsafe-inline'/nonce blocks exactly that script, breaking HMR. The
// production bundle injects no inline script, so the policy only needs to
// exist there — which is also the only build `vite preview` (and so the
// Playwright suite in e2e/) ever serves.
//
// style-src carries 'unsafe-inline' because WelcomePage.tsx, OnboardingTour.tsx
// and PlansView.tsx use React's style={{...}}, which renders as a real `style`
// attribute — there is no inline <script> anywhere in src/ (no
// dangerouslySetInnerHTML), so script-src does not need the same allowance.
//
// img-src admits images.unsplash.com for WelcomePage.tsx's marketing photo —
// confirmed by actually loading the built page and checking the console for
// CSP violations, which is also how this directive was caught missing in the
// first place; a static read of the policy string would not have found it.
//
// connect-src is pinned to this app's one production API origin
// (src/api.ts). A deployment overriding it via VITE_API_BASE_URL (see
// frontend/.env.example) is not covered — update this list by hand if that
// ever becomes more than a rare override.
//
// frame-ancestors is listed anyway, even though a <meta> delivery (the only
// option here — there is no app server to set a response header) cannot
// enforce it; Chrome logs exactly that as a console warning, harmlessly.
// Clickjacking defence for this app has to live at the edge (reverse proxy
// headers) instead.
function cspPlugin(): Plugin {
  const policy = [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' https://images.unsplash.com",
    "connect-src 'self' https://hoopai.ithacateens.com",
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'none'",
  ].join("; ")

  return {
    name: "hoopai-csp",
    apply: "build",
    transformIndexHtml() {
      return [
        {
          tag: "meta",
          attrs: { "http-equiv": "Content-Security-Policy", content: policy },
          injectTo: "head-prepend",
        },
      ]
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), cspPlugin()],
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
