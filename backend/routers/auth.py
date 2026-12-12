"""Signup, login, and account self-service (password/email/profile/2FA)."""

from __future__ import annotations

import logging
import secrets
import sqlite3
import time
from typing import Literal

import httpx
import pyotp
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr, Field, model_validator

from backend import config
from backend.database import connection
from backend.security import (
    CurrentUser,
    create_token,
    hash_password,
    verify_password,
    waste_time_like_a_real_verify,
)

log = logging.getLogger("hoopai.auth")

router = APIRouter()


class Credentials(BaseModel):
    # EmailStr was imported but unused in the original, and `email` was a plain
    # str — so "not an email" was a valid account name.
    email: EmailStr
    password: str = Field(min_length=config.MIN_PASSWORD_LENGTH, max_length=1024)


class LoginRequest(BaseModel):
    email: EmailStr
    # No min_length on login: rejecting a short password here would tell an
    # attacker their guess was too short to be the real one, and it would lock
    # out any account created before the rule existed.
    password: str = Field(max_length=1024)
    # Second factor, submitted only on the retry after the server has told the
    # client this account needs one. Absent on every other login.
    totp_code: str | None = Field(default=None, max_length=10)


class TokenResponse(BaseModel):
    token: str
    email: str


class VerifyResponse(BaseModel):
    message: str


class AccountInfo(BaseModel):
    email: str
    pending_email: str | None
    display_name: str | None
    bio: str | None
    notify_analysis_complete: bool
    notify_product_tips: bool
    notify_auto_download: bool
    private_by_default: bool
    totp_enabled: bool


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(min_length=config.MIN_PASSWORD_LENGTH, max_length=1024)


class ChangeEmailRequest(BaseModel):
    new_email: EmailStr
    # Email is the account's recovery/login identifier, so changing it is
    # treated like a security action: the current session being valid is not
    # enough, the caller must also prove they still know the password — the
    # same reasoning as _load_owned_job's "unguessable id is a speed bump, not
    # access control" in video.py, applied to a stolen-but-live token instead
    # of a guessed id.
    current_password: str = Field(max_length=1024)


class PreferencesRequest(BaseModel):
    # All optional: this is a partial update (PATCH), so a client flipping one
    # toggle must not silently reset the other three to their field defaults.
    notify_analysis_complete: bool | None = None
    notify_product_tips: bool | None = None
    notify_auto_download: bool | None = None
    private_by_default: bool | None = None

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "PreferencesRequest":
        # `bool | None` exists so an OMITTED field means "leave unchanged" —
        # that's what update_preferences' exclude_unset=True relies on. But
        # the same type also lets a client send the field with value `null`,
        # which is "explicitly set to None," not "omitted." That value then
        # reaches a NOT NULL column and raises a raw sqlite3.IntegrityError
        # (an unhandled 500) instead of a clean 422. Reject it here, where a
        # bad request belongs.
        explicit_nulls = [field for field in self.model_fields_set if getattr(self, field) is None]
        if explicit_nulls:
            raise ValueError(f"{', '.join(explicit_nulls)} cannot be null; omit the field to leave it unchanged.")
        return self


class ProfileRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    bio: str | None = Field(default=None, max_length=500)


class TwoFactorSetupRequest(BaseModel):
    # Password-gated like disable_two_factor: setup overwrites totp_secret and
    # clears totp_enabled unconditionally, so a bare valid token — the thing an
    # attacker might actually have stolen — must not be enough to reach it. A
    # version of this endpoint that skipped this check let anyone holding a
    # live token silently turn an account's 2FA off (and re-enable it under a
    # secret of their own choosing) with no password involved at all.
    current_password: str = Field(max_length=1024)


class TwoFactorSetupResponse(BaseModel):
    secret: str
    provisioning_uri: str


class TwoFactorCodeRequest(BaseModel):
    code: str = Field(max_length=10)


class TwoFactorDisableRequest(BaseModel):
    current_password: str = Field(max_length=1024)


_VERIFICATION_TTL_SECONDS = 24 * 3600  # tokens expire after 24 hours


