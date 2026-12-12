import { Icon } from "../icons"

export function FootageThumbCell({
  index,
  label,
  sublabel = "Job ID",
}: {
  index: number
  label: string
  sublabel?: string
}) {
  return (
    <div className="file-cell">
      <div className={`thumb thumb-${(index % 3) + 1}`}>
        <Icon name="play" size={15} />
      </div>
      <div>
        <strong>{label}</strong>
        <small>{sublabel}</small>
      </div>
    </div>
  )
}
