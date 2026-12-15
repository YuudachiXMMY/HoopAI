// Marks a control whose backend endpoint doesn't exist yet (see CLAUDE.md
// pitfalls — e.g. password change, 2FA, leagues, billing, support chat all
// have no corresponding route in backend/routers/). Shown instead of letting
// the control silently "succeed" with nothing persisted.
export function ComingSoonBadge() {
  return <span className="coming-soon-badge">Coming soon</span>
}