def _normalise(email: str) -> str:
    return email.strip().lower()


def _send_email(to_email: str, subject: str, body_html: str) -> bool:
    """Send a transactional email via Resend.

    Returns True when the mail was either sent or deliberately skipped because
    no RESEND_API_KEY is configured (see config.EMAIL_ENABLED's docstring —
    that's a documented local-dev tolerance, not a failure). Returns False
    only when a send was actually attempted and did not succeed, so a caller
    where delivery matters (e.g. an email-change confirmation) can tell
    "nothing was sent because mail is off" apart from "mail is on and this one
    failed."
    """
    api_key = config.RESEND_API_KEY
    if not api_key:
        log.warning("RESEND_API_KEY not set — skipping %r email for %s", subject, to_email)
        return True

    try:
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"from": config.EMAIL_FROM, "to": [to_email], "subject": subject, "html": body_html},
            timeout=10.0,
        )
        if resp.status_code >= 400:
            log.error("Resend API error %s: %s", resp.status_code, resp.text)
            return False
        log.info("%r email sent to %s", subject, to_email)
        return True
    except Exception:
        log.exception("failed to send %r email to %s", subject, to_email)
        return False


def _send_verification_email(to_email: str, token: str) -> bool:
    verify_url = f"https://hoopai.ithacateens.com/auth/verify/{token}"
    return _send_email(
        to_email,
        "Verify your HoopAI account",
        (
            f"<p>Welcome to HoopAI!</p>"
            f"<p>Click the link below to verify your email address. "
            f"The link expires in 24 hours.</p>"
            f"<p><a href='{verify_url}'>{verify_url}</a></p>"
        ),
    )


def _send_email_change_email(to_email: str, token: str) -> bool:
    verify_url = f"https://hoopai.ithacateens.com/auth/email/verify/{token}"
    return _send_email(
        to_email,
        "Confirm your new HoopAI email address",
        (
            f"<p>Click the link below to confirm this address as your new HoopAI login email. "
            f"The link expires in 24 hours.</p>"
            f"<p><a href='{verify_url}'>{verify_url}</a></p>"
            f"<p>If you didn't request this, you can ignore this email — your account is unaffected.</p>"
        ),
    )


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(data: Credentials) -> TokenResponse:
    email = _normalise(data.email)

    # Hashed BEFORE the connection is opened. argon2 takes tens of
    # milliseconds and is serialised behind a semaphore, so doing it inside the
    # block would hold an open SQLite connection for the whole wait.
    password_hash = hash_password(data.password)
    verified = 0 if config.EMAIL_ENABLED else 1

    with connection() as conn:
        try:
            cursor = conn.execute(
                "INSERT INTO users (email, password_hash, verified) VALUES (?, ?, ?)",
                (email, password_hash, verified),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="That email is already registered.",
            ) from None

        user_id = cursor.lastrowid
        token = secrets.token_urlsafe(32)
        expires_at = time.time() + _VERIFICATION_TTL_SECONDS
        conn.execute(
            "INSERT INTO verification_tokens (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, user_id, expires_at),
        )

    log.info("signup: user %s", user_id)
    _send_verification_email(email, token)
    return TokenResponse(token=create_token(user_id, email), email=email)


@router.get("/verify/{token}", response_model=VerifyResponse)
def verify_email(token: str) -> VerifyResponse:
    """Confirm a brand-new signup. Scoped to purpose='signup' only — an
    email-change token (same table, different lifecycle in verify_email_change
    below) must not be redeemable here, since the two rows mean different
    things: one marks an account verified, the other replaces its email.
    """
    now = time.time()
    with connection() as conn:
        row = conn.execute(
            "SELECT user_id, expires_at FROM verification_tokens WHERE token = ? AND purpose = 'signup'",
            (token,),
        ).fetchone()

        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid or already-used verification link.")
        if row["expires_at"] < now:
            conn.execute("DELETE FROM verification_tokens WHERE token = ?", (token,))
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="This verification link has expired. Please sign up again.")

        conn.execute("UPDATE users SET verified = 1 WHERE id = ?", (row["user_id"],))
        conn.execute("DELETE FROM verification_tokens WHERE token = ?", (token,))
        log.info("email verified: user %s", row["user_id"])

    return VerifyResponse(message="Email verified. You can now log in.")


