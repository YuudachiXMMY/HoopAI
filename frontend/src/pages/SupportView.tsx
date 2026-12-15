import { useState } from "react"
import { ComingSoonBadge } from "../components/ComingSoon"
import { EmptyState } from "../components/EmptyState"
import { Icon } from "../icons"

const supportFaqs = [
  {
    question: "How long does game analysis take?",
    answer:
      "Roughly as long as the video itself, often longer — a 5-minute game can take 10+ minutes. HoopAI processes one video at a time, so check back rather than waiting on the page.",
    category: "Processing",
  },
  {
    question: "What video formats can I upload?",
    answer: "MP4, MOV, M4V, AVI, MKV, or WEBM, up to 512 MB. Files under 1 KB are rejected as empty.",
    category: "Uploads",
  },
  {
    question: "Can I edit an automatically created highlight?",
    answer:
      "Not yet — trimming or relabeling clips in HoopAI isn't available. You can download any clip and edit it yourself.",
    category: "Highlights",
  },
  {
    question: "Why is my upload stuck as \"pending\"?",
    answer:
      "HoopAI processes one video at a time; \"pending\" means other uploads are ahead of yours in the queue. If uploads fail outright, you may have hit the 50-video storage limit.",
    category: "Troubleshooting",
  },
  {
    question: "How do I manage or change my plan?",
    answer: "Billing isn't live yet — every account runs on the same free tier for now.",
    category: "Billing",
  },
]

export function SupportView({ email: _email }: { email: string }) {
  const [faqSearch, setFaqSearch] = useState("")
  const [openFaq, setOpenFaq] = useState<number | null>(0)

  const filteredFaqs = supportFaqs.filter((faq) =>
    `${faq.question} ${faq.answer} ${faq.category}`.toLowerCase().includes(faqSearch.toLowerCase()),
  )

  return (
    <div className="support-page">
      <header className="support-hero">
        <div className="support-hero-copy">
          <p className="eyebrow">HOOPAI SUPPORT</p>
          <h1>How can we help?</h1>
          <p>Find quick answers below. Live chat with the HoopAI team is coming soon.</p>
          <label className="support-search">
            <Icon name="search" size={18} />
            <input
              type="search"
              value={faqSearch}
              onChange={(event) => setFaqSearch(event.target.value)}
              placeholder="Search questions, uploads, billing..."
              aria-label="Search frequently asked questions"
            />
          </label>
        </div>
      </header>

      <div className="support-layout">
        <section className="faq-section" aria-labelledby="faq-title">
          <div className="support-section-heading">
            <div>
              <p className="eyebrow accent">QUICK ANSWERS</p>
              <h2 id="faq-title">Frequently asked questions</h2>
            </div>
            <span>{filteredFaqs.length} articles</span>
          </div>
          <div className="faq-list">
            {filteredFaqs.map((faq) => {
              const originalIndex = supportFaqs.indexOf(faq)
              const isOpen = openFaq === originalIndex
              return (
                <article className={`faq-item ${isOpen ? "open" : ""}`} key={faq.question}>
                  <button type="button" aria-expanded={isOpen} onClick={() => setOpenFaq(isOpen ? null : originalIndex)}>
                    <span className="faq-category">{faq.category}</span>
                    <strong>{faq.question}</strong>
                    <span className="faq-toggle" aria-hidden="true">
                      {isOpen ? "−" : "+"}
                    </span>
                  </button>
                  {isOpen && <p>{faq.answer}</p>}
                </article>
              )
            })}
            {!filteredFaqs.length && (
              <EmptyState
                className="faq-empty"
                icon="search"
                iconSize={21}
                title="No matching answers"
                description="Try another search term."
              />
            )}
          </div>
        </section>

        <aside className="support-contact" data-coming-soon>
          <p className="eyebrow light">STILL NEED HELP?</p>
          <h2>Talk to the team</h2>
          <p>Live chat isn't available yet.</p>
          <button type="button" disabled>
            <Icon name="help" size={17} />
            Start a conversation
            <ComingSoonBadge />
          </button>
        </aside>
      </div>
    </div>
  )
}
