import { useCallback, useEffect, useState } from "react"
import { getApiError, listJobs } from "../api"
import type { JobResult } from "../types"

const POLL_INTERVAL_MS = 5000

// Polls while anything is still pending/processing so an upload's status
// moves to "done" on screen without the user having to refresh manually.
export function useJobs() {
  const [jobs, setJobs] = useState<JobResult[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")

  const refresh = useCallback(async () => {
    try {
      const data = await listJobs()
      setJobs(data)
      setError("")
    } catch (err) {
      setError(getApiError(err, "Could not load your videos."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  useEffect(() => {
    const hasActiveJob = jobs.some((job) => job.status === "pending" || job.status === "processing")
    if (!hasActiveJob) return
    const timer = window.setInterval(refresh, POLL_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [jobs, refresh])

  return { jobs, loading, error, refresh }
}
