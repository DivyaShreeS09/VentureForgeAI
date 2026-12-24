"""BACKEND_CORS_ORIGINS decides which browser origins may call the API."""

from __future__ import annotations

from app.main import parse_cors_origins


def test_parses_a_single_origin():
    assert parse_cors_origins("http://localhost:5173") == ["http://localhost:5173"]


def test_parses_multiple_comma_separated_origins_and_trims_whitespace():
    raw = "https://app.example.com, https://preview.example.com"
    assert parse_cors_origins(raw) == [
        "https://app.example.com",
        "https://preview.example.com",
    ]


def test_drops_empty_entries_from_a_trailing_comma():
    assert parse_cors_origins("https://a.example.com,") == ["https://a.example.com"]


def test_empty_string_yields_no_allowed_origins():
    # Honest fail-closed behavior: an unset/blank BACKEND_CORS_ORIGINS in a deployment means
    # no browser-based frontend can reach the API — a loud, debuggable failure, not the previous
    # silent hardcoded-localhost-only bug that just happened to work locally.
    assert parse_cors_origins("") == []


def test_live_request_reflects_the_actually_configured_origin(client):
    """`client` (tests/conftest.py) uses the real `app.main.app` built from this environment's
    actual BACKEND_CORS_ORIGINS — proving the running app genuinely reads configuration rather
    than a hardcoded list."""
    from app.core.config import settings

    configured_origin = parse_cors_origins(settings.backend_cors_origins)[0]

    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": configured_origin,
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.headers.get("access-control-allow-origin") == configured_origin
