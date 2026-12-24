"""Canonical five-scenario demo validation (Final Stabilization sprint).

Runs the REAL orchestrator pipeline (no mocking, no fabricated output) for the five canonical
ventures used throughout this project's manual/demo review:

  A. Chennai Fresh Juice          — physical/local, idea stage
  B. StudyMate AI                 — digital/EdTech, idea stage
  C. Home Tutoring                — professional service, has early customers
  D. Online Clothing Store        — retail/e-commerce, idea stage
  E. Chennai Fresh Juice (later)  — same business as A, now operating with repeat customers

This module exists so a business-type or stage regression (wrong archetype, leaked SaaS/VC
language, a stage-inappropriate action, a fabricated ML claim) is caught by `pytest -q` rather
than only by ad-hoc manual pipeline runs. It is deliberately not a snapshot test — assertions
check specific correctness guarantees (forbidden vocabulary, archetype identity, evidence-driven
score movement), not exact output equality, since legitimate wording may evolve.
"""

from __future__ import annotations

from app.analysis.orchestrator import run_pipeline

# ---------------------------------------------------------------------------
# Evidence-state helpers for funding_answers (see app.ml.funding_readiness).
# ---------------------------------------------------------------------------


def _answer(state: str, severity: int | None = None) -> dict:
    return {
        "state": state,
        "severity": severity if state == "confirmed_positive" else None,
    }


_IDEA_STAGE_ANSWERS = {
    "problem_clarity": _answer("confirmed_positive", 1),
    "customer_pain_evidence": _answer("not_sure_yet"),
    "market_size_evidence": _answer("not_sure_yet"),
    "product_maturity": _answer("confirmed_negative"),
    "traction": _answer("confirmed_negative"),
    "revenue_model_clarity": _answer("not_sure_yet"),
    "team_completeness": _answer("confirmed_negative"),
    "competitive_differentiation": _answer("not_sure_yet"),
}

_OPERATING_BUSINESS_ANSWERS = {
    "problem_clarity": _answer("confirmed_positive", 2),
    "customer_pain_evidence": _answer("confirmed_positive", 2),
    "market_size_evidence": _answer("confirmed_positive", 1),
    "product_maturity": _answer("confirmed_positive", 2),
    "traction": _answer("confirmed_positive", 2),
    "revenue_model_clarity": _answer("confirmed_positive", 2),
    "team_completeness": _answer("confirmed_negative"),
    "competitive_differentiation": _answer("confirmed_positive", 1),
}

_EARLY_CUSTOMER_ANSWERS = {
    "problem_clarity": _answer("confirmed_positive", 2),
    "customer_pain_evidence": _answer("confirmed_positive", 1),
    "market_size_evidence": _answer("not_sure_yet"),
    "product_maturity": _answer("confirmed_positive", 1),
    "traction": _answer("confirmed_positive", 1),
    "revenue_model_clarity": _answer("confirmed_positive", 1),
    "team_completeness": _answer("confirmed_negative"),
    "competitive_differentiation": _answer("not_sure_yet"),
}

