import { useEffect, useReducer, useRef, useState } from "react"
import { getApiError, getJobResult } from "../api"
import type { JobResult } from "../types"

// A detail fetch can fail on its own (timeout, transient 5xx) without the
// LIST endpoint's status ever changing, so a failed fetch cannot rely solely
// on `jobs` getting a new reference (useJobs' poll loop) to get retried — see
// the effect's own comment below on `retryTick` for why.
export const RETRY_DELAY_MS = 5000

// GET /video/jobs returns a thin JobResult: backend.routers.video.list_jobs
// always sets clips=[] and never computes queue_position (see video.py) —
// only GET /video/results/{job_id} (get_results) actually globs the clips
// directory and computes queue position. This fetches that real, fully
// populated JobResult for whichever jobs need it and merges it in, so
// callers always see accurate clips/queue_position instead of the list
// endpoint's placeholders.
export function useJobDetails(jobs: JobResult[]) {
  // Single source of truth: a ref, not useState — there is exactly one place
  // this data lives, so nothing can write one copy and forget the other.
  // `forceRender` is the only way a write here becomes visible to callers.
  const detailsRef = useRef<Record<string, JobResult>>({})
  const [, forceRender] = useReducer((tick: number) => tick + 1, 0)
  const [error, setError] = useState("")
  const [retryTick, setRetryTick] = useState(0)

  useEffect(() => {
    const needsDetail = jobs.filter((job) => job.status === "done" || job.status === "pending")
    // A cached detail is only trustworthy once its own status is terminal
    // (done/error). One fetched while the job was still "pending" (clips
    // still empty, queue_position still set) must be refetched once the job
    // moves on — otherwise clips/queue_position freeze at that snapshot
    // forever, even after the job actually finishes.
    const missing = needsDetail.filter((job) => {
      const cached = detailsRef.current[job.job_id]
      return !cached || (cached.status !== "done" && cached.status !== "error")
    })
    if (!missing.length) return

    let cancelled = false
    let retryTimer: number | undefined

    Promise.allSettled(
      missing.map((job) => getJobResult(job.job_id).then((detail) => [job.job_id, detail] as const)),
    ).then((results) => {
      if (cancelled) return

      const fulfilled = results.filter(
        (result): result is PromiseFulfilledResult<readonly [string, JobResult]> => result.status === "fulfilled",
      )
      if (fulfilled.length) {
        detailsRef.current = { ...detailsRef.current, ...Object.fromEntries(fulfilled.map((r) => r.value)) }
        forceRender()
      }

      const rejections = missing
        .map((job, index) => ({ job, result: results[index]! }))
        .filter((entry): entry is { job: JobResult; result: PromiseRejectedResult } => entry.result.status === "rejected")

      if (rejections.length) {
        rejections.forEach(({ job, result }) => console.error(`Failed to load details for job ${job.job_id}:`, result.reason))
        // Always prefix which job(s) this is about, rather than passing the
        // job-specific wording only as getApiError's fallback: getApiError
        // returns a plain Error's own `.message` in preference to that
        // fallback, which would otherwise silently drop the job id for the
        // common case of a non-axios rejection.
        const label =
          rejections.length === 1
            ? `job ${rejections[0]!.job.job_id.slice(0, 8)}`
            : `${rejections.length} jobs`
        const detail = getApiError(rejections[0]!.result.reason, "an unknown error")
        setError(`Could not load details for ${label}: ${detail}`)
        // A failed detail fetch has to retry on its own schedule: useJobs
        // (see hooks/useJobs.ts) stops polling once the LIST endpoint
        // reports no pending/processing job, which says nothing about
        // whether THIS job's DETAIL fetch actually succeeded. Without this
        // timer, a job whose detail call fails while it's the only active
        // job would get stuck showing stale clips/queue_position forever —
        // `jobs` never gets a new array reference again to re-trigger this
        // effect, since the list endpoint already considers the job settled.
        retryTimer = window.setTimeout(() => setRetryTick((tick) => tick + 1), RETRY_DELAY_MS)
      } else {
        setError("")
      }
    })
    return () => {
      cancelled = true
      if (retryTimer !== undefined) window.clearTimeout(retryTimer)
    }
    // `jobs` (not a derived id string) is a dependency on purpose: useJobs
    // hands back a new array reference on every poll tick even when the set
    // of ids is unchanged, which is what makes this effect re-run and notice
    // a job's status needs rechecking, instead of permanently stalling after
    // the first pass.
    //
    // `retryTick` is the other dependency, and it changes on a schedule
    // entirely independent of `jobs` — see the `setTimeout` above. It exists
    // because `jobs` alone is not sufficient: a rejected detail fetch needs
    // to retry even when the list endpoint's poll loop has already stopped
    // (no job pending/processing there), which is exactly the case where
    // `jobs` would otherwise never change again.
    //
    // `detailsRef` is deliberately not (and cannot be) a dependency, even
    // though the body reads it — it is a ref, and reading the latest ref
    // value inside an effect without depending on it is the entire point of
    // using one here: depending on the *data* this effect itself produces is
    // what caused the busy-loop fixed in e2e/job-polling.spec.ts (thousands
    // of requests in a few seconds for one pending job, not the 5s cadence
    // useJobs documents).
  }, [jobs, retryTick])

  const enrichedJobs = jobs.map((job) => detailsRef.current[job.job_id] ?? job)
  return { jobs: enrichedJobs, error }
}
