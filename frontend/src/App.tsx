import { useEffect, useState } from "react"
import { UNAUTHORIZED_EVENT, clearAuthToken, getAuthToken, getAuthUserEmail, isTokenExpired, listJobs } from "./api"
import { Dashboard } from "./pages/Dashboard"
import { LoginPage } from "./pages/LoginPage"
import { SignUpPage } from "./pages/SignUpPage"
import { WelcomePage } from "./pages/WelcomePage"

type View = "welcome" | "signup" | "login" | "dashboard"

function restoredSession(): { view: View; email: string | null } {
  const token = getAuthToken()
  if (!token || isTokenExpired(token)) return { view: "welcome", email: null }

  const email = getAuthUserEmail()
  if (!email) return { view: "welcome", email: null }

  return { view: "dashboard", email }
}

export default function App() {
  const [{ view, email }, setSession] = useState<{ view: View; email: string | null }>(restoredSession)

  // Any 401, from any request anywhere in the app, clears the token and
  // fires this (see api.ts) — that's the one place a dead session sends the
  // user back to login, rather than every call site checking for it itself.
  useEffect(() => {
    const onUnauthorized = () => setSession({ view: "login", email: null })
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [])

  // A locally-decoded `exp` only proves the browser's clock thinks the token
  // is still valid — the server can still reject it (secret rotated,
  // account gone). One real request settles that instead of guessing; the
  // listener above is what actually reacts if it comes back 401.
  useEffect(() => {
    if (view !== "dashboard") return
    listJobs().catch(() => {})
  }, [view])

  if (view === "welcome") {
    return (
      <WelcomePage
        onLogin={() => setSession({ view: "login", email: null })}
        onSignUp={() => setSession({ view: "signup", email: null })}
      />
    )
  }
  if (view === "signup") {
    return (
      <SignUpPage
        onBack={() => setSession({ view: "welcome", email: null })}
        onLogin={() => setSession({ view: "login", email: null })}
      />
    )
  }
  if (view === "login") {
    return (
      <LoginPage
        onBack={() => setSession({ view: "welcome", email: null })}
        onSignUp={() => setSession({ view: "signup", email: null })}
        onComplete={() => setSession({ view: "dashboard", email: getAuthUserEmail() })}
      />
    )
  }

  return (
    <Dashboard
      email={email ?? ""}
      onLogout={() => setSession({ view: "login", email: null })}
      onAddAccount={() => {
        clearAuthToken()
        setSession({ view: "signup", email: null })
      }}
    />
  )
}
