"""Password change, email change, notification preferences, and profile."""

from __future__ import annotations

from tests.conftest import auth


def test_change_password_requires_current_password(client, make_user):
    _, token = make_user(password="correct-horse-battery")

    wrong = client.post(
        "/auth/password",
        json={"current_password": "not-it", "new_password": "new-horse-battery"},
        headers=auth(token),
    )
    assert wrong.status_code == 401


def test_change_password_then_old_password_stops_working(client, make_user):
    email, token = make_user(password="correct-horse-battery")

    ok = client.post(
        "/auth/password",
        json={"current_password": "correct-horse-battery", "new_password": "new-horse-battery"},
        headers=auth(token),
    )
    assert ok.status_code == 200

    old = client.post("/auth/login", json={"email": email, "password": "correct-horse-battery"})
    assert old.status_code == 401

    new = client.post("/auth/login", json={"email": email, "password": "new-horse-battery"})
    assert new.status_code == 200


def test_change_password_rejects_a_short_new_password(client, make_user):
    _, token = make_user(password="correct-horse-battery")
    resp = client.post(
        "/auth/password",
        json={"current_password": "correct-horse-battery", "new_password": "short"},
        headers=auth(token),
    )
    assert resp.status_code == 422


def test_change_password_requires_a_token(client):
    resp = client.post(
        "/auth/password",
        json={"current_password": "x", "new_password": "new-horse-battery"},
    )
    assert resp.status_code in (401, 403)


def test_change_email_without_outbound_mail_applies_immediately(client, make_user, monkeypatch):
    from backend import config

    monkeypatch.setattr(config, "EMAIL_ENABLED", False)
    email, token = make_user(password="correct-horse-battery")

    resp = client.post(
        "/auth/email",
        json={"new_email": "new-address@example.com", "current_password": "correct-horse-battery"},
        headers=auth(token),
    )
    assert resp.status_code == 200

    old_login = client.post("/auth/login", json={"email": email, "password": "correct-horse-battery"})
    assert old_login.status_code == 401

    new_login = client.post(
        "/auth/login", json={"email": "new-address@example.com", "password": "correct-horse-battery"}
    )
    assert new_login.status_code == 200


def test_change_email_with_outbound_mail_requires_confirmation(client, make_user, monkeypatch):
    from backend import config

    email, token = make_user(password="correct-horse-battery")
    monkeypatch.setattr(config, "EMAIL_ENABLED", True)

    resp = client.post(
        "/auth/email",
        json={"new_email": "pending@example.com", "current_password": "correct-horse-battery"},
        headers=auth(token),
    )
    assert resp.status_code == 200

    # The email has not changed yet — the old one still logs in.
    still_old = client.post("/auth/login", json={"email": email, "password": "correct-horse-battery"})
    assert still_old.status_code == 200


def test_change_email_confirmation_link_applies_the_change(client, make_user, monkeypatch):
    from backend import config
    from backend.database import connection

    email, token = make_user(password="correct-horse-battery")
    monkeypatch.setattr(config, "EMAIL_ENABLED", True)

    client.post(
        "/auth/email",
        json={"new_email": "pending@example.com", "current_password": "correct-horse-battery"},
        headers=auth(token),
    )

    with connection() as conn:
        row = conn.execute(
            "SELECT token FROM verification_tokens WHERE purpose = 'email_change'"
        ).fetchone()
    assert row is not None

    confirm = client.get(f"/auth/email/verify/{row['token']}")
    assert confirm.status_code == 200

    new_login = client.post(
        "/auth/login", json={"email": "pending@example.com", "password": "correct-horse-battery"}
    )
    assert new_login.status_code == 200


def test_change_email_rejects_an_address_already_in_use(client, make_user):
    make_user()  # occupies student1@example.com
    email, token = make_user(password="correct-horse-battery")

    resp = client.post(
        "/auth/email",
        json={"new_email": "student1@example.com", "current_password": "correct-horse-battery"},
        headers=auth(token),
    )
    assert resp.status_code == 409


def test_change_email_requires_current_password(client, make_user):
    _, token = make_user(password="correct-horse-battery")
    resp = client.post(
        "/auth/email",
        json={"new_email": "new@example.com", "current_password": "wrong"},
        headers=auth(token),
    )
    assert resp.status_code == 401


def test_a_signup_verification_token_cannot_confirm_an_email_change(client, monkeypatch):
    """The two kinds of token share a table; `purpose` must keep them apart."""
    from backend import config
    from backend.database import connection

    monkeypatch.setattr(config, "EMAIL_ENABLED", True)
    client.post("/auth/signup", json={"email": "a@example.com", "password": "correct-horse"})

    with connection() as conn:
        row = conn.execute("SELECT token FROM verification_tokens WHERE purpose = 'signup'").fetchone()

    resp = client.get(f"/auth/email/verify/{row['token']}")
    assert resp.status_code == 404


def test_preferences_default_to_sane_values(client, make_user):
    _, token = make_user()
    resp = client.get("/auth/me", headers=auth(token))
    assert resp.status_code == 200
    body = resp.json()
    assert body["notify_analysis_complete"] is True
    assert body["notify_product_tips"] is True
    assert body["notify_auto_download"] is False
    assert body["private_by_default"] is True
    assert body["totp_enabled"] is False


def test_updating_one_preference_does_not_reset_the_others(client, make_user):
    _, token = make_user()

    client.patch("/auth/preferences", json={"notify_product_tips": False}, headers=auth(token))
    resp = client.patch("/auth/preferences", json={"notify_auto_download": True}, headers=auth(token))

    assert resp.status_code == 200
    body = resp.json()
    assert body["notify_product_tips"] is False  # still off from the first call
    assert body["notify_auto_download"] is True
    assert body["notify_analysis_complete"] is True  # untouched default


def test_update_profile(client, make_user):
    _, token = make_user()
    resp = client.patch(
        "/auth/profile", json={"display_name": "Alex", "bio": "Point guard."}, headers=auth(token)
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["display_name"] == "Alex"
    assert body["bio"] == "Point guard."


def test_update_profile_rejects_an_oversized_bio(client, make_user):
    _, token = make_user()
    resp = client.patch("/auth/profile", json={"bio": "x" * 501}, headers=auth(token))
    assert resp.status_code == 422


def test_settings_endpoints_do_not_leak_across_accounts(client, make_user):
    """A token only ever reads/writes the row CurrentUser resolved it to."""
    _, token_a = make_user()
    email_b, token_b = make_user()

    client.patch("/auth/profile", json={"display_name": "Alice"}, headers=auth(token_a))
    resp_b = client.get("/auth/me", headers=auth(token_b))
    assert resp_b.json()["display_name"] is None
    assert resp_b.json()["email"] == email_b