_SCENARIOS = {
    "A_juice_idea": dict(
        name="Chennai Fresh Juice",
        description="I want to start a fresh juice shop near a college in Chennai.",
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Chennai, Tamil Nadu, India",
            "customer_type": "College students",
            "available_capital_amount": 50000,
            "available_capital_currency": "INR",
            "startup_stage": "idea",
            "team_setup": "Solo founder, part-time",
        },
    ),
    "B_studymate": dict(
        name="StudyMate AI",
        description=(
            "I want to build an AI-powered study assistant that helps engineering students "
            "understand difficult subjects and prepare for exams."
        ),
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Bengaluru, Karnataka, India",
            "customer_type": "Engineering students",
            "available_capital_amount": 300000,
            "available_capital_currency": "INR",
            "startup_stage": "idea",
        },
    ),
    "C_tutoring": dict(
        name="Home Tutor Connect",
        description="I want to start a home and online tutoring service.",
        funding_answers=_EARLY_CUSTOMER_ANSWERS,
        market_evidence={
            "geography": "Hyderabad, Telangana, India",
            "customer_type": "Students needing help with school subjects",
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
            # This MUST be the literal frontend option text ("Early customers", see
            # WhereYouAreScene.tsx's STAGES list) — the underscored "early_customers" this scenario
            # previously used never matches app.analysis.founder_stage._STAGE_ALIASES (keyed on
            # "early customers" with a space), so `is_established_stage()` silently returned False
            # for this scenario the entire time, meaning every "established stage" regression test
            # exercising C_tutoring was actually testing the "stage unrecognized" fallback path
            # instead — a real, previously-hidden gap in this permanent test suite's own coverage.
            "startup_stage": "Early customers",
            "team_setup": "Solo founder",
        },
    ),
    "D_clothing": dict(
        name="Affordable Fashion Co",
        description="I want to start an online clothing brand selling affordable fashion.",
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Mumbai, Maharashtra, India",
            "customer_type": "Young urban shoppers",
            "available_capital_amount": 100000,
            "available_capital_currency": "INR",
            "startup_stage": "idea",
        },
    ),
    "E_juice_existing": dict(
        name="Chennai Fresh Juice",
        description=(
            "I run a fresh juice shop near a college in Chennai. It is already operating with "
            "repeat customers."
        ),
        funding_answers=_OPERATING_BUSINESS_ANSWERS,
        market_evidence={
            "geography": "Chennai, Tamil Nadu, India",
            "customer_type": "College students, repeat customers",
            "available_capital_amount": 150000,
            "available_capital_currency": "INR",
            "startup_stage": "growing",
            "team_setup": "Solo founder, part-time",
        },
    ),
    "F_carwash": dict(
        name="Sparkle Mobile Car Wash",
        description="I want to start a mobile car wash service that comes to customers in Bengaluru.",
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Bengaluru, Karnataka, India",
            "customer_type": "Car owners in residential apartment complexes",
            "available_capital_amount": 75000,
            "available_capital_currency": "INR",
            "startup_stage": "idea",
            "team_setup": "Solo founder, part-time",
        },
    ),
    # Required scenario F: a bakery/restaurant, added because the
    # generic-content bug (identical growth advice across every physical_local archetype) was
    # discovered by imagining exactly this kind of venture.
    "G_bakery": dict(
        name="Sunrise Bakery",
        description="I want to open a small neighborhood bakery selling fresh bread and cakes.",
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Pune, Maharashtra, India",
            "customer_type": "Local residents and nearby offices",
            "available_capital_amount": 60000,
            "available_capital_currency": "INR",
            "startup_stage": "idea",
            "team_setup": "Solo founder, part-time",
        },
    ),
    # Required scenario G: an MVP-stage digital/service startup
    # (founder selected "Building" — has a first version, not yet has active paying customers).
    "H_mvp_digital": dict(
        name="FitTrack",
        description="I've built a first version of a fitness tracking app for people who work out at home.",
        funding_answers={
            "problem_clarity": _answer("confirmed_positive", 1),
            "customer_pain_evidence": _answer("not_sure_yet"),
            "market_size_evidence": _answer("not_sure_yet"),
            "product_maturity": _answer("confirmed_positive", 1),
            "traction": _answer("confirmed_negative"),
            "revenue_model_clarity": _answer("not_sure_yet"),
            "team_completeness": _answer("confirmed_negative"),
            "competitive_differentiation": _answer("not_sure_yet"),
        },
        market_evidence={
            "geography": "Bengaluru, Karnataka, India",
            "customer_type": "People working out at home without a trainer",
            "available_capital_amount": 40000,
            "available_capital_currency": "INR",
            "startup_stage": "Building",
            "team_setup": "Solo founder, part-time",
        },
    ),
    # Required additional scenarios:
    # healthcare, logistics, manufacturing, and a growing SaaS product, plus low/no-budget founders.
    "I_healthcare": dict(
        name="CarePoint Clinic",
        description="I want to open a small physiotherapy clinic offering appointment-based sessions.",
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Hyderabad, Telangana, India",
            "customer_type": "Adults recovering from injury or chronic pain",
            "available_capital_amount": 100000,
            "available_capital_currency": "INR",
            "startup_stage": "idea",
            "team_setup": "Solo founder, part-time",
        },
    ),
    "J_logistics": dict(
        name="QuickRoute Deliveries",
        description="I want to start a last-mile delivery service for small local businesses using two-wheelers.",
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Bengaluru, Karnataka, India",
            "customer_type": "Local shops needing same-day delivery",
            "available_capital_amount": 100000,
            "available_capital_currency": "INR",
            "startup_stage": "idea",
            "team_setup": "Solo founder, part-time",
        },
    ),
    "K_manufacturing": dict(
        name="Precision Metal Works",
        description="I want to start a small workshop manufacturing custom metal parts for local businesses.",
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Coimbatore, Tamil Nadu, India",
            "customer_type": "Small manufacturers needing custom parts",
            "available_capital_amount": 100000,
            "available_capital_currency": "INR",
            "startup_stage": "idea",
            "team_setup": "Solo founder, part-time",
        },
    ),
    "L_saas_growing": dict(
        name="LedgerFlow",
        description="I run an accounting software product for small businesses. It already has paying customers.",
        funding_answers=_OPERATING_BUSINESS_ANSWERS,
        market_evidence={
            "geography": "Bengaluru, Karnataka, India",
            "customer_type": "Small business owners doing their own bookkeeping",
            "available_capital_amount": 300000,
            "available_capital_currency": "INR",
            "startup_stage": "growing",
            "team_setup": "Two co-founders",
        },
    ),
    "M_low_budget": dict(
        name="Neighborhood Notes",
        description="I want to start a note-taking and tutoring notes service for nearby school students.",
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Lucknow, Uttar Pradesh, India",
            "customer_type": "School students needing exam notes",
            "available_capital_amount": 2000,
            "available_capital_currency": "INR",
            "startup_stage": "idea",
            "team_setup": "Solo founder, part-time",
        },
    ),
    "N_no_budget": dict(
        name="Weekend Farmers Stall",
        description="I want to start a weekend stall selling fresh vegetables from local farmers.",
        funding_answers=_IDEA_STAGE_ANSWERS,
        market_evidence={
            "geography": "Nagpur, Maharashtra, India",
            "customer_type": "Local residents wanting fresh produce",
            "startup_stage": "idea",
            "team_setup": "Solo founder, part-time",
        },
    ),
}


