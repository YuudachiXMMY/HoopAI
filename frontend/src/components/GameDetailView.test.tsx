import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import type { GameSummary, JobResult } from "../types"
import { GameDetailView } from "./GameDetailView"

const { getJobResult } = vi.hoisted(() => ({ getJobResult: vi.fn() }))

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api")
  return { ...actual, getJobResult }
})

function job(overrides: Partial<JobResult> = {}): JobResult {
  return {
    job_id: "job-1",
    status: "done",
    basket_count: 0,
    clips: [],
    error: null,
    queue_position: null,
    ...overrides,
  }
}

function groupGame(jobs: JobResult[]): GameSummary {
  return {
    game_id: "group-1",
    is_group: true,
    jobs,
    basket_count: 0,
    status: "done",
    created_at: "2026-12-12T00:00:00Z",
  }
}

describe("GameDetailView", () => {
  // Regression test for a bug where a rejected per-job detail fetch was
  // silently dropped: no console.error, no visible error, and the affected
  // job rendered "No baskets found" as if it had genuinely finished with
  // zero events, masking the real fetch failure.
  it("reports a per-job detail fetch failure instead of swallowing it", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {})
    const job1 = job({ job_id: "job-1" })
    const job2 = job({ job_id: "job-2" })
    getJobResult.mockImplementation((jobId: string) =>
      jobId === "job-1" ? Promise.resolve(job1) : Promise.reject(new Error("network down")),
    )

    render(<GameDetailView game={groupGame([job1, job2])} onBack={vi.fn()} onSplit={vi.fn()} />)

    expect(await screen.findByText("network down")).toBeInTheDocument()
    expect(errorSpy).toHaveBeenCalledWith("Failed to load clip details:", expect.any(Error))
    errorSpy.mockRestore()
  })

  // Regression test for a bug where a successful split never cleared the
  // `splitting` lock (only the catch branch did), leaving every split button
  // permanently disabled after a successful partial split.
  it("re-enables split controls after a successful split", async () => {
    const job1 = job({ job_id: "job-1" })
    const job2 = job({ job_id: "job-2" })
    getJobResult.mockImplementation((jobId: string) =>
      Promise.resolve(jobId === "job-1" ? job1 : job2),
    )
    let resolveSplit!: () => void
    const onSplit = vi.fn(() => new Promise<void>((resolve) => (resolveSplit = resolve)))
    const user = userEvent.setup()

    render(<GameDetailView game={groupGame([job1, job2])} onBack={vi.fn()} onSplit={onSplit} />)
    const splitAllButton = await screen.findByRole("button", { name: "Split all videos apart" })

    await user.click(splitAllButton)
    expect(splitAllButton).toBeDisabled()

    resolveSplit()
    await waitFor(() => expect(splitAllButton).not.toBeDisabled())
  })
})
