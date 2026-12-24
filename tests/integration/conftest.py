"""Integration fixtures use the same persistence and AI isolation as backend tests."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from test_support import (
    _fast_isolated_auth,
    _isolate_provider_from_the_real_network,
    anonymous_client,
    app_overrides,
    client,
    db_session,
    make_user_client,
    wait_for_terminal_analysis,
)

__all__ = [
    "_fast_isolated_auth",
    "_isolate_provider_from_the_real_network",
    "anonymous_client",
    "app_overrides",
    "client",
    "db_session",
    "make_user_client",
    "wait_for_terminal_analysis",
]
