"""Render computed venture assessments as founder-facing prose."""

from __future__ import annotations

from app.analysis.vocabulary import confident_archetype_label, with_article
from app.analysis.vocabulary import readable_label as _normalize_acronym

_READINESS_PHRASE: dict[str, str] = {
    "ready": "genuinely ready for investor conversations",
    "developing": "making real progress, with a handful of gaps still worth closing before you pitch",
    "early_stage": "still early — the right next moves are about validating the idea, not pitching it yet",
}


def _readable_label(label: str) -> str:
    return _normalize_acronym(label.replace("_", " "))


def build_overall_assessment(
    industry_prediction: dict | None,
    funding_assessment: dict,
    evidence_check: dict,
    venture_positioning: dict | None = None,
    model_category: dict | None = None,
) -> str:
    """Build overall assessment."""
    # With no `model_category` behind it, a `model_category_fallback` is the hardcoded
    # placeholder used when the classifier is unavailable, so it is never narrated as a
    # fact.
    is_placeholder_fallback = (
        venture_positioning is not None
        and venture_positioning.get("resolution_source") == "model_category_fallback"
        and not model_category
    )
    if (
        venture_positioning is not None
        and venture_positioning.get("primary_domain")
        and not is_placeholder_fallback
    ):
        primary = _readable_label(venture_positioning["primary_domain"])
        is_low_confidence = bool(venture_positioning.get("is_low_confidence"))
        alternatives = [
            _readable_label(d)
            for d in (venture_positioning.get("secondary_domains") or [])
            if d
        ]
        if (
            not alternatives
            and venture_positioning.get("resolution_source")
            == "model_category_fallback"
        ):
            # The Judge fell all the way back to the raw classifier with no taxonomy or local model
            # corroboration — its own next-ranked guesses are the only real alternatives on hand.
            alternatives = [
                _readable_label(t["industry"])
                for t in (model_category or {}).get("top_3", [])[1:3]
                if t.get("industry")
            ]

        industry_sentence = f"This reads to me as {with_article(primary)} venture"
        if is_low_confidence:
            if alternatives:
                alt_text = " or ".join(alternatives)
                industry_sentence += (
                    f", though I'm not fully certain — {alt_text} read plausibly too from what's "
                    "here, so I'd treat this as a working hypothesis rather than a settled fact"
                )
            else:
                industry_sentence += (
                    ", though I'd hold that loosely until more evidence comes in"
                )
        industry_sentence += "."
    elif industry_prediction is not None:
        # Backward-compatible path for any caller that hasn't computed venture_positioning yet.
        # Same business_archetype confidence gate as app.analysis.planning._display_domain: a
        # confident archetype match is immune to the bag-of-words dilution the raw classifier is
        # prone to, so it must win here too rather than only in the primary venture_positioning
        # branch above.
        business_archetype = (venture_positioning or {}).get("business_archetype")
        archetype_label = confident_archetype_label(business_archetype)
        confident_archetype = bool(archetype_label)
        display_label = (
            archetype_label
            if confident_archetype
            else _readable_label(industry_prediction["predicted_industry"])
        )
        industry_sentence = f"This reads to me as {with_article(display_label)} venture"
        if industry_prediction.get("is_uncertain") and not confident_archetype:
            industry_sentence += (
                ", though I'd hold that loosely until more evidence comes in"
            )
        industry_sentence += "."
    else:
        industry_sentence = "I couldn't confidently place this in a specific industry from what was submitted — that's fine, it just means the read below leans more on your own answers than on a pattern match."

    readiness_phrase = _READINESS_PHRASE.get(
        funding_assessment["level"], _readable_label(funding_assessment["level"])
    )
    readiness_sentence = f"Overall, you're {readiness_phrase}."

    caveat = ""
    if evidence_check.get("low_confidence"):
        caveat = " I'd treat the industry read above as a working hypothesis rather than a settled fact for now."

    return f"{industry_sentence} {readiness_sentence}{caveat}".strip()
