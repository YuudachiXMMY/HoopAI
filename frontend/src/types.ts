export type JobStatus = "pending" | "processing" | "done" | "error"

// Mirrors backend.routers.video.JobResult exactly — see backend/routers/video.py.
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
