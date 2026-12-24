"""Validate generated output for inconsistent claims and inappropriate terminology."""

from __future__ import annotations

import re

from app.ai.grounding_validator import find_track_violation

# Excludes a "/$1"-style rate denominator (e.g. "an approximate reference rate of ₹83/$1") — that
# is a disclosed, legitimate FX-conversion methodology note, not a price asserted to the founder in
# USD. A bare "$<digit>" anywhere else (a price, a revenue figure) is a real violation.
_USD_PATTERN = re.compile(r"(?<!/)\$\d")

# Stage-language contradiction: any of these phrases in a fully operating/growing venture's output
# is a genuine leak of idea-stage advice (see tests/test_demo_scenarios.py's own live-confirmed
# regression on this exact phrase set).
_IDEA_STAGE_PHRASES = (
    "build an mvp",
    "build your mvp",
    "run your first pilot",
    "working prototype",
)
_OPERATING_STAGES = {"growing", "operating", "early_customers"}


def _flatten_text(node) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        out: list[str] = []
        for v in node.values():
            out.extend(_flatten_text(v))
        return out
    if isinstance(node, list):
        out = []
        for v in node:
            out.extend(_flatten_text(v))
        return out
    return []


def run_output_quality_gate(
    final_output: dict, business_track: str | None = None, stage: str | None = None
) -> dict:
    """Run output quality gate."""
    text = " ".join(_flatten_text(final_output))
    lowered = text.lower()
    flags: list[dict] = []

    violation = find_track_violation(text, business_track)
    if violation:
        flags.append(
            {
                "check": "wrong_track_vocabulary",
                "detail": f"Found business-track-inappropriate term {violation!r} for track {business_track!r}.",
            }
        )

    if _USD_PATTERN.search(text):
        flags.append(
            {
                "check": "usd_leakage",
                "detail": "Found a literal '$<digit>' amount in the final output — this system is India-first (INR).",
            }
        )

    if stage in _OPERATING_STAGES:
        for phrase in _IDEA_STAGE_PHRASES:
            if phrase in lowered:
                flags.append(
                    {
                        "check": "stage_contradiction",
                        "detail": f"Found idea-stage phrase {phrase!r} in output for a founder-reported stage of {stage!r}.",
                    }
                )

    return {"passed": not flags, "flags": flags}
