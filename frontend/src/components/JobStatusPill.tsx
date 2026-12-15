import type { JobResult } from "../types"

export function JobStatusPill({ job }: { job: JobResult }) {
  const label =
    job.status === "pending" && job.queue_position
      ? `Pending · #${job.queue_position} in queue`
      : job.status[0]!.toUpperCase() + job.status.slice(1)

  return (
    <span className={`job-status ${job.status}`}>
      <i />
      {label}
    </span>
  )
}
