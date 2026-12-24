"""Requests that arrive together must not slip past a limit. This needs real row and advisory
locks, so it runs only where POSTGRES_TEST_URL names a server; it uses its own database there."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from app.models.user import AuditEvent, AuthSession, RateLimitEvent, User
from app.schemas.auth import RegisterRequest
from app.services import auth_service, rate_limit
from fastapi import HTTPException
from sqlalchemy import create_engine, func, make_url, select, text
from sqlalchemy.orm import sessionmaker
from test_support import TEST_PASSWORD

SERVER = os.environ.get("POSTGRES_TEST_URL")
pytestmark = pytest.mark.skipif(not SERVER, reason="POSTGRES_TEST_URL is not set")
TOGETHER = 20


@pytest.fixture
def sessions():
    name = f"limits_{uuid.uuid4().hex}"
    server = create_engine(SERVER, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    engine = create_engine(make_url(SERVER).set(database=name), pool_size=TOGETHER)
    try:
        for model in (User, AuthSession, AuditEvent, RateLimitEvent):
            model.__table__.create(engine)
        yield sessionmaker(bind=engine, autoflush=False)
    finally:
        engine.dispose()
        with server.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name}"))
        server.dispose()


def _together(sessions, action) -> list[int]:
    start = Barrier(TOGETHER)

    def one(_):
        with sessions() as db:
            db.execute(select(1))  # connected before the start
            db.rollback()
            start.wait()
            try:
                action(db)
            except HTTPException as refused:
                return refused.status_code
            return 200

    with ThreadPoolExecutor(TOGETHER) as pool:
        return list(pool.map(one, range(TOGETHER)))


@pytest.mark.parametrize("rule", ["login", "register", "recovery_ip"])
def test_attempts_made_together_are_all_counted(sessions, rule):
    codes = _together(sessions, lambda db: rate_limit.enforce(db, rule, "same"))
    allowed = rate_limit.RULES[rule][0]
    assert codes.count(200) == allowed
    assert codes.count(429) == TOGETHER - allowed
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(RateLimitEvent)) == allowed


def test_the_daily_ai_limit_holds_for_requests_made_together(sessions, monkeypatch):
    monkeypatch.setattr(rate_limit.settings, "ai_provider", "hosted")
    monkeypatch.setattr(rate_limit.settings, "hosted_ai_daily_requests", 7)
    codes = _together(sessions, lambda db: rate_limit.enforce(db, "assistant", "u"))
    assert codes.count(200) == 7


def test_wrong_passwords_sent_together_still_lock_the_account(sessions):
    account = RegisterRequest(
        email="ada@example.com",
        password=TEST_PASSWORD,
        display_name="Ada",
        age_group="adult",
    )
    with sessions() as db:
        auth_service.register_user(db, account, None)
    codes = _together(
        sessions,
        lambda db: auth_service.login(db, "ada@example.com", "Wrong-Pass-99", None),
    )
    assert codes.count(401) == rate_limit.settings.auth_max_failed_logins
    assert codes.count(429) == TOGETHER - rate_limit.settings.auth_max_failed_logins
