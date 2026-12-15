import axios from "axios"
import type { ClipInfo, GameSummary, JobResult } from "./types"

const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.DEV ? "/hoopai-api" : "https://hoopai.ithacateens.com")

export const api = axios.create({ baseURL: apiBaseUrl })

const TOKEN_KEY = "token"

export function getAuthToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function clearAuthToken() {
  localStorage.removeItem(TOKEN_KEY)
}

// Every request goes through this instance, so attaching the header here
// (rather than per call-site, as upload was the only one doing before) means
// a request can never go out missing it just because a call-site forgot.
api.interceptors.request.use((config) => {
  const token = getAuthToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// A 401 means this token is dead (expired, revoked, secret rotated) no
// matter which call site hit it — useJobs' polling, an upload, anything.
// Clearing it and broadcasting here, once, means every call site's own
// catch block can stay a plain error-display concern instead of each
// needing its own "and also check for 401" branch.
export const UNAUTHORIZED_EVENT = "hoopai:unauthorized"

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      clearAuthToken()
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
    }
    return Promise.reject(error)
  },
)

// Mirrors backend.routers.auth.TokenResponse exactly: both fields are
// always present on a successful /auth/login or /auth/signup response.
type AuthResponse = {
  token: string
  email: string
}

type ApiErrorData = {
  detail?: string | Array<{ msg?: string }>
  message?: string
}

function getRequestUrl(baseURL?: string, path?: string) {
  if (!baseURL && !path) return ""

  try {
    return new URL(path ?? "", baseURL).toString()
  } catch {
    return `${baseURL ?? ""}${path ?? ""}`
  }
}

export function storeAuthToken(data: AuthResponse) {
  // `data` crossed a network boundary — the type above states the normal
  // contract, but this guard is what actually enforces it against a server
  // that (bug, version skew) didn't honor it.
  if (!data.token) {
    throw new Error("The server did not return an authentication token.")
  }

  localStorage.setItem(TOKEN_KEY, data.token)
}

export function isApiStatus(error: unknown, status: number) {
  return axios.isAxiosError(error) && error.response?.status === status
}

// Extracts a user-facing message from the various shapes an Axios error can
// take: a FastAPI string `detail`, a 422 validation `detail` array, a plain
// `message` field, or no response at all (network failure) — falling back
// to `fallback` only once none of those apply.
export function getApiError(error: unknown, fallback: string) {
  if (axios.isAxiosError<ApiErrorData>(error)) {
    const detail = error.response?.data?.detail
    const requestUrl = getRequestUrl(error.config?.baseURL, error.config?.url)
    const withRequestUrl = (message: string) =>
      requestUrl ? `${message} Request URL: ${requestUrl}` : message

    if (typeof detail === "string") return withRequestUrl(detail)
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item) => item.msg)
        .filter((message): message is string => Boolean(message))
      if (messages.length) return withRequestUrl(messages.join(" "))
    }
    if (error.response?.data?.message) {
      return withRequestUrl(error.response.data.message)
    }
    if (!error.response) {
      const message = error.code
        ? `${error.message} (${error.code})`
        : error.message
      return withRequestUrl(message)
    }

    return withRequestUrl(fallback)
  }

  if (error instanceof Error && error.message) return error.message
  return fallback
}

// Reads the `email`/`exp` claims out of a JWT for display and expiry checks
// ONLY. This does not verify the signature (the browser has no SECRET_KEY to
// verify it with) — it is not a trust boundary. Every request is still
// authorized server-side by backend.security.decode_token on each call; a
// forged payload here would just show the wrong email, not grant anything.
function decodeJwtPayload(token: string): { email?: string; exp?: number } | null {
  const segment = token.split(".")[1]
  if (!segment) return null
  try {
    const normalized = segment.replace(/-/g, "+").replace(/_/g, "/")
    return JSON.parse(atob(normalized))
  } catch {
    return null
  }
}

// Display/session-restore only — see decodeJwtPayload above for why this is
// not a trust boundary.
export function getAuthUserEmail(): string | null {
  const token = getAuthToken()
  if (!token) return null
  return decodeJwtPayload(token)?.email ?? null
}

// Fallback shown until the account has a real display_name set (the column
// is nullable, and every signup starts out without one) — derived from the
// one field that's guaranteed to exist.
export function displayNameFromEmail(email: string): string {
  const local = email.split("@")[0] ?? email
  const words = local
    .split(/[._-]+/)
    .filter(Boolean)
    .map((part) => part[0]!.toUpperCase() + part.slice(1))
  return words.length ? words.join(" ") : email
}

// Local-clock check only — see decodeJwtPayload above for why this is not a
// trust boundary; the server independently rejects an actually-dead token.
export function isTokenExpired(token: string): boolean {
  const payload = decodeJwtPayload(token)
  if (!payload?.exp) return true
  return Date.now() >= payload.exp * 1000
}

// Mirrors backend.routers.auth.AccountInfo exactly.
export type AccountInfo = {
  email: string
  pending_email: string | null
  display_name: string | null
  bio: string | null
  notify_analysis_complete: boolean
  notify_product_tips: boolean
  notify_auto_download: boolean
  private_by_default: boolean
  totp_enabled: boolean
}

