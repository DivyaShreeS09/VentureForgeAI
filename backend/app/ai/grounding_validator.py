"""Grounding validator."""

from __future__ import annotations

import re

from app.ai.india_context import forbidden_terms_for_track


def _contains_forbidden_term(text: str, forbidden_terms: list[str]) -> str | None:
    """Returns the first forbidden term found as a whole word/phrase in `text`, or None. Word-
    boundary matching avoids flagging an unrelated substring (e.g. "aws" inside "draws") — the same
    false-positive class caught in tests/test_demo_scenarios.py."""
    lowered = (text or "").lower()
    for term in forbidden_terms:
        if re.search(r"\b" + re.escape(term) + r"\b", lowered):
            return term
    return None


def find_track_violation(text: str, business_track: str | None) -> str | None:
    """Public single-string check: returns the violating forbidden term, or None if `text` is
    clean for this venture's business track."""
    return _contains_forbidden_term(text, forbidden_terms_for_track(business_track))
