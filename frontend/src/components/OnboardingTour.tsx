import { useEffect, useState } from "react"
import { Icon } from "../icons"

type TourStep = {
  target: string
  title: string
  description: string
}

type TourRect = {
  top: number
  right: number
  bottom: number
  left: number
  width: number
  height: number
}

function TourSpotlight({ rect }: { rect: TourRect }) {
  return (
    <div
      className="tour-spotlight"
      style={{
        top: rect.top - 8,
        left: rect.left - 8,
        width: rect.width + 16,
        height: rect.height + 16,
      }}
    />
  )
}

function TourArrow({
  rect,
  tooltip,
}: {
  rect: TourRect
  tooltip: { top: number; left: number; width: number; placement: "above" | "below" }
}) {
  const targetX = rect.left + rect.width / 2
  const targetY = tooltip.placement === "below" ? rect.bottom + 7 : rect.top - 7
  const cardX = tooltip.left + tooltip.width / 2
  const cardY = tooltip.placement === "below" ? tooltip.top : tooltip.top + 220
  const bendY = cardY + (targetY - cardY) / 2

  return (
    <svg className="tour-arrow" aria-hidden="true">
      <defs>
        <marker id="tour-arrowhead" markerHeight="8" markerWidth="8" orient="auto" refX="7" refY="4">
          <path d="M0 0 8 4 0 8Z" />
        </marker>
      </defs>
      <path
        d={`M ${cardX} ${cardY} C ${cardX} ${bendY}, ${targetX} ${bendY}, ${targetX} ${targetY}`}
        markerEnd="url(#tour-arrowhead)"
      />
    </svg>
  )
}

function TourTooltip({
  step,
  stepIndex,
  stepCount,
  position,
  onNext,
  onSkip,
}: {
  step: TourStep
  stepIndex: number
  stepCount: number
  position: { top: number; left: number; width: number }
  onNext: () => void
  onSkip: () => void
}) {
  const isLast = stepIndex === stepCount - 1

  return (
    <section className="tour-tooltip" role="dialog" aria-modal="true" aria-labelledby="tour-title" style={position}>
      <button className="tour-skip" type="button" onClick={onSkip}>
        Skip
      </button>
      <p className="tour-kicker">QUICK TOUR</p>
      <h2 id="tour-title">{step.title}</h2>
      <p className="tour-description">{step.description}</p>
      <div className="tour-footer">
        <div>
          <span className="tour-count">
            {stepIndex + 1} of {stepCount}
          </span>
          <span className="tour-dots" aria-hidden="true">
            {Array.from({ length: stepCount }, (_, index) => (
              <i className={index === stepIndex ? "active" : ""} key={index} />
            ))}
          </span>
        </div>
        <button className="tour-next" type="button" onClick={onNext}>
          {isLast ? "Start creating" : "Next"}
          <Icon name={isLast ? "check" : "arrow"} size={15} />
        </button>
      </div>
    </section>
  )
}

export function OnboardingTour({ onDismiss }: { onDismiss: () => void }) {
  const steps: TourStep[] = [
    {
      target: "upload",
      title: "Upload your first game",
      description: "Choose footage from your phone or camera to get started.",
    },
    {
      target: "stats",
      title: "See your results",
      description: "Games, highlights, and time saved stay easy to understand.",
    },
    {
      target: "activity",
      title: "Keep every game organized",
      description: "Your latest footage and completed analyses stay together here.",
    },
    {
      target: "highlights",
      title: "Open your highlights",
      description: "Open Highlights anytime to review, export, and share your best moments.",
    },
    {
      target: "footage",
      title: "You're ready to create",
      description: "Your original games stay organized in Game Footage whenever you need them.",
    },
  ]
  const [stepIndex, setStepIndex] = useState(0)
  const [rect, setRect] = useState<TourRect | null>(null)

  useEffect(() => {
    let settleTimer = 0

    const findTarget = () =>
      Array.from(document.querySelectorAll<HTMLElement>(`[data-tour="${steps[stepIndex].target}"]`)).find(
        (element) => {
          const bounds = element.getBoundingClientRect()
          return bounds.width > 0 && bounds.height > 0
        },
      )

    const measure = () => {
      const target = findTarget()
      if (!target) return
      const bounds = target.getBoundingClientRect()
      setRect({
        top: bounds.top,
        right: bounds.right,
        bottom: bounds.bottom,
        left: bounds.left,
        width: bounds.width,
        height: bounds.height,
      })
    }

    const target = findTarget()
    target?.scrollIntoView({ behavior: "smooth", block: "center" })
    measure()
    settleTimer = window.setTimeout(measure, 350)
    window.addEventListener("resize", measure)
    window.addEventListener("scroll", measure, true)

    return () => {
      window.clearTimeout(settleTimer)
      window.removeEventListener("resize", measure)
      window.removeEventListener("scroll", measure, true)
    }
  }, [stepIndex])

  if (!rect) return null

  const tooltipWidth = Math.min(340, window.innerWidth - 32)
  const tooltipHeight = 220
  const canFitBelow = window.innerHeight - rect.bottom > tooltipHeight + 42
  const placement: "above" | "below" = canFitBelow || rect.top < tooltipHeight + 42 ? "below" : "above"
  const tooltipTop =
    placement === "below"
      ? Math.min(rect.bottom + 34, window.innerHeight - tooltipHeight - 16)
      : Math.max(16, rect.top - tooltipHeight - 34)
  const tooltipLeft = Math.min(
    Math.max(16, rect.left + rect.width / 2 - tooltipWidth / 2),
    window.innerWidth - tooltipWidth - 16,
  )
  const tooltip = { top: tooltipTop, left: tooltipLeft, width: tooltipWidth, placement }

  const next = () => {
    if (stepIndex === steps.length - 1) {
      onDismiss()
      return
    }
    setRect(null)
    setStepIndex((current) => current + 1)
  }

  return (
    <div className="tour-layer">
      <TourSpotlight rect={rect} />
      <TourArrow rect={rect} tooltip={tooltip} />
      <TourTooltip
        step={steps[stepIndex]}
        stepIndex={stepIndex}
        stepCount={steps.length}
        position={{ top: tooltip.top, left: tooltip.left, width: tooltip.width }}
        onNext={next}
        onSkip={onDismiss}
      />
    </div>
  )
}
