import { test, expect } from "@playwright/test"

// Production-only: see the comment on hoopai-csp in vite.config.ts for why
// this header must not exist in `npm run dev`.
test("the built page carries a restrictive Content-Security-Policy", async ({ page }) => {
  await page.goto("/")

  const content = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute("content")
  expect(content).toBeTruthy()

  // Exact per-directive equality, not substring `toContain` — a `toContain`
  // check on e.g. "script-src 'self'" would keep passing even if the real
  // directive were widened to "script-src 'self' 'unsafe-inline'" (exactly
  // the class of regression each comment below says it exists to catch),
  // since that wider string still contains the narrower one as a substring.
  const directives = Object.fromEntries(
    content!.split(";").map((directive) => {
      const [name, ...values] = directive.trim().split(/\s+/)
      return [name, values.join(" ")]
    }),
  )

  expect(directives["default-src"]).toBe("'self'")
  // No dangerouslySetInnerHTML and no inline <script> in the production
  // bundle — a regression here would mean something started inline-injecting
  // script, which is the exact class of bug CSP exists to contain.
  expect(directives["script-src"]).toBe("'self'")
  // WelcomePage/OnboardingTour/PlansView use React's style={{...}}, which
  // renders as a real `style` attribute, so style-src must tolerate it, and
  // Google Fonts needs both the stylesheet origin and the font-file origin.
  expect(directives["style-src"]).toBe("'self' 'unsafe-inline' https://fonts.googleapis.com")
  expect(directives["font-src"]).toBe("'self' https://fonts.gstatic.com")
  // WelcomePage.tsx's marketing photo.
  expect(directives["img-src"]).toBe("'self' https://images.unsplash.com")
  // The only origin this app ever calls in production (src/api.ts).
  expect(directives["connect-src"]).toBe("'self' https://hoopai.ithacateens.com")
  expect(directives["object-src"]).toBe("'none'")
  expect(directives["base-uri"]).toBe("'self'")
  expect(directives).toHaveProperty("upgrade-insecure-requests")
  expect(directives["frame-ancestors"]).toBe("'none'")
})

// Chrome logs this every time, because frame-ancestors genuinely cannot be
// enforced from a <meta> tag — there is no app server here to set it as a
// response header instead. Expected and harmless; see the comment on
// cspPlugin in vite.config.ts. Anything else logged here is a real
// regression this test exists to catch.
//
// A regex, not an exact string: pinning the exact Chromium wording would
// make this test fail on an unrelated Chromium copy change, reporting a
// "new CSP violation" that is neither new nor a violation.
const EXPECTED_META_WARNING = /frame-ancestors.*ignored.*<meta>/i

test("the built page loads with no Content-Security-Policy violations", async ({ page }) => {
  const violations: string[] = []
  page.on("console", (msg) => {
    if (msg.type() === "error" && /Content Security Policy/i.test(msg.text()) && !EXPECTED_META_WARNING.test(msg.text())) {
      violations.push(msg.text())
    }
  })

  await page.goto("/", { waitUntil: "networkidle" })
  // WelcomePage's hero image loads async; give it a beat to either succeed or
  // report a violation before asserting.
  await page.waitForTimeout(500)

  expect(violations).toEqual([])
})