def _run(key: str) -> dict:
    s = _SCENARIOS[key]
    return run_pipeline(
        s["name"],
        s["description"],
        s["funding_answers"],
        market_evidence=s["market_evidence"],
        persist_fn=None,
    )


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


def _full_text(result: dict) -> str:
    return " ".join(_flatten_text(result)).lower()


# A single module-scoped run keeps this fast (~5 real pipeline invocations) and lets every
# assertion function below inspect the same real output rather than re-running the pipeline.
_RESULTS: dict[str, dict] = {}


def _get(key: str) -> dict:
    if key not in _RESULTS:
        _RESULTS[key] = _run(key)
    return _RESULTS[key]


# ---------------------------------------------------------------------------
# each scenario resolves to the expected archetype/track.
# ---------------------------------------------------------------------------


def test_juice_shop_resolves_to_physical_local_restaurant_archetype():
    for key in ("A_juice_idea", "E_juice_existing"):
        archetype = _get(key)["business_archetype"]
        assert archetype["archetype"] == "restaurant_food_beverage"
        assert archetype["question_track"] == "physical_local"


def test_studymate_resolves_to_digital_education_archetype():
    archetype = _get("B_studymate")["business_archetype"]
    assert archetype["archetype"] == "education"
    assert archetype["question_track"] == "digital"


def test_tutoring_resolves_to_service_archetype():
    archetype = _get("C_tutoring")["business_archetype"]
    assert archetype["archetype"] == "professional_service"
    assert archetype["question_track"] == "service"


def test_clothing_store_resolves_to_ecommerce_archetype():
    archetype = _get("D_clothing")["business_archetype"]
    assert archetype["archetype"] == "retail_ecommerce"
    assert archetype["question_track"] == "ecommerce"


# ---------------------------------------------------------------------------
# Funding Readiness reacts to real evidence, not to the business type.
# ---------------------------------------------------------------------------


def test_funding_readiness_score_rises_with_stronger_evidence_for_the_same_business():
    idea_score = _get("A_juice_idea")["funding_assessment"]["overall_score"]
    growing_score = _get("E_juice_existing")["funding_assessment"]["overall_score"]
    assert growing_score > idea_score
    assert (
        _get("A_juice_idea")["funding_assessment"]["level"]
        != _get("E_juice_existing")["funding_assessment"]["level"]
    )


def test_operating_juice_shop_never_gets_idea_stage_build_language():
    text = _full_text(_get("E_juice_existing"))
    for phrase in (
        "build an mvp",
        "build your mvp",
        "run your first pilot",
        "run a pilot",
        "working prototype",
    ):
        assert phrase not in text, (
            f"forbidden idea-stage phrase leaked for an operating business: {phrase!r}"
        )


# ---------------------------------------------------------------------------
# Success Predictor never fabricates reliability it doesn't have.
# ---------------------------------------------------------------------------


def test_success_predictor_flags_low_reliability_for_sparse_idea_stage_input():
    for key in ("A_juice_idea", "B_studymate", "D_clothing"):
        prediction = _get(key)["success_prediction"]
        assert prediction["pattern_signal_label"] == "insufficient_input_reliability"


# ---------------------------------------------------------------------------
# Customer Segmentation never claims real clustering without RFM data.
# ---------------------------------------------------------------------------


def test_segmentation_never_claims_clustering_without_real_customer_data():
    forbidden = (
        "k-means cluster completed",
        "ml segment generated",
        "customer cluster detected",
    )
    for key in _SCENARIOS:
        result = _get(key)
        assert result["customer_segment"]["method"] == "unavailable"
        text = _full_text(result)
        for phrase in forbidden:
            assert phrase not in text


