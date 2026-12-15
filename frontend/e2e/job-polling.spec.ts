import { test, expect } from "@playwright/test"
import { fakeJwt, json } from "./fixtures"
import type { ClipInfo, JobResult } from "../src/types"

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

test("polling a pending job's details stays near the documented 5s cadence, not a busy loop", async ({ page }) => {
  let resultsCalls = 0

  await page.route(`${API_ORIGIN}/auth/login`, (route) => json(route, 200, { token: fakeJwt(EMAIL), email: EMAIL }))
  await page.route(`${API_ORIGIN}/video/games`, (route) => json(route, 200, []))
  await page.route(`${API_ORIGIN}/video/jobs`, (route) =>
    json(route, 200, [
      { job_id: JOB_ID, status: "pending", basket_count: 0, clips: [], error: null, queue_position: null } satisfies JobResult,
    ]),
  )
  // Never resolves to "done" in this test — the point is to measure request
  // volume while a job stays pending, not to exercise the done transition
  // (critical-path.spec.ts already covers that).
  await page.route(`${API_ORIGIN}/video/results/${JOB_ID}`, (route) => {
    resultsCalls++
    json(route, 200, {
      job_id: JOB_ID,
      status: "pending",
      basket_count: 0,
      clips: [],
      error: null,
      queue_position: 1,
    } satisfies JobResult)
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

// Regression test for a second bug this PR fixes: a failed detail fetch
// used to be able to get permanently stuck. useJobs (hooks/useJobs.ts) only
// keeps polling GET /video/jobs while that LIST endpoint itself reports a
// pending/processing job — it says nothing about whether this job's DETAIL
// fetch (GET /video/results/{id}) succeeded. If the LIST endpoint already
// calls the job "done" (so useJobs' poll loop stops immediately) and the
// first DETAIL fetch fails, nothing used to ever retry it: `jobs` never got
// a new array reference again, and the old effect depended on nothing else
// that would change. This test asserts recovery happens with NO further
// user action (no upload, no refresh) — only useJobDetails' own retry timer.
const DETAIL_RETRY_JOB_ID = "33333333-3333-3333-3333-333333333333"
const DETAIL_RETRY_CLIP: ClipInfo = { id: "clip-9", filename: "clip_09.mp4", display_name: "Recovered clip", sequence: 1 }

test("recovers a job's details after a transient fetch failure, even though the list endpoint already calls it done", async ({
  page,
}) => {
  let resultsAttempts = 0

  await page.route(`${API_ORIGIN}/auth/login`, (route) => json(route, 200, { token: fakeJwt(EMAIL), email: EMAIL }))
  await page.route(`${API_ORIGIN}/video/games`, (route) => json(route, 200, []))
  await page.route(`${API_ORIGIN}/video/jobs`, (route) =>
    json(route, 200, [
      {
        job_id: DETAIL_RETRY_JOB_ID,
        status: "done",
        basket_count: 3,
        clips: [],
        error: null,
        queue_position: null,
      } satisfies JobResult,
    ]),
  )
  await page.route(`${API_ORIGIN}/video/results/${DETAIL_RETRY_JOB_ID}`, (route) => {
    resultsAttempts++
    if (resultsAttempts === 1) {
      // A transient failure on the FIRST attempt only — exactly the shape of
      // bug this test guards against: a one-off timeout/5xx, not a
      // permanently broken endpoint.
      route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "temporarily unavailable" }) })
      return
    }
    json(route, 200, {
      job_id: DETAIL_RETRY_JOB_ID,
      status: "done",
      basket_count: 3,
      clips: [DETAIL_RETRY_CLIP],
      error: null,
      queue_position: null,
    } satisfies JobResult)
  })

  await page.addInitScript(() => localStorage.setItem("hoopai-onboarding-complete", "true"))
  await page.goto("/")
  await page.getByRole("button", { name: "Log in", exact: true }).click()
  await page.getByLabel("Email address").fill(EMAIL)
  await page.getByLabel("Password").fill("a-very-strong-password")
  await page.getByRole("button", { name: "Log In" }).click()
  await expect(page.getByRole("button", { name: "Open account menu" })).toBeVisible()

  // No upload, no manual refresh, no further navigation — recovery has to
  // come from useJobDetails' own retry schedule alone. The timeout here must
  // clear useJobDetails.ts's RETRY_DELAY_MS (5s) with real margin.
  await expect(page.getByTestId("job-clips-count").first()).toHaveText("1", { timeout: 15_000 })
  expect(resultsAttempts).toBeGreaterThanOrEqual(2)
})
