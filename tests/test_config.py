"""Configuration must refuse to start rather than fall back to a weak default.

This file is why the repository can be public. Every assertion here is "the
process stops" — the alternative, a default signing key, is a published
credential, and a published signing key means anyone can mint a token for any
account.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _import_config_with(env: dict[str, str], expr: str = "c.SECRET_KEY"):
    """Import backend.config in a clean interpreter with exactly this env.

    A subprocess rather than `importlib.reload`, because the settings are read
    once at import and the assertions here are all about what happens *during*
    that import — a reload in this interpreter would be fighting whatever
    conftest.py already put in `os.environ`.
    """
    script = f"import backend.config as c; print({expr})"
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPO_ROOT,
        env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(REPO_ROOT), **env},
        capture_output=True,
        text=True,
    )


def test_a_missing_secret_key_stops_the_process():
    result = _import_config_with({})
    assert result.returncode != 0
    assert "HOOPAI_SECRET_KEY" in result.stderr


def test_a_short_secret_key_stops_the_process():
    result = _import_config_with({"HOOPAI_SECRET_KEY": "x"})
    assert result.returncode != 0
    assert "characters" in result.stderr


def test_an_adequate_secret_key_imports():
    result = _import_config_with({"HOOPAI_SECRET_KEY": "k" * 48})
    assert result.returncode == 0, result.stderr


def test_the_published_literal_is_gone_from_the_source():
    """Belt and braces: grep the tree for the key that was committed.

    The constant was duplicated across auth.py and video.py, so deleting one
    copy and believing the job done is a live failure mode.
    """
    offenders = []
    for path in (REPO_ROOT / "backend").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        # tests/ legitimately references it to prove it is rejected.
        if "hoopai-secret-change-in-production" in text:
            offenders.append(str(path.relative_to(REPO_ROOT)))
    assert offenders == [], f"hardcoded signing key still present in: {offenders}"


def test_cors_is_not_a_wildcard():
    from backend import config

    assert "*" not in config.CORS_ORIGINS


# -- The CORS origin regex ----------------------------------------------------
#
# `_origin_regex` returns the pattern the middleware is actually given, which
# is not the string the environment supplied: it is wrapped in \A(?:...)\Z so
# it can only match a whole origin. These assert that property directly rather
# than through the middleware, deliberately — Starlette matches with
# `re.fullmatch`, which anchors implicitly, so a request-level test cannot tell
# a wrapped pattern from an unwrapped one. The wrap is what makes the anchoring
# true independently of that, and `re.match` below is what demonstrates it.

_KEY = {"HOOPAI_SECRET_KEY": "k" * 48}

ATTACKER_SUFFIX = "https://anything.figma.site.attacker.example"


def _origin_regex_for(value: str) -> str:
    """The effective pattern a fresh process builds from this env value."""
    result = _import_config_with(
        {**_KEY, "HOOPAI_CORS_ORIGIN_REGEX": value}, "c.CORS_ORIGIN_REGEX"
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_no_origin_regex_by_default():
    result = _import_config_with(_KEY, "c.CORS_ORIGIN_REGEX")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "None"


@pytest.mark.parametrize(
    "supplied",
    [
        # Anchored by hand, which is the documented example and the common case.
        r"^https://[a-z0-9-]+\.figma\.site$",
        # Not anchored at all. Accepted — the wrap is what anchors it, so the
        # environment is not required to get this right.
        r"https://[a-z0-9-]+\.figma\.site",
        # Anchored at the start only.
        r"^https://[a-z0-9-]+\.figma\.site",
        # A top-level alternation with one unanchored branch. The branch cannot
        # leak, because the wrap groups the alternation rather than sitting
        # inside one arm of it.
        r"^https://good\.example$|https://[a-z0-9-]+\.figma\.site",
    ],
)
def test_the_effective_pattern_matches_whole_origins_only(supplied):
    effective = _origin_regex_for(supplied)

    # `re.match` rather than `fullmatch` on purpose: `match` anchors only the
    # start, so it is the weaker semantics, and passing under it means the
    # pattern carries its own anchoring instead of borrowing the middleware's.
    assert re.match(effective, "https://thorn-snout-04735436.figma.site")
    assert re.match(effective, ATTACKER_SUFFIX) is None
    assert re.match(effective, "https://thorn-snout-04735436.figma.site\n") is None


def test_a_global_inline_flag_stops_the_process():
    """`(?i)` is legal only at the very start, so wrapping would invalidate it.

    Worth its own error: re's own message ("global flags not at the start of
    the expression") reads like a bug in config.py rather than something to
    change in the environment.
    """
    result = _import_config_with(
        {**_KEY, "HOOPAI_CORS_ORIGIN_REGEX": r"(?i)^https://[a-z0-9-]+\.figma\.site$"},
        "c.CORS_ORIGIN_REGEX",
    )
    assert result.returncode != 0
    assert "(?i:" in result.stderr


def test_an_uncompilable_origin_regex_stops_the_process():
    """Otherwise the first browser request is a 500, long after a green deploy."""
    result = _import_config_with(
        {**_KEY, "HOOPAI_CORS_ORIGIN_REGEX": r"^https://[a-z0-9-\.figma\.site$"},
        "c.CORS_ORIGIN_REGEX",
    )
    assert result.returncode != 0
    assert "HOOPAI_CORS_ORIGIN_REGEX" in result.stderr


@pytest.mark.parametrize(
    "name", ["JOB_WORKERS", "JOB_QUEUE_SIZE", "MAX_UPLOAD_BYTES", "JOB_TIMEOUT_SECONDS"]
)
def test_the_host_protecting_limits_are_finite(name):
    from backend import config

    importlib.reload  # keep the import meaningful to linters
    value = getattr(config, name)
    assert isinstance(value, int) and value >= 0


# -- Outbound email -----------------------------------------------------------
# The key is optional, so what is worth asserting is the three ways it goes
# wrong: absent (fine — the feature is simply off), malformed (stop, because
# the alternative is mail that silently never sends), and committed (never).

_EMAIL_KEY = "re_" + "x" * 20


def test_no_email_key_is_not_an_error():
    """A laptop with no mail provider still has to boot the API."""
    result = _import_config_with(_KEY, "c.RESEND_API_KEY")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "None"


def test_a_well_formed_email_key_is_read():
    result = _import_config_with(
        {**_KEY, "HOOPAI_RESEND_API_KEY": _EMAIL_KEY}, "c.RESEND_API_KEY"
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == _EMAIL_KEY


def test_surrounding_whitespace_is_not_part_of_the_email_key():
    """`.env` files and copy-paste both add trailing spaces; a key with one is
    a 401 from Resend that looks nothing like a configuration problem."""
    result = _import_config_with(
        {**_KEY, "HOOPAI_RESEND_API_KEY": f"  {_EMAIL_KEY}\t"}, "c.RESEND_API_KEY"
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == _EMAIL_KEY


@pytest.mark.parametrize(
    "supplied",
    [
        # A placeholder copied out of .env.example and never filled in.
        "changeme",
        # The case the prefix guard exists for: a value mangled on the way in,
        # so the `re_` is gone. Accepted silently, it fails only at send time.
        "AbCdEfGhNotARealKey",
    ],
)
def test_a_malformed_email_key_stops_the_process(supplied):
    result = _import_config_with(
        {**_KEY, "HOOPAI_RESEND_API_KEY": supplied}, "c.RESEND_API_KEY"
    )
    assert result.returncode != 0
    assert "HOOPAI_RESEND_API_KEY" in result.stderr
    # The value must not be echoed back. A ConfigError goes to stderr and from
    # there into the container log, which is a much more durable place than the
    # shell the value was pasted into.
    assert supplied not in result.stderr


# -- Making the key mandatory -------------------------------------------------
# HOOPAI_REQUIRE_EMAIL exists because "optional" was read by a deploy as
# "omittable", and the resulting API passed every check it had while sending
# nothing. The assertions here are the two halves of that trade: production
# cannot boot without a key, and a laptop still can.


def test_requiring_email_without_a_key_stops_the_process():
    """The whole point. A deploy that forgets the key must not come up."""
    result = _import_config_with(
        {**_KEY, "HOOPAI_REQUIRE_EMAIL": "1"}, "c.RESEND_API_KEY"
    )
    assert result.returncode != 0
    assert "HOOPAI_RESEND_API_KEY" in result.stderr
    # The error has to name the way out, or the next operator under deploy
    # pressure reaches for deleting the check.
    assert "HOOPAI_REQUIRE_EMAIL" in result.stderr


def test_requiring_email_with_a_key_imports():
    result = _import_config_with(
        {**_KEY, "HOOPAI_REQUIRE_EMAIL": "1", "HOOPAI_RESEND_API_KEY": _EMAIL_KEY},
        "c.EMAIL_ENABLED",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"


def test_not_requiring_email_still_boots_without_a_key():
    """The laptop case, stated as a test so that tightening production cannot
    quietly take it away."""
    result = _import_config_with(_KEY, "c.EMAIL_ENABLED")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


@pytest.mark.parametrize("supplied", ["0", "false", "no", "off", "FALSE", "Off"])
def test_the_requirement_can_be_switched_off_by_value(supplied):
    """`HOOPAI_REQUIRE_EMAIL=false` must mean false.

    The naive `bool(os.environ.get(...))` reading makes every one of these
    true, which would flip the flag's meaning for anyone who writes it out
    rather than deleting the line.
    """
    result = _import_config_with(
        {**_KEY, "HOOPAI_REQUIRE_EMAIL": supplied}, "c.REQUIRE_EMAIL"
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


def test_an_unrecognised_flag_value_stops_the_process():
    """Neither reading of a typo is safe to assume: guessing true takes down a
    laptop that has no key, guessing false reinstates the silent failure."""
    result = _import_config_with(
        {**_KEY, "HOOPAI_REQUIRE_EMAIL": "maybe"}, "c.REQUIRE_EMAIL"
    )
    assert result.returncode != 0
    assert "HOOPAI_REQUIRE_EMAIL" in result.stderr


def test_the_example_env_does_not_claim_the_key_is_unread():
    """The outage was caused by a comment, not by code.

    `.env.example` told the operator "Nothing reads it yet: there is no
    mail-sending code in backend/" for as long as that was true, and kept
    telling them after auth.py started reading it — so the deploy that landed
    the feature left the key out on the file's own advice. This asserts the
    sentence is gone; the general rule it stands for is that a new required
    setting and its .env.example entry land in the same commit.
    """
    text = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "Nothing reads it yet" not in text
    # And the variable is present as a live, empty assignment rather than a
    # commented-out suggestion, so that filling it in is an edit and not an
    # act of noticing.
    assert re.search(r"^HOOPAI_RESEND_API_KEY=$", text, re.MULTILINE)


def test_no_resend_key_is_committed_anywhere_in_the_tree():
    """Resend keys look like `re_<base62>` and are easy to paste into a file.

    Same reasoning as the SECRET_KEY grep above, with a worse payload: this
    repository is public, and a send-mail-as-our-domain credential in the
    history is phishing capability that outlives any later deletion.
    """
    # The leading character class is load-bearing: a bare `re_[A-Za-z0-9]+`
    # also matches the middle of an ordinary identifier, and this file is full
    # of names like `..._are_indistinguishable`.
    result = subprocess.run(
        ["git", "grep", "-nIE", r"(^|[^A-Za-z0-9_])re_[A-Za-z0-9_]{12,}"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    # This file is excluded: the literals above are deliberately not keys.
    offenders = [
        line
        for line in result.stdout.splitlines()
        if not line.startswith("tests/test_config.py:")
    ]
    assert offenders == [], "possible Resend key committed:\n" + "\n".join(offenders)
