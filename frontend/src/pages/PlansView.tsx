import { useState } from "react"
import { ComingSoonBadge } from "../components/ComingSoon"
import { Icon } from "../icons"
import type { IconName } from "../icons"

const workspacePlans: Array<{
  name: string
  description: string
  monthlyPrice: number
  annualPrice: number
  games: string
  features: string[]
  featured?: boolean
}> = [
  {
    name: "Starter",
    description: "For players building a personal highlight library.",
    monthlyPrice: 0,
    annualPrice: 0,
    games: "2 game analyses / month",
    features: ["720p exports", "Automatic highlight detection", "3 GB storage"],
  },
  {
    name: "Pro",
    description: "For serious players and coaches reviewing every game.",
    monthlyPrice: 24,
    annualPrice: 19,
    games: "12 game analyses / month",
    features: ["1080p exports", "Advanced play detection", "50 GB storage"],
    featured: true,
  },
  {
    name: "Team",
    description: "For programs that need a shared film workspace.",
    monthlyPrice: 59,
    annualPrice: 49,
    games: "Unlimited game analyses",
    features: ["4K exports", "Up to 15 members", "250 GB shared storage"],
  },
]

export function PlansView() {
  const [annual, setAnnual] = useState(true)

  return (
    <div className="plans-page">
      <header className="plans-hero">
        <div className="plans-hero-copy">
          <p className="eyebrow accent">WORKSPACE PLANS</p>
          <h1>More film. More insight. Your plan.</h1>
          <p>
            Billing isn't live yet — every account runs on the same free tier today. This is a preview of what's
            planned.
          </p>
        </div>
        <div className="billing-switch" aria-label="Billing frequency">
          <button className={!annual ? "active" : ""} type="button" onClick={() => setAnnual(false)}>
            Monthly
          </button>
          <button className={annual ? "active" : ""} type="button" onClick={() => setAnnual(true)}>
            Annual <span>Save 20%</span>
          </button>
        </div>
      </header>

      <section className="plan-grid" aria-label="Available plans">
        {workspacePlans.map((plan, index) => {
          const price = annual ? plan.annualPrice : plan.monthlyPrice
          const icon: IconName = plan.name === "Team" ? "basketball" : plan.name === "Pro" ? "clips" : "play"
          return (
            <article
              className={`plan-card ${plan.featured ? "featured" : ""}`}
              key={plan.name}
              style={{ "--plan-index": index } as React.CSSProperties}
            >
              {plan.featured && <span className="plan-popular">MOST POPULAR</span>}
              <div className="plan-card-heading">
                <span className="plan-icon">
                  <Icon name={icon} size={18} />
                </span>
                <div>
                  <h2>{plan.name}</h2>
                  <p>{plan.description}</p>
                </div>
              </div>
              <div className="plan-price">
                <strong>${price}</strong>
                <span>
                  / month
                  {annual && price > 0 && <small>billed annually</small>}
                </span>
              </div>
              <div className="plan-usage">
                <Icon name="film" size={16} />
                <strong>{plan.games}</strong>
              </div>
              <ul>
                {plan.features.map((feature) => (
                  <li key={feature}>
                    <Icon name="check" size={14} />
                    {feature}
                  </li>
                ))}
              </ul>
              <button className="plan-button" type="button" disabled title="Billing isn't available yet">
                Choose {plan.name} <ComingSoonBadge />
              </button>
            </article>
          )
        })}
      </section>

      <footer className="plans-footer">
        <div>
          <Icon name="lock" size={17} />
          <span>
            <strong>Nothing to lose</strong>
            Every account is on the same free tier while billing is in development.
          </span>
        </div>
      </footer>
    </div>
  )
}