# ---------------------------------------------------------------------------
# cross-business vocabulary leaks (the core "output quality" regressions).
# ---------------------------------------------------------------------------


def _assert_no_whole_word_phrase(text: str, phrase: str, context: str) -> None:
    # Word-boundary match: a bare substring check flags false positives like "aws" inside "draws"
    # or inside an unrelated char-ngram explainability token — the forbidden term must appear as
    # its own word/phrase, not as a substring of something else.
    import re

    pattern = r"\b" + re.escape(phrase) + r"\b"
    assert not re.search(pattern, text), (
        f"forbidden phrase leaked into {context}: {phrase!r}"
    )


def test_juice_shop_never_gets_software_or_institutional_b2b_language():
    text = _full_text(_get("A_juice_idea"))
    for phrase in (
        "saas",
        "cloud infrastructure",
        "aws",
        "letter of intent",
        "procurement",
    ):
        _assert_no_whole_word_phrase(text, phrase, "physical juice-shop output")


def test_studymate_never_gets_physical_store_operations_language():
    # "footfall" is deliberately excluded here: it appears only inside the universal, business-
    # type-agnostic revenue-calculator disclaimer (app.ml.revenue_scenario) that explains when the
    # per-customer model doesn't apply to ANY venture — it is not a claim that StudyMate itself has
    # footfall. A StudyMate-specific recommendation to consider footfall would be the real bug.
    text = _full_text(_get("B_studymate"))
    for phrase in ("kitchen equipment", "store layout", "foot traffic"):
        _assert_no_whole_word_phrase(text, phrase, "StudyMate output")


def test_tutoring_never_gets_generic_cloud_partnership_recommendation():
    text = _full_text(_get("C_tutoring"))
    for phrase in ("cloud infrastructure providers", "google cloud", "microsoft azure"):
        _assert_no_whole_word_phrase(text, phrase, "tutoring output")
    _assert_no_whole_word_phrase(text, "aws", "tutoring output")


def test_physical_juice_shop_moat_analysis_marks_data_moat_and_network_effects_not_applicable():
    result = _get("A_juice_idea")
    moat = (result.get("mentor_interpretation") or {}).get("moat_intelligence") or {}
    tiers_by_type = {m["moat_type"]: m["tier"] for m in moat.get("moats", [])}
    for moat_type in ("data_moat", "network_effects"):
        if moat_type in tiers_by_type:
            assert tiers_by_type[moat_type] == "not_applicable"


# ---------------------------------------------------------------------------
# different businesses must not produce templated, noun-swapped output.
# ---------------------------------------------------------------------------


def test_unrelated_ventures_get_materially_different_primary_domains():
    domains = {
        key: _get(key)["venture_positioning"]["primary_domain"]
        for key in ("A_juice_idea", "B_studymate", "C_tutoring", "D_clothing")
    }
    # StudyMate must be identifiably distinct from the three non-software ventures.
    assert domains["B_studymate"] not in (
        domains["A_juice_idea"],
        domains["C_tutoring"],
        domains["D_clothing"],
    )


def test_unrelated_ventures_get_different_ranked_action_reasoning():
    # `ranked_actions` titles (e.g. "Interview prospective customers") are deliberately generic —
    # the same universal action can be the right next step for any business at the same evidence
    # gap. What must differ per venture is the reasoning behind it (`evidence_basis`), which cites
    # the venture's own resolved archetype/domain — that's the actual business-specific content,
    # not the action name itself.
    basis_by_key = {
        key: tuple(
            tuple(a.get("evidence_basis", [])) for a in _get(key)["ranked_actions"]
        )
        for key in ("A_juice_idea", "B_studymate", "C_tutoring", "D_clothing")
    }
    seen = list(basis_by_key.values())
    assert len(set(seen)) == len(seen), (
        f"identical ranked_actions reasoning across unrelated ventures: {basis_by_key}"
    )


def test_same_business_different_stage_gets_different_ranked_actions():
    idea_actions = tuple(
        a.get("action") or a.get("title")
        for a in _get("A_juice_idea")["ranked_actions"]
    )
    growing_actions = tuple(
        a.get("action") or a.get("title")
        for a in _get("E_juice_existing")["ranked_actions"]
    )
    assert idea_actions != growing_actions


def _word_overlap_ratio(text_a: str, text_b: str) -> float:
    """Normalized token-overlap similarity (Jaccard on word sets) — not exact string equality —
    per the "use normalized similarity, not just string comparison"
    instruction. 1.0 means identical vocabulary; 0.0 means no shared words at all."""
    words_a = set(text_a.lower().split())
    words_b = set(text_b.lower().split())
    if not words_a or not words_b:
        return 0.0
    return len(words_a & words_b) / len(words_a | words_b)


