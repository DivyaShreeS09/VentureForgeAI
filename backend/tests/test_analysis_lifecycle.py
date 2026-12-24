"""Regression coverage for the analysis-progress lifecycle stuck-forever gap: a server
process crashing/restarting mid-analysis used to leave the `Analysis` row `RUNNING` forever,
and the unique-RUNNING-per-startup index meant every future "Analyze"/"Retry" click for that
startup just returned the same dead row instead of starting a new run. See
`app.services.analysis_service.reconcile_stale_running_analyses` and its call from
`app.main`'s lifespan.
"""

import time
import uuid
from datetime import datetime, timezone

from app.models.analysis import Analysis
from app.models.startup import Startup
from app.services.analysis_service import (
    reconcile_stale_running_analyses,
    start_analysis_for_startup,
)
from tests.conftest import wait_for_terminal_analysis


def _make_startup(db_session) -> Startup:
    now = datetime.now(timezone.utc)
    startup = Startup(
        id=uuid.uuid4(),
        name="StuckCo",
        description="A startup used only to test the analysis lifecycle.",
        funding_answers={"problem_clarity": 2},
        company_metrics={},
        revenue_assumptions={},
        market_evidence={},
        created_at=now,
        updated_at=now,
    )
    db_session.add(startup)
    db_session.commit()
    db_session.refresh(startup)
    return startup


def test_reconcile_marks_stale_running_rows_failed_with_a_clear_message(db_session):
    startup = _make_startup(db_session)
    now = datetime.now(timezone.utc)
    stale = Analysis(
        startup_id=startup.id, status="RUNNING", created_at=now, updated_at=now
    )
    db_session.add(stale)
    db_session.commit()
    db_session.refresh(stale)

    reconciled_count = reconcile_stale_running_analyses(db_session)

    assert reconciled_count == 1
    db_session.refresh(stale)
    assert stale.status == "FAILED"
    assert "restart" in stale.error_message.lower()


def test_reconcile_leaves_non_running_rows_untouched(db_session):
    startup = _make_startup(db_session)
    now = datetime.now(timezone.utc)
    completed = Analysis(
        startup_id=startup.id, status="COMPLETED", created_at=now, updated_at=now
    )
    db_session.add(completed)
    db_session.commit()
    db_session.refresh(completed)

    assert reconcile_stale_running_analyses(db_session) == 0
    db_session.refresh(completed)
    assert completed.status == "COMPLETED"


def test_a_stale_running_row_would_otherwise_block_every_future_analyze_call(
    db_session,
):
    """The production partial index blocks stale runs until reconciliation releases it."""
    from sqlalchemy import inspect

    indexes = inspect(db_session.get_bind()).get_indexes("analyses")
    running_guard = next(
        i for i in indexes if i["name"] == "ux_analyses_one_running_per_startup"
    )
    assert running_guard["unique"]

    startup = _make_startup(db_session)
    now = datetime.now(timezone.utc)
    stale = Analysis(
        startup_id=startup.id, status="RUNNING", created_at=now, updated_at=now
    )
    db_session.add(stale)
    db_session.commit()
    db_session.refresh(stale)

    from sqlalchemy.orm import sessionmaker

    session_factory = sessionmaker(
        autocommit=False, autoflush=False, bind=db_session.get_bind()
    )
    blocked = start_analysis_for_startup(db_session, startup, session_factory)
    assert blocked.id == stale.id  # confirms the dead row is what blocks a fresh run

    # After reconciliation (what the lifespan hook does at process start), a fresh analyze call
    # is no longer blocked by the dead row.
    reconcile_stale_running_analyses(db_session)
    fresh = start_analysis_for_startup(db_session, startup, session_factory)
    assert fresh.id != stale.id
    assert fresh.status == "RUNNING"

    # Let the real background thread this spawned reach a terminal status before the test's
    # file-backed DB gets torn down — otherwise it fails mid-flight against a dropped table.
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        db_session.expire_all()
        current = db_session.get(Analysis, fresh.id)
        if current is not None and current.status in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.02)
    else:
        raise TimeoutError(
            "background analysis thread did not reach a terminal status in time"
        )


def test_a_new_analysis_reaches_a_terminal_status(client):
    """a brand-new startup's analysis must start immediately
    and reach a terminal state, never spinning forever."""
    startup = client.post(
        "/api/v1/startups",
        json={
            "name": "FreshCo",
            "description": "A completely new startup used to verify the analysis pipeline reaches a terminal state.",
            "funding_answers": {"problem_clarity": 2},
        },
    ).json()
    started = client.post(f"/api/v1/startups/{startup['id']}/analyze").json()
    assert started["status"] == "RUNNING"

    result = wait_for_terminal_analysis(client, started["id"])
    assert result["status"] in ("COMPLETED", "FAILED")


def test_reanalyzing_the_same_startup_after_completion_starts_a_genuinely_new_run(
    client,
):
    """TEST C: re-analyzing an already-completed startup must not be blocked by a stale guard
    — it should start a fresh analysis with its own id."""
    startup = client.post(
        "/api/v1/startups",
        json={
            "name": "ReanalyzeCo",
            "description": "A startup analyzed twice to confirm re-analysis is never blocked.",
            "funding_answers": {"problem_clarity": 2},
        },
    ).json()
    first = client.post(f"/api/v1/startups/{startup['id']}/analyze").json()
    wait_for_terminal_analysis(client, first["id"])

    second = client.post(f"/api/v1/startups/{startup['id']}/analyze").json()
    assert second["id"] != first["id"]
    result = wait_for_terminal_analysis(client, second["id"])
    assert result["status"] in ("COMPLETED", "FAILED")
