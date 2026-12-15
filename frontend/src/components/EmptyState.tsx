import { Icon } from "../icons"
import type { IconName } from "../icons"

export function EmptyState({
  icon,
  iconSize,
  title,
  description,
  className = "empty-state",
}: {
  icon: IconName
  iconSize?: number
  title: string
  description: string
  className?: string
}) {
  return (
    <div className={className}>
      <Icon name={icon} size={iconSize} />
      <strong>{title}</strong>
      <span>{description}</span>
    </div>
  )
}
