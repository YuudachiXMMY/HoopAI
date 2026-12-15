import { test, expect, type Page, type Route } from "@playwright/test"

// Regression test for a busy-poll found by instrumenting
// critical-path.spec.ts's own mocks: hooks/useJobDetails.ts used to refetch
// GET /video/results/{job_id} on every render triggered by its own state
// update, not on the 5s cadence useJobs.ts documents (POLL_INTERVAL_MS).
// Measured before the fix: ~2,400 requests in 3 seconds for a single
// pending job. The backend side this would hammer is backend/jobs.py's
// single-worker queue, sized deliberately small for a shared VPS.

const API_ORIGIN = "https://hoopai.ithacateens.com"
const EMAIL = "player@example.com"
const JOB_ID = "22222222-2222-2222-2222-222222222222"

function fakeJwt(email: string): string {
  const base64url = (value: object) => Buffer.from(JSON.stringify(value)).toString("base64url")
  const now = Math.floor(Date.now() / 1000)
  return `${base64url({ alg: "HS256", typ: "JWT" })}.${base64url({ sub: "1", email, iat: now, exp: now + 3600 })}.sig`
}

test("polling a pending job's details stays near the documented 5s cadence, not a busy loop", async ({ page }) => {
  let resultsCalls = 0

  const json = (route: Route, status: number, body: unknown) =>
    route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) })

  await page.route(`${API_ORIGIN}/auth/login`, (route) => json(route, 200, { token: fakeJwt(EMAIL), email: EMAIL }))
  await page.route(`${API_ORIGIN}/video/games`, (route) => json(route, 200, []))
  await page.route(`${API_ORIGIN}/video/jobs`, (route) =>
    json(route, 200, [
      { job_id: JOB_ID, status: "pending", basket_count: 0, clips: [], error: null, queue_position: null },
    ]),
  )
  // Never resolves to "done" in this test — the point is to measure request
  // volume while a job stays pending, not to exercise the done transition
  // (critical-path.spec.ts already covers that).
  await page.route(`${API_ORIGIN}/video/results/${JOB_ID}`, (route) => {
    resultsCalls++
    json(route, 200, { job_id: JOB_ID, status: "pending", basket_count: 0, clips: [], error: null, queue_position: 1 })
  })

  await page.addInitScript(() => localStorage.setItem("hoopai-onboarding-complete", "true"))
  await page.goto("/")
  await page.getByRole("button", { name: "Log in", exact: true }).click()
  await page.getByLabel("Email address").fill(EMAIL)
  await page.getByLabel("Password").fill("a-very-strong-password")
  await page.getByRole("button", { name: "Log In" }).click()
  await expect(page.getByRole("button", { name: "Open account menu" })).toBeVisible()

  await page.waitForTimeout(3_000)

  // useJobs polls every 5s and useJobDetails rides that same cadence (see its
  // own comment on why `jobs`, not `detailsByJobId`, is the dependency) — so
  // within a 3s window this should be a small, roughly-constant number
  // (the initial mount fetch plus maybe one more), not one growing with how
  // fast promises happen to resolve.
  expect(resultsCalls).toBeLessThan(10)
})
