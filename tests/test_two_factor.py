"""TOTP-based two-factor authentication: setup, enable, login, disable."""

from __future__ import annotations
from urllib.parse import quote

import pyotp

from tests.conftest import auth


def _enroll(client, token: str, password: str = "correct-horse-battery") -> pyotp.TOTP:
    setup = client.post("/auth/2fa/setup", json={"current_password": password}, headers=auth(token))
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    totp = pyotp.TOTP(secret)
    verify = client.post("/auth/2fa/verify", json={"code": totp.now()}, headers=auth(token))
    assert verify.status_code == 200
    return totp


def test_setup_returns_a_provisioning_uri_for_the_account_email(client, make_user):
    email, token = make_user()
    resp = client.post("/auth/2fa/setup", json={"current_password": "correct-horse-battery"}, headers=auth(token))
    assert resp.status_code == 200
    assert quote(email, safe="") in resp.json()["provisioning_uri"]


def test_setup_requires_the_current_password(client, make_user):
    _, token = make_user(password="correct-horse-battery")
    resp = client.post("/auth/2fa/setup", json={"current_password": "wrong"}, headers=auth(token))
    assert resp.status_code == 400


def test_setup_is_rejected_without_a_password_field(client, make_user):
    _, token = make_user()
    resp = client.post("/auth/2fa/setup", json={}, headers=auth(token))
    assert resp.status_code == 422


def test_rerunning_setup_on_an_enrolled_account_cannot_silently_disable_2fa(client, make_user):
    """The bug this guards against: /2fa/setup used to take no password at
    all, so any valid bearer token could reset totp_secret and clear
    totp_enabled on an already-protected account — a full 2FA takeover
    primitive. A wrong password must leave the account's 2FA untouched."""
    _, token = make_user(password="correct-horse-battery")
    _enroll(client, token)

    wrong = client.post("/auth/2fa/setup", json={"current_password": "wrong"}, headers=auth(token))
    assert wrong.status_code == 400
    assert client.get("/auth/me", headers=auth(token)).json()["totp_enabled"] is True

    # The correct password is still allowed to re-issue a secret, but (same
    # as first-time setup) the account isn't considered 2FA-enabled again
    # until /2fa/verify proves the caller can produce a code from it.
    ok = client.post("/auth/2fa/setup", json={"current_password": "correct-horse-battery"}, headers=auth(token))
    assert ok.status_code == 200
    assert client.get("/auth/me", headers=auth(token)).json()["totp_enabled"] is False


def test_verify_without_setup_is_rejected(client, make_user):
    _, token = make_user()
    resp = client.post("/auth/2fa/verify", json={"code": "000000"}, headers=auth(token))
    assert resp.status_code == 400


def test_verify_with_a_wrong_code_does_not_enable_it(client, make_user):
    _, token = make_user()
    client.post("/auth/2fa/setup", json={"current_password": "correct-horse-battery"}, headers=auth(token))
    resp = client.post("/auth/2fa/verify", json={"code": "000000"}, headers=auth(token))
    # 400, not 401 — the session is fine, only the submitted code was wrong;
    # a 401 here would trip the frontend's global dead-token interceptor.
    assert resp.status_code == 400
    assert client.get("/auth/me", headers=auth(token)).json()["totp_enabled"] is False


def test_repeated_wrong_verify_codes_eventually_lock_out_verify(client, make_user, monkeypatch):
    """/2fa/verify has no password gate (only a live token), so unlike login's
    TOTP check it needs its own brute-force throttle."""
    from backend import config

    monkeypatch.setattr(config, "LOGIN_MAX_FAILURES", 3)
    _, token = make_user(password="correct-horse-battery")
    client.post("/auth/2fa/setup", json={"current_password": "correct-horse-battery"}, headers=auth(token))

    for _ in range(3):
        resp = client.post("/auth/2fa/verify", json={"code": "000000"}, headers=auth(token))
        assert resp.status_code == 400

    locked = client.post("/auth/2fa/verify", json={"code": "000000"}, headers=auth(token))
    assert locked.status_code == 429


def test_two_factor_state_does_not_leak_across_accounts(client, make_user):
    _, token_a = make_user(password="correct-horse-battery")
    _, token_b = make_user()

    _enroll(client, token_a)

    assert client.get("/auth/me", headers=auth(token_b)).json()["totp_enabled"] is False
    assert client.get("/auth/me", headers=auth(token_a)).json()["totp_enabled"] is True


def test_enabling_2fa_then_logging_in_requires_a_code(client, make_user):
    email, token = make_user(password="correct-horse-battery")
    _enroll(client, token)

    first = client.post("/auth/login", json={"email": email, "password": "correct-horse-battery"})
    assert first.status_code == 401
    assert "code" in first.json()["detail"].lower()


def test_logging_in_with_the_correct_code_succeeds(client, make_user):
    email, token = make_user(password="correct-horse-battery")
    totp = _enroll(client, token)

    resp = client.post(
        "/auth/login",
        json={"email": email, "password": "correct-horse-battery", "totp_code": totp.now()},
    )
    assert resp.status_code == 200
    assert resp.json()["token"]


def test_logging_in_with_the_wrong_code_fails(client, make_user):
    email, token = make_user(password="correct-horse-battery")
    _enroll(client, token)

    resp = client.post(
        "/auth/login",
        json={"email": email, "password": "correct-horse-battery", "totp_code": "000000"},
    )
    assert resp.status_code == 401


def test_a_missing_totp_code_does_not_count_against_the_lockout(client, make_user, monkeypatch):
    """The expected first response for a 2FA account must not spend a retry."""
    from backend import config

    monkeypatch.setattr(config, "LOGIN_MAX_FAILURES", 3)
    email, token = make_user(password="correct-horse-battery")
    totp = _enroll(client, token)

    for _ in range(5):
        resp = client.post("/auth/login", json={"email": email, "password": "correct-horse-battery"})
        assert resp.status_code == 401

    # Still not locked — a real code should work right after.
    ok = client.post(
        "/auth/login",
        json={"email": email, "password": "correct-horse-battery", "totp_code": totp.now()},
    )
    assert ok.status_code == 200


def test_wrong_totp_codes_eventually_lock_the_account(client, make_user, monkeypatch):
    from backend import config

    monkeypatch.setattr(config, "LOGIN_MAX_FAILURES", 3)
    email, token = make_user(password="correct-horse-battery")
    _enroll(client, token)

    for _ in range(3):
        assert client.post(
            "/auth/login",
            json={"email": email, "password": "correct-horse-battery", "totp_code": "000000"},
        ).status_code == 401

    locked = client.post(
        "/auth/login",
        json={"email": email, "password": "correct-horse-battery", "totp_code": "000000"},
    )
    assert locked.status_code == 429


def test_disable_requires_the_current_password(client, make_user):
    _, token = make_user(password="correct-horse-battery")
    _enroll(client, token)

    resp = client.post("/auth/2fa/disable", json={"current_password": "wrong"}, headers=auth(token))
    assert resp.status_code == 400
    assert client.get("/auth/me", headers=auth(token)).json()["totp_enabled"] is True


def test_disable_turns_it_off(client, make_user):
    email, token = make_user(password="correct-horse-battery")
    _enroll(client, token)

    resp = client.post(
        "/auth/2fa/disable", json={"current_password": "correct-horse-battery"}, headers=auth(token)
    )
    assert resp.status_code == 200
    assert client.get("/auth/me", headers=auth(token)).json()["totp_enabled"] is False

    # Login no longer needs a code.
    plain = client.post("/auth/login", json={"email": email, "password": "correct-horse-battery"})
    assert plain.status_code == 200
