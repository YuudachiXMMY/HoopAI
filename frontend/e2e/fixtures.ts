import type { Route } from "@playwright/test"

// Shared by every spec that needs a logged-in session or a JSON-mocked
// backend route. Pulled out of individual spec files after `fakeJwt` drifted
// between two near-identical copies (different signature placeholder, one
// inlined into a template literal) with no behavioral reason for the
// difference — see git history on this file for the two originals.

// Mirrors backend.security.create_token's payload shape closely enough for
// src/api.ts's decodeJwtPayload (which never checks the signature — see its
// own comment on why that's not a trust boundary). The signature segment is
// deliberately garbage: nothing on the client ever verifies it.
export function fakeJwt(email: string): string {
  const base64url = (value: object) => Buffer.from(JSON.stringify(value)).toString("base64url")
  const header = base64url({ alg: "HS256", typ: "JWT" })
  const now = Math.floor(Date.now() / 1000)
  const payload = base64url({ sub: "1", email, iat: now, exp: now + 3600 })
  return `${header}.${payload}.not-a-real-signature`
}

export function json(route: Route, status: number, body: unknown) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) })
}
