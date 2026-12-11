import { useEffect, useState } from "react"
import { getJobResult } from "../api"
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
  const [error, setError] = useState("")

  const needsDetail = jobs.filter((job) => job.status === "done" || job.status === "pending")
  const idsKey = needsDetail.map((job) => job.job_id).join(",")

  useEffect(() => {
    const missing = needsDetail.filter((job) => !(job.job_id in detailsByJobId))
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
        setDetailsByJobId((current) => ({ ...current, ...Object.fromEntries(fulfilled.map((r) => r.value)) }))
      }
      setError(results.some((result) => result.status === "rejected") ? "Could not load some job details." : "")
    })
    return () => {
      cancelled = true
    }
    // idsKey stands in for `needsDetail` (a fresh array every render); detailsByJobId
    // re-triggers this to pick up what the previous run just merged in, and it's a
    // safe no-op once `missing` is empty.
  }, [idsKey, detailsByJobId])

  const enrichedJobs = jobs.map((job) => detailsByJobId[job.job_id] ?? job)
  return { jobs: enrichedJobs, error }
}
