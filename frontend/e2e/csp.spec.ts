import { test, expect } from "@playwright/test"

// Production-only: see the comment on hoopai-csp in vite.config.ts for why
// this header must not exist in `npm run dev`.
test("the built page carries a restrictive Content-Security-Policy", async ({ page }) => {
  await page.goto("/")

  const content = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute("content")
  expect(content).toBeTruthy()

  // The directives this app actually needs and nothing wider. Each assertion
  // names the concrete thing it would catch regressing:
  expect(content).toContain("default-src 'self'")
  // No dangerouslySetInnerHTML and no inline <script> in the production
  // bundle — a regression here would mean something started inline-injecting
  // script, which is the exact class of bug CSP exists to contain.
  expect(content).toContain("script-src 'self'")
  // WelcomePage/OnboardingTour/PlansView use React's style={{...}}, which
  // renders as a real `style` attribute, so style-src must tolerate it.
  expect(content).toContain("'unsafe-inline'")
  // Google Fonts: index.css's @import plus the actual font files.
  expect(content).toContain("https://fonts.googleapis.com")
  expect(content).toContain("https://fonts.gstatic.com")
  // The only origin this app ever calls in production (src/api.ts).
  expect(content).toContain("https://hoopai.ithacateens.com")
  // WelcomePage.tsx's marketing photo.
  expect(content).toContain("https://images.unsplash.com")
  expect(content).toContain("object-src 'none'")
  expect(content).toContain("frame-ancestors 'none'")
})

// Chrome logs this every time, because frame-ancestors genuinely cannot be
// enforced from a <meta> tag — there is no app server here to set it as a
// response header instead. Expected and harmless; see the comment on
// cspPlugin in vite.config.ts. Anything else logged here is a real
// regression this test exists to catch.
const EXPECTED_META_WARNING =
  "The Content Security Policy directive 'frame-ancestors' is ignored when delivered via a <meta> element."

test("the built page loads with no Content-Security-Policy violations", async ({ page }) => {
  const violations: string[] = []
  page.on("console", (msg) => {
    if (msg.type() === "error" && /Content Security Policy/i.test(msg.text()) && msg.text() !== EXPECTED_META_WARNING) {
      violations.push(msg.text())
    }
  })

  await page.goto("/", { waitUntil: "networkidle" })
  // WelcomePage's hero image loads async; give it a beat to either succeed or
  // report a violation before asserting.
  await page.waitForTimeout(500)

  expect(violations).toEqual([])
})
