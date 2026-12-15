import { displayNameFromEmail } from "../api"
import { Icon } from "../icons"

export type AccountSection = "settings" | "profile" | "security"

export function initialsFromName(name: string): string {
  return name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase()
}

export function ProfileAvatar({ email }: { email: string }) {
  return <div className="avatar">{initialsFromName(displayNameFromEmail(email))}</div>
}

export function AccountMenu({
  id,
  email,
  onHelp,
  onLogout,
  onOpenSection,
  onSwitchPlans,
}: {
  id: string
  email: string
  onHelp: () => void
  onLogout: () => void
  onOpenSection: (section: AccountSection) => void
  onSwitchPlans: () => void
}) {
  return (
    <div className="account-menu" id={id} role="menu">
      <div className="account-menu-user">
        <ProfileAvatar email={email} />
        <div>
          <strong>{displayNameFromEmail(email)}</strong>
          <span>{email}</span>
        </div>
      </div>
      <div className="account-menu-group">
        <button type="button" role="menuitem" onClick={() => onOpenSection("settings")}>
          <Icon name="settings" size={16} />
          <span>Settings</span>
        </button>
        <button type="button" role="menuitem" onClick={() => onOpenSection("profile")}>
          <Icon name="user" size={16} />
          <span>Profile</span>
        </button>
        <button type="button" role="menuitem" onClick={() => onOpenSection("security")}>
          <Icon name="lock" size={16} />
          <span>Security</span>
        </button>
      </div>
      <div className="account-menu-group">
        <button type="button" role="menuitem" onClick={onSwitchPlans}>
          <Icon name="basketball" size={16} />
          <span>Switch plans</span>
        </button>
        <button type="button" role="menuitem" onClick={onHelp}>
          <Icon name="help" size={16} />
          <span>Help</span>
        </button>
      </div>
      <button className="account-menu-logout" type="button" role="menuitem" onClick={onLogout}>
        <Icon name="arrow" size={16} />
        <span>Log out</span>
      </button>
    </div>
  )
}
