import { useEffect, useRef, useState } from "react"
import { getApiError, getJobResult } from "../api"
import type { JobResult } from "../types"

// GET /video/jobs returns a thin JobResult: backend.routers.video.list_jobs
// always sets clips=[] and never computes queue_position (see video.py) —
// only GET /video/results/{job_id} (get_results) actually globs the clips
// directory and computes queue position. This fetches that real, fully
// populated JobResult for whichever jobs need it and merges it in, so
// callers always see accurate clips/queue_position instead of the list
// endpoint's placeholders.
export function useJobDetails(jobs: JobResult[]) {
  const [detailsByJobId, setDetailsByJobId] = useState<Record<string, JobResult>>({})
  // Mirrors detailsByJobId for the effect below to read without the effect
  // depending on it — see the effect's own comment for why that dependency
  // used to exist, and the busy-loop it caused.
  const detailsRef = useRef(detailsByJobId)
  const [error, setError] = useState("")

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
    Promise.allSettled(
      missing.map((job) => getJobResult(job.job_id).then((detail) => [job.job_id, detail] as const)),
    ).then((results) => {
      if (cancelled) return

      const fulfilled = results.filter(
        (result): result is PromiseFulfilledResult<readonly [string, JobResult]> => result.status === "fulfilled",
      )
      if (fulfilled.length) {
        const merged = { ...detailsRef.current, ...Object.fromEntries(fulfilled.map((r) => r.value)) }
        detailsRef.current = merged
        setDetailsByJobId(merged)
      }

      const rejected = results.filter(
        (result): result is PromiseRejectedResult => result.status === "rejected",
      )
      if (rejected.length) {
        rejected.forEach((result) => console.error("Failed to load job details:", result.reason))
        setError(getApiError(rejected[0].reason, "Could not load some job details."))
      } else {
        setError("")
      }
    })
    return () => {
      cancelled = true
    }
    // `jobs` (not a derived id string) is the dependency on purpose: useJobs
    // hands back a new array reference on every poll tick even when the set
    // of ids is unchanged, which is what makes this effect re-run and notice
    // a job's status (or a previously-rejected fetch) needs rechecking,
    // instead of permanently stalling after the first pass.
    //
    // detailsByJobId/detailsRef is deliberately NOT a dependency, even though
    // the body reads it: a cached detail for a pending job is never
    // "terminal", so depending on it meant this effect also re-ran the instant
    // its own previous fetch landed — a busy loop with no gap at all, found by
    // actually measuring request volume against a mocked backend in
    // e2e/job-polling.spec.ts (thousands of requests in a few seconds for one
    // pending job, not the 5s cadence useJobs documents). detailsRef exists
    // so this effect can still read the latest cached value — updated inline
    // above, right alongside the state it mirrors — without that read
    // forcing a rerun.
  }, [jobs])

  const enrichedJobs = jobs.map((job) => detailsByJobId[job.job_id] ?? job)
  return { jobs: enrichedJobs, error }
}
