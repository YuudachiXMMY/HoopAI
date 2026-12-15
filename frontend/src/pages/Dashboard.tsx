import { useEffect, useState } from "react"
import { clearAuthToken, displayNameFromEmail, getApiError, uploadVideo } from "../api"
import { AccountMenu, ProfileAvatar, type AccountSection } from "../components/AccountMenu"
import { OnboardingTour } from "../components/OnboardingTour"
import { useGames } from "../hooks/useGames"
import { useJobDetails } from "../hooks/useJobDetails"
import { useJobs } from "../hooks/useJobs"
import { Icon } from "../icons"
import { GameFootageView } from "./GameFootageView"
import { HighlightsView } from "./HighlightsView"
import { OverviewView } from "./OverviewView"
import { PlansView } from "./PlansView"
import { SettingsView } from "./SettingsView"
import { SupportView } from "./SupportView"

const primaryNav = [
  ["Overview", "dashboard"],
  ["Highlights", "clips"],
  ["Game footage", "film"],
] as const

export function Dashboard({
  email,
  onLogout,
  onAddAccount,
}: {
  email: string
  onLogout: () => void
  onAddAccount: () => void
}) {
  const { jobs: jobsSummary, loading, error: jobsError, refresh } = useJobs()
  const { jobs, error: detailsError } = useJobDetails(jobsSummary)
  const { games, loading: gamesLoading, error: gamesError, refresh: refreshGames } = useGames()
  const error = jobsError || detailsError || gamesError
  const [activeNav, setActiveNav] = useState("Overview")
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [showOnboarding, setShowOnboarding] = useState(
    () => localStorage.getItem("hoopai-onboarding-complete") !== "true",
  )
  const [uploadWorkflowOpen, setUploadWorkflowOpen] = useState(false)
  const [uploadStatus, setUploadStatus] = useState<"idle" | "uploading" | "success" | "error">("idle")
  const [uploadMessage, setUploadMessage] = useState("")
  const [selectedFileName, setSelectedFileName] = useState<string | null>(null)

  const highlightsReady = jobs
    .filter((job) => job.status === "done")
    .reduce((sum, job) => sum + job.basket_count, 0)

  const submitUpload = async (file?: File) => {
    if (!file) return
    setSelectedFileName(file.name)
    setUploadMessage("")
    setUploadStatus("uploading")

    try {
      await uploadVideo(file)
      setUploadStatus("success")
      setUploadMessage("Upload complete. We'll process it next — check back on Game footage.")
      refresh()
      refreshGames()
    } catch (err) {
      setUploadStatus("error")
      setUploadMessage(getApiError(err, "The video could not be uploaded."))
    }
  }

  useEffect(() => {
    if (!accountMenuOpen) return

    const closeOnOutsideClick = (event: MouseEvent) => {
      if (!(event.target as Element).closest(".account-menu-shell")) {
        setAccountMenuOpen(false)
      }
    }
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setAccountMenuOpen(false)
    }

    document.addEventListener("click", closeOnOutsideClick)
    document.addEventListener("keydown", closeOnEscape)
    return () => {
      document.removeEventListener("click", closeOnOutsideClick)
      document.removeEventListener("keydown", closeOnEscape)
    }
  }, [accountMenuOpen])

  // Shared by every account-menu destination: close the menu, switch the
  // active panel, then scroll back to its top (deferred a tick so it runs
  // after the panel swap has actually rendered).
  const navigateToPanel = (label: string) => {
    setAccountMenuOpen(false)
    setActiveNav(label)
    window.setTimeout(() => window.scrollTo({ top: 0, behavior: "smooth" }), 0)
  }

  const openProfileSettings = (section: AccountSection) =>
    navigateToPanel(section === "profile" ? "Profile" : section === "security" ? "Security" : "Settings")

  const logout = () => {
    setAccountMenuOpen(false)
    clearAuthToken()
    onLogout()
  }

  const switchPlans = () => navigateToPanel("Plans")

  const openSupport = () => navigateToPanel("Support")

  const dismissOnboarding = () => {
    localStorage.setItem("hoopai-onboarding-complete", "true")
    setShowOnboarding(false)
  }

  const openUploadWorkflow = () => {
    setActiveNav("Overview")
    setUploadWorkflowOpen(true)
    window.setTimeout(() => {
      document.getElementById("upload-workflow")?.scrollIntoView({ behavior: "smooth", block: "center" })
    }, 0)
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-ball">
            <span />
            <span />
          </div>
          <span className="brand-name">
            HOOP<span>AI</span>
          </span>
        </div>

        <nav className="nav">
          <p className="nav-label">Workspace</p>
          {primaryNav.map(([label, icon]) => (
            <button
              className={`nav-item ${activeNav === label ? "active" : ""}`}
              data-tour={label === "Highlights" ? "highlights" : label === "Game footage" ? "footage" : undefined}
              key={label}
              onClick={() => setActiveNav(label)}
            >
              <Icon name={icon} />
              <span>{label}</span>
              {label === "Highlights" && highlightsReady > 0 && (
                <span className="nav-count">{highlightsReady}</span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="account-menu-shell">
            {accountMenuOpen && (
              <AccountMenu
                id="desktop-account-menu"
                email={email}
                onHelp={openSupport}
                onLogout={logout}
                onOpenSection={openProfileSettings}
                onSwitchPlans={switchPlans}
              />
            )}
            <button
              className="profile"
              aria-controls="desktop-account-menu"
              aria-expanded={accountMenuOpen}
              aria-haspopup="menu"
              aria-label="Open account menu"
              title="Open account menu"
              onClick={() => setAccountMenuOpen((open) => !open)}
            >
              <ProfileAvatar email={email} />
              <div>
                <strong>{displayNameFromEmail(email)}</strong>
                <span>{email}</span>
              </div>
              <Icon name="chevron" size={15} />
            </button>
          </div>
        </div>
      </aside>

      <header className="mobile-appbar">
        <div className="brand mobile-brand">
          <div className="brand-ball">
            <span />
            <span />
          </div>
          <span className="brand-name">
            HOOP<span>AI</span>
          </span>
        </div>
        <div className="account-menu-shell mobile-account-menu-shell">
          {accountMenuOpen && (
            <AccountMenu
              id="mobile-account-menu"
              email={email}
              onHelp={openSupport}
              onLogout={logout}
              onOpenSection={openProfileSettings}
              onSwitchPlans={switchPlans}
            />
          )}
          <button
            className="mobile-profile-trigger"
            aria-controls="mobile-account-menu"
            aria-expanded={accountMenuOpen}
            aria-haspopup="menu"
            aria-label="Open account menu"
            title="Open account menu"
            onClick={() => setAccountMenuOpen((open) => !open)}
          >
            <ProfileAvatar email={email} />
          </button>
        </div>
      </header>

      <main className="main">
        {error && <p className="inline-error">{error}</p>}
        {activeNav === "Support" ? (
          <SupportView email={email} />
        ) : ["Settings", "Profile", "Security"].includes(activeNav) ? (
          <SettingsView
            mode={activeNav.toLowerCase() as AccountSection}
            email={email}
            onAddAccount={onAddAccount}
            onLogout={logout}
          />
        ) : activeNav === "Plans" ? (
          <PlansView />
        ) : activeNav === "Highlights" ? (
          <HighlightsView jobs={jobs} loading={loading} />
        ) : activeNav === "Game footage" ? (
          <GameFootageView
            games={games}
            loading={gamesLoading}
            onUploadClick={openUploadWorkflow}
            refresh={refreshGames}
          />
        ) : (
          <OverviewView
            email={email}
            jobs={jobs}
            loading={loading}
            uploadWorkflowOpen={uploadWorkflowOpen}
            uploadStatus={uploadStatus}
            uploadMessage={uploadMessage}
            selectedFileName={selectedFileName}
            onOpenUploadWorkflow={() => setUploadWorkflowOpen(true)}
            onUpload={submitUpload}
            onViewAllFootage={() => setActiveNav("Game footage")}
            onOpenHighlights={() => setActiveNav("Highlights")}
          />
        )}
      </main>

      <nav className="mobile-nav" aria-label="Primary navigation">
        {primaryNav.map(([label, icon]) => (
          <button
            className={activeNav === label ? "active" : ""}
            data-tour={label === "Highlights" ? "highlights" : label === "Game footage" ? "footage" : undefined}
            key={label}
            onClick={() => setActiveNav(label)}
          >
            <Icon name={icon} />
            <span>{label === "Game footage" ? "Footage" : label}</span>
            {label === "Highlights" && highlightsReady > 0 && <i>{highlightsReady}</i>}
          </button>
        ))}
      </nav>
      {showOnboarding && activeNav === "Overview" && <OnboardingTour onDismiss={dismissOnboarding} />}
    </div>
  )
}
