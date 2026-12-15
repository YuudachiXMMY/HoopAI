import { defineConfig } from "@playwright/test"

// Runs against the production build (`vite preview`), not the dev server:
// the critical-path test mocks every backend call via page.route, and the
// CSP test asserts a header that the build-only hoopai-csp plugin injects
// (see vite.config.ts) — dev intentionally does not carry it, since Vite's
// own Fast Refresh preamble is an inline <script> a strict script-src would
// block.
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: "list",
  use: {
    baseURL: "http://localhost:4173",
    trace: "retain-on-failure",
  },
  webServer: {
    command: "npm run preview -- --port 4173 --strictPort",
    url: "http://localhost:4173",
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
})