export async function getAccount(): Promise<AccountInfo> {
  const response = await api.get<AccountInfo>("/auth/me")
  return response.data
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  await api.post("/auth/password", { current_password: currentPassword, new_password: newPassword })
}

export async function requestEmailChange(newEmail: string, currentPassword: string): Promise<string> {
  const response = await api.post<{ message: string }>("/auth/email", {
    new_email: newEmail,
    current_password: currentPassword,
  })
  return response.data.message
}

export async function updatePreferences(
  patch: Partial<
    Pick<
      AccountInfo,
      "notify_analysis_complete" | "notify_product_tips" | "notify_auto_download" | "private_by_default"
    >
  >,
): Promise<AccountInfo> {
  const response = await api.patch<AccountInfo>("/auth/preferences", patch)
  return response.data
}

// `string | null` on both fields, not just `string`, because the backend's
// ProfileRequest accepts `str | None` over nullable columns — sending `null`
// is the real mechanism for clearing display_name/bio back to unset, a
// different persisted state than an empty string.
export async function updateProfile(patch: { display_name?: string | null; bio?: string | null }): Promise<AccountInfo> {
  const response = await api.patch<AccountInfo>("/auth/profile", patch)
  return response.data
}

export async function setupTwoFactor(currentPassword: string): Promise<{ secret: string; provisioning_uri: string }> {
  const response = await api.post<{ secret: string; provisioning_uri: string }>("/auth/2fa/setup", {
    current_password: currentPassword,
  })
  return response.data
}

export async function verifyTwoFactor(code: string): Promise<void> {
  await api.post("/auth/2fa/verify", { code })
}

export async function disableTwoFactor(currentPassword: string): Promise<void> {
  await api.post("/auth/2fa/disable", { current_password: currentPassword })
}

// Second argument is only sent on the retry after the server has asked for
// it (see LoginPage) — login() with it omitted is indistinguishable from the
// current single-step flow for every account that has not turned 2FA on.
export async function login(
  email: string,
  password: string,
  totpCode?: string,
): Promise<{ token: string; email: string }> {
  const response = await api.post<{ token: string; email: string }>("/auth/login", {
    email,
    password,
    ...(totpCode ? { totp_code: totpCode } : {}),
  })
  return response.data
}

// The backend answers a 2FA account's first login attempt with a 401 and an
// `X-HoopAI-Error: totp_required` header (backend/routers/auth.py's
// "totp-required" outcome), rather than a different status code, so that an
// account with no 2FA configured sees no change in behaviour at all. Keying
// off this header rather than the human-readable `detail` string means a
// copy edit to that message can't silently desync the two sides and break
// the two-step login flow.
export function needsTwoFactorCode(error: unknown): boolean {
  return (
    isApiStatus(error, 401) &&
    axios.isAxiosError(error) &&
    error.response?.headers?.["x-hoopai-error"] === "totp_required"
  )
}

export async function uploadVideo(file: File): Promise<{ job_id: string; status: string }> {
  const form = new FormData()
  form.append("file", file)
  const response = await api.post("/video/upload", form)
  return response.data
}

export async function listJobs(): Promise<JobResult[]> {
  const response = await api.get<JobResult[]>("/video/jobs")
  return response.data
}

export async function getJobResult(jobId: string): Promise<JobResult> {
  const response = await api.get<JobResult>(`/video/results/${jobId}`)
  return response.data
}

async function fetchClipBlob(jobId: string, clipName: string): Promise<Blob> {
  const response = await api.get(
    `/video/results/${jobId}/clips/${encodeURIComponent(clipName)}`,
    { responseType: "blob" },
  )
  return response.data
}

// `<video src>`/`<a href>` can't carry an Authorization header, and this API
// authenticates with one instead of a cookie — so playback and download both
// have to fetch the bytes through axios first and hand the player/anchor an
// object URL instead of the real endpoint.
export async function fetchClipObjectUrl(jobId: string, clipName: string): Promise<string> {
  const blob = await fetchClipBlob(jobId, clipName)
  return URL.createObjectURL(blob)
}

export async function downloadClip(jobId: string, clipName: string): Promise<void> {
  const url = await fetchClipObjectUrl(jobId, clipName)
  try {
    const link = document.createElement("a")
    link.href = url
    link.download = clipName
    document.body.appendChild(link)
    link.click()
    link.remove()
  } finally {
    URL.revokeObjectURL(url)
  }
}

export async function renameClip(clipId: string, displayName: string): Promise<ClipInfo> {
  const response = await api.patch<ClipInfo>(`/video/clips/${encodeURIComponent(clipId)}`, {
    display_name: displayName,
  })
  return response.data
}

export async function listGames(): Promise<GameSummary[]> {
  const response = await api.get<GameSummary[]>("/video/games")
  return response.data
}

export async function mergeGames(jobIds: string[]): Promise<GameSummary> {
  const response = await api.post<GameSummary>("/video/games/merge", { job_ids: jobIds })
  return response.data
}

// Omitting `jobIds` dissolves the whole group; passing it detaches only those
// videos and leaves the rest merged. See backend.routers.video.split_game.
export async function splitGame(gameId: string, jobIds?: string[]): Promise<GameSummary[]> {
  const response = await api.post<GameSummary[]>(
    `/video/games/${encodeURIComponent(gameId)}/split`,
    jobIds ? { job_ids: jobIds } : {},
  )
  return response.data
}