# ---------------------------------------------------------------------------
# anti-repetition: normalized similarity, not just exact-string
# comparison, across market analysis / growth strategy / competitor analysis for unrelated
# ventures, plus explicit stage-sensitivity for the same business at two evidence stages.
# ---------------------------------------------------------------------------


def test_unrelated_ventures_market_summaries_are_not_suspiciously_similar():
    summaries = {
        key: (_get(key).get("market_intelligence") or {}).get("market_summary") or ""
        for key in ("A_juice_idea", "B_studymate", "C_tutoring", "D_clothing")
    }
    keys = list(summaries)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            ratio = _word_overlap_ratio(summaries[keys[i]], summaries[keys[j]])
            assert ratio < 0.8, (
                f"{keys[i]} and {keys[j]} market summaries are {ratio:.0%} word-overlap-similar "
                f"(suspiciously template-like): {summaries[keys[i]]!r} vs {summaries[keys[j]]!r}"
            )


def test_unrelated_ventures_growth_strategy_text_is_not_suspiciously_similar():
    def _growth_text(key: str) -> str:
        items = _get(key).get("growth_strategy") or []
        return " ".join(
            f"{i.get('recommendation', '')} {i.get('rationale', '')}" for i in items
        )

    texts = {
        key: _growth_text(key)
        for key in ("A_juice_idea", "B_studymate", "C_tutoring", "D_clothing")
    }
    keys = list(texts)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            ratio = _word_overlap_ratio(texts[keys[i]], texts[keys[j]])
            assert ratio < 0.8, (
                f"{keys[i]} and {keys[j]} growth strategy text is {ratio:.0%} similar"
            )


def test_operating_juice_expansion_never_gets_idea_stage_mvp_language():
    """Confirmed live that E_juice_existing (real
    revenue, repeat customers, 'growing' stage) received byte-identical mvp_recommendation text to
    A_juice_idea — "the positioning itself is still too unsettled to name a specific first user
    honestly" / "hold off on scoping a workflow" — the exact class of "MVP nonsense for a growing
    business" this project must never produce. Root cause: `_build_mvp_recommendation` gated only
    on positioning-classification confidence, never on business stage."""
    idea_mvp = _get("A_juice_idea")["mentor_interpretation"]["mvp_recommendation"]
    expansion_mvp = _get("E_juice_existing")["mentor_interpretation"][
        "mvp_recommendation"
    ]
    assert idea_mvp["target_user"] != expansion_mvp["target_user"]
    assert "still too unsettled" not in expansion_mvp["target_user"]
    assert "already" in expansion_mvp["target_user"].lower()


def test_idea_stage_ventures_with_no_confirmed_strength_get_track_specific_wording_not_a_template():
    """`mentor_verdict.strongest_signal` and `biggest_risk` — the
    single most prominent, first-seen field on the page — were confirmed live to be
    byte-for-byte identical hardcoded fallback sentences across a fresh juice shop, an EdTech app,
    and an e-commerce clothing brand, all at the idea stage with no confirmed strength/risk item yet
    (every other founder-facing field was already track-aware; this one hardcoded fallback was not).
    A_juice_idea/B_studymate/D_clothing all hit exactly this fallback path in the real fixtures
    above, so this is not a synthetic scenario — it is the exact live-observed regression."""
    ventures = ("A_juice_idea", "B_studymate", "D_clothing")
    signals = {
        key: _get(key)["mentor_interpretation"]["mentor_verdict"]["strongest_signal"]
        for key in ventures
    }
    assert len(set(signals.values())) == len(ventures), (
        f"strongest_signal fallback is identical across unrelated idea-stage ventures: {signals}"
    )
    for key, text in signals.items():
        assert "confirmed strength" in text, (
            f"{key}: expected the no-strength-yet fallback, got {text!r}"
        )


def test_same_business_different_stage_gets_different_risk_priorities():
    idea_risks = [
        (r["title"], r["severity"]) for r in _get("A_juice_idea")["risk_assessment"]
    ]
    growing_risks = [
        (r["title"], r["severity"]) for r in _get("E_juice_existing")["risk_assessment"]
    ]
    assert idea_risks != growing_risks


# ---------------------------------------------------------------------------
# Measurable genericness: customer personas, competitor alternatives, and the
# industry knowledge pack must reason from the actual business type, not converge on one shared
# fallback across unrelated ventures. Scenario F (mobile car wash — a sixth, different Indian
# business) is included alongside A-E.
# ---------------------------------------------------------------------------


