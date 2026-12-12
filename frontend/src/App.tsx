import { useEffect, useState } from "react"
import { UNAUTHORIZED_EVENT, clearAuthToken, getAuthToken, getAuthUserEmail, isTokenExpired } from "./api"
import { Dashboard } from "./pages/Dashboard"
import { LoginPage } from "./pages/LoginPage"
import { SignUpPage } from "./pages/SignUpPage"
import { WelcomePage } from "./pages/WelcomePage"

// A dashboard session always has a real email; every other view has none —
// modeling it this way (rather than two independent fields) means
// `email={email ?? ""}` typos or a missing-email dashboard render are
// compile errors, not a silent blank name.
type Session =
  | { view: "welcome"; email: null }
  | { view: "signup"; email: null }
  | { view: "login"; email: null }
  | { view: "dashboard"; email: string }

function restoredSession(): Session {
  const token = getAuthToken()
  if (!token || isTokenExpired(token)) return { view: "welcome", email: null }

  const email = getAuthUserEmail()
  if (!email) return { view: "welcome", email: null }

  return { view: "dashboard", email }
}

export default function App() {
  const [session, setSession] = useState<Session>(restoredSession)

  // Any 401, from any request anywhere in the app, clears the token and
  // fires this (see api.ts) — that's the one place a dead session sends the
  // user back to login, rather than every call site checking for it itself.
  // (A locally-decoded `exp` only proves the browser's clock thinks the
  // token is still valid; this listener is what reacts once the server
  // actually rejects a token — e.g. via Dashboard's own first /video/jobs
  // request on mount, so no separate verification request is needed here.)
  useEffect(() => {
    const onUnauthorized = () => setSession({ view: "login", email: null })
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [])

  if (session.view === "welcome") {
    return (
      <WelcomePage
        onLogin={() => setSession({ view: "login", email: null })}
        onSignUp={() => setSession({ view: "signup", email: null })}
      />
    )
  }
  if (session.view === "signup") {
    return (
      <SignUpPage
        onBack={() => setSession({ view: "welcome", email: null })}
        onLogin={() => setSession({ view: "login", email: null })}
      />
    )
  }
  if (session.view === "login") {
    return (
      <LoginPage
        onBack={() => setSession({ view: "welcome", email: null })}
        onSignUp={() => setSession({ view: "signup", email: null })}
        onComplete={(loggedInEmail) => setSession({ view: "dashboard", email: loggedInEmail })}
      />
    )
  }

  return (
    <Dashboard
      email={session.email}
      onLogout={() => setSession({ view: "login", email: null })}
      onAddAccount={() => {
        clearAuthToken()
        setSession({ view: "signup", email: null })
      }}
    />
  )
}
