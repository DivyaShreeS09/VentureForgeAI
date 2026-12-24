"""Registration, sessions, CSRF, lockout, recovery and account lifecycle."""

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Lock

import pytest
from app.core import security
from app.core.config import settings
from app.models.user import AuditEvent, AuthSession, User
from app.services import rate_limit
from app.services.auth_service import utcnow
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_support import TEST_PASSWORD

API = "/api/v1/auth"


def _register(client, email="ada@example.com", **overrides):
    payload = {
        "email": email,
        "password": TEST_PASSWORD,
        "display_name": "Ada",
        "age_group": "adult",
    }
    payload.update(overrides)
    return client.post(f"{API}/register", json=payload)


def _csrf(response) -> dict:
    return {"X-CSRF-Token": response.json()["csrf_token"]}


# --- password primitives -------------------------------------------------------------


def test_password_hash_is_salted_and_verifiable():
    first = security.hash_password("Correct-Horse-9")
    second = security.hash_password("Correct-Horse-9")
    assert first != second
    assert first.startswith("scrypt$")
    assert "Correct-Horse-9" not in first
    assert security.verify_password("Correct-Horse-9", first)
    assert not security.verify_password("correct-horse-9", first)


def test_few_password_checks_run_at_once(monkeypatch):
    """Each one needs 64 MB: fifteen sign-ins together once took the public server down."""
    running, most, lock = 0, 0, Lock()

    def slow(*_, **__):
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.02)
        with lock:
            running -= 1
        return b"x" * 32

    monkeypatch.setattr(security.hashlib, "scrypt", slow)
    with ThreadPoolExecutor(12) as pool:
        assert (
            len(list(pool.map(security.hash_password, ["Correct-Horse-9"] * 12))) == 12
        )
    assert most == 2


@pytest.mark.parametrize("stored", ["", "plain", "scrypt$x$y", "md5$1$2$3$4$5"])
def test_malformed_stored_hash_never_verifies(stored):
    assert security.verify_password("anything", stored) is False


@pytest.mark.parametrize(
    ("password", "email"),
    [
        ("short1!", ""),
        ("aaaaaaaaaaaa", ""),
        ("password123", ""),
        ("x" * 129, ""),
        ("my-ada.lovelace-pass", "ada.lovelace@example.com"),
    ],
)
def test_password_policy_rejects_weak_passwords(password, email):
    assert security.password_problem(password, email) is not None


def test_password_policy_accepts_a_reasonable_passphrase():
    assert security.password_problem("Correct-Horse-9", "ada@example.com") is None


# --- registration --------------------------------------------------------------------


def test_register_sets_httponly_cookie_and_never_returns_secrets(anonymous_client):
    response = _register(anonymous_client)
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "ada@example.com"
    assert body["user"]["primary_role"] == "founder"
    assert len(body["recovery_code"]) == 24
    assert "password" not in str(body).lower().replace("recovery", "")
    cookie = response.headers["set-cookie"].lower()
    assert settings.auth_cookie_name in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert anonymous_client.get(f"{API}/me").status_code == 200


def test_register_normalizes_email_and_blocks_duplicates(anonymous_client):
    assert _register(anonymous_client, "Ada@Example.com ").status_code == 201
    duplicate = _register(TestClient(anonymous_client.app), "ADA@example.com")
    assert duplicate.status_code == 409


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "not-an-email"},
        {"email": "a@b"},
        {"password": "short"},
        {"password": "password123"},
        {"display_name": "   "},
        {"role": "admin"},
        {"age_group": "unknown"},
    ],
)
def test_register_rejects_invalid_input(anonymous_client, overrides):
    assert _register(anonymous_client, **overrides).status_code == 422


@pytest.mark.parametrize("role", ["investor", "supplier"])
def test_minors_cannot_register_for_financial_roles(anonymous_client, role):
    response = _register(anonymous_client, role=role, age_group="minor")
    assert response.status_code == 403


def test_stored_password_is_hashed(anonymous_client, db_session):
    _register(anonymous_client)
    user = db_session.scalar(select(User))
    assert TEST_PASSWORD not in user.password_hash
    assert user.password_hash.startswith("scrypt$")
    assert user.recovery_code_hash and len(user.recovery_code_hash) == 64


