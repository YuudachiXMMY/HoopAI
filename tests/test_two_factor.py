"""TOTP-based two-factor authentication: setup, enable, login, disable."""

from __future__ import annotations
from urllib.parse import quote

import pyotp

from tests.conftest import auth


def _enroll(client, token: str) -> pyotp.TOTP:
    setup = client.post("/auth/2fa/setup", headers=auth(token))
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    totp = pyotp.TOTP(secret)
    verify = client.post("/auth/2fa/verify", json={"code": totp.now()}, headers=auth(token))
    assert verify.status_code == 200
    return totp


def test_setup_returns_a_provisioning_uri_for_the_account_email(client, make_user):
    email, token = make_user()
    resp = client.post("/auth/2fa/setup", headers=auth(token))
    assert resp.status_code == 200
    assert quote(email, safe="") in resp.json()["provisioning_uri"]


def test_verify_without_setup_is_rejected(client, make_user):
    _, token = make_user()
    resp = client.post("/auth/2fa/verify", json={"code": "000000"}, headers=auth(token))
    assert resp.status_code == 400


def test_verify_with_a_wrong_code_does_not_enable_it(client, make_user):
    _, token = make_user()
    client.post("/auth/2fa/setup", headers=auth(token))
    resp = client.post("/auth/2fa/verify", json={"code": "000000"}, headers=auth(token))
    assert resp.status_code == 401
    assert client.get("/auth/me", headers=auth(token)).json()["totp_enabled"] is False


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
    assert resp.status_code == 401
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
