export type JobStatus = "pending" | "processing" | "done" | "error"

// Mirrors backend.routers.video.ClipInfo exactly. `filename` is the stable
// key the download/play endpoints are keyed on; `display_name` is what the
// UI shows and what PATCH /video/clips/{id} renames.
export type ClipInfo = {
  id: string
  filename: string
  display_name: string
  sequence: number
}

// Mirrors backend.routers.video.JobResult exactly — see backend/routers/video.py.
// The two endpoints that return this shape populate it differently: list_jobs
// (GET /video/jobs) and list_games (GET /video/games) always send clips=[] and
// omit queue_position, while get_results (GET /video/results/{id}) computes
// both for real. See hooks/useJobDetails.ts, which exists specifically to
// paper over that gap.
export type JobResult = {
  job_id: string
  status: JobStatus
  basket_count: number
  clips: ClipInfo[]
  error: string | null
  queue_position: number | null
}

// Mirrors backend.routers.video.GameSummary exactly: one row per standalone
// upload or merged group of uploads, as shown in Game Footage.
export type GameSummary = {
  game_id: string
  is_group: boolean
  jobs: JobResult[]
  basket_count: number
  status: JobStatus
  created_at: string
}

export type AuthUser = {
  email: string
}
