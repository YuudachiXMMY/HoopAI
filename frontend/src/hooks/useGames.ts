import { useCallback, useEffect, useRef, useState } from "react"
import { getApiError, listGames } from "../api"
import type { GameSummary } from "../types"

const POLL_INTERVAL_MS = 5000

// Mirrors useJobs' polling design exactly, including the mountedRef reset on
// every mount (not just its useRef(true) initializer) — see useJobs.ts for
// why: Strict Mode's mount/unmount/remount cycle in dev would otherwise leave
// the ref stuck at false forever after the first unmount.
export function useGames() {
  const [games, setGames] = useState<GameSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  const refresh = useCallback(async () => {
    try {
      const data = await listGames()
      if (!mountedRef.current) return
      setGames(data)
      setError("")
    } catch (err) {
      if (!mountedRef.current) return
      setError(getApiError(err, "Could not load your games."))
    } finally {
      if (mountedRef.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  useEffect(() => {
    const hasActiveGame = games.some((game) => game.status === "pending" || game.status === "processing")
    if (!hasActiveGame) return
    const timer = window.setInterval(refresh, POLL_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [games, refresh])

  return { games, loading, error, refresh }
}
