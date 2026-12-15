import { useState } from "react"
import { getApiError, isApiStatus, login, needsTwoFactorCode, storeAuthToken } from "../api"
import { AuthLayout } from "../components/AuthLayout"
import { Icon } from "../icons"

export function LoginPage({
  onBack,
  onComplete,
  onSignUp,
}: {
  onBack: () => void
  onComplete: (email: string) => void
  onSignUp: () => void
}) {
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [authError, setAuthError] = useState("")
  // Set once the server has rejected a password-only attempt because this
  // account has 2FA on — the email/password are held here so the retry can
  // resubmit all three together without asking the user to type them again.
  const [pendingTotp, setPendingTotp] = useState<{ email: string; password: string } | null>(null)

  const submitLogin = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setAuthError("")
    setIsSubmitting(true)

    const form = new FormData(event.currentTarget)
    const email = pendingTotp?.email ?? String(form.get("email") ?? "")
    const password = pendingTotp?.password ?? String(form.get("password") ?? "")
    const totpCode = pendingTotp ? String(form.get("totp_code") ?? "") : undefined

    try {
      const response = await login(email, password, totpCode)
      storeAuthToken(response)
      onComplete(response.email)
    } catch (error) {
      if (!pendingTotp && needsTwoFactorCode(error)) {
        setPendingTotp({ email, password })
        return
      }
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
    <AuthLayout
      onBack={onBack}
      proof={
        <div className="signup-proof" aria-hidden="true">
          <span>248</span>
          <p>HIGHLIGHTS CREATED</p>
        </div>
      }
    >
      <section className="signup-card login-card" aria-labelledby="login-title">
        <div className="signup-card-accent" />
        <div className="signup-heading">
          <span className="signup-kicker">YOUR HIGHLIGHTS ARE WAITING</span>
          <h1 id="login-title">Welcome back</h1>
          <p>Log in to access your highlights</p>
        </div>

        <form className="signup-form" onSubmit={submitLogin}>
          {pendingTotp ? (
            <label>
              <span>Verification code</span>
              <input
                name="totp_code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                placeholder="6-digit code"
                autoFocus
                required
              />
            </label>
          ) : (
            <>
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
            </>
          )}
          {pendingTotp && (
            <p className="auth-message">
              Enter the code from your authenticator app.{" "}
              <button type="button" onClick={() => setPendingTotp(null)}>
                Use a different account
              </button>
            </p>
          )}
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
    </AuthLayout>
  )
}
