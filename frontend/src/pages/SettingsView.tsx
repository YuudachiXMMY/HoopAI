import { useEffect, useState } from "react"
import {
  type AccountInfo,
  changePassword,
  disableTwoFactor,
  displayNameFromEmail,
  getAccount,
  getApiError,
  requestEmailChange,
  setupTwoFactor,
  updatePreferences,
  updateProfile,
  verifyTwoFactor,
} from "../api"
import type { AccountSection } from "../components/AccountMenu"
import { ProfileAvatar, initialsFromName } from "../components/AccountMenu"
import { ComingSoonBadge } from "../components/ComingSoon"
import { Icon } from "../icons"
import type { IconName } from "../icons"

const leagues = [
  { name: "Metro City Basketball", location: "Chicago, IL", level: "Competitive", teams: 12, season: "Fall 2025" },
  { name: "Northside Rec League", location: "Chicago, IL", level: "Recreational", teams: 18, season: "Open enrollment" },
  { name: "Windy City Pro-Am", location: "Evanston, IL", level: "Advanced", teams: 8, season: "Summer 2025" },
  { name: "Lakeshore Hoops", location: "Oak Park, IL", level: "All levels", teams: 16, season: "Winter 2025" },
]

const preferenceFields = [
  {
    key: "notify_analysis_complete" as const,
    title: "Analysis complete",
    description: "Email me when a game is ready to review.",
  },
  {
    key: "notify_product_tips" as const,
    title: "Product tips",
    description: "Send occasional workflow tips and feature news.",
  },
  {
    key: "notify_auto_download" as const,
    title: "Automatic downloads",
    description: "Download finished highlight reels automatically.",
  },
  {
    key: "private_by_default" as const,
    title: "Private by default",
    description: "Keep new highlights private until I share them.",
  },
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

  const [account, setAccount] = useState<AccountInfo | null>(null)
  const [accountError, setAccountError] = useState("")

  useEffect(() => {
    getAccount()
      .then(setAccount)
      .catch((err) => setAccountError(getApiError(err, "Could not load your account.")))
  }, [])

  const applyAccount = (next: AccountInfo) => {
    setAccount(next)
    setAccountError("")
  }

  // Shared by every "an action just succeeded server-side, now re-sync the
  // locally held account" call site. Swallowing this refetch's failure
  // silently (as each call site used to do individually) left the UI
  // showing stale security-relevant state — e.g. 2FA still "Not enabled"
  // right after it was actually turned on — with no indication anything
  // was wrong, so a failure here now surfaces as a visible notice instead.
  const refreshAccount = () =>
    getAccount()
      .then(applyAccount)
      .catch(() => setAccountError("Saved, but couldn't refresh your account view. Reload to confirm."))

  // -- Profile: display name / bio -----------------------------------------
  const [displayName, setDisplayName] = useState("")
  const [bio, setBio] = useState("")
  const [profileStatus, setProfileStatus] = useState<{ kind: "idle" | "saving" | "error" | "saved"; message: string }>({
    kind: "idle",
    message: "",
  })

  useEffect(() => {
    if (!account) return
    setDisplayName(account.display_name ?? name)
    setBio(account.bio ?? "")
  }, [account, name])

  const saveProfile = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setProfileStatus({ kind: "saving", message: "" })
    try {
      const next = await updateProfile({ display_name: displayName.trim(), bio: bio.trim() })
      applyAccount(next)
      setProfileStatus({ kind: "saved", message: "Profile saved." })
    } catch (err) {
      setProfileStatus({ kind: "error", message: getApiError(err, "Could not save your profile.") })
    }
  }

  // -- Settings: notification preferences ----------------------------------
  const [preferencesError, setPreferencesError] = useState("")

  const togglePreference = async (key: (typeof preferenceFields)[number]["key"]) => {
    if (!account) return
    setPreferencesError("")
    try {
      const next = await updatePreferences({ [key]: !account[key] })
      applyAccount(next)
    } catch (err) {
      setPreferencesError(getApiError(err, "Could not update that preference."))
    }
  }

  // -- Settings: email change ----------------------------------------------
  const [emailFormOpen, setEmailFormOpen] = useState(false)
  const [emailStatus, setEmailStatus] = useState<{ kind: "idle" | "saving" | "error" | "sent"; message: string }>({
    kind: "idle",
    message: "",
  })

  const submitEmailChange = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setEmailStatus({ kind: "saving", message: "" })
    try {
      const message = await requestEmailChange(
        String(form.get("new_email") ?? ""),
        String(form.get("current_password") ?? ""),
      )
      setEmailStatus({ kind: "sent", message })
      event.currentTarget.reset()
      refreshAccount()
    } catch (err) {
      setEmailStatus({ kind: "error", message: getApiError(err, "Could not update your email.") })
    }
  }

  // -- Security: change password -------------------------------------------
  const [passwordFormOpen, setPasswordFormOpen] = useState(false)
  const [passwordStatus, setPasswordStatus] = useState<{ kind: "idle" | "saving" | "error" | "saved"; message: string }>({
    kind: "idle",
    message: "",
  })

  const submitPasswordChange = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const newPassword = String(form.get("new_password") ?? "")
    if (newPassword !== String(form.get("confirm_password") ?? "")) {
      setPasswordStatus({ kind: "error", message: "The two passwords don't match." })
      return
    }

    setPasswordStatus({ kind: "saving", message: "" })
    try {
      await changePassword(String(form.get("current_password") ?? ""), newPassword)
      setPasswordStatus({ kind: "saved", message: "Password updated." })
      event.currentTarget.reset()
      setPasswordFormOpen(false)
    } catch (err) {
      setPasswordStatus({ kind: "error", message: getApiError(err, "Could not update your password.") })
    }
  }

  // -- Security: two-factor authentication ---------------------------------
  // "setup-password" collects the current password before calling
  // /2fa/setup — that endpoint overwrites totp_secret and clears
  // totp_enabled unconditionally, so (same as disabling) it requires proof
  // of the password rather than just a valid session.
  const [twoFactorStage, setTwoFactorStage] = useState<"idle" | "setup-password" | "setup" | "disable">("idle")
  const [twoFactorSecret, setTwoFactorSecret] = useState<{ secret: string; provisioning_uri: string } | null>(null)
  const [twoFactorStatus, setTwoFactorStatus] = useState<{ kind: "idle" | "busy" | "error"; message: string }>({
    kind: "idle",
    message: "",
  })

  const submitTwoFactorSetup = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setTwoFactorStatus({ kind: "busy", message: "" })
    try {
      setTwoFactorSecret(await setupTwoFactor(String(form.get("current_password") ?? "")))
      setTwoFactorStage("setup")
      setTwoFactorStatus({ kind: "idle", message: "" })
    } catch (err) {
      setTwoFactorStatus({ kind: "error", message: getApiError(err, "Could not start two-factor setup.") })
    }
  }

  const submitTwoFactorCode = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setTwoFactorStatus({ kind: "busy", message: "" })
    try {
      await verifyTwoFactor(String(form.get("code") ?? ""))
      setTwoFactorStage("idle")
      setTwoFactorSecret(null)
      setTwoFactorStatus({ kind: "idle", message: "" })
      refreshAccount()
    } catch (err) {
      setTwoFactorStatus({ kind: "error", message: getApiError(err, "That code didn't work.") })
    }
  }

  const submitTwoFactorDisable = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setTwoFactorStatus({ kind: "busy", message: "" })
    try {
      await disableTwoFactor(String(form.get("current_password") ?? ""))
      setTwoFactorStage("idle")
      setTwoFactorStatus({ kind: "idle", message: "" })
      refreshAccount()
    } catch (err) {
      setTwoFactorStatus({ kind: "error", message: getApiError(err, "Could not disable two-factor authentication.") })
    }
  }

  const pageCopyByMode: Record<
    AccountSection,
    { eyebrow: string; title: string; description: string; icon: IconName; badge: string }
  > = {
    settings: {
      eyebrow: "PREFERENCES",
      title: "Settings",
      description: "Notifications, highlight defaults, and your account email.",
      icon: "settings",
      badge: "Personal preferences",
    },
    profile: {
      eyebrow: "PUBLIC PROFILE",
      title: "How others see you",
      description: "Your display name and bio. HoopAI doesn't support a photo upload yet.",
      icon: "user",
      badge: "Public preview",
    },
    security: {
      eyebrow: "ACCOUNT SECURITY",
      title: "Security & accounts",
      description: "Your password and two-factor authentication.",
      icon: "lock",
      badge: account?.totp_enabled ? "2FA enabled" : "Account protected",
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

      {accountError && <p className="inline-error">{accountError}</p>}

      <div className={`settings-grid settings-grid-${mode}`}>
        {mode === "profile" && (
          <>
            <section className="settings-card profile-settings" id="profile-settings">
              <div className="card-heading">
                <span className="heading-icon">
                  <Icon name="user" />
                </span>
                <div>
                  <h2>Profile details</h2>
                  <p>Name and bio.</p>
                </div>
              </div>
              <form onSubmit={saveProfile}>
                <div className="photo-editor">
                  <div className="profile-photo">
                    <span>{initialsFromName(displayName || name)}</span>
                  </div>
                  <div>
                    <strong>Profile photo</strong>
                    <p>Uploading a photo isn't available yet.</p>
                    <button className="secondary-button" type="button" disabled>
                      <Icon name="camera" size={15} /> Change photo <ComingSoonBadge />
                    </button>
                  </div>
                </div>
                <div className="form-grid">
                  <label className="public-name-field">
                    <span>Full name</span>
                    <input
                      value={displayName}
                      onChange={(event) => setDisplayName(event.target.value)}
                      maxLength={80}
                      disabled={!account}
                    />
                  </label>
                  <label className="bio-field">
                    <span>Bio</span>
                    <textarea
                      rows={5}
                      value={bio}
                      onChange={(event) => setBio(event.target.value)}
                      maxLength={500}
                      disabled={!account}
                      placeholder="A few words about your game."
                    />
                  </label>
                </div>
                <div className="card-actions">
                  <span>
                    {profileStatus.kind === "error" || profileStatus.kind === "saved" ? profileStatus.message : ""}
                  </span>
                  <button className="primary-button" type="submit" disabled={!account || profileStatus.kind === "saving"}>
                    {profileStatus.kind === "saving" ? "Saving..." : "Save profile"}
                  </button>
                </div>
              </form>
            </section>

            <aside className="settings-card public-preview-card">
              <p className="eyebrow accent">PROFILE PREVIEW</p>
              <div className="public-profile-cover">
                <div className="profile-photo">
                  <span>{initialsFromName(displayName || name)}</span>
                </div>
              </div>
              <h2>{displayName || name}</h2>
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
            <section className="settings-card preferences-card">
              <div className="card-heading">
                <span className="heading-icon">
                  <Icon name="settings" />
                </span>
                <div>
                  <h2>Preferences</h2>
                  <p>Notifications and highlight defaults.</p>
                </div>
              </div>
              {preferencesError && <p className="inline-error">{preferencesError}</p>}
              <div className="preference-list">
                {preferenceFields.map((preference) => (
                  <div className="preference-row" key={preference.key}>
                    <div>
                      <strong>{preference.title}</strong>
                      <p>{preference.description}</p>
                    </div>
                    <button
                      className={`toggle ${account?.[preference.key] ? "active" : ""}`}
                      type="button"
                      role="switch"
                      aria-checked={Boolean(account?.[preference.key])}
                      disabled={!account}
                      onClick={() => togglePreference(preference.key)}
                    >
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
                <input type="email" value={account?.pending_email ? `${email} (pending confirmation)` : email} disabled />
              </label>
              {emailFormOpen ? (
                <form className="password-form" onSubmit={submitEmailChange}>
                  <label>
                    <span>New email address</span>
                    <input name="new_email" type="email" required />
                  </label>
                  <label>
                    <span>Current password</span>
                    <input name="current_password" type="password" autoComplete="current-password" required />
                  </label>
                  {emailStatus.kind !== "idle" && (
                    <p className={emailStatus.kind === "error" ? "inline-error" : "auth-message"}>{emailStatus.message}</p>
                  )}
                  <div className="card-actions">
                    <button className="secondary-button" type="button" onClick={() => setEmailFormOpen(false)}>
                      Cancel
                    </button>
                    <button className="primary-button" type="submit" disabled={emailStatus.kind === "saving"}>
                      {emailStatus.kind === "saving" ? "Sending..." : "Update email"}
                    </button>
                  </div>
                </form>
              ) : (
                <button className="secondary-button save-email-button" onClick={() => setEmailFormOpen(true)}>
                  Update email
                </button>
              )}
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
            <section className="settings-card security-settings" id="security-settings">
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
                <button
                  className="security-trigger"
                  type="button"
                  onClick={() => setPasswordFormOpen((open) => !open)}
                  aria-expanded={passwordFormOpen}
                >
                  <span className="security-option-icon">
                    <Icon name="lock" size={17} />
                  </span>
                  <span className="security-option-copy">
                    <strong>Change password</strong>
                    <small>{passwordFormOpen ? "Close" : "Update your login password"}</small>
                  </span>
                </button>
                {passwordFormOpen && (
                  <form className="password-form" onSubmit={submitPasswordChange}>
                    <label>
                      <span>Current password</span>
                      <input name="current_password" type="password" autoComplete="current-password" required />
                    </label>
                    <label>
                      <span>New password</span>
                      <input name="new_password" type="password" autoComplete="new-password" minLength={10} required />
                    </label>
                    <label>
                      <span>Confirm new password</span>
                      <input name="confirm_password" type="password" autoComplete="new-password" minLength={10} required />
                    </label>
                    {passwordStatus.kind === "error" && <p className="inline-error">{passwordStatus.message}</p>}
                    <div className="card-actions">
                      <span />
                      <button className="primary-button" type="submit" disabled={passwordStatus.kind === "saving"}>
                        {passwordStatus.kind === "saving" ? "Saving..." : "Update password"}
                      </button>
                    </div>
                  </form>
                )}
                {!passwordFormOpen && passwordStatus.kind === "saved" && (
                  <p className="auth-message">{passwordStatus.message}</p>
                )}

                <button
                  className="security-trigger"
                  type="button"
                  onClick={() => setTwoFactorStage(account?.totp_enabled ? "disable" : "setup-password")}
                  aria-expanded={twoFactorStage !== "idle"}
                  disabled={!account || twoFactorStatus.kind === "busy"}
                >
                  <span className="security-option-icon two-factor">
                    <Icon name="check" size={17} />
                  </span>
                  <span className="security-option-copy">
                    <strong>Two-factor authentication</strong>
                    <small>{account?.totp_enabled ? "Enabled — tap to turn off" : "Not enabled"}</small>
                  </span>
                </button>

                {twoFactorStatus.kind === "error" && <p className="inline-error">{twoFactorStatus.message}</p>}

                {twoFactorStage === "setup-password" && (
                  <form className="password-form" onSubmit={submitTwoFactorSetup}>
                    <label>
                      <span>Current password</span>
                      <input name="current_password" type="password" autoComplete="current-password" autoFocus required />
                    </label>
                    <div className="card-actions">
                      <button className="secondary-button" type="button" onClick={() => setTwoFactorStage("idle")}>
                        Cancel
                      </button>
                      <button className="primary-button" type="submit" disabled={twoFactorStatus.kind === "busy"}>
                        {twoFactorStatus.kind === "busy" ? "Verifying..." : "Continue"}
                      </button>
                    </div>
                  </form>
                )}

                {twoFactorStage === "setup" && twoFactorSecret && (
                  <form className="password-form" onSubmit={submitTwoFactorCode}>
                    <p>
                      Scan this with your authenticator app, or enter the secret manually:{" "}
                      <code>{twoFactorSecret.secret}</code>
                    </p>
                    <label>
                      <span>6-digit code</span>
                      <input name="code" type="text" inputMode="numeric" autoFocus required />
                    </label>
                    <div className="card-actions">
                      <button
                        className="secondary-button"
                        type="button"
                        onClick={() => {
                          setTwoFactorStage("idle")
                          setTwoFactorSecret(null)
                        }}
                      >
                        Cancel
                      </button>
                      <button className="primary-button" type="submit" disabled={twoFactorStatus.kind === "busy"}>
                        {twoFactorStatus.kind === "busy" ? "Verifying..." : "Enable 2FA"}
                      </button>
                    </div>
                  </form>
                )}

                {twoFactorStage === "disable" && (
                  <form className="password-form" onSubmit={submitTwoFactorDisable}>
                    <label>
                      <span>Current password</span>
                      <input name="current_password" type="password" autoComplete="current-password" required />
                    </label>
                    <div className="card-actions">
                      <button className="secondary-button" type="button" onClick={() => setTwoFactorStage("idle")}>
                        Cancel
                      </button>
                      <button className="primary-button" type="submit" disabled={twoFactorStatus.kind === "busy"}>
                        {twoFactorStatus.kind === "busy" ? "Disabling..." : "Disable 2FA"}
                      </button>
                    </div>
                  </form>
                )}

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