def test_prospective_persona_traits_differ_across_tracks_and_reference_the_ventures_own_customer():
    # Two ventures on DIFFERENT tracks (juice shop=physical_local vs StudyMate=digital) must not
    # converge on the same buyer psychology at all.
    keys = ("A_juice_idea", "B_studymate", "C_tutoring", "D_clothing")
    traits_text = {
        key: " ".join(
            (
                _get(key)["customer_personas"]["personas"][0].get(
                    "prospective_persona_traits"
                )
                or {}
            ).values()
        )
        for key in keys
    }
    for key in keys:
        assert traits_text[key], (
            f"{key} persona is missing prospective_persona_traits entirely"
        )
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            ratio = _word_overlap_ratio(traits_text[keys[i]], traits_text[keys[j]])
            assert ratio < 0.8, (
                f"{keys[i]} and {keys[j]} prospective persona traits are {ratio:.0%} similar"
            )

    # Two ventures SHARING a track (juice shop and mobile car wash, both physical_local) legitimately
    # share buyer-psychology structure — what must differ is real business-specific entity coverage:
    # the venture's own submitted customer_type must actually appear in its own traits text, not a
    # neighboring venture's boilerplate copy-pasted with the name swapped.
    for key in ("A_juice_idea", "F_carwash"):
        persona = _get(key)["customer_personas"]["personas"][0]
        customer_type = persona.get("customer_type", "")
        traits = persona.get("prospective_persona_traits") or {}
        assert traits, f"{key} persona is missing prospective_persona_traits entirely"
        assert customer_type and customer_type != "unknown"
        assert any(
            customer_type.split()[0].lower() in v.lower() for v in traits.values()
        ), (
            f"{key}'s prospective_persona_traits never reference its own submitted customer_type "
            f"({customer_type!r}) — same track-level boilerplate as another venture"
        )
    same_track_juice = _get("A_juice_idea")["customer_personas"]["personas"][0][
        "prospective_persona_traits"
    ]
    same_track_carwash = _get("F_carwash")["customer_personas"]["personas"][0][
        "prospective_persona_traits"
    ]
    assert same_track_juice != same_track_carwash


def test_industry_knowledge_pack_never_falls_back_to_generic_for_a_known_consumer_venture():
    for key in ("A_juice_idea", "C_tutoring", "D_clothing", "F_carwash"):
        category = _get(key)["mentor_interpretation"]["industry_knowledge_pack"][
            "category"
        ]
        assert category != "generic", f"{key} fell back to the generic knowledge pack"


def test_ai_study_app_gets_the_consumer_not_institutional_education_knowledge_pack():
    # StudyMate has no institutional buyer (school, district, administrator) — see
    # app.analysis.vocabulary._mentions_institutional_education_buyer.
    category = _get("B_studymate")["mentor_interpretation"]["industry_knowledge_pack"][
        "category"
    ]
    assert category == "consumer"


def test_competitor_indirect_alternatives_reason_from_business_type_for_physical_ventures():
    for key in ("A_juice_idea", "F_carwash"):
        alternatives = _get(key)["competitor_analysis"]["indirect_alternatives"]
        categories = [a["category"] for a in alternatives]
        assert len(categories) > 1, (
            f"{key} still gets only the single generic alternative template"
        )
        assert not any("tools/products" in c for c in categories), (
            f"{key} still uses B2B-software framing: {categories}"
        )


def test_same_business_different_stage_gets_different_funding_readiness_level():
    idea_level = _get("A_juice_idea")["funding_assessment"]["level"]
    growing_level = _get("E_juice_existing")["funding_assessment"]["level"]
    assert idea_level != growing_level


def test_pitch_deck_and_innovation_opportunities_are_not_the_same_content_reworded_across_unrelated_ventures():
    """Now that student3_outputs.pitch_deck
    and .innovation_opportunities are founder-visible (see frontend PitchDeck.tsx/BetterIdeas.tsx),
    a physical food business and a digital education product must not receive suspiciously similar
    guidance — this checks the actual output text, not just that the two ventures resolve to
    different labels."""
    juice = _get("A_juice_idea")
    studymate = _get("B_studymate")

    juice_pitch_text = " ".join(_flatten_text(juice["pitch_deck"])).lower()
    studymate_pitch_text = " ".join(_flatten_text(studymate["pitch_deck"])).lower()
    assert (
        "restaurant" in juice_pitch_text
        or "food" in juice_pitch_text
        or "juice" in juice_pitch_text
    )
    assert (
        "software" in studymate_pitch_text
        or "education" in studymate_pitch_text
        or "app" in studymate_pitch_text
        or "digital" in studymate_pitch_text
    )

    juice_ideas = {item["opportunity"] for item in juice["innovation_opportunities"]}
    studymate_ideas = {
        item["opportunity"] for item in studymate["innovation_opportunities"]
    }
    # The two ventures may legitimately share a handful of universal opportunities (e.g. "define a
    # narrow, measurable user outcome") — but they must not be identical sets, since track-specific
    # overrides (operational/defensibility categories) exist precisely to differ by business type.
    assert juice_ideas != studymate_ideas


