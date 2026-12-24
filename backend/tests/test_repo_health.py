"""Repository health checks.

These are structural trip-wires, not business-logic tests — each catches a *category* of
regression this project has already shipped and had to fix, so it doesn't silently reappear after
a future edit. A failure here does not necessarily mean the new code is wrong; it means a human
must consciously look at it and either extend the relevant allowlist below or fix the code.
"""

from __future__ import annotations

from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"

# Files allowed to read `predicted_industry` (the raw, dilutable trained-classifier label)
# directly, because they either (a) gate it behind a confident business_archetype check before
# ever showing it to a founder (see app.analysis.planning._display_domain and its equivalents in
# competitor_agent.py/customer_persona_agent.py/assessment.py/nodes.py), (b) attribute it
# explicitly as a model claim rather than asserting it as fact (evidence_ledger.py), or (c) only
# use it as internal/structural evidence — a schema field, or context fed to Gemini/the model
# category resolver rather than displayed directly (ai/schemas.py, ai/guardrails.py, ml/predictor.py,
# schemas/discovery_preview.py, api/v1/predict.py, orchestrator.py, venture_positioning.py,
# alternative_explanation_engine.py).
_PREDICTED_INDUSTRY_ALLOWLIST = {
    "analysis/competitors.py",
    "analysis/personas.py",
    "analysis/planning.py",
    "analysis/assessment.py",
    "analysis/nodes.py",
    "analysis/evidence_ledger.py",
    "analysis/venture_positioning.py",
    "analysis/orchestrator.py",
    "analysis/explanations.py",
    # Reviewed: states the label only when the classifier was confident, worded as a model claim.
    "assistant/tools.py",
    "analysis/venture_frame.py",  # builds a HypothesisField explicitly sourced to "industry_classifier" — never asserted as fact
    "ai/schemas.py",
    "ai/guardrails.py",
    "ml/predictor.py",
    "schemas/discovery_preview.py",
    "api/v1/predict.py",
}


def _files_containing(pattern: str) -> set[str]:
    matches = set()
    for path in APP_DIR.rglob("*.py"):
        if pattern in path.read_text(encoding="utf-8"):
            matches.add(str(path.relative_to(APP_DIR)).replace("\\", "/"))
    return matches


def test_no_new_file_reads_raw_predicted_industry_without_review():
    """Confirmed regression pattern this project has shipped twice: a file reads the raw, bag-of-
    words classifier label straight into founder-facing text, bypassing the business_archetype
    confidence gate every safe consumer already uses. This won't catch a subtle misuse inside an
    already-allowlisted file, but it stops a brand-new file from reintroducing the bug silently."""
    found = _files_containing("predicted_industry")
    unexpected = found - _PREDICTED_INDUSTRY_ALLOWLIST
    assert not unexpected, (
        f"New file(s) read `predicted_industry` directly: {unexpected}. If this text ever reaches "
        "a founder, it must be gated behind a confident business_archetype check (see "
        "app.analysis.planning._display_domain) before display, or explicitly attributed as a model "
        "claim (see app.analysis.evidence_ledger._industry_prediction_item) rather than asserted as "
        "fact. Once reviewed, add the file to _PREDICTED_INDUSTRY_ALLOWLIST above."
    )


def test_physical_local_archetypes_never_mark_recurring_revenue_appropriate():
    """Confirmed regression this project already fixed once: a physical/local business track must
    never be told a subscription/per-customer-per-month revenue model is appropriate for it — that
    is exactly the bug that let a juice shop get SaaS-shaped revenue assumptions."""
    from app.ml.business_archetype import ARCHETYPES, question_track_for

    for name, spec in ARCHETYPES.items():
        if question_track_for(name) == "physical_local":
            assert spec.recurring_revenue_assumption_appropriate is False, (
                f"Archetype '{name}' is on the physical_local track but marks "
                "recurring_revenue_assumption_appropriate=True — this would let a physical "
                "business reach subscription-only revenue assumptions."
            )


def test_customer_segmentation_never_claims_clustering_without_a_real_trained_prediction():
    """Confirmed intentional design: the non-ML
    'prospective segment hypothesis' enrichment (app.analysis.planning._PROSPECTIVE_SEGMENT_HYPOTHESES)
    must never cause `method` to report anything other than "unavailable" — only a real
    `predict_customer_segment()` artifact prediction may ever set method="clustering_model"."""
    from app.analysis import planning

    result = planning.customer_segment(
        None,
        {"missing_evidence": []},
        business_archetype={
            "archetype": "software_saas",
            "label": "Software / SaaS",
            "confidence": 0.9,
            "is_uncertain": False,
        },
        customer_type="Engineering students",
    )
    assert result["method"] == "unavailable"
    assert result["model_version"] == "unavailable"
