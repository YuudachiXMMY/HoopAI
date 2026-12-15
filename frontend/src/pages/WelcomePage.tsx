import { useState } from "react"
import { Icon } from "../icons"

function WelcomeLogo() {
  return (
    <a className="welcome-logo" href="#welcome-top" aria-label="HoopAI home">
      <span className="welcome-ball">
        <i />
        <i />
      </span>
      <span className="welcome-logo-name">
        HOOP<span>AI</span>
      </span>
    </a>
  )
}

export function WelcomePage({ onLogin, onSignUp }: { onLogin: () => void; onSignUp: () => void }) {
  const workflow = [
    {
      number: "01",
      icon: "upload",
      title: "Upload your game footage",
      text: "Drop in a full game from any phone or camera.",
    },
    {
      number: "02",
      icon: "basketball",
      title: "We find every basket",
      text: "HoopAI watches the whole game so you don't have to.",
    },
    {
      number: "03",
      icon: "download",
      title: "Download your highlights",
      text: "Get clean clips of every made shot, ready to share.",
    },
  ] as const
  const plans = [
    {
      name: "Silver",
      tone: "silver",
      icon: "play",
      label: "STARTER",
      description: "Start slow, a reliable choice.",
      tokens: "50,000",
      price: "Free",
    },
    {
      name: "Steel",
      tone: "steel",
      icon: "film",
      label: "FLEXIBLE",
      description: "Pay as you play and buy only the tokens you need.",
      tokens: "0",
      price: "$3.99",
      tokenRate: "$1 = 200,000 tokens",
    },
    {
      name: "Gold",
      tone: "gold",
      icon: "basketball",
      label: "POPULAR",
      description: "More features to improve your game.",
      tokens: "2,000,000",
      price: "$5.99",
    },
    {
      name: "Platinum",
      tone: "platinum",
      icon: "activity",
      label: "ELITE",
      description: "Optimizing the perfect athlete.",
      tokens: "10,000,000",
      price: "$18.99",
    },
  ] as const
  const showcaseTabs = [
    { id: "clips", label: "Clip collection", icon: "clips" },
    { id: "progress", label: "Skill progress", icon: "activity" },
    { id: "plays", label: "Skill breakdown", icon: "basketball" },
  ] as const
  const [showcaseTab, setShowcaseTab] = useState<"clips" | "progress" | "plays">("clips")
  const [selectedPlan, setSelectedPlan] = useState<string | null>(null)

  return (
    <div className="welcome-page" id="welcome-top">
      <header className="welcome-header">
        <WelcomeLogo />
        <nav aria-label="Welcome navigation">
          <a href="#welcome-product">Product</a>
          <a href="#welcome-workflow">How it works</a>
          <a href="#welcome-footer">Resources</a>
        </nav>
        <div className="welcome-header-actions">
          <button className="welcome-login" onClick={onLogin}>
            Log in
          </button>
          <button className="welcome-header-cta" onClick={onSignUp}>
            Try for free <Icon name="arrow" size={15} />
          </button>
        </div>
      </header>

      <main>
        <section className="welcome-hero" id="welcome-product">
          <div className="welcome-copy">
            <p className="welcome-kicker">
              <span /> YOUR GAME, EDITED FOR YOU
            </p>
            <h1>
              Your game. <em>Your highlights.</em> Ready to share.
            </h1>
            <p className="welcome-lead">
              Upload the game and leave the editing to HoopAI. Every basket becomes a clean, share-ready clip in
              minutes.
            </p>
            <div className="welcome-actions">
              <button className="welcome-primary" onClick={onSignUp}>
                Try for free <Icon name="arrow" size={17} />
              </button>
              <a className="welcome-demo" href="#welcome-workflow">
                <span>
                  <Icon name="play" size={14} />
                </span>{" "}
                See how it works
              </a>
            </div>
            <div className="welcome-proof">
              <span>
                <Icon name="check" size={13} /> No editing skills needed
              </span>
              <span>
                <Icon name="check" size={13} /> Every basket saved
              </span>
              <span>
                <Icon name="check" size={13} /> Ready to share
              </span>
            </div>
          </div>

          <div className="editing-picture" aria-label="HoopAI video editor preview">
            <div className="editor-window">
              <header className="editor-toolbar">
                <div className="editor-window-controls" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </div>
                <div className="editor-project">
                  <span>EDITING</span>
                  <strong>Varsity vs. Eastside</strong>
                </div>
                <div className="editor-toolbar-actions">
                  <span>
                    <i /> Saved
                  </span>
                  <button type="button" onClick={onSignUp}>
                    Export highlights
                  </button>
                </div>
              </header>

              <div className="editor-workspace">
                <aside className="editor-media">
                  <div className="editor-media-heading">
                    <span>GAME CLIPS</span>
                    <b>12</b>
                  </div>
                  {["Corner three", "Fast-break finish", "Game winner"].map((clip, index) => (
                    <div className={`editor-media-clip media-clip-${index + 1}`} key={clip}>
                      <span>
                        <Icon name="play" size={11} />
                      </span>
                      <div>
                        <strong>{clip}</strong>
                        <small>00:{12 + index * 3}</small>
                      </div>
                    </div>
                  ))}
                  <button className="editor-add-media" type="button">
                    <Icon name="upload" size={14} /> Add footage
                  </button>
                </aside>

                <div className="editor-stage">
                  <figure className="editor-canvas">
                    <img
                      src="https://images.unsplash.com/photo-1783906030964-705d1e457f83?crop=entropy&cs=tinysrgb&fit=max&fm=jpg&ixid=M3w3Nzg4Nzd8MHwxfHNlYXJjaHwxfHxiYXNrZXRiYWxsJTIwZ2FtZSUyMGFjdGlvbiUyMGluZG9vciUyMGNvdXJ0JTIwcGxheWVyJTIwc2hvb3Rpbmd8ZW58MXx8fHwxNzkzNTM4MDgwfDA&ixlib=rb-4.1.0&q=80&w=1080"
                      alt="Basketball player shooting during an indoor game"
                    />
                    <button type="button" aria-label="Play editing preview">
                      <Icon name="play" size={21} />
                    </button>
                    <span className="editor-timecode">00:14 / 00:18</span>
                    <span className="editor-detection">
                      <Icon name="check" size={12} /> Basket found
                    </span>
                    <small className="editor-credit">Photo by Kenneth Schipper on Unsplash</small>
                  </figure>

                  <div className="editor-timeline">
                    <div className="timeline-topbar">
                      <div>
                        <button type="button">
                          <Icon name="play" size={12} />
                        </button>
                        <span>00:14:08</span>
                      </div>
                      <div>
                        <span>&minus;</span>
                        <i />
                        <span>+</span>
                      </div>
                    </div>
                    <div className="timeline-ruler">
                      <span>00:00</span>
                      <span>00:05</span>
                      <span>00:10</span>
                      <span>00:15</span>
                      <span>00:20</span>
                    </div>
                    <div className="timeline-track">
                      <b>VIDEO</b>
                      <div className="timeline-video">
                        <span />
                        <span />
                        <span />
                        <span />
                        <span />
                        <span />
                      </div>
                    </div>
                    <div className="timeline-track highlight-track">
                      <b>CLIPS</b>
                      <div>
                        <span>Corner three</span>
                        <span>Fast break</span>
                        <span>Game winner</span>
                      </div>
                    </div>
                    <i className="timeline-playhead" />
                  </div>
                </div>
              </div>
            </div>
            <div className="editor-ready-card">
              <span>
                <Icon name="clips" size={18} />
              </span>
              <p>
                <small>HIGHLIGHTS READY</small>
                <strong>12 clips</strong>
              </p>
              <em>2:46 total</em>
            </div>
          </div>
        </section>

        <section className="welcome-workflow" id="welcome-workflow">
          <div className="welcome-section-heading">
            <div>
              <p className="welcome-section-kicker">FROM GAME TO HIGHLIGHTS</p>
              <h2>How It Works</h2>
            </div>
            <p>Your game becomes shareable highlights in three simple steps.</p>
          </div>
          <div className="welcome-steps">
            {workflow.map((step, index) => (
              <article key={step.number}>
                <div>
                  <span>{step.number}</span>
                  <i>
                    <Icon name={step.icon} size={20} />
                  </i>
                </div>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
                {index < workflow.length - 1 && (
                  <span className="welcome-step-arrow">
                    <Icon name="chevron" size={14} />
                  </span>
                )}
              </article>
            ))}
          </div>
        </section>

        <section className="welcome-showcase">
          <div className="showcase-heading">
            <p className="welcome-section-kicker">CLIPS THAT SHOW YOUR GROWTH</p>
            <h2>From collected clips to visible progress.</h2>
            <p>
              HoopAI gathers your best moments automatically, then helps you see how your skills develop from one
              game to the next.
            </p>
          </div>

          <div className="showcase-shell">
            <div className="showcase-tabs" role="tablist" aria-label="HoopAI organization features">
              {showcaseTabs.map((tab) => (
                <button
                  className={showcaseTab === tab.id ? "active" : ""}
                  type="button"
                  role="tab"
                  aria-selected={showcaseTab === tab.id}
                  aria-controls={`showcase-${tab.id}`}
                  key={tab.id}
                  onClick={() => setShowcaseTab(tab.id)}
                >
                  <span>
                    <Icon name={tab.icon} size={17} />
                  </span>
                  {tab.label}
                  <Icon name="chevron" size={14} />
                </button>
              ))}
            </div>

            <div className="showcase-panel" id={`showcase-${showcaseTab}`} role="tabpanel">
              {showcaseTab === "clips" && (
                <div className="clip-organizer">
                  <div className="showcase-panel-heading">
                    <div>
                      <span>AUTOMATIC CLIP COLLECTION</span>
                      <h3>Your best plays collect themselves.</h3>
                    </div>
                    <small>24 SAVED</small>
                  </div>
                  <div className="organized-clips">
                    {[
                      { skill: "Shooting", title: "3 Pointer", earlier: "3 weeks ago", recent: "4 days ago" },
                      {
                        skill: "Finishing",
                        title: "Right-hand Layup",
                        earlier: "1 month ago",
                        recent: "6 days ago",
                      },
                      {
                        skill: "Shot creation",
                        title: "Step-back Jumper",
                        earlier: "5 weeks ago",
                        recent: "Yesterday",
                      },
                    ].map((clip) => (
                      <div className="clip-comparison" key={clip.title}>
                        <span className="comparison-skill">{clip.skill}</span>
                        <div className="comparison-pair">
                          <button type="button" aria-label={`Play earlier ${clip.title}`}>
                            <span>
                              <Icon name="play" size={12} />
                            </span>
                            <strong>{clip.title}</strong>
                            <small>from {clip.earlier}</small>
                          </button>
                          <Icon name="arrow" size={17} />
                          <button type="button" aria-label={`Play recent ${clip.title}`}>
                            <span>
                              <Icon name="play" size={12} />
                            </span>
                            <strong>{clip.title}</strong>
                            <small>from {clip.recent}</small>
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {showcaseTab === "progress" && (
                <div className="progress-showcase">
                  <div className="showcase-panel-heading">
                    <div>
                      <span>SKILL TIMELINE &middot; LAST 5 GAMES</span>
                      <h3>See your game improve over time.</h3>
                    </div>
                    <small className="trend-up">+36 SKILL SCORE</small>
                  </div>
                  <div className="season-summary">
                    <div>
                      <span>SHOOTING</span>
                      <strong>74</strong>
                      <small>+18% across 5 games</small>
                    </div>
                    <div>
                      <span>FINISHING</span>
                      <strong>81</strong>
                      <small>+24% across 5 games</small>
                    </div>
                  </div>
                  <div className="game-timeline" aria-label="Overall skill score over five games">
                    {[42, 51, 59, 68, 78].map((score, index) => (
                      <div className="game-bar" key={index}>
                        <span>{score}</span>
                        <i style={{ height: `${score}px` }} />
                        <small>G{index + 1}</small>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {showcaseTab === "plays" && (
                <div className="plays-showcase">
                  <div className="showcase-panel-heading">
                    <div>
                      <span>INDIVIDUAL SKILL GROWTH</span>
                      <h3>See exactly where you're improving.</h3>
                    </div>
                    <small>SKILL SCORE</small>
                  </div>
                  <div className="play-breakdown">
                    {[
                      ["Shooting form", 82],
                      ["Ball handling", 74],
                      ["Finishing", 68],
                      ["Shot creation", 61],
                    ].map(([skill, score]) => (
                      <div className="play-row" key={skill}>
                        <span>{skill}</span>
                        <div>
                          <i style={{ width: `${Number(score)}%` }} />
                        </div>
                        <strong>{score}</strong>
                      </div>
                    ))}
                  </div>
                  <div className="move-tags">
                    <span>Finishing +12%</span>
                    <span>Step-back +9%</span>
                    <span>Ball control +8%</span>
                    <span>Shot balance +6%</span>
                  </div>
                </div>
              )}
            </div>
          </div>
        </section>

        <section className="welcome-plans" id="pricing">
          <div className="plan-heading">
            <p className="welcome-section-kicker">CHOOSE YOUR PLAN</p>
            <h2>Built for every kind of season.</h2>
            <p>Pick the plan that feels right. Pricing and feature details can be added when they're ready.</p>
          </div>
          <div className="plan-grid">
            {plans.map((plan) => {
              const isSelected = selectedPlan === plan.name
              return (
                <article className={`plan-card plan-${plan.tone} ${isSelected ? "selected" : ""}`} key={plan.name}>
                  <div className="plan-card-top">
                    <span className="plan-marker">
                      <Icon name={plan.icon} size={21} />
                    </span>
                    <span className="plan-tier">{plan.label}</span>
                  </div>
                  <h3>{plan.name}</h3>
                  <p className="plan-placeholder">{plan.description}</p>
                  <div className="plan-value">
                    <strong>{plan.price}</strong>
                    <span>{plan.price === "Free" ? "forever" : "per month"}</span>
                  </div>
                  <div className="plan-tokens">
                    <Icon name="activity" size={15} />
                    <span>
                      <strong>{plan.tokens === "0" ? "No tokens" : plan.tokens}</strong>{" "}
                      {plan.tokens === "0" ? "included" : "tokens included"}
                      {"tokenRate" in plan && <small>{plan.tokenRate}</small>}
                    </span>
                  </div>
                  <button type="button" aria-pressed={isSelected} onClick={() => setSelectedPlan(plan.name)}>
                    {isSelected ? (
                      <>
                        <Icon name="check" size={15} /> Selected
                      </>
                    ) : (
                      `Choose ${plan.name}`
                    )}
                  </button>
                </article>
              )
            })}
          </div>
        </section>

        <section className="welcome-closing">
          <div>
            <p className="welcome-section-kicker">YOUR NEXT HIGHLIGHT STARTS HERE</p>
            <h2>
              Spend less time editing.
              <br />
              More time on the game.
            </h2>
          </div>
          <button onClick={onSignUp}>
            Upload your first game <Icon name="arrow" size={17} />
          </button>
        </section>
      </main>

      <footer className="welcome-footer" id="welcome-footer">
        <div className="welcome-footer-main">
          <div>
            <WelcomeLogo />
            <p>AI-powered highlights for players, coaches, and teams that live for the game.</p>
          </div>
          <div className="welcome-footer-links">
            <div>
              <strong>Product</strong>
              <a href="#welcome-product">Overview</a>
              <a href="#welcome-workflow">How it works</a>
              <a href="#pricing">Pricing</a>
            </div>
            <div>
              <strong>Company</strong>
              <a href="#about">About</a>
              <a href="#contact">Contact</a>
              <a href="#careers">Careers</a>
            </div>
            <div>
              <strong>Resources</strong>
              <a href="#help">Help center</a>
              <a href="#privacy">Privacy</a>
              <a href="#terms">Terms</a>
            </div>
          </div>
        </div>
        <div className="welcome-footer-bottom">
          <span>&copy; 2025 HoopAI. All rights reserved.</span>
          <span>BUILT FOR THE GAME</span>
        </div>
      </footer>
    </div>
  )
}
