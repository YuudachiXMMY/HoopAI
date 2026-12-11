import { useState } from "react"
import { api, getApiError, isApiStatus, storeAuthToken } from "../api"
import { Icon } from "../icons"

export function LoginPage({
  onBack,
  onComplete,
  onSignUp,
}: {
  onBack: () => void
  onComplete: () => void
  onSignUp: () => void
}) {
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [authError, setAuthError] = useState("")

  const submitLogin = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setAuthError("")
    setIsSubmitting(true)

    const form = new FormData(event.currentTarget)

    try {
      const response = await api.post("/auth/login", {
        email: String(form.get("email") ?? ""),
        password: String(form.get("password") ?? ""),
      })
      storeAuthToken(response.data)
      onComplete()
    } catch (error) {
      setAuthError(
        isApiStatus(error, 403)
          ? "Please verify your email before logging in. Check your inbox."
          : getApiError(error, "We could not log you in."),
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <main className="signup-page">
      <div className="signup-glow signup-glow-orange" />
      <div className="signup-glow signup-glow-cyan" />
      <div className="signup-court-lines" aria-hidden="true">
        <span />
        <span />
      </div>

      <button className="signup-logo" type="button" onClick={onBack} aria-label="Back to HoopAI home">
        <span className="signup-ball">
          <i />
          <i />
        </span>
        <span className="signup-logo-name">
          Hoop<span>AI</span>
        </span>
      </button>

      <section className="signup-card login-card" aria-labelledby="login-title">
        <div className="signup-card-accent" />
        <div className="signup-heading">
          <span className="signup-kicker">YOUR HIGHLIGHTS ARE WAITING</span>
          <h1 id="login-title">Welcome back</h1>
          <p>Log in to access your highlights</p>
        </div>

        <form className="signup-form" onSubmit={submitLogin}>
          <label>
            <span>Email address</span>
            <input name="email" type="email" autoComplete="email" placeholder="you@example.com" required />
          </label>
          <label>
            <span className="login-label-row">
              <span>Password</span>
            </span>
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              placeholder="Enter your password"
              required
            />
          </label>
          {authError && (
            <p className="auth-message" role="alert">
              {authError}
            </p>
          )}
          <button className="signup-submit" type="submit" disabled={isSubmitting}>
            {isSubmitting ? "Logging in..." : "Log In"}
            {!isSubmitting && <Icon name="arrow" size={17} />}
          </button>
        </form>

        <p className="signup-login">
          Don&apos;t have an account?{" "}
          <button type="button" onClick={onSignUp}>
            Sign up
          </button>
        </p>
      </section>

      <div className="signup-proof" aria-hidden="true">
        <span>248</span>
        <p>HIGHLIGHTS CREATED</p>
      </div>
      <p className="signup-footer">AI-POWERED BASKETBALL HIGHLIGHTS</p>
    </main>
  )
}