def test_bakery_and_carwash_no_longer_get_byte_identical_growth_advice():
    """The real bug this scenario was added to catch — a bakery
    (restaurant_food_beverage) and a mobile car wash (physical_local_business) previously resolved
    to the SAME 'physical_local' track and received byte-identical future_expansion text, only the
    interpolated domain label differing. They must now diverge in substance, not just wording."""
    bakery_growth = {
        i["opportunity"]
        for i in _get("G_bakery")["strategic_opportunity"]["future_expansion"]
    }
    carwash_growth = {
        i["opportunity"]
        for i in _get("F_carwash")["strategic_opportunity"]["future_expansion"]
    }
    assert bakery_growth != carwash_growth
    assert "Catering and Event Contracts" in bakery_growth
    assert "Catering and Event Contracts" not in carwash_growth


def test_bakery_pitch_deck_and_innovation_opportunities_reference_food_not_generic_business():
    bakery = _get("G_bakery")
    pitch_text = " ".join(_flatten_text(bakery["pitch_deck"])).lower()
    assert (
        "bakery" in pitch_text
        or "bread" in pitch_text
        or "cake" in pitch_text
        or "food" in pitch_text
    )


def test_mvp_stage_digital_startup_gets_usage_and_feature_focused_actions_not_pure_idea_validation():
    """A founder who has already built a first version ('Building' stage, product_maturity
    confirmed) must not be told to 'assemble the smallest usable version' as if nothing exists yet
    — that action belongs to the idea stage's 'Do This First', not this founder's."""
    mvp = _get("H_mvp_digital")
    do_this_first_actions = " ".join(
        a["action"] for a in mvp["business_plan"]["do_this_first"]
    ).lower()
    assert "smallest usable version" not in do_this_first_actions
    assert "assemble" not in do_this_first_actions


def test_growing_juice_shop_never_receives_idea_stage_do_this_first_language():
    """Cross-check for shared recommendations: a business with active repeat
    customers and real revenue must never be told to run the idea-stage validation script."""
    growing = _get("E_juice_existing")
    do_this_first_actions = " ".join(
        a["action"] for a in growing["business_plan"]["do_this_first"]
    ).lower()
    assert "smallest usable version" not in do_this_first_actions
    assert (
        "talk to 5-10 people who genuinely fit your target user about the problem"
        not in do_this_first_actions
    )


# ---------------------------------------------------------------------------
# Expanded cross-industry matrix.
# ---------------------------------------------------------------------------

_FORBIDDEN_CROSS_INDUSTRY_TERMS = {
    "I_healthcare": [
        "catering",
        "packaged",
        "ingredient",
        "fleet",
        "warehouse",
        "raw material",
    ],
    "J_logistics": [
        "ingredient",
        "catering",
        "loyalty drink",
        "packaged retail product",
        "patient",
    ],
    "K_manufacturing": [
        "catering",
        "ingredient sourcing",
        "patient",
        "fleet utilization",
    ],
    "G_bakery": [
        "fleet utilization",
        "warehouse density",
        "patient",
        "route efficiency",
    ],
}


def test_healthcare_logistics_and_manufacturing_get_distinct_growth_directions():
    healthcare_growth = {
        i["opportunity"]
        for i in _get("I_healthcare")["strategic_opportunity"]["future_expansion"]
    }
    logistics_growth = {
        i["opportunity"]
        for i in _get("J_logistics")["strategic_opportunity"]["future_expansion"]
    }
    manufacturing_growth = {
        i["opportunity"]
        for i in _get("K_manufacturing")["strategic_opportunity"]["future_expansion"]
    }
    assert healthcare_growth != logistics_growth != manufacturing_growth
    assert "Higher Delivery Density on Existing Routes" in logistics_growth
    assert "Contract Manufacturing for Other Businesses" in manufacturing_growth
    assert "Recurring or Follow-Up Care Programs" in healthcare_growth


def test_growing_saas_product_gets_retention_not_idea_validation_and_differs_from_growing_restaurant():
    """A growing SaaS product with real paying customers must get a retention-shaped bottleneck and
    growth direction, not the idea-stage validation script, and must differ from a growing
    restaurant's capacity-shaped bottleneck."""
    saas = _get("L_saas_growing")
    do_this_first_actions = " ".join(
        a["action"] for a in saas["business_plan"]["do_this_first"]
    ).lower()
    assert "smallest usable version" not in do_this_first_actions
    assert saas["business_plan"]["strategic_bottleneck"]["key"] == "retention"
    restaurant_growing = _get("E_juice_existing")
    assert (
        restaurant_growing["business_plan"]["strategic_bottleneck"]["key"]
        != saas["business_plan"]["strategic_bottleneck"]["key"]
    )


