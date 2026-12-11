import { useState } from "react"
import { JobStatusPill } from "../components/JobStatusPill"
import { Icon } from "../icons"
import type { JobResult } from "../types"

export function GameFootageView({
  jobs,
  loading,
  onUploadClick,
}: {
  jobs: JobResult[]
  loading: boolean
  onUploadClick: () => void
}) {
  const [query, setQuery] = useState("")
  const footage = jobs.filter((job) => job.job_id.toLowerCase().includes(query.toLowerCase()))
  const doneJobs = jobs.filter((job) => job.status === "done")
  const totalBaskets = doneJobs.reduce((sum, job) => sum + job.basket_count, 0)

  return (
    <div className="workspace-page">
      <header className="workspace-header">
        <div>
          <p className="eyebrow">GAME FOOTAGE / {jobs.length} FILES</p>
          <h1>Your footage, all in one place.</h1>
          <p>Every video you've uploaded, its processing status, and how many baskets it found.</p>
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
            <small>TOTAL FOOTAGE</small>
            <strong>{jobs.length}</strong>
          </p>
        </div>
        <div>
          <span className="summary-icon orange">
            <Icon name="activity" />
          </span>
          <p>
            <small>GAMES PROCESSED</small>
            <strong>{doneJobs.length}</strong>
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
        <div className="table-card footage-table">
          <div className="table-head">
            <span>Footage</span>
            <span>Baskets</span>
            <span>Status</span>
            <span>Queue position</span>
            <span />
          </div>
          {loading && <div className="table-row">Loading&hellip;</div>}
          {footage.map((job, index) => (
            <div className="table-row" key={job.job_id}>
              <div className="file-cell">
                <div className={`thumb thumb-${(index % 3) + 1}`}>
                  <Icon name="play" size={15} />
                </div>
                <div>
                  <strong>{job.job_id}</strong>
                  <small>Job ID</small>
                </div>
              </div>
              <strong className="job-events" data-label="Baskets">
                {job.status === "done" ? job.basket_count : "—"}
              </strong>
              <JobStatusPill job={job} />
              <span className="job-time" data-label="Queue position">
                {job.queue_position ?? "—"}
              </span>
              {job.error ? <span className="row-action" title={job.error}>!</span> : <button className="row-action">&bull;&bull;&bull;</button>}
            </div>
          ))}
          {!loading && !footage.length && (
            <div className="footage-empty">
              <Icon name="search" />
              <strong>No footage found</strong>
              <span>Try another job ID, or upload your first game.</span>
            </div>
          )}
        </div>
      </section>
    </div>
  )
}
