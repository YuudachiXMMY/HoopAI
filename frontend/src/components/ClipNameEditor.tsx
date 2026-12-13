import { useState } from "react"
import { getApiError, renameClip } from "../api"
import { Icon } from "../icons"
import type { ClipInfo } from "../types"

// Inline rename control shared by HighlightsView and GameDetailView: shows
// the clip's current display_name with a pencil trigger, swaps to a text
// input on click, and PATCHes /video/clips/{id} on save. The caller owns the
// post-rename state (there is no shared clip cache to invalidate here), so
// this only reports the server's updated ClipInfo back up via `onRenamed`.
export function ClipNameEditor({ clip, onRenamed }: { clip: ClipInfo; onRenamed: (clip: ClipInfo) => void }) {
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState(clip.display_name)
  const [error, setError] = useState("")
  const [saving, setSaving] = useState(false)

  const startEditing = () => {
    setValue(clip.display_name)
    setError("")
    setEditing(true)
  }

  const cancel = () => {
    setEditing(false)
    setError("")
  }

  const save = async () => {
    const trimmed = value.trim()
    if (!trimmed) {
      setError("Name cannot be empty.")
      return
    }
    if (trimmed === clip.display_name) {
      setEditing(false)
      return
    }

    setSaving(true)
    try {
      const updated = await renameClip(clip.id, trimmed)
      onRenamed(updated)
      setEditing(false)
      setError("")
    } catch (err) {
      setError(getApiError(err, "Could not rename this clip."))
    } finally {
      setSaving(false)
    }
  }

  if (!editing) {
    return (
      <span className="clip-name-editor">
        <span className="clip-name">{clip.display_name}</span>
        <button
          className="clip-rename-trigger"
          type="button"
          aria-label={`Rename ${clip.display_name}`}
          onClick={startEditing}
        >
          <Icon name="edit" size={13} />
        </button>
      </span>
    )
  }

  return (
    <span className="clip-name-editor editing">
      <input
        aria-label="Clip name"
        autoFocus
        value={value}
        disabled={saving}
        onChange={(event) => setValue(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter") save()
          if (event.key === "Escape") cancel()
        }}
      />
      <button type="button" onClick={save} disabled={saving} aria-label="Save name">
        <Icon name="check" size={13} />
      </button>
      <button type="button" onClick={cancel} disabled={saving} aria-label="Cancel rename">
        &times;
      </button>
      {error && <span className="inline-error">{error}</span>}
    </span>
  )
}