_LoginOutcome = Literal["unknown", "unverified", "locked", "wrong-password", "totp-required", "totp-invalid", "ok"]


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest) -> TokenResponse:
    email = _normalise(data.email)
    now = time.time()

    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        # One message for "no such account" and for "wrong password", and (see
        # below) one response time for both.
        #
        # THIS DOES NOT MAKE ACCOUNT ENUMERATION IMPOSSIBLE, only harder here.
        # `/auth/signup` still answers 409 for an address that already exists,
        # which is a cleaner oracle than anything this endpoint leaks — POST a
        # list of firstname.lastname@school.tld and read off the hits. Closing
        # that needs an email-verification step, i.e. a feature rather than a
        # patch; until then, assume an attacker can learn who has an account
        # and note that the per-account lockout below is consequently a
        # targeted denial-of-service primitive against any address they
        # confirm.
        detail="Invalid email or password.",
    )

    # NOTHING IN THIS FUNCTION RAISES INSIDE A `with connection()` BLOCK.
    #
    # `connection()` rolls back on any exception, HTTPException included. The
    # first version of this handler recorded the failed attempt and then raised
    # 401 from inside the block — so every increment and every lockout was
    # rolled back on its way out, and the throttle counted to one forever while
    # looking entirely correct in the source. The tests caught it; reading it
    # did not. Hence: decide inside the block, raise after it has committed.
    outcome: _LoginOutcome
    retry_after: int
    with connection() as conn:
        user = conn.execute(
            """
            SELECT id, email, password_hash, failed_logins, locked_until, verified,
                   totp_enabled, totp_secret
            FROM users WHERE email = ?
            """,
            (email,),
        ).fetchone()

        def _record_failure(failures: int) -> None:
            # Shared by the wrong-password and wrong-totp-code branches: both
            # are "the account holder proved something false," and brute-forcing
            # either one is the same attack the lockout exists to slow down.
            #
            # The request that trips the lock still reports its own outcome
            # ("wrong-password"/"totp-invalid", a 401) rather than "locked" —
            # the account only starts answering 429 on the *next* attempt, once
            # `locked_until` is in the past-vs-future comparison above instead
            # of being the row this UPDATE just wrote.
            locks_now = failures >= config.LOGIN_MAX_FAILURES
            conn.execute(
                "UPDATE users SET failed_logins = ?, locked_until = ? WHERE id = ?",
                (
                    0 if locks_now else failures,
                    now + config.LOGIN_LOCKOUT_SECONDS if locks_now else None,
                    user["id"],
                ),
            )
            if locks_now:
                log.warning("login: account %s locked after %d failures", user["id"], failures)

        if user is None:
            waste_time_like_a_real_verify()
            outcome, retry_after = "unknown", 0
        elif not user["verified"]:
            outcome, retry_after = "unverified", 0
        elif (user["locked_until"] or 0) > now:
            outcome, retry_after = "locked", int(user["locked_until"] - now) + 1
        elif not verify_password(data.password, user["password_hash"]):
            # Per-account, not per-IP. An IP limiter is the wrong tool here:
            # every request arrives via Cloudflare, so the edge sees one source
            # address for the whole internet (see the long note in
            # IthacaServer infrastructure/traefik/dynamic/middlewares.yml).
            # The account is the dimension that is actually observable.
            _record_failure(user["failed_logins"] + 1)
            outcome, retry_after = "wrong-password", 0
        elif user["totp_enabled"] and not data.totp_code:
            # Password was right; this is the expected first response for a
            # 2FA account, not a failure — do not touch failed_logins here, or
            # every normal two-step login would burn one of the ten attempts
            # before the user even sees the code field.
            outcome, retry_after = "totp-required", 0
        elif user["totp_enabled"] and not pyotp.TOTP(user["totp_secret"]).verify(data.totp_code, valid_window=1):
            _record_failure(user["failed_logins"] + 1)
            outcome, retry_after = "totp-invalid", 0
        else:
            conn.execute(
                "UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = ?",
                (user["id"],),
            )
            outcome, retry_after = "ok", 0

    if outcome == "unverified":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email before logging in. Check your inbox for the verification link.",
        )
    if outcome == "locked":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )
    if outcome == "totp-required":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Two-factor authentication code required.",
            # A stable, non-prose signal for the frontend's needsTwoFactorCode
            # to key off of, so a copy edit to `detail` can't silently break
            # the two-step login flow — see frontend/src/api.ts.
            headers={"X-HoopAI-Error": "totp_required"},
        )
    if outcome == "totp-invalid":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid verification code.",
        )
    if outcome != "ok":
        raise invalid

    return TokenResponse(token=create_token(user["id"], user["email"]), email=user["email"])


