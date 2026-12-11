import { useState } from "react"
import { api, getApiError } from "../api"
import { Icon } from "../icons"

function CheckEmailPage({
  email,
  onBack,
  onLogin,
  onTryAgain,
}: {
  email: string
  onBack: () => void
  onLogin: () => void
  onTryAgain: () => void
}) {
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

      <section className="signup-card email-check-card" aria-labelledby="check-email-title">
        <div className="signup-card-accent" />
        <div className="signup-heading">
          <h1 id="check-email-title">Check your email</h1>
          <p>
            We sent a verification link to <strong>{email}</strong>. Click it to activate your account, then come
            back to log in.
          </p>
        </div>
        <button className="signup-submit" type="button" onClick={onLogin}>
          Go to log in <Icon name="arrow" size={17} />
        </button>
        <p className="email-check-note">
          Didn&apos;t get it? Check spam, or{" "}
          <button type="button" onClick={onTryAgain}>
            Try signing up again
          </button>
          .
        </p>
      </section>

      <p className="signup-footer">AI-POWERED BASKETBALL HIGHLIGHTS</p>
    </main>
  )
}

export function SignUpPage({ onBack, onLogin }: { onBack: () => void; onLogin: () => void }) {
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [authError, setAuthError] = useState("")
  const [verificationEmail, setVerificationEmail] = useState("")

  const submitSignUp = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setAuthError("")
    setIsSubmitting(true)

    const form = new FormData(event.currentTarget)
    const email = String(form.get("email") ?? "")

    try {
      // backend.routers.auth.Credentials only has email/password — there is
      // nowhere for a name to go, so it is never collected or sent here.
      const response = await api.post<{ token: string; email: string }>("/auth/signup", {
        email,
        password: String(form.get("password") ?? ""),
      })

      setVerificationEmail(response.data.email || email)
    } catch (error) {
      setAuthError(getApiError(error, "We could not create your account."))
    } finally {
      setIsSubmitting(false)
    }
  }

  if (verificationEmail) {
    return (
      <CheckEmailPage
        email={verificationEmail}
        onBack={onBack}
        onLogin={onLogin}
        onTryAgain={() => {
          setVerificationEmail("")
          setAuthError("")
        }}
      />
    )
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

      <section className="signup-card" aria-labelledby="signup-title">
        <div className="signup-card-accent" />
        <div className="signup-heading">
          <span className="signup-kicker">START YOUR HIGHLIGHT REEL</span>
          <h1 id="signup-title">Create your account</h1>
          <p>Turn full-game footage into shareable moments in minutes.</p>
        </div>

        <form className="signup-form" onSubmit={submitSignUp}>
          <label>
            <span>Email address</span>
            <input name="email" type="email" autoComplete="email" placeholder="you@example.com" required />
          </label>
          <label>
            <span>Password</span>
            {/* backend.config.MIN_PASSWORD_LENGTH defaults to 10 — matched here
                so the form never rejects a password the server would accept,
                or accepts one the server will 422 on. */}
            <input
              name="password"
              type="password"
              autoComplete="new-password"
              placeholder="At least 10 characters"
              minLength={10}
              required
            />
          </label>
          {authError && (
            <p className="auth-message" role="alert">
              {authError}
            </p>
          )}
          <button className="signup-submit" type="submit" disabled={isSubmitting}>
            {isSubmitting ? "Creating account..." : "Create Account"}
            {!isSubmitting && <Icon name="arrow" size={17} />}
          </button>
        </form>

        <p className="signup-login">
          Already have an account?{" "}
          <button type="button" onClick={onLogin}>
            Log in
          </button>
        </p>
        <p className="signup-terms">
          By creating an account, you agree to our <a href="#terms">Terms</a> and{" "}
          <a href="#privacy">Privacy Policy</a>.
        </p>
      </section>

      <div className="signup-proof" aria-hidden="true">
        <span>93.4%</span>
        <p>DETECTION ACCURACY</p>
      </div>
      <p className="signup-footer">AI-POWERED BASKETBALL HIGHLIGHTS</p>
    </main>
  )
}
