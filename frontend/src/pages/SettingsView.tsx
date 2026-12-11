import { displayNameFromEmail } from "../api"
import type { AccountSection } from "../components/AccountMenu"
import { ProfileAvatar } from "../components/AccountMenu"
import { ComingSoonBadge } from "../components/ComingSoon"
import { Icon } from "../icons"
import type { IconName } from "../icons"

const leagues = [
  { name: "Metro City Basketball", location: "Chicago, IL", level: "Competitive", teams: 12, season: "Fall 2025" },
  { name: "Northside Rec League", location: "Chicago, IL", level: "Recreational", teams: 18, season: "Open enrollment" },
  { name: "Windy City Pro-Am", location: "Evanston, IL", level: "Advanced", teams: 8, season: "Summer 2025" },
  { name: "Lakeshore Hoops", location: "Oak Park, IL", level: "All levels", teams: 16, season: "Winter 2025" },
]

export function SettingsView({
  mode,
  email,
  onAddAccount,
  onLogout,
}: {
  mode: AccountSection
  email: string
  onAddAccount: () => void
  onLogout: () => void
}) {
  const name = displayNameFromEmail(email)

  const pageCopyByMode: Record<
    AccountSection,
    { eyebrow: string; title: string; description: string; icon: IconName; badge: string }
  > = {
    settings: {
      eyebrow: "PREFERENCES",
      title: "Settings",
      description: "Notifications and highlight defaults — most of this is still being built.",
      icon: "settings",
      badge: "Personal preferences",
    },
    profile: {
      eyebrow: "PUBLIC PROFILE",
      title: "How others see you",
      description: "HoopAI only stores your email today, so your profile is read-only for now.",
      icon: "user",
      badge: "Public preview",
    },
    security: {
      eyebrow: "ACCOUNT SECURITY",
      title: "Security & accounts",
      description: "Your login is protected by the password you signed up with.",
      icon: "lock",
      badge: "Account protected",
    },
  }
  const pageCopy = pageCopyByMode[mode]

  return (
    <div className="settings-page">
      <header className="settings-header">
        <div>
          <p className="eyebrow">{pageCopy.eyebrow}</p>
          <h1>{pageCopy.title}</h1>
          <p>{pageCopy.description}</p>
        </div>
        <span className="settings-badge">
          <Icon name={pageCopy.icon} size={15} /> {pageCopy.badge}
        </span>
      </header>

      <div className={`settings-grid settings-grid-${mode}`}>
        {mode === "profile" && (
          <>
            <section className="settings-card profile-settings" id="profile-settings" data-coming-soon>
              <div className="card-heading">
                <span className="heading-icon">
                  <Icon name="user" />
                </span>
                <div>
                  <h2>Profile details</h2>
                  <p>Name, bio, and photo. &nbsp;<ComingSoonBadge /></p>
                </div>
              </div>
              <div className="photo-editor">
                <div className="profile-photo">
                  <span>{name.split(" ").map((part) => part[0]).join("").slice(0, 2)}</span>
                </div>
                <div>
                  <strong>Profile photo</strong>
                  <p>Uploading a photo isn't available yet.</p>
                  <button className="secondary-button" disabled>
                    <Icon name="camera" size={15} /> Change photo
                  </button>
                </div>
              </div>
              <div className="form-grid">
                <label className="public-name-field">
                  <span>Full name</span>
                  <input value={name} disabled title="Derived from your email — editing isn't available yet" />
                </label>
                <label className="bio-field">
                  <span>Bio</span>
                  <textarea rows={5} disabled placeholder="Not available yet" />
                </label>
              </div>
              <div className="card-actions">
                <span>Profile editing is coming soon.</span>
                <button className="primary-button" disabled>
                  Save profile
                </button>
              </div>
            </section>

            <aside className="settings-card public-preview-card">
              <p className="eyebrow accent">PROFILE PREVIEW</p>
              <div className="public-profile-cover">
                <div className="profile-photo">
                  <span>{name.split(" ").map((part) => part[0]).join("").slice(0, 2)}</span>
                </div>
              </div>
              <h2>{name}</h2>
              <span className="public-profile-role">HOOPAI MEMBER</span>
              <div className="public-profile-meta">
                <span>
                  <Icon name="user" size={14} /> {email}
                </span>
              </div>
            </aside>
          </>
        )}

        {mode === "settings" && (
          <>
            <section className="settings-card preferences-card" data-coming-soon>
              <div className="card-heading">
                <span className="heading-icon">
                  <Icon name="settings" />
                </span>
                <div>
                  <h2>Preferences</h2>
                  <p>Notifications and highlight defaults. &nbsp;<ComingSoonBadge /></p>
                </div>
              </div>
              <div className="preference-list">
                {[
                  { title: "Analysis complete", description: "Email me when a game is ready to review." },
                  { title: "Product tips", description: "Send occasional workflow tips and feature news." },
                  { title: "Automatic downloads", description: "Download finished highlight reels automatically." },
                  { title: "Private by default", description: "Keep new highlights private until I share them." },
                ].map((preference) => (
                  <div className="preference-row" key={preference.title}>
                    <div>
                      <strong>{preference.title}</strong>
                      <p>{preference.description}</p>
                    </div>
                    <button className="toggle" type="button" role="switch" aria-checked={false} disabled>
                      <span />
                    </button>
                  </div>
                ))}
              </div>
            </section>

            <aside className="settings-card account-preferences-card">
              <div className="card-heading">
                <span className="heading-icon dark">
                  <Icon name="model" />
                </span>
                <div>
                  <h2>Workspace</h2>
                  <p>Your account and analysis defaults.</p>
                </div>
              </div>
              <label className="settings-email">
                <span>Account email</span>
                <input type="email" value={email} disabled title="Changing your email isn't available yet" />
              </label>
              <button className="secondary-button save-email-button" disabled>
                Update email <ComingSoonBadge />
              </button>
              <div className="model-setting">
                <span className="model-setting-icon">
                  <Icon name="model" size={17} />
                </span>
                <p>
                  <small>DETECTION MODEL</small>
                  <strong>custom YOLOv8 (ball / hoop)</strong>
                </p>
              </div>
            </aside>
          </>
        )}

        {mode === "security" && (
          <>
            <section className="settings-card security-settings" id="security-settings" data-coming-soon>
              <div className="card-heading">
                <span className="heading-icon dark">
                  <Icon name="lock" />
                </span>
                <div>
                  <h2>Security</h2>
                  <p>Protect your account and sessions.</p>
                </div>
              </div>

              <div className="security-stack">
                <button className="security-trigger" type="button" disabled>
                  <span className="security-option-icon">
                    <Icon name="lock" size={17} />
                  </span>
                  <span className="security-option-copy">
                    <strong>Change password</strong>
                    <small>Not available yet</small>
                  </span>
                  <ComingSoonBadge />
                </button>

                <button className="security-trigger" type="button" disabled>
                  <span className="security-option-icon two-factor">
                    <Icon name="check" size={17} />
                  </span>
                  <span className="security-option-copy">
                    <strong>Two-factor authentication</strong>
                    <small>Not available yet</small>
                  </span>
                  <ComingSoonBadge />
                </button>

                <button className="security-trigger logout-trigger" type="button" onClick={onLogout}>
                  <span className="security-option-icon logout">
                    <Icon name="arrow" size={17} />
                  </span>
                  <span className="security-option-copy">
                    <strong>Log out</strong>
                    <small>End your current HoopAI session</small>
                  </span>
                </button>
              </div>
            </section>
            <aside className="settings-card account-management-card">
              <div className="card-heading">
                <span className="heading-icon">
                  <Icon name="user" />
                </span>
                <div>
                  <h2>Accounts</h2>
                  <p>Signed in as this account.</p>
                </div>
              </div>
              <div className="current-account">
                <ProfileAvatar email={email} />
                <div>
                  <strong>{name}</strong>
                  <span>{email}</span>
                  <small>Current account</small>
                </div>
              </div>
              <button className="secondary-button add-account-button" onClick={onAddAccount}>
                <Icon name="user" size={15} /> Sign up for another account
              </button>
              <p className="account-management-note">
                HoopAI signs you out of this account first — switching between multiple signed-in accounts isn't
                available yet.
              </p>
            </aside>
          </>
        )}
      </div>

      {mode === "profile" && (
        <section className="league-section" data-coming-soon>
          <div className="league-intro">
            <div>
              <p className="eyebrow accent">FIND YOUR LEAGUE</p>
              <h2>Bring your community into focus.</h2>
              <p>League directories aren't available yet. &nbsp;<ComingSoonBadge /></p>
            </div>
            <label className="league-search">
              <Icon name="search" size={17} />
              <input aria-label="Search leagues" placeholder="Search by league, city, or level" disabled />
            </label>
          </div>
          <div className="league-list">
            {leagues.map((league) => (
              <article className="league-card" key={league.name}>
                <div className="league-mark">
                  {league.name.split(" ").slice(0, 2).map((word) => word[0]).join("")}
                </div>
                <div className="league-copy">
                  <h3>{league.name}</h3>
                  <span>
                    <Icon name="location" size={13} /> {league.location}
                  </span>
                  <div>
                    <b>{league.level}</b>
                    <small>{league.teams} teams</small>
                    <small>{league.season}</small>
                  </div>
                </div>
                <button className="league-button" disabled>
                  Join league
                </button>
              </article>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
