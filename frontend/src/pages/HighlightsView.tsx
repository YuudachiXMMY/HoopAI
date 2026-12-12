import { useState } from "react"
import { downloadClip, getApiError } from "../api"
import { ClipPlayer } from "../components/ClipPlayer"
import { ComingSoonBadge } from "../components/ComingSoon"
import { EmptyState } from "../components/EmptyState"
import { Icon } from "../icons"
import type { JobResult } from "../types"

const tones = ["orange", "blue", "green", "gold", "navy", "red"]

type Clip = { jobId: string; clipName: string; basketCount: number }

export function HighlightsView({ jobs, loading }: { jobs: JobResult[]; loading: boolean }) {
  const [error, setError] = useState("")
  const [playing, setPlaying] = useState<Clip | null>(null)
  const [newestFirst, setNewestFirst] = useState(true)

  let clips: Clip[] = jobs
    .filter((job) => job.status === "done")
    .flatMap((job) => job.clips.map((clipName) => ({ jobId: job.job_id, clipName, basketCount: job.basket_count })))
  if (!newestFirst) clips = [...clips].reverse()

  return (
    <div className="workspace-page">
      <header className="workspace-header">
        <div>
          <p className="eyebrow">HIGHLIGHT LIBRARY / {clips.length} CLIPS</p>
          <h1>Every bucket, ready to share.</h1>
          <p>Every clip HoopAI cut from your uploaded games, across every job.</p>
        </div>
        <button className="primary-button" disabled title="Reel export is not available yet">
          <Icon name="clips" size={15} /> Create reel <ComingSoonBadge />
        </button>
      </header>

      <div className="workspace-toolbar">
        <div className="filter-tabs">
          <button className="active">
            All clips
            <span>{clips.length}</span>
          </button>
        </div>
        <button className="secondary-button" type="button" onClick={() => setNewestFirst((current) => !current)}>
          <Icon name="film" size={14} /> {newestFirst ? "Newest first" : "Oldest first"}{" "}
          <Icon name="chevron" size={13} />
        </button>
      </div>

      {error && <p className="inline-error">{error}</p>}

      {loading && <p>Loading&hellip;</p>}

      {!loading && clips.length === 0 && (
        <EmptyState
          icon="clips"
          title="No highlights yet"
          description="Upload a game from Overview and check back once it finishes processing."
        />
      )}

      <section className="highlight-grid">
        {clips.map((clip, index) => (
          <article className="highlight-card" key={`${clip.jobId}-${clip.clipName}`}>
            <div className={`highlight-preview highlight-${tones[index % tones.length]}`}>
              <span className="court-line" />
              <button aria-label={`Play ${clip.clipName}`} onClick={() => setPlaying(clip)}>
                <Icon name="play" size={18} />
              </button>
              <span className="clip-number">CLIP {String(index + 1).padStart(2, "0")}</span>
            </div>
            <div className="highlight-copy">
              <div>
                <h3>{clip.clipName}</h3>
                <p>Job {clip.jobId.slice(0, 8)}</p>
              </div>
            </div>
            <div className="clip-meta">
              <span>BASKETS IN GAME</span>
              <strong>{clip.basketCount}</strong>
              <button
                onClick={() =>
                  downloadClip(clip.jobId, clip.clipName).catch((err) =>
                    setError(getApiError(err, "Could not download this clip.")),
                  )
                }
              >
                <Icon name="download" size={13} /> Download
              </button>
            </div>
          </article>
        ))}
      </section>

      {playing && <ClipPlayer jobId={playing.jobId} clipName={playing.clipName} onClose={() => setPlaying(null)} />}
    </div>
  )
}
