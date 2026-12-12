export type JobStatus = "pending" | "processing" | "done" | "error"

// Mirrors backend.routers.video.JobResult exactly — see backend/routers/video.py.
// The two endpoints that return this shape populate it differently: list_jobs
// (GET /video/jobs) always sends clips=[] and omits queue_position, while
// get_results (GET /video/results/{id}) computes both for real. See
// hooks/useJobDetails.ts, which exists specifically to paper over that gap.
export type JobResult = {
  job_id: string
  status: JobStatus
  basket_count: number
  clips: string[]
  error: string | null
  queue_position: number | null
}

export type AuthUser = {
  email: string
}
