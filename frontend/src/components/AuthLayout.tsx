import type { ReactNode } from "react"

export function AuthLayout({
  onBack,
  proof,
  children,
}: {
  onBack: () => void
  proof?: ReactNode
  children: ReactNode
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

      {children}

      {proof}
      <p className="signup-footer">AI-POWERED BASKETBALL HIGHLIGHTS</p>
    </main>
  )
}