def test_registration_is_rate_limited(anonymous_client):
    codes = [
        _register(anonymous_client, f"user{i}@example.com").status_code
        for i in range(12)
    ]
    assert codes[:10] == [201] * 10
    assert codes[10:] == [429, 429]


# --- login, lockout and logout -------------------------------------------------------


def test_login_failure_is_identical_for_unknown_email_and_wrong_password(
    anonymous_client,
):
    _register(anonymous_client)
    fresh = TestClient(anonymous_client.app)
    wrong = fresh.post(
        f"{API}/login", json={"email": "ada@example.com", "password": "Wrong-Pass-99"}
    )
    unknown = fresh.post(
        f"{API}/login",
        json={"email": "nobody@example.com", "password": "Wrong-Pass-99"},
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_login_after_registration_in_a_fresh_browser(anonymous_client):
    _register(anonymous_client)
    fresh = TestClient(anonymous_client.app)
    response = fresh.post(
        f"{API}/login", json={"email": "ada@example.com", "password": TEST_PASSWORD}
    )
    assert response.status_code == 200
    assert fresh.get(f"{API}/me").json()["user"]["email"] == "ada@example.com"


def test_account_locks_after_repeated_failures_even_with_the_right_password(
    anonymous_client, db_session
):
    _register(anonymous_client)
    fresh = TestClient(anonymous_client.app)
    for _ in range(settings.auth_max_failed_logins):
        bad = fresh.post(
            f"{API}/login",
            json={"email": "ada@example.com", "password": "Wrong-Pass-99"},
        )
        assert bad.status_code == 401
    locked = fresh.post(
        f"{API}/login", json={"email": "ada@example.com", "password": TEST_PASSWORD}
    )
    assert locked.status_code == 429
    user = db_session.scalar(select(User))
    user.locked_until = utcnow() - timedelta(seconds=1)
    db_session.commit()
    ok = fresh.post(
        f"{API}/login", json={"email": "ada@example.com", "password": TEST_PASSWORD}
    )
    assert ok.status_code == 200


def _guess(app, times):
    """Someone else, in a browser that never signed in, trying wrong passwords."""
    stranger = TestClient(app)
    body = {"email": "ada@example.com", "password": "Wrong-Pass-99"}
    return [stranger.post(f"{API}/login", json=body).status_code for _ in range(times)]


def test_strangers_cannot_lock_the_owner_out_of_a_known_browser(anonymous_client):
    csrf = _csrf(_register(anonymous_client))
    assert anonymous_client.post(f"{API}/logout", headers=csrf).status_code == 204
    assert anonymous_client.get(f"{API}/me").status_code == 401  # not a sign-in
    assert _guess(anonymous_client.app, 6)[-1] == 429
    good = {"email": "ada@example.com", "password": TEST_PASSWORD}
    assert anonymous_client.post(f"{API}/login", json=good).status_code == 200
    # Signing in there does not lift the lock for anyone else.
    assert (
        TestClient(anonymous_client.app).post(f"{API}/login", json=good).status_code
        == 429
    )


def test_a_known_browser_has_only_its_own_few_attempts(anonymous_client):
    csrf = _csrf(_register(anonymous_client))
    anonymous_client.post(f"{API}/logout", headers=csrf)
    bad = {"email": "ada@example.com", "password": "Wrong-Pass-99"}
    codes = [
        anonymous_client.post(f"{API}/login", json=bad).status_code for _ in range(6)
    ]
    assert codes == [401] * 5 + [429]


def test_a_device_cookie_counts_only_for_its_own_account(anonymous_client):
    _register(TestClient(anonymous_client.app))
    csrf = _csrf(_register(anonymous_client, email="mallory@example.com"))
    anonymous_client.post(f"{API}/logout", headers=csrf)
    bad = {"email": "ada@example.com", "password": "Wrong-Pass-99"}
    codes = [
        anonymous_client.post(f"{API}/login", json=bad).status_code for _ in range(5)
    ]
    good = bad | {"password": TEST_PASSWORD}
    codes.append(anonymous_client.post(f"{API}/login", json=good).status_code)
    assert codes == [401] * 5 + [429]


def test_login_attempts_are_rate_limited_per_address_and_email(anonymous_client):
    fresh = TestClient(anonymous_client.app)
    codes = [
        fresh.post(
            f"{API}/login", json={"email": "ghost@example.com", "password": "x" * 12}
        ).status_code
        for _ in range(12)
    ]
    assert codes[:10] == [401] * 10
    assert codes[10:] == [429, 429]


def test_logout_invalidates_the_session_cookie(anonymous_client):
    response = _register(anonymous_client)
    token = anonymous_client.cookies.get(settings.auth_cookie_name)
    out = anonymous_client.post(f"{API}/logout", headers=_csrf(response))
    assert out.status_code == 204
    replay = TestClient(anonymous_client.app)
    replay.cookies.set(settings.auth_cookie_name, token)
    assert replay.get(f"{API}/me").status_code == 401


def test_sessions_expire_absolutely_and_when_idle(anonymous_client, db_session):
    _register(anonymous_client)
    session = db_session.scalar(select(AuthSession))
    session.last_seen_at = utcnow() - timedelta(
        hours=settings.auth_idle_timeout_hours + 1
    )
    db_session.commit()
    assert anonymous_client.get(f"{API}/me").status_code == 401

    session.last_seen_at = utcnow()
    session.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert anonymous_client.get(f"{API}/me").status_code == 401


def test_tampered_or_missing_cookie_is_unauthenticated(anonymous_client):
    assert anonymous_client.get(f"{API}/me").status_code == 401
    anonymous_client.cookies.set(settings.auth_cookie_name, "forged-token")
    assert anonymous_client.get(f"{API}/me").status_code == 401


# --- CSRF and origin -----------------------------------------------------------------


def test_state_changing_requests_need_the_csrf_token(anonymous_client):
    response = _register(anonymous_client)
    body = {"primary_role": "founder", "roles": ["founder"]}
    assert anonymous_client.put(f"{API}/roles", json=body).status_code == 403
    assert (
        anonymous_client.put(
            f"{API}/roles", json=body, headers={"X-CSRF-Token": "wrong"}
        ).status_code
        == 403
    )
    assert (
        anonymous_client.put(
            f"{API}/roles", json=body, headers=_csrf(response)
        ).status_code
        == 200
    )


def test_untrusted_origin_is_rejected_on_state_changing_requests(anonymous_client):
    response = _register(anonymous_client)
    headers = {**_csrf(response), "Origin": "https://evil.example"}
    forbidden = anonymous_client.put(
        f"{API}/roles",
        json={"primary_role": "founder", "roles": ["founder"]},
        headers=headers,
    )
    assert forbidden.status_code == 403
    hostile_login = TestClient(anonymous_client.app).post(
        f"{API}/login",
        json={"email": "ada@example.com", "password": TEST_PASSWORD},
        headers={"Origin": "https://evil.example"},
    )
    assert hostile_login.status_code == 403
    trusted = anonymous_client.put(
        f"{API}/roles",
        json={"primary_role": "founder", "roles": ["founder"]},
        headers={**_csrf(response), "Origin": "http://localhost:5173"},
    )
    assert trusted.status_code == 200


# --- password change and recovery ----------------------------------------------------


def test_password_change_requires_current_password_and_revokes_other_sessions(
    anonymous_client,
):
    first = _register(anonymous_client)
    other = TestClient(anonymous_client.app)
    login = other.post(
        f"{API}/login", json={"email": "ada@example.com", "password": TEST_PASSWORD}
    )
    wrong = anonymous_client.post(
        f"{API}/password",
        json={"current_password": "Wrong-Pass-99", "new_password": "Another-Pass-77"},
        headers=_csrf(first),
    )
    assert wrong.status_code == 403
    weak = anonymous_client.post(
        f"{API}/password",
        json={"current_password": TEST_PASSWORD, "new_password": "short"},
        headers=_csrf(first),
    )
    assert weak.status_code == 422
    changed = anonymous_client.post(
        f"{API}/password",
        json={"current_password": TEST_PASSWORD, "new_password": "Another-Pass-77"},
        headers=_csrf(first),
    )
    assert changed.status_code == 204
    assert anonymous_client.get(f"{API}/me").status_code == 200
    assert other.get(f"{API}/me").status_code == 401
    assert login.status_code == 200
    fresh = TestClient(anonymous_client.app)
    old = fresh.post(
        f"{API}/login", json={"email": "ada@example.com", "password": TEST_PASSWORD}
    )
    new = fresh.post(
        f"{API}/login", json={"email": "ada@example.com", "password": "Another-Pass-77"}
    )
    assert (old.status_code, new.status_code) == (401, 200)


def test_recovery_code_resets_password_once(anonymous_client):
    registered = _register(anonymous_client)
    code = registered.json()["recovery_code"]
    fresh = TestClient(anonymous_client.app)
    bad = fresh.post(
        f"{API}/recover",
        json={
            "email": "ada@example.com",
            "recovery_code": "AAAA-BBBB-CCCC-DDDD-EEEE",
            "new_password": "Brand-New-Pass-5",
        },
    )
    assert bad.status_code == 400
    ok = fresh.post(
        f"{API}/recover",
        json={
            "email": "ada@example.com",
            "recovery_code": code.lower(),
            "new_password": "Brand-New-Pass-5",
        },
    )
    assert ok.status_code == 200
    new_code = ok.json()["recovery_code"]
    assert new_code != code
    assert anonymous_client.get(f"{API}/me").status_code == 401  # old session revoked
    assert fresh.get(f"{API}/me").status_code == 200
    reuse = TestClient(anonymous_client.app).post(
        f"{API}/recover",
        json={
            "email": "ada@example.com",
            "recovery_code": code,
            "new_password": "Third-Pass-123",
        },
    )
    assert reuse.status_code == 400


def test_recovery_failure_does_not_reveal_whether_the_account_exists(anonymous_client):
    _register(anonymous_client)
    fresh = TestClient(anonymous_client.app)
    body = {
        "recovery_code": "AAAA-BBBB-CCCC-DDDD-EEEE",
        "new_password": "Brand-New-Pass-5",
    }
    known = fresh.post(f"{API}/recover", json={"email": "ada@example.com", **body})
    unknown = fresh.post(f"{API}/recover", json={"email": "no@example.com", **body})
    assert known.status_code == unknown.status_code == 400
    assert known.json() == unknown.json()


# --- roles and account deletion ------------------------------------------------------


def test_roles_can_be_extended_but_primary_must_be_among_them(anonymous_client):
    response = _register(anonymous_client)
    headers = _csrf(response)
    ok = anonymous_client.put(
        f"{API}/roles",
        json={"primary_role": "mentor", "roles": ["founder", "mentor", "mentor"]},
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json()["roles"] == ["founder", "mentor"]
    bad = anonymous_client.put(
        f"{API}/roles",
        json={"primary_role": "researcher", "roles": ["founder"]},
        headers=headers,
    )
    assert bad.status_code == 422


def test_minor_cannot_add_investor_role_later(anonymous_client):
    response = _register(anonymous_client, age_group="minor")
    attempt = anonymous_client.put(
        f"{API}/roles",
        json={"primary_role": "founder", "roles": ["founder", "investor"]},
        headers=_csrf(response),
    )
    assert attempt.status_code == 403


def test_account_deletion_needs_the_password_and_removes_ventures(
    anonymous_client, db_session
):
    from app.models.startup import Startup

    response = _register(anonymous_client)
    headers = _csrf(response)
    created = anonymous_client.post(
        "/api/v1/startups",
        json={"name": "Nova", "description": "A subscription analytics dashboard."},
        headers=headers,
    )
    assert created.status_code == 201
    wrong = anonymous_client.post(
        f"{API}/delete-account", json={"password": "Wrong-Pass-99"}, headers=headers
    )
    assert wrong.status_code == 403
    gone = anonymous_client.post(
        f"{API}/delete-account", json={"password": TEST_PASSWORD}, headers=headers
    )
    assert gone.status_code == 204
    assert db_session.scalar(select(User)) is None
    assert db_session.scalar(select(Startup)) is None
    fresh = TestClient(anonymous_client.app)
    assert (
        fresh.post(
            f"{API}/login", json={"email": "ada@example.com", "password": TEST_PASSWORD}
        ).status_code
        == 401
    )


# --- audit trail ---------------------------------------------------------------------


def test_security_events_are_audited_without_secrets(anonymous_client, db_session):
    _register(anonymous_client)
    fresh = TestClient(anonymous_client.app)
    fresh.post(
        f"{API}/login", json={"email": "ada@example.com", "password": "Wrong-Pass-99"}
    )
    events = db_session.scalars(select(AuditEvent)).all()
    actions = {event.action for event in events}
    assert {"account.registered", "login.failed"} <= actions
    dump = " ".join(str(event.detail) for event in events)
    assert "Wrong-Pass-99" not in dump and TEST_PASSWORD not in dump


# --- persistent abuse controls -------------------------------------------------------


def test_rate_limit_attempts_are_stored_in_the_database(anonymous_client, db_session):
    from app.models.user import RateLimitEvent

    for _ in range(3):
        anonymous_client.post(
            f"{API}/login", json={"email": "ghost@example.com", "password": "x" * 12}
        )
    rows = db_session.scalars(select(RateLimitEvent)).all()
    assert sorted(r.rule for r in rows) == ["login"] * 3 + ["sign_in_ip"] * 3
    logins = [r.key for r in rows if r.rule == "login"]
    assert all("ghost@example.com" in key for key in logins)


def test_a_full_window_is_still_enforced_from_stored_rows_alone(
    anonymous_client, db_session
):
    """A restarted process has no memory; the stored attempts alone must block."""
    from app.models.user import RateLimitEvent

    for _ in range(10):
        db_session.add(
            RateLimitEvent(
                rule="login", key="testclient|ghost@example.com", created_at=utcnow()
            )
        )
    db_session.commit()
    blocked = anonymous_client.post(
        f"{API}/login", json={"email": "ghost@example.com", "password": "x" * 12}
    )
    assert blocked.status_code == 429


def test_strangers_cannot_use_up_recovery_for_a_known_browser(
    anonymous_client, monkeypatch
):
    monkeypatch.setitem(rate_limit.RULES, "recovery_account", (1, 3600))
    code = _register(anonymous_client).json()["recovery_code"]
    body = {
        "email": "ada@example.com",
        "recovery_code": "AAAA-BBBB-CCCC-DDDD-EEEE",
        "new_password": "Brand-New-Pass-5",
    }
    stranger = TestClient(anonymous_client.app)
    codes = [stranger.post(f"{API}/recover", json=body).status_code for _ in range(2)]
    assert codes == [400, 429]
    owner = anonymous_client.post(f"{API}/recover", json=body | {"recovery_code": code})
    assert owner.status_code == 200


def test_old_attempts_expire_out_of_the_window(anonymous_client, db_session):
    from app.models.user import RateLimitEvent

    for _ in range(10):
        db_session.add(
            RateLimitEvent(
                rule="login",
                key="testclient|ghost@example.com",
                created_at=utcnow() - timedelta(minutes=10),
            )
        )
    db_session.commit()
    allowed = anonymous_client.post(
        f"{API}/login", json={"email": "ghost@example.com", "password": "x" * 12}
    )
    assert allowed.status_code == 401
    assert (
        db_session.scalar(
            select(RateLimitEvent).where(
                RateLimitEvent.created_at < utcnow() - timedelta(minutes=1)
            )
        )
        is None
    )


def test_forwarded_address_is_ignored_unless_a_proxy_is_trusted(
    anonymous_client, monkeypatch
):
    body = {"email": "ghost@example.com", "password": "x" * 12}
    codes = [
        anonymous_client.post(
            f"{API}/login", json=body, headers={"X-Forwarded-For": f"10.0.0.{i}"}
        ).status_code
        for i in range(12)
    ]
    assert codes[10:] == [429, 429]  # spoofed addresses did not evade the limit

    monkeypatch.setattr(settings, "auth_trust_forwarded_for", True)
    other = anonymous_client.post(
        f"{API}/login", json=body, headers={"X-Forwarded-For": "203.0.113.9"}
    )
    assert other.status_code == 401  # a distinct trusted address has its own budget

    # Behind two proxies the caller is the entry before the last, not the proxy itself.
    monkeypatch.setattr(settings, "auth_forwarded_hops", 2)
    codes = [
        anonymous_client.post(
            f"{API}/login",
            json=body,
            headers={"X-Forwarded-For": f"spoofed, 198.51.100.{i}, 10.1.1.1"},
        ).status_code
        for i in range(12)
    ]
    assert set(codes) == {401}


def test_only_the_website_proxy_adds_a_trusted_address(anonymous_client, monkeypatch):
    """The host's own proxies add the last three entries; the website adds one before them."""
    monkeypatch.setattr(settings, "auth_trust_forwarded_for", True)
    monkeypatch.setattr(settings, "auth_forwarded_hops", 3)
    digest = hashlib.sha256(b"website-key").hexdigest()
    monkeypatch.setattr(settings, "api_proxy_key_sha256", digest)

    def attempts(name, chain, **headers):
        body = {"email": f"{name}@example.com", "password": "x" * 12}
        return [
            anonymous_client.post(
                f"{API}/login",
                json=body,
                headers={"X-Forwarded-For": chain.format(i), **headers},
            ).status_code
            for i in range(11)
        ]

    direct = "203.0.113.{}, 198.51.100.7, 10.0.0.1, 10.0.0.2"
    assert attempts("direct", direct)[-1] == 429
    wrong_key = {"X-Api-Proxy-Key": "guess"}
    assert attempts("wrong", direct, **wrong_key)[-1] == 429
    # Through the website the same position holds the visitor, so visitors stay separate.
    key = {"X-Api-Proxy-Key": "website-key"}
    assert set(attempts("visitors", direct, **key)) == {401}
    one_visitor = "203.0.113.{}, 192.0.2.4, 198.51.100.8, 10.0.0.1, 10.0.0.2"
    assert attempts("visitor", one_visitor, **key)[-1] == 429


def test_an_unset_proxy_key_never_matches(anonymous_client, monkeypatch):
    monkeypatch.setattr(settings, "auth_trust_forwarded_for", True)
    codes = [
        anonymous_client.post(
            f"{API}/login",
            json={"email": "ghost@example.com", "password": "x" * 12},
            headers={"X-Forwarded-For": f"203.0.113.{i}, 198.51.100.7", **key},
        ).status_code
        for i, key in enumerate([{}, {"X-Api-Proxy-Key": ""}] * 6)
    ]
    assert codes[10:] == [429, 429]


def test_registration_cannot_be_repeated_with_made_up_addresses(
    anonymous_client, monkeypatch
):
    monkeypatch.setattr(settings, "auth_trust_forwarded_for", True)
    monkeypatch.setitem(rate_limit.RULES, "register", (1, 3600))
    codes = [
        anonymous_client.post(
            f"{API}/register",
            json={
                "email": f"new{i}@example.com",
                "password": TEST_PASSWORD,
                "display_name": "Ada",
                "age_group": "adult",
            },
            headers={"X-Forwarded-For": f"203.0.113.{i}, 198.51.100.7"},
        ).status_code
        for i in range(2)
    ]
    assert codes == [201, 429]


def test_one_address_cannot_try_endless_accounts(anonymous_client, monkeypatch):
    monkeypatch.setitem(rate_limit.RULES, "sign_in_ip", (3, 300))
    codes = [
        anonymous_client.post(
            f"{API}/login",
            json={"email": f"person{i}@example.com", "password": "x" * 12},
        ).status_code
        for i in range(4)
    ]
    assert codes == [401, 401, 401, 429]


def test_recovery_attempts_are_also_capped_per_account(anonymous_client, monkeypatch):
    monkeypatch.setattr(settings, "auth_trust_forwarded_for", True)
    _register(anonymous_client)
    codes = []
    for i in range(12):
        codes.append(
            anonymous_client.post(
                f"{API}/recover",
                json={
                    "email": "ada@example.com",
                    "recovery_code": "AAAA-BBBB-CCCC-DDDD-EEEE",
                    "new_password": "Brand-New-Pass-5",
                },
                headers={"X-Forwarded-For": f"198.51.100.{i}"},
            ).status_code
        )
    assert codes[:10] == [400] * 10
    assert codes[10:] == [429, 429]