def _load_user_row(user_id: int, conn) -> sqlite3.Row:
    """Fetch the caller's own row. `user_id` comes from CurrentUser (a verified
    JWT subject), never from the request body, so there is no cross-account
    read here to guard against — unlike video.py's `_load_owned_job`, which
    exists precisely because a job id *does* come from the request.
    """
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        # Only reachable if the account was deleted after the token was
        # issued — tokens are not revoked server-side. A 401 tells the client
        # to drop the dead token rather than retry a 404 forever.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account no longer exists.")
    return row


def _account_info(user: sqlite3.Row, conn) -> AccountInfo:
    """Build the AccountInfo response from a loaded user row. One place for the
    pending-email lookup and field list so a future column, or a fix to the
    pending-email query, only has to change once instead of in get_account,
    update_preferences, and update_profile separately.
    """
    pending = conn.execute(
        "SELECT new_email FROM verification_tokens WHERE user_id = ? AND purpose = 'email_change'",
        (user["id"],),
    ).fetchone()
    return AccountInfo(
        email=user["email"],
        pending_email=pending["new_email"] if pending else None,
        display_name=user["display_name"],
        bio=user["bio"],
        notify_analysis_complete=bool(user["notify_analysis_complete"]),
        notify_product_tips=bool(user["notify_product_tips"]),
        notify_auto_download=bool(user["notify_auto_download"]),
        private_by_default=bool(user["private_by_default"]),
        totp_enabled=bool(user["totp_enabled"]),
    )


def _apply_partial_update(conn, user_id: int, updates: dict) -> None:
    """Shared by update_preferences/update_profile. `updates` keys are always
    Pydantic field names from PreferencesRequest/ProfileRequest, never
    request-controlled strings, so this f-string builds a fixed SQL shape —
    only the bound values are attacker-influenced.
    """
    if not updates:
        return
    assignments = ", ".join(f"{column} = ?" for column in updates)
    conn.execute(f"UPDATE users SET {assignments} WHERE id = ?", (*updates.values(), user_id))


@router.get("/me", response_model=AccountInfo)
def get_account(user_id: CurrentUser) -> AccountInfo:
    with connection() as conn:
        user = _load_user_row(user_id, conn)
        return _account_info(user, conn)


@router.post("/password", response_model=VerifyResponse)
def change_password(data: ChangePasswordRequest, user_id: CurrentUser) -> VerifyResponse:
    # Hashed outside the connection for the same reason as signup: argon2
    # takes tens of milliseconds and would otherwise hold a write lock idle.
    with connection() as conn:
        user = _load_user_row(user_id, conn)
        if not verify_password(data.current_password, user["password_hash"]):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")

    new_hash = hash_password(data.new_password)
    with connection() as conn:
        cursor = conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
        if cursor.rowcount == 0:
            # The account vanished in the window between the password check
            # above and this UPDATE (hashing takes tens of milliseconds and
            # runs outside any connection — see the comment on signup). A
            # 0-row UPDATE must not be reported as a successful password
            # change: that would tell the caller their account is protected
            # by a password that was, in fact, never written anywhere.
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account no longer exists.")

    log.info("password changed: user %s", user_id)
    return VerifyResponse(message="Password updated.")