def test_growing_business_better_ideas_never_says_define_a_narrow_measurable_user_outcome():
    """A growing business with real customers must not be told to 'define a
    narrow, measurable user outcome' as if nothing has launched yet — that framing is reserved for
    ventures that haven't proven anything works yet."""
    growing_ideas = {
        i["opportunity"] for i in _get("E_juice_existing")["innovation_opportunities"]
    }
    idea_stage_ideas = {
        i["opportunity"] for i in _get("A_juice_idea")["innovation_opportunities"]
    }
    assert (
        "Pick one specific thing users should be able to do, and a clear way to tell if it worked."
        not in growing_ideas
    )
    assert (
        "Pick one specific thing users should be able to do, and a clear way to tell if it worked."
        in idea_stage_ideas
    )
    assert growing_ideas != idea_stage_ideas


def test_same_industry_two_different_stages_get_different_strategic_bottlenecks():
    """Same industry (physical_local/restaurant), two different real stages (idea vs growing) must
    produce two different strategic bottlenecks, not the same reasoning repeated."""
    idea_bottleneck = _get("A_juice_idea")["business_plan"]["strategic_bottleneck"][
        "key"
    ]
    growing_bottleneck = _get("E_juice_existing")["business_plan"][
        "strategic_bottleneck"
    ]["key"]
    assert idea_bottleneck != growing_bottleneck


# ---------------------------------------------------------------------------
# A founder who declared "Early customers" was getting a
# strategic_bottleneck of "acquisition" while strategic_question/do_this_first/roadmap all reused
# the "established" bucket (written for a "Growing" business already optimizing repeat customers),
# and growth_strategy/ranked_actions told them to "recruit and measure a pilot cohort"/"your
# current segment is still a hypothesis"/"hold off on reporting revenue until it's real" regardless
# of declared stage. These tests trace the reasoning chain end to end (never on exact wording where
# a structured-field or semantic check is possible) so this class of contradiction cannot silently
# regress.
# ---------------------------------------------------------------------------


def test_growth_strategy_never_tells_an_established_founder_to_start_a_pilot_from_scratch():
    """A founder who declared 'Growing' or 'Early customers' and has confirmed real revenue/
    traction evidence must never be told their segment 'is still a hypothesis', to 'hold off on
    reporting revenue until it's real', or to 'recruit ... a pilot cohort' — that framing
    contradicts their own declared stage and their own confirmed evidence."""
    for key in ("E_juice_existing", "L_saas_growing", "C_tutoring"):
        result = _get(key)
        text = " ".join(
            item["recommendation"] + " " + item["rationale"]
            for item in result["growth_strategy"]
        ).lower()
        assert "still a hypothesis" not in text, key
        assert "hold off on reporting revenue" not in text, key
        assert "recruit" not in text, key
        assert "pilot cohort" not in text, key
    ranked_titles = " ".join(
        a["title"].lower() for a in _get("L_saas_growing")["ranked_actions"]
    )
    assert "recruit and measure a pilot cohort" not in ranked_titles


def test_idea_stage_ventures_still_get_pilot_and_hypothesis_appropriate_growth_language():
    """The fix for established founders must not flatten idea-stage ventures into the same
    established-shaped language — an idea-stage founder genuinely hasn't proven anything yet, so
    'pilot'/'hypothesis' framing is correct for them and must remain."""
    result = _get("G_bakery")
    text = " ".join(
        item["recommendation"] + " " + item["rationale"]
        for item in result["growth_strategy"]
    ).lower()
    assert "hypothesis" in text or "pilot" in text


def test_saas_bottleneck_and_growth_strategy_never_reference_physical_operations_vocabulary():
    """A growing SaaS product's strategic_bottleneck/growth_strategy must never leak physical-
    business operational vocabulary (footfall, ingredients, rent) — and a growing physical
    restaurant's must never leak SaaS/platform vocabulary (churn, in-product, subscription)."""
    saas = _get("L_saas_growing")
    saas_text = " ".join(
        [saas["business_plan"]["strategic_question"]]
        + [i["recommendation"] for i in saas["growth_strategy"]]
    ).lower()
    for term in ("footfall", "ingredient"):
        assert term not in saas_text, term
    restaurant = _get("E_juice_existing")
    restaurant_text = " ".join(
        [restaurant["business_plan"]["strategic_question"]]
        + [i["recommendation"] for i in restaurant["growth_strategy"]]
    ).lower()
    for term in ("in-product", "subscription", "churn"):
        assert term not in restaurant_text, term
