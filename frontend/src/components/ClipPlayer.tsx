import { useEffect, useState } from "react"
import { fetchClipObjectUrl, getApiError } from "../api"

// A plain <video src={...}> can't carry an Authorization header, so playback
// fetches the clip as a blob first (see api.ts fetchClipObjectUrl) and hands
// the player an object URL instead of the real endpoint.
export function ClipPlayer({ jobId, clipName, onClose }: { jobId: string; clipName: string; onClose: () => void }) {
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    let objectUrl: string | null = null
    let cancelled = false

    fetchClipObjectUrl(jobId, clipName)
      .then((result) => {
        if (cancelled) {
          URL.revokeObjectURL(result)
          return
        }
        objectUrl = result
        setUrl(result)
      })
      .catch((err) => setError(getApiError(err, "Could not load this clip.")))

    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [jobId, clipName])

  return (
    <div className="clip-player-overlay" role="dialog" aria-modal="true" aria-label={clipName} onClick={onClose}>
      <div className="clip-player" onClick={(event) => event.stopPropagation()}>
        <button className="clip-player-close" type="button" onClick={onClose} aria-label="Close">
          &times;
        </button>
        {error ? <p className="inline-error">{error}</p> : url ? <video src={url} controls autoPlay /> : null}
      </div>
    </div>
  )
}