@router.post("/email", response_model=VerifyResponse)
def request_email_change(data: ChangeEmailRequest, user_id: CurrentUser) -> VerifyResponse:
    new_email = _normalise(data.new_email)

    with connection() as conn:
        user = _load_user_row(user_id, conn)
        if not verify_password(data.current_password, user["password_hash"]):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")

        taken = conn.execute("SELECT id FROM users WHERE email = ?", (new_email,)).fetchone()
        if taken is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That email is already registered.")

        # Without outbound mail there is nothing that can prove the new
        # address belongs to this person, so — same tolerance as signup —
        # apply it immediately rather than leave the account stuck in a
        # pending state no local deploy can ever clear.
        if not config.EMAIL_ENABLED:
            conn.execute("UPDATE users SET email = ? WHERE id = ?", (new_email, user_id))
            log.info("email changed (no outbound mail configured): user %s", user_id)
            return VerifyResponse(message="Email updated.")

        # One pending change at a time: an older token for this user must not
        # go on working once a newer request has superseded it.
        conn.execute("DELETE FROM verification_tokens WHERE user_id = ? AND purpose = 'email_change'", (user_id,))
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO verification_tokens (token, user_id, expires_at, purpose, new_email) VALUES (?, ?, ?, 'email_change', ?)",
            (token, user_id, time.time() + _VERIFICATION_TTL_SECONDS, new_email),
        )

    sent = _send_email_change_email(new_email, token)
    log.info("email change requested: user %s", user_id)
    if not sent:
        # The token row above already committed. Reporting success here would
        # leave the caller waiting on a confirmation link that was never
        # actually sent, with pending_email populated and no way to know
        # anything went wrong until the token quietly expires in 24h. Clean
        # up the token so this doesn't also block a retry via the "one
        # pending change at a time" delete above.
        with connection() as conn:
            conn.execute("DELETE FROM verification_tokens WHERE token = ?", (token,))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not send the confirmation email. Please try again in a moment.",
        )
    return VerifyResponse(message=f"Confirmation link sent to {new_email}.")


@router.get("/email/verify/{token}", response_model=VerifyResponse)
def verify_email_change(token: str) -> VerifyResponse:
    now = time.time()
    with connection() as conn:
        row = conn.execute(
            "SELECT user_id, expires_at, new_email FROM verification_tokens WHERE token = ? AND purpose = 'email_change'",
            (token,),
        ).fetchone()

        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid or already-used confirmation link.")
        if row["expires_at"] < now:
            conn.execute("DELETE FROM verification_tokens WHERE token = ?", (token,))
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="This confirmation link has expired. Please request the change again.")

        try:
            conn.execute("UPDATE users SET email = ? WHERE id = ?", (row["new_email"], row["user_id"]))
        except sqlite3.IntegrityError:
            # Someone else registered or moved to this address while the link
            # was outstanding. Delete the stale token either way — retrying
            # won't make the address free.
            conn.execute("DELETE FROM verification_tokens WHERE token = ?", (token,))
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That email is already registered.") from None

        conn.execute("DELETE FROM verification_tokens WHERE token = ?", (token,))
        log.info("email change confirmed: user %s", row["user_id"])

    return VerifyResponse(message="Email address updated. Log in with your new email.")


@router.patch("/preferences", response_model=AccountInfo)
def update_preferences(data: PreferencesRequest, user_id: CurrentUser) -> AccountInfo:
    updates = data.model_dump(exclude_unset=True)
    with connection() as conn:
        _apply_partial_update(conn, user_id, updates)
        user = _load_user_row(user_id, conn)
        return _account_info(user, conn)


@router.patch("/profile", response_model=AccountInfo)
def update_profile(data: ProfileRequest, user_id: CurrentUser) -> AccountInfo:
    updates = data.model_dump(exclude_unset=True)
    with connection() as conn:
        _apply_partial_update(conn, user_id, updates)
        user = _load_user_row(user_id, conn)
        info = _account_info(user, conn)

    log.info("profile updated: user %s", user_id)
    return info


