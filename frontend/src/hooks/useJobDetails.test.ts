import { act, renderHook } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import * as api from "../api"
import type { JobResult } from "../types"
import { RETRY_DELAY_MS, useJobDetails } from "./useJobDetails"

vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>()
  return { ...actual, getJobResult: vi.fn() }
})

const getJobResult = vi.mocked(api.getJobResult)

function pendingJob(id: string): JobResult {
  return { job_id: id, status: "pending", basket_count: 0, clips: [], error: null, queue_position: 1 }
}

function doneJob(id: string): JobResult {
  return { job_id: id, status: "done", basket_count: 3, clips: [], error: null, queue_position: null }
}

// Flushes pending microtasks (Promise.allSettled().then(...)) without
// relying on fake timers — for tests that never schedule a setTimeout.
const flushAsync = () => act(() => new Promise((resolve) => setTimeout(resolve, 0)))

beforeEach(() => {
  getJobResult.mockReset()
})

afterEach(() => {
  vi.useRealTimers()
})

describe("useJobDetails", () => {
  it("fetches details once for a job that needs them, and enriches it once resolved", async () => {
    getJobResult.mockResolvedValue(doneJob("job-1"))
    const jobs = [pendingJob("job-1")]

    const { result } = renderHook(({ jobs }) => useJobDetails(jobs), { initialProps: { jobs } })
    await flushAsync()

    expect(getJobResult).toHaveBeenCalledTimes(1)
    expect(getJobResult).toHaveBeenCalledWith("job-1")
    expect(result.current.jobs[0]!.status).toBe("done")
    expect(result.current.jobs[0]!.clips).toEqual([])
    expect(result.current.error).toBe("")
  })

  // Regression test for the busy-loop this hook used to cause: it previously
  // put the merged detail record in its own effect's dependency array, so
  // completing a fetch — which updates that record — immediately re-ran the
  // effect again with no gap, even though `jobs` itself never changed. The
  // fix keeps the merged record in a ref (never a dependency); this test
  // locks that in by re-rendering with the SAME `jobs` reference, the way
  // React does on every render this hook's own state update causes, and
  // asserting that alone never queues another fetch.
  it("does not refetch a job again just because its own detail update caused a re-render", async () => {
    getJobResult.mockResolvedValue(doneJob("job-1"))
    const jobs = [pendingJob("job-1")]

    const { rerender } = renderHook(({ jobs }) => useJobDetails(jobs), { initialProps: { jobs } })
    await flushAsync()
    expect(getJobResult).toHaveBeenCalledTimes(1)

    rerender({ jobs })
    rerender({ jobs })
    await flushAsync()

    expect(getJobResult).toHaveBeenCalledTimes(1)
  })

  // Regression test for the stuck-job bug this PR fixes: useJobs (see
  // hooks/useJobs.ts) stops polling once the LIST endpoint reports no
  // pending/processing job, which says nothing about whether this job's
  // DETAIL fetch actually succeeded. A failed detail fetch must retry on
  // its own, independent of `jobs` ever changing again.
  it("retries a failed detail fetch on its own schedule, without `jobs` changing", async () => {
    vi.useFakeTimers()
    getJobResult.mockRejectedValueOnce(new Error("network blip")).mockResolvedValueOnce(doneJob("job-1"))

    const jobs = [pendingJob("job-1")]
    const { result } = renderHook(({ jobs }) => useJobDetails(jobs), { initialProps: { jobs } })

    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(getJobResult).toHaveBeenCalledTimes(1)
    expect(result.current.error).toContain("job-1".slice(0, 8))
    expect(result.current.jobs[0]!.status).toBe("pending")

    // `jobs` is never touched here — the retry has to come from the hook
    // itself, not from a new poll tick upstream.
    await act(() => vi.advanceTimersByTimeAsync(RETRY_DELAY_MS))

    expect(getJobResult).toHaveBeenCalledTimes(2)
    expect(result.current.error).toBe("")
    expect(result.current.jobs[0]!.status).toBe("done")
  })

  it("stops retrying once the job's detail fetch succeeds", async () => {
    vi.useFakeTimers()
    getJobResult.mockResolvedValue(doneJob("job-1"))
    const jobs = [pendingJob("job-1")]

    renderHook(({ jobs }) => useJobDetails(jobs), { initialProps: { jobs } })
    await act(() => vi.advanceTimersByTimeAsync(0))
    expect(getJobResult).toHaveBeenCalledTimes(1)

    // No rejection occurred, so no retry timer should have been scheduled —
    // advancing well past RETRY_DELAY_MS must not trigger another fetch.
    await act(() => vi.advanceTimersByTimeAsync(RETRY_DELAY_MS * 3))
    expect(getJobResult).toHaveBeenCalledTimes(1)
  })
})
