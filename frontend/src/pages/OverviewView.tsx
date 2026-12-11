import { useRef } from "react"
import { displayNameFromEmail } from "../api"
import { JobStatusPill } from "../components/JobStatusPill"
import { Icon } from "../icons"
import type { JobResult } from "../types"

type UploadStatus = "idle" | "uploading" | "success" | "error"

export function OverviewView({
  email,
  jobs,
  loading,
  uploadWorkflowOpen,
  uploadStatus,
  uploadMessage,
  selectedFileName,
  onOpenUploadWorkflow,
  onUpload,
  onViewAllFootage,
  onOpenHighlights,
}: {
  email: string
  jobs: JobResult[]
  loading: boolean
  uploadWorkflowOpen: boolean
  uploadStatus: UploadStatus
  uploadMessage: string
  selectedFileName: string | null
  onOpenUploadWorkflow: () => void
  onUpload: (file?: File) => void
  onViewAllFootage: () => void
  onOpenHighlights: () => void
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const firstName = displayNameFromEmail(email).split(" ")[0]

  const gamesProcessed = jobs.length
  const highlightsReady = jobs.filter((job) => job.status === "done").reduce((sum, job) => sum + job.basket_count, 0)
  const inQueue = jobs.filter((job) => job.status === "pending" || job.status === "processing").length

  return (
    <>
      <header className="overview-header">
        <div>
          <p className="eyebrow">OVERVIEW</p>
          <h1>Good morning, {firstName}</h1>
          <p>Upload a game or continue with your latest highlights.</p>
        </div>
      </header>

      <section
        className={`overview-upload-card ${uploadWorkflowOpen || selectedFileName ? "workflow-open" : ""}`}
        data-tour="upload"
        id="upload-workflow"
      >
        <div className="overview-upload-copy">
          <p className="eyebrow accent">START HERE</p>
          <h2>Create highlights from a full game.</h2>
          <p>Start with your game video. We'll watch the whole thing and cut a clip around every basket.</p>
          {!uploadWorkflowOpen && !selectedFileName && (
            <button className="upload-workflow-trigger" type="button" onClick={onOpenUploadWorkflow}>
              <Icon name="upload" size={16} />
              Upload footage
              <Icon name="arrow" size={15} />
            </button>
          )}
        </div>
        {(uploadWorkflowOpen || selectedFileName) && (
          <div className="upload-workflow-step">
            <div className="upload-step-heading">
              <span>STEP 1</span>
              <strong>Choose your game video</strong>
            </div>
            <button
              className={`dropzone ${selectedFileName ? "has-file" : ""} upload-${uploadStatus}`}
              onClick={() => inputRef.current?.click()}
              disabled={uploadStatus === "uploading"}
            >
              <input
                ref={inputRef}
                type="file"
                accept="video/*"
                onChange={(event) => onUpload(event.target.files?.[0])}
              />
              <span className="upload-icon">
                <Icon
                  name={uploadStatus === "success" ? "check" : uploadStatus === "uploading" ? "activity" : "upload"}
                  size={22}
                />
              </span>
              <span className="drop-copy">
                <strong>{selectedFileName || "Select a video from your device"}</strong>
                <small>
                  {uploadStatus === "uploading"
                    ? "Uploading to HoopAI..."
                    : uploadMessage || "MP4, MOV, M4V, AVI, MKV or WEBM · up to 512 MB"}
                </small>
              </span>
              <span className="browse">
                {uploadStatus === "uploading" ? "Uploading" : selectedFileName ? "Change" : "Choose file"}
              </span>
            </button>
            <p className="upload-next-hint">
              {uploadStatus === "success" ? (
                <button className="text-button" type="button" onClick={onViewAllFootage}>
                  View it in Game footage <Icon name="arrow" size={13} />
                </button>
              ) : (
                "We queue one video at a time — yours will start processing as soon as it's next up."
              )}
            </p>
          </div>
        )}
      </section>

      <section className="overview-stats" data-tour="stats">
        {[
          { icon: "film" as const, label: "Games processed", value: String(gamesProcessed) },
          { icon: "clips" as const, label: "Highlights ready", value: String(highlightsReady) },
          { icon: "activity" as const, label: "In queue", value: String(inQueue) },
        ].map((stat) => (
          <article key={stat.label}>
            <span>
              <Icon name={stat.icon} size={19} />
            </span>
            <div>
              <small>{stat.label}</small>
              <strong>{stat.value}</strong>
            </div>
          </article>
        ))}
      </section>

      <section className="recent-section overview-recent" data-tour="activity">
        <div className="section-title-row">
          <div>
            <p className="eyebrow">RECENT GAMES</p>
            <h2>Pick up where you left off</h2>
          </div>
          <button className="text-button" onClick={onViewAllFootage}>
            View all footage <Icon name="arrow" size={16} />
          </button>
        </div>
        <div className="table-card overview-table">
          <div className="table-head">
            <span>Job</span>
            <span>Baskets</span>
            <span>Clips</span>
            <span>Status</span>
            <span />
          </div>
          {loading && <div className="table-row">Loading&hellip;</div>}
          {!loading && jobs.length === 0 && (
            <div className="empty-state">
              <Icon name="film" />
              <strong>No games yet</strong>
              <span>Upload a game above to find its baskets.</span>
            </div>
          )}
          {jobs.slice(0, 5).map((job, index) => (
            <div className="table-row" key={job.job_id}>
              <div className="file-cell">
                <div className={`thumb thumb-${(index % 3) + 1}`}>
                  <Icon name="play" size={15} />
                </div>
                <div>
                  <strong>{job.job_id.slice(0, 8)}</strong>
                  <small>Job ID</small>
                </div>
              </div>
              <strong className="job-clips" data-label="Baskets">
                {job.status === "done" ? job.basket_count : "—"}
              </strong>
              <strong className="job-clips" data-label="Clips">
                {job.status === "done" ? job.clips.length : "—"}
              </strong>
              <JobStatusPill job={job} />
              <button className="overview-open" type="button" onClick={onOpenHighlights}>
                Open
              </button>
            </div>
          ))}
        </div>
      </section>
    </>
  )
}