@router.post("/2fa/setup", response_model=TwoFactorSetupResponse)
def setup_two_factor(data: TwoFactorSetupRequest, user_id: CurrentUser) -> TwoFactorSetupResponse:
    """Generate (or regenerate) a TOTP secret. Not yet enabled — enabling
    happens in /2fa/verify, once the caller has proven they can actually
    produce a code from it. Storing the secret here but leaving totp_enabled
    at 0 means an abandoned setup never locks anyone out: login only checks
    totp_enabled, not whether a secret is present.

    Password-gated for the same reason as disable_two_factor: this
    unconditionally overwrites totp_secret and clears totp_enabled, so a bare
    valid token is not enough to reach it — otherwise a stolen-but-live token
    could silently turn an already-enabled account's 2FA off and reinstall a
    secret the attacker controls, with no password involved at all.
    """
    with connection() as conn:
        user = _load_user_row(user_id, conn)
        if not verify_password(data.current_password, user["password_hash"]):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")

        secret = pyotp.random_base32()
        conn.execute("UPDATE users SET totp_secret = ?, totp_enabled = 0 WHERE id = ?", (secret, user_id))

    uri = pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name="HoopAI")
    return TwoFactorSetupResponse(secret=secret, provisioning_uri=uri)


_TotpVerifyOutcome = Literal["locked", "not-set-up", "invalid", "ok"]


@router.post("/2fa/verify", response_model=VerifyResponse)
def verify_two_factor(data: TwoFactorCodeRequest, user_id: CurrentUser) -> VerifyResponse:
    now = time.time()
    outcome: _TotpVerifyOutcome
    retry_after = 0

    # Same shape as login(): decide inside the block, raise after it has
    # committed, so a lockout UPDATE is never rolled back by the exception
    # that reports it.
    with connection() as conn:
        user = _load_user_row(user_id, conn)

        if (user["totp_verify_locked_until"] or 0) > now:
            outcome, retry_after = "locked", int(user["totp_verify_locked_until"] - now) + 1
        elif not user["totp_secret"]:
            outcome = "not-set-up"
        elif not pyotp.TOTP(user["totp_secret"]).verify(data.code, valid_window=1):
            # Unlike login's TOTP check, an authenticated caller here needs no
            # password to keep guessing — only a live token. Without its own
            # throttle this endpoint allows unlimited 6-digit guesses against
            # whatever secret setup last installed.
            failures = user["totp_verify_failures"] + 1
            locks_now = failures >= config.LOGIN_MAX_FAILURES
            conn.execute(
                "UPDATE users SET totp_verify_failures = ?, totp_verify_locked_until = ? WHERE id = ?",
                (
                    0 if locks_now else failures,
                    now + config.LOGIN_LOCKOUT_SECONDS if locks_now else None,
                    user_id,
                ),
            )
            outcome = "invalid"
        else:
            conn.execute(
                "UPDATE users SET totp_enabled = 1, totp_verify_failures = 0, totp_verify_locked_until = NULL WHERE id = ?",
                (user_id,),
            )
            outcome = "ok"

    if outcome == "locked":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many invalid codes. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )
    if outcome == "not-set-up":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Call /auth/2fa/setup first.")
    if outcome == "invalid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification code.")

    log.info("2FA enabled: user %s", user_id)
    return VerifyResponse(message="Two-factor authentication enabled.")


@router.post("/2fa/disable", response_model=VerifyResponse)
def disable_two_factor(data: TwoFactorDisableRequest, user_id: CurrentUser) -> VerifyResponse:
    # Password-gated like email changes: turning 2FA off is the one action
    # that permanently removes a security control, so a bare valid token
    # (the thing an attacker might actually have stolen) is not enough.
    with connection() as conn:
        user = _load_user_row(user_id, conn)
        if not verify_password(data.current_password, user["password_hash"]):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")

        conn.execute("UPDATE users SET totp_enabled = 0, totp_secret = NULL WHERE id = ?", (user_id,))

    log.info("2FA disabled: user %s", user_id)
    return VerifyResponse(message="Two-factor authentication disabled.")
