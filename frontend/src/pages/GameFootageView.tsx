import { useState } from "react"
import { getApiError, mergeGames, splitGame } from "../api"
import { EmptyState } from "../components/EmptyState"
import { FootageThumbCell } from "../components/FootageThumbCell"
import { GameDetailView } from "../components/GameDetailView"
import { JobStatusPill } from "../components/JobStatusPill"
import { Icon } from "../icons"
import type { GameSummary } from "../types"

export function GameFootageView({
  games,
  loading,
  onUploadClick,
  refresh,
}: {
  games: GameSummary[]
  loading: boolean
  onUploadClick: () => void
  refresh: () => void
}) {
  const [query, setQuery] = useState("")
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [openGameId, setOpenGameId] = useState<string | null>(null)
  const [error, setError] = useState("")
  const [merging, setMerging] = useState(false)

  const footage = games.filter((game) =>
    game.jobs.some((job) => job.job_id.toLowerCase().includes(query.toLowerCase())),
  )
  const doneGames = games.filter((game) => game.status === "done")
  const totalBaskets = doneGames.reduce((sum, game) => sum + game.basket_count, 0)
  const totalClips = games.reduce((sum, game) => sum + game.jobs.length, 0)

  const openGame = games.find((game) => game.game_id === openGameId) ?? null
  if (openGame) {
    return (
      <GameDetailView
        game={openGame}
        onBack={() => setOpenGameId(null)}
        onSplit={async (jobIds) => {
          await splitGame(openGame.game_id, jobIds)
          refresh()
          // The group may have fully dissolved — drop back to the list rather
          // than keep showing a detail view for an id that no longer groups
          // anything.
          if (!jobIds || jobIds.length >= openGame.jobs.length) setOpenGameId(null)
        }}
      />
    )
  }

  const toggleSelected = (gameId: string) => {
    setSelected((current) => {
      const next = new Set(current)
      if (next.has(gameId)) next.delete(gameId)
      else next.add(gameId)
      return next
    })
  }

  const mergeSelected = async () => {
    setMerging(true)
    setError("")
    try {
      const jobIds = games
        .filter((game) => selected.has(game.game_id))
        .flatMap((game) => game.jobs.map((job) => job.job_id))
      await mergeGames(jobIds)
      setSelected(new Set())
      refresh()
    } catch (err) {
      setError(getApiError(err, "Could not merge those games."))
    } finally {
      setMerging(false)
    }
  }

  return (
    <div className="workspace-page">
      <header className="workspace-header">
        <div>
          <p className="eyebrow">GAME FOOTAGE / {games.length} GAMES</p>
          <h1>Your footage, all in one place.</h1>
          <p>Every video you've uploaded, grouped by game, with its processing status and baskets found.</p>
        </div>
        <button className="primary-button" onClick={onUploadClick}>
          <Icon name="upload" size={15} /> Upload footage
        </button>
      </header>

      <section className="footage-summary">
        <div>
          <span className="summary-icon">
            <Icon name="film" />
          </span>
          <p>
            <small>TOTAL VIDEOS</small>
            <strong>{totalClips}</strong>
          </p>
        </div>
        <div>
          <span className="summary-icon orange">
            <Icon name="activity" />
          </span>
          <p>
            <small>GAMES PROCESSED</small>
            <strong>{doneGames.length}</strong>
          </p>
        </div>
        <div>
          <span className="summary-icon green">
            <Icon name="clips" />
          </span>
          <p>
            <small>BASKETS FOUND</small>
            <strong>{totalBaskets}</strong>
          </p>
        </div>
      </section>

      <section className="footage-library">
        <div className="footage-tools">
          <div>
            <p className="eyebrow">SOURCE LIBRARY</p>
            <h2>All game footage</h2>
          </div>
          <label className="footage-search">
            <Icon name="search" size={16} />
            <input
              aria-label="Search by job ID"
              placeholder="Search by job ID"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
        </div>

        {error && <p className="inline-error">{error}</p>}

        {selected.size >= 2 && (
          <div className="footage-merge-bar">
            <span>{selected.size} games selected</span>
            <button className="secondary-button" type="button" onClick={mergeSelected} disabled={merging}>
              {merging ? "Merging…" : "Merge selected"}
            </button>
          </div>
        )}

        <div className="table-card footage-table">
          <div className="table-head">
            <span />
            <span>Footage</span>
            <span>Baskets</span>
            <span>Status</span>
            <span>Queue position</span>
          </div>
          {loading && <div className="table-row">Loading&hellip;</div>}
          {footage.map((game, index) => {
            const label = game.is_group
              ? `${game.jobs.length} videos merged`
              : game.jobs[0]!.job_id
            const sublabel = game.is_group ? `Game ${game.game_id.slice(0, 8)}` : "Job ID"
            const soloQueuePosition = !game.is_group ? game.jobs[0]!.queue_position : null

            return (
              <div
                className="table-row footage-row"
                key={game.game_id}
                onClick={() => setOpenGameId(game.game_id)}
                role="button"
                tabIndex={0}
              >
                <span onClick={(event) => event.stopPropagation()}>
                  <input
                    type="checkbox"
                    aria-label={`Select ${label}`}
                    checked={selected.has(game.game_id)}
                    onChange={() => toggleSelected(game.game_id)}
                  />
                </span>
                <FootageThumbCell index={index} label={label} sublabel={sublabel} />
                <strong className="job-events" data-label="Baskets">
                  {game.status === "done" ? game.basket_count : "—"}
                </strong>
                <JobStatusPill
                  job={{
                    job_id: game.game_id,
                    status: game.status,
                    basket_count: game.basket_count,
                    clips: [],
                    error: null,
                    queue_position: soloQueuePosition,
                  }}
                />
                <span className="job-time" data-label="Queue position">
                  {soloQueuePosition ?? "—"}
                </span>
              </div>
            )
          })}
          {!loading && !footage.length && (
            <EmptyState
              className="footage-empty"
              icon="search"
              title="No footage found"
              description="Try another job ID, or upload your first game."
            />
          )}
        </div>
      </section>
    </div>
  )
}
