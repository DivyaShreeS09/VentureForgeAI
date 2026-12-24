"""Critical Functional Acceptance Test regression: `evidence_confidence_check_node` used to quote
the raw, potentially dilution-misclassified `predicted_industry` label directly into a
founder-visible note whenever the classifier itself reported low confidence — exactly the
situation where that raw label is most likely to be wrong, and the one place in the codebase that
bypassed the business_archetype confidence gate every other founder-facing surface already uses.
"""

from app.analysis.nodes import evidence_confidence_check_node


def test_uncertain_industry_prefers_confident_archetype_label_in_evidence_note():
    state = {
        "industry_prediction": {
            "predicted_industry": "education",
            "is_uncertain": True,
            "uncertainty_reasons": [
                "Top prediction confidence is below the reliability threshold."
            ],
        },
        "business_archetype": {
            "archetype": "restaurant_food_beverage",
            "label": "Restaurant / Food & Beverage",
            "confidence": 0.9,
            "is_uncertain": False,
        },
        "funding_assessment": {},
    }
    result = evidence_confidence_check_node(state)
    notes = " ".join(result["evidence_check"]["notes"])
    assert "education" not in notes.lower()
    assert "Restaurant / Food & Beverage" in notes


def test_uncertain_industry_with_no_confident_archetype_keeps_raw_label():
    state = {
        "industry_prediction": {
            "predicted_industry": "saas",
            "is_uncertain": True,
            "uncertainty_reasons": [],
        },
        "business_archetype": None,
        "funding_assessment": {},
    }
    result = evidence_confidence_check_node(state)
    notes = " ".join(result["evidence_check"]["notes"])
    assert "saas" in notes
