import { useEffect, useState } from "react"
import { downloadClip, getApiError, getJobResult } from "../api"
import type { GameSummary, JobResult } from "../types"
import { ClipNameEditor } from "./ClipNameEditor"
import { ClipPlayer } from "./ClipPlayer"
import { EmptyState } from "./EmptyState"
import { Icon } from "../icons"

// GET /video/games sends each member job "bare" (clips=[], see
// backend.routers.video._bare_job_result) to avoid re-globbing every job's
// clips_dir on every games poll. This view is where that detail is actually
// wanted, so it fetches the full result — including clips — per job itself,
// the same trade Dashboard.tsx makes via useJobDetails for the jobs list.
export function GameDetailView({
  game,
  onBack,
  onSplit,
}: {
  game: GameSummary
  onBack: () => void
  onSplit: (jobIds?: string[]) => Promise<void>
}) {
  const [detailsByJobId, setDetailsByJobId] = useState<Record<string, JobResult>>({})
  const [error, setError] = useState("")
  const [playing, setPlaying] = useState<{ jobId: string; filename: string } | null>(null)
  const [renamedNames, setRenamedNames] = useState<Record<string, string>>({})
  const [splitting, setSplitting] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    Promise.allSettled(
      game.jobs
        .filter((job) => job.status === "done")
        .map((job) => getJobResult(job.job_id).then((detail) => [job.job_id, detail] as const)),
    ).then((results) => {
      if (cancelled) return
      const fulfilled = results.filter(
        (result): result is PromiseFulfilledResult<readonly [string, JobResult]> => result.status === "fulfilled",
      )
      setDetailsByJobId(Object.fromEntries(fulfilled.map((entry) => entry.value)))

      const rejected = results.filter(
        (result): result is PromiseRejectedResult => result.status === "rejected",
      )
      if (rejected.length) {
        rejected.forEach((result) => console.error("Failed to load clip details:", result.reason))
        setError(getApiError(rejected[0].reason, "Could not load some clips."))
      }
    })
    return () => {
      cancelled = true
    }
  }, [game])

  const handleSplit = async (jobId?: string) => {
    setSplitting(jobId ?? "all")
    setError("")
    try {
      await onSplit(jobId ? [jobId] : undefined)
    } catch (err) {
      setError(getApiError(err, "Could not split this game."))
    } finally {
      setSplitting(null)
    }
  }

  return (
    <div className="workspace-page">
      <header className="workspace-header">
        <div>
          <button className="secondary-button back-button" type="button" onClick={onBack}>
            &larr; Back to Game footage
          </button>
          <h1>{game.is_group ? `Merged game · ${game.jobs.length} videos` : "Game detail"}</h1>
          <p>
            {game.basket_count} basket{game.basket_count === 1 ? "" : "s"} found across {game.jobs.length} video
            {game.jobs.length === 1 ? "" : "s"}.
          </p>
        </div>
        {game.is_group && (
          <button
            className="secondary-button"
            type="button"
            onClick={() => handleSplit()}
            disabled={splitting !== null}
          >
            Split all videos apart
          </button>
        )}
      </header>

      {error && <p className="inline-error">{error}</p>}

      {game.jobs.map((job) => {
        const detail = detailsByJobId[job.job_id]
        const clips = detail?.clips ?? []

        return (
          <section className="table-card footage-table" key={job.job_id}>
            <div className="footage-tools">
              <div>
                <p className="eyebrow">VIDEO {job.job_id.slice(0, 8)}</p>
                <h2>{job.status === "done" ? `${job.basket_count} baskets` : job.status}</h2>
              </div>
              {game.is_group && (
                <button
                  className="secondary-button"
                  type="button"
                  onClick={() => handleSplit(job.job_id)}
                  disabled={splitting !== null}
                >
                  Split out
                </button>
              )}
            </div>

            {job.status === "done" && clips.length === 0 && (
              <EmptyState
                icon="clips"
                title="No baskets found"
                description="HoopAI found no scoring events in this video."
              />
            )}

            {clips.map((clip) => {
              const displayClip = { ...clip, display_name: renamedNames[clip.id] ?? clip.display_name }
              return (
                <div className="table-row clip-list-row" key={clip.id}>
                  <ClipNameEditor
                    clip={displayClip}
                    onRenamed={(updated) =>
                      setRenamedNames((current) => ({ ...current, [updated.id]: updated.display_name }))
                    }
                  />
                  <span className="clip-list-actions">
                    <button
                      type="button"
                      onClick={() => setPlaying({ jobId: job.job_id, filename: clip.filename })}
                    >
                      <Icon name="play" size={13} /> Play
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        downloadClip(job.job_id, clip.filename).catch((err) =>
                          setError(getApiError(err, "Could not download this clip.")),
                        )
                      }
                    >
                      <Icon name="download" size={13} /> Download
                    </button>
                  </span>
                </div>
              )
            })}
          </section>
        )
      })}

      {playing && <ClipPlayer jobId={playing.jobId} clipName={playing.filename} onClose={() => setPlaying(null)} />}
    </div>
  )
}
