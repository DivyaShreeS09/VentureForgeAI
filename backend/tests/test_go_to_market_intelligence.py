"""Final Functional Validation sprint regression: `validation_roadmap`'s second step used to
hardcode "a letter of intent or signed trial" for every pre-traction venture whose resolved
category wasn't literally "direct_to_consumer" — institutional-B2B language for an education/
consumer product sold directly to individuals, confirmed live for an AI study-assistant founder
selling to individual engineering students.
"""

from app.analysis.go_to_market_intelligence import build_go_to_market_intelligence


def test_education_category_gets_direct_purchase_framing_not_letter_of_intent():
    result = build_go_to_market_intelligence(
        primary_domain="EdTech",
        model_category_label="education",
        deployment_sectors=[],
        funding_level="early_stage",
        startup_description="An AI-powered study assistant for engineering students preparing for exams.",
        venture_signals={"has_prototype": False},
    )
    step_2 = result["validation_roadmap"][1]
    assert "letter of intent" not in step_2.lower()
    assert "pay for it" in step_2.lower()


def test_consumer_category_gets_direct_purchase_framing_not_letter_of_intent():
    result = build_go_to_market_intelligence(
        primary_domain="General Consumer App",
        model_category_label="consumer",
        deployment_sectors=[],
        funding_level="early_stage",
        startup_description="A consumer app for everyday personal use.",
        venture_signals={"has_prototype": False},
    )
    step_2 = result["validation_roadmap"][1]
    assert "letter of intent" not in step_2.lower()


def test_b2b_category_keeps_letter_of_intent_framing():
    result = build_go_to_market_intelligence(
        primary_domain="Enterprise AI",
        model_category_label="b2b",
        deployment_sectors=[],
        funding_level="early_stage",
        startup_description="An enterprise analytics platform sold to operations teams.",
        venture_signals={"has_prototype": False},
    )
    step_2 = result["validation_roadmap"][1]
    assert "letter of intent" in step_2.lower()
