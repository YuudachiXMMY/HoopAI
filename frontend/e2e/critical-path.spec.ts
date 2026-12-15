import { test, expect, type Page } from "@playwright/test"
import { fakeJwt, json } from "./fixtures"
import type { ClipInfo, JobResult } from "../src/types"

// Exercises the one path every other feature in this app sits behind:
// login -> upload a video -> watch it finish processing -> download the
// resulting clip. Before this test, none of frontend/src was ever run in a
// real browser by CI — only type-checked and bundled (see vite.config.ts's
// build step) — so a change that type-checks fine but breaks, say, the
// upload button's onClick wiring had nothing here to catch it.
//
// What this does NOT cover: the real pipeline. `data/models/basketball.pt`
// is gitignored and not present in CI (see CLAUDE.md's pitfall #8 on why that
// file isn't just committed), so there is no YOLO inference to run here even
// in principle. Every backend call is intercepted with page.route and
// answered with the exact response shapes backend/routers/video.py and
// backend/routers/auth.py actually return (see tests/test_video_clips.py and
// tests/test_auth_flow.py on the backend side for the contracts this mirrors)
// — this test is about the frontend's handling of that contract: does login
// store a session, does an upload show up as pending, does a poll tick move
// it to done, does a finished clip's Download button fetch and save bytes.

const API_ORIGIN = "https://hoopai.ithacateens.com"
const EMAIL = "player@example.com"
const JOB_ID = "11111111-1111-1111-1111-111111111111"
const CLIP: ClipInfo = { id: "clip-1", filename: "clip_01.mp4", display_name: "2026-12-15 09:00 #1", sequence: 1 }

async function mockBackend(page: Page) {
  // Flips once, shortly after the upload fires — long enough that the first
  // post-upload refresh() (Dashboard.submitUpload calls it synchronously,
  // before any poll tick) still observes "pending", so the test also proves
  // useJobs' POLL_INTERVAL_MS poll loop is what picks up the transition, not
  // just the immediate post-upload refresh.
  let jobDone = false
  const markDoneSoon = () => {
    setTimeout(() => {
      jobDone = true
    }, 1500)
  }

  // Annotated against the real JobResult type (not a bare object literal) so
  // a typo'd field name is a compile error here, rather than a silent mock
  // that no longer matches what the real component expects.
  const bareJob = (): JobResult => ({
    job_id: JOB_ID,
    status: jobDone ? "done" : "pending",
    basket_count: jobDone ? 3 : 0,
    clips: [],
    error: null,
    queue_position: null,
  })

  const detailedJob = (): JobResult => ({
    job_id: JOB_ID,
    status: jobDone ? "done" : "pending",
    basket_count: jobDone ? 3 : 0,
    clips: jobDone ? [CLIP] : [],
    error: null,
    queue_position: jobDone ? null : 1,
  })

  await page.route(`${API_ORIGIN}/auth/login`, (route) => json(route, 200, { token: fakeJwt(EMAIL), email: EMAIL }))

  await page.route(`${API_ORIGIN}/video/jobs`, (route) => json(route, 200, [bareJob()]))

  await page.route(`${API_ORIGIN}/video/games`, (route) => json(route, 200, []))

  await page.route(`${API_ORIGIN}/video/upload`, (route) => {
    markDoneSoon()
    json(route, 202, { job_id: JOB_ID, status: "pending" })
  })

  await page.route(`${API_ORIGIN}/video/results/${JOB_ID}`, (route) => json(route, 200, detailedJob()))

  await page.route(`${API_ORIGIN}/video/results/${JOB_ID}/clips/${CLIP.filename}`, (route) =>
    route.fulfill({ status: 200, contentType: "video/mp4", body: Buffer.from("not a real clip, just test bytes") }),
  )
}

test("login, upload a video, watch it finish, download the clip", async ({ page }) => {
  // Skip the first-run tour overlay — it isn't part of this path, and it sits
  // on top of the upload button.
  await page.addInitScript(() => localStorage.setItem("hoopai-onboarding-complete", "true"))
  await mockBackend(page)

  await page.goto("/")
  await page.getByRole("button", { name: "Log in", exact: true }).click()

  await page.getByLabel("Email address").fill(EMAIL)
  await page.getByLabel("Password").fill("a-very-strong-password")
  await page.getByRole("button", { name: "Log In" }).click()

  // Dashboard loaded: the sidebar only renders once `session.view === "dashboard"`.
  await expect(page.getByRole("button", { name: "Open account menu" })).toBeVisible()

  await page.getByRole("button", { name: "Upload footage" }).click()
  await page.locator('input[type="file"]').setInputFiles({
    name: "game.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.from("not a real video, just test bytes"),
  })

  await expect(page.getByText("Upload complete.")).toBeVisible()

  // The poll loop (useJobs, every 5s while a job is pending/processing) is
  // what should carry this from 0 to done — nothing here forces a refetch.
  //
  // By test id, not `.overview-table .job-clips` — that class is shared by
  // BOTH the Baskets and the Clips cell (see OverviewView.tsx). An earlier
  // version of this test asserted ".job-clips.first()" (ambiguous between
  // the two) toHaveText("3"): that passed, but only because `.first()`
  // actually selected Baskets, which bareJob() alone sets to 3 from the LIST
  // endpoint — it would have kept passing even if useJobDetails' own
  // DETAIL-fetch enrichment were completely broken. Baskets and Clips are
  // intentionally different numbers here (3 baskets, 1 exported clip
  // covering them) specifically so a test that conflates the two cells can't
  // accidentally pass for the wrong reason the way that one did.
  await expect(page.getByTestId("job-baskets-count").first()).toHaveText("3", { timeout: 10_000 })
  // This is the one that actually depends on useJobDetails: clips.length is
  // 0 on every response until the detail fetch's own payload reports it.
  await expect(page.getByTestId("job-clips-count").first()).toHaveText("1", { timeout: 10_000 })

  await page.getByRole("button", { name: "Highlights" }).click()
  await expect(page.getByText(CLIP.display_name)).toBeVisible()

  const download = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download" }).click(),
  ]).then(([download]) => download)

  expect(download.suggestedFilename()).toBe(CLIP.filename)
})
