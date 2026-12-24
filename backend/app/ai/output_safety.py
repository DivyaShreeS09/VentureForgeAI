"""Checks applied to generated text before it is shown beside deterministic results."""

import re
from collections.abc import Iterable

from app.ai.grounding_validator import find_track_violation
from app.ai.india_context import find_geography_violation
from app.ai.schemas import (
    _CORPORATE_SUFFIX_PATTERN,
    _EMAIL_PATTERN,
    _URL_OR_DOMAIN_PATTERN,
)

_TITLE_CASE_SEQUENCE = re.compile(r"\b[A-Z][a-zA-Z]+(?:\s[A-Z][a-zA-Z]+)+\b")


def title_case_names(*texts: str) -> set[str]:
    """Multi-word Title-Case sequences: how an organisation or product name usually looks."""
    return {name for text in texts for name in _TITLE_CASE_SEQUENCE.findall(text or "")}


def is_safe_generated(
    fields: Iterable[str],
    known_names: set[str],
    business_track: str | None = None,
    allow_named_entities: bool = False,
) -> bool:
    """False when any field has a link or address, suits the wrong kind of business or place,
    or (unless named entities are allowed) names something the venture never mentioned.

    Fields are checked one by one: joining them could form a false name across the boundary."""
    for text in fields:
        if _URL_OR_DOMAIN_PATTERN.search(text) or _EMAIL_PATTERN.search(text):
            return False
        if find_track_violation(text, business_track) or find_geography_violation(text):
            return False
        if allow_named_entities:
            continue
        if (
            _CORPORATE_SUFFIX_PATTERN.search(text)
            or title_case_names(text) - known_names
        ):
            return False
    return True
