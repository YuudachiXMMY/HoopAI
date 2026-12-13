import { renderHook, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import type { GameSummary } from "../types"
import { useGames } from "./useGames"

const { listGames } = vi.hoisted(() => ({ listGames: vi.fn() }))

vi.mock("../api", async () => {
  const actual = await vi.importActual<typeof import("../api")>("../api")
  return { ...actual, listGames }
})

function game(overrides: Partial<GameSummary> = {}): GameSummary {
  return {
    game_id: "job-1",
    is_group: false,
    jobs: [],
    basket_count: 0,
    status: "done",
    created_at: "2026-12-12T00:00:00Z",
    ...overrides,
  }
}

describe("useGames", () => {
  beforeEach(() => {
    listGames.mockReset()
  })

  it("loads games on mount and clears the loading flag", async () => {
    listGames.mockResolvedValueOnce([game()])

    const { result } = renderHook(() => useGames())
    expect(result.current.loading).toBe(true)

    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.games).toEqual([game()])
    expect(result.current.error).toBe("")
  })

  it("surfaces an error message when the fetch fails", async () => {
    listGames.mockRejectedValueOnce(new Error("network down"))

    const { result } = renderHook(() => useGames())

    await waitFor(() => expect(result.current.error).toBe("network down"))
    expect(result.current.loading).toBe(false)
  })

  it("polls while a game is pending or processing, and stops once none are", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    listGames.mockResolvedValueOnce([game({ status: "processing" })])

    const { result } = renderHook(() => useGames())
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(listGames).toHaveBeenCalledTimes(1)

    listGames.mockResolvedValueOnce([game({ status: "done" })])
    await vi.advanceTimersByTimeAsync(5000)
    expect(listGames).toHaveBeenCalledTimes(2)
    await waitFor(() => expect(result.current.games[0]!.status).toBe("done"))

    await vi.advanceTimersByTimeAsync(10000)
    expect(listGames).toHaveBeenCalledTimes(2)

    vi.useRealTimers()
  })

  it("does not update state from an in-flight refresh after unmount", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {})
    let resolveFetch!: (games: GameSummary[]) => void
    listGames.mockReturnValueOnce(new Promise((resolve) => (resolveFetch = resolve)))

    const { unmount } = renderHook(() => useGames())
    unmount()
    resolveFetch([game()])
    await Promise.resolve()
    await Promise.resolve()

    const unmountedWarning = errorSpy.mock.calls.some((call) =>
      String(call[0]).includes("unmounted component"),
    )
    expect(unmountedWarning).toBe(false)
    errorSpy.mockRestore()
  })
})
