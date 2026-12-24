import joblib
import pytest
from app.analysis import planning
from app.ml.funding_readiness import assess_funding_readiness
from app.ml.segmentation import (
    SegmentationArtifactUnavailable,
    load_segmentation_artifact,
)
from sklearn.cluster import KMeans
from sklearn.preprocessing import RobustScaler


def test_planning_outputs_are_grounded_and_do_not_claim_traction():
    funding = assess_funding_readiness(
        {"problem_clarity": {"state": "confirmed_positive", "severity": 2}}
    )
    segment = planning.customer_segment(None, funding)
    actions = planning.ranked_actions(funding, None, segment)
    deck = planning.pitch_deck(
        "Nova", "A workflow tool for operations teams.", None, funding, segment, actions
    )

    assert segment["method"] == "unavailable"
    assert actions[0]["ranking_version"] == "next-action-rules-v1"
    next_steps = next(slide for slide in deck if slide["title"] == "What We Need Next")
    assert "No funding ask here" in " ".join(next_steps["content"])


def test_pitch_deck_what_we_need_next_reflects_the_founders_stated_goal_not_only_evidence_gaps():
    """Two ventures with identical (default, all-not-sure-yet)
    funding-readiness evidence would previously produce a byte-identical "What We Need Next" slide
    regardless of what the founder actually said they needed help with. The founder's own stated
    goal (key_constraint) must now change this slide's content."""
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(None, funding)
    actions = planning.ranked_actions(funding, None, segment)

    def next_step_slide(key_constraint):
        deck = planning.pitch_deck(
            "Nova",
            "A workflow tool for operations teams.",
            None,
            funding,
            segment,
            actions,
            key_constraint=key_constraint,
        )
        return " ".join(
            next(slide for slide in deck if slide["title"] == "What We Need Next")[
                "content"
            ]
        )

    no_goal = next_step_slide(None)
    customers_goal = next_step_slide("need_customers")
    money_goal = next_step_slide("limited_money")

    assert customers_goal != money_goal != no_goal
    assert "finding new customers" in customers_goal.lower()
    assert "limited budget" in money_goal.lower()
    assert (
        "No funding ask here" in customers_goal and "No funding ask here" in money_goal
    )


# --- Business-archetype override (juice-shop-near-college dilution bug) --------------------
#
# The trained industry classifier (`predict_industry`) is a bag-of-words model: "juice shop near
# my college" reads as "education" because "college"/"students" outvote "juice shop" on raw
# keyword count. `ranked_actions`/`innovation`/`growth_strategy`/`pitch_deck` used to build their
# prose straight from that raw `predicted_industry` string; these tests pin the fix — a confident
# `business_archetype` (see app.ml.business_archetype) must override it in the generated text.

_MISCLASSIFIED_INDUSTRY = {"predicted_industry": "education", "is_uncertain": False}
_CONFIDENT_JUICE_SHOP_ARCHETYPE = {
    "archetype": "restaurant_food_beverage",
    "label": "Restaurant / Food & Beverage",
    "confidence": 0.9,
    "is_uncertain": False,
}


def test_ranked_actions_prefers_confident_archetype_over_misclassified_industry():
    funding = assess_funding_readiness(
        {"problem_clarity": {"state": "not_sure_yet", "severity": 2}}
    )
    segment = planning.customer_segment(None, funding)
    actions = planning.ranked_actions(
        funding,
        _MISCLASSIFIED_INDUSTRY,
        segment,
        business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE,
    )
    serialized = str(actions).lower()
    assert "education" not in serialized
    assert "restaurant / food & beverage" in serialized


def test_innovation_prefers_confident_archetype_over_misclassified_industry():
    funding = assess_funding_readiness({})
    opportunities = planning.innovation(
        _MISCLASSIFIED_INDUSTRY,
        funding,
        business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE,
    )
    serialized = str(opportunities).lower()
    assert "education" not in serialized
    assert "restaurant / food & beverage" in serialized


def test_growth_strategy_prefers_confident_archetype_over_misclassified_industry():
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(None, funding)
    actions = planning.ranked_actions(
        funding,
        _MISCLASSIFIED_INDUSTRY,
        segment,
        business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE,
    )
    items = planning.growth_strategy(
        segment,
        actions,
        _MISCLASSIFIED_INDUSTRY,
        business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE,
    )
    serialized = str(items).lower()
    assert "education" not in serialized


def test_growth_strategy_acquisition_and_partnership_text_differs_by_business_track():
    """A live pipeline run showed `growth_strategy()`'s acquisition/
    partnership/retention recommendations were byte-for-byte identical for a Chennai juice shop and
    an AI study assistant at idea stage (both hit the generic no-segment-data fallback). Confirms
    the physical_local override now produces genuinely different, business-specific text."""
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(
        None, funding
    )  # always "unavailable" here -> no channels
    actions = planning.ranked_actions(funding, None, segment)

    physical_items = planning.growth_strategy(
        segment, actions, None, business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE
    )
    generic_items = planning.growth_strategy(
        segment, actions, None, business_archetype=None
    )

    physical_acquisition = next(
        i["recommendation"] for i in physical_items if i["area"] == "acquisition"
    )
    generic_acquisition = next(
        i["recommendation"] for i in generic_items if i["area"] == "acquisition"
    )
    assert physical_acquisition != generic_acquisition
    assert "foot traffic" in physical_acquisition.lower()

    physical_partnership = next(
        i["recommendation"] for i in physical_items if i["area"] == "partnership"
    )
    assert (
        "college" in physical_partnership.lower()
        or "office park" in physical_partnership.lower()
    )


def test_growth_strategy_never_uses_pilot_or_hypothesis_language_for_an_established_founder():
    """A founder who declared 'Growing' or 'Early customers' (see
    app.analysis.founder_stage.is_established_stage) was previously told, unconditionally, that their
    'current segment is still a hypothesis' and to 'hold off on reporting revenue until it's real' —
    contradicting their own declared stage. Confirms these items now branch on startup_stage."""
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(None, funding)
    actions = planning.ranked_actions(funding, None, segment, startup_stage="Growing")
    established_items = planning.growth_strategy(
        segment, actions, None, startup_stage="Growing"
    )
    idea_items = planning.growth_strategy(
        segment, actions, None, startup_stage="Just an idea"
    )

    established_text = str(established_items).lower()
    assert "still a hypothesis" not in established_text
    assert "hold off on reporting revenue" not in established_text
    assert "pilot cohort" not in established_text

    idea_text = str(idea_items).lower()
    assert "still a hypothesis" in idea_text
    assert "hold off on reporting revenue" in idea_text


def test_ranked_actions_never_tells_an_established_founder_to_recruit_a_fresh_pilot_cohort():
    """The 'traction' dimension's default action title ('Recruit and measure a pilot cohort') was
    forced to the top-ranked action for any founder whose traction evidence wasn't fully confirmed
    — including one who already declared 'Early customers'/'Growing'. An established founder gets a
    'strengthen existing evidence' action instead; an idea-stage founder keeps the original."""
    funding = assess_funding_readiness(
        {"traction": {"state": "confirmed_positive", "severity": 1}}
    )
    segment = planning.customer_segment(None, funding)

    established_actions = planning.ranked_actions(
        funding, None, segment, startup_stage="Early customers"
    )
    idea_actions = planning.ranked_actions(
        funding, None, segment, startup_stage="Just an idea"
    )

    established_titles = [a["title"] for a in established_actions]
    idea_titles = [a["title"] for a in idea_actions]
    assert (
        "Find a small group of real customers and track how they actually respond (a pilot)"
        not in established_titles
    )
    assert (
        "Find a small group of real customers and track how they actually respond (a pilot)"
        in idea_titles
    )


def test_pitch_deck_prefers_confident_archetype_over_misclassified_industry():
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(None, funding)
    deck = planning.pitch_deck(
        "Campus Fresh Juice",
        "A small juice shop near my college.",
        _MISCLASSIFIED_INDUSTRY,
        funding,
        segment,
        [],
        business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE,
    )
    idea_slide = next(slide for slide in deck if slide["title"] == "The Idea")
    serialized = str(idea_slide).lower()
    assert "education" not in serialized
    assert "restaurant / food & beverage" in serialized


def test_pitch_deck_solution_slide_never_says_mvp_or_prototype_for_a_physical_business():
    """The deck used to say "a demonstrable MVP
    or prototype outcome" unconditionally — software language for a juice shop, car wash, or
    bakery. Pitch Deck Simplification pass folded the old "Product" slide's track-aware content
    into "The Solution" — the same real-vs-fake-product distinction must still hold there."""
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(None, funding)
    deck = planning.pitch_deck(
        "Campus Fresh Juice",
        "A small juice shop near my college.",
        None,
        funding,
        segment,
        [],
        business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE,
    )
    solution_slide = next(slide for slide in deck if slide["title"] == "The Solution")
    serialized = str(solution_slide).lower()
    assert "mvp" not in serialized
    # The override text does say "not a prototype" (a deliberate negation) — the bug being pinned
    # is the positive recommendation to build one, so check for that specific phrase instead.
    assert "demonstrable mvp or prototype outcome" not in serialized
    assert "in-person trial" in serialized


def test_pitch_deck_launch_plan_and_money_slides_differ_by_track_when_no_channel_evidence_exists():
    """Quality Pass pitch-deck audit: at idea stage (no recommended_channels/pricing evidence yet),
    the go-to-market/business-model fallback text previously fell back to the exact same sentences
    for every business type — a juice shop and a StudyMate-style software product got a
    byte-for-byte identical deck for these slides. Pitch Deck Simplification pass renamed these to
    "How We Start"/"How It Makes Money" — the same track-awareness must still hold. Prove
    they differ, and that a physical business's fallback text talks about foot traffic, not a
    generic channel."""
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(
        None, funding
    )  # no evidence -> no recommended_channels
    physical_deck = planning.pitch_deck(
        "Campus Fresh Juice",
        "A small juice shop near my college.",
        None,
        funding,
        segment,
        [],
        business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE,
    )
    digital_archetype = {
        "archetype": "software_saas",
        "label": "Software / SaaS",
        "confidence": 0.9,
        "is_uncertain": False,
        "question_track": "digital",
    }
    digital_deck = planning.pitch_deck(
        "StudyMate AI",
        "An AI study assistant for students.",
        None,
        funding,
        segment,
        [],
        business_archetype=digital_archetype,
    )

    for slide_title in ("How We Start", "How It Makes Money"):
        physical_content = next(s for s in physical_deck if s["title"] == slide_title)[
            "content"
        ]
        digital_content = next(s for s in digital_deck if s["title"] == slide_title)[
            "content"
        ]
        assert physical_content != digital_content, (
            f"{slide_title} slide is identical across tracks"
        )

    physical_gtm = next(s for s in physical_deck if s["title"] == "How We Start")[
        "content"
    ]
    assert "foot traffic" in str(physical_gtm).lower()


def test_planning_nodes_fall_back_to_raw_industry_when_archetype_is_uncertain():
    """An uncertain/low-confidence archetype must never override a confident, correctly-matching
    classifier result — the override is a targeted dilution fix, not a blanket replacement."""
    funding = assess_funding_readiness({})
    uncertain_archetype = {
        "archetype": "other",
        "label": "Other / Unclassified",
        "confidence": 0.1,
        "is_uncertain": True,
    }
    opportunities = planning.innovation(
        {"predicted_industry": "saas"}, funding, business_archetype=uncertain_archetype
    )
    assert "saas" in str(opportunities).lower()


def test_risks_are_business_type_aware_not_identical_across_archetypes():
    """Critical Functional Acceptance Test finding: a live pipeline run showed `planning.risks()`
    produced byte-for-byte identical output for a physical juice shop and an AI study assistant —
    `risks(funding, industry)` accepted an `industry` argument it never actually read. This pins
    the fix: a confident `business_archetype` must now change the concrete mitigation/why-it-matters
    text for the categories where the business type genuinely changes the right next step."""
    funding = assess_funding_readiness({})
    physical = planning.risks(
        funding, None, business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE
    )
    digital = planning.risks(
        funding,
        None,
        business_archetype={
            "archetype": "software_saas",
            "label": "Software / SaaS",
            "confidence": 0.9,
            "is_uncertain": False,
            "question_track": "digital",
        },
    )
    physical_by_category = {r["category"]: r for r in physical}
    digital_by_category = {r["category"]: r for r in digital}
    for category in ("market", "financial", "regulatory_legal", "operations"):
        assert (
            physical_by_category[category]["mitigation"]
            != digital_by_category[category]["mitigation"]
        ), category
    # Backward-compatible default (no business_archetype) must be unchanged from before this fix.
    default = planning.risks(funding, None)
    assert default[0]["mitigation"] == "Interview target users before committing scope."


def test_risks_interpolate_real_location_for_physical_businesses_without_fabricating_data():
    funding = assess_funding_readiness({})
    result = planning.risks(
        funding,
        None,
        business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE,
        location="Chennai, Tamil Nadu, India",
    )
    operations_risk = next(r for r in result if r["category"] == "operations")
    assert "Chennai, Tamil Nadu, India" in operations_risk["mitigation"]
    # It must frame this as something the founder still has to verify, never as data this system
    # already knows or verified on its own.
    assert (
        "own" in operations_risk["mitigation"].lower()
        or "check" in operations_risk["mitigation"].lower()
    )


def test_risks_use_supported_categories_and_mitigations():
    risks = planning.risks(assess_funding_readiness({}), None)
    assert {risk["category"] for risk in risks} == {
        "market",
        "adoption",
        "competition",
        "technical",
        "operations",
        "financial",
        "regulatory_legal",
        "execution_team",
        "privacy_security",
    }
    assert all(risk["mitigation"] for risk in risks)


def test_pitch_deck_has_exactly_the_8_simplified_sections_and_labels_unknown_values():
    """The deck is now exactly the 8 plain-language slides a
    founder needs (Idea/Problem/Solution/Who Will Buy/How It Makes Money/Why This Can Work/
    How We Start/What We Need Next) — not an 18-slide VC-style deck. Real-Investor-Pitch pass
    renamed "What Makes It Different" -> "Why This Can Work" and "Simple Launch Plan" ->
    "How We Start" to match how a founder would actually pitch this to someone considering
    funding, supporting, or partnering with the venture."""
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(None, funding)
    deck = planning.pitch_deck(
        "Nova", "A workflow tool for operations teams.", None, funding, segment, []
    )
    titles = [slide["title"] for slide in deck]
    assert titles == [
        "The Idea",
        "The Problem",
        "The Solution",
        "Who Will Buy",
        "How It Makes Money",
        "Why This Can Work",
        "How We Start",
        "What We Need Next",
    ]
    money_slide = next(
        slide for slide in deck if slide["title"] == "How It Makes Money"
    )
    assert money_slide["evidence_status"] == "unknown"
    for slide in deck:
        assert len(slide["content"]) <= 3, f"{slide['title']} has more than 3 bullets"


def test_pitch_deck_prefers_the_validated_llm_venture_profile_over_track_templates_when_present():
    """`pitch_deck` used to be 100% track-templated and never read the
    validated LLM `venture_profile` even when one existed. "Who Will Buy" and "Why This Can Work"
    must now use the profile's genuinely venture-specific `who_its_for`/`strongest_opportunity`
    fields when present, while every other slide (still exactly 8, same titles) is unaffected."""
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(None, funding)
    venture_profile = {
        "executive_abstract": "A subscription meal-kit service for busy college students near campus.",
        "who_its_for": "college students living off-campus who don't have time to cook but want healthier food than delivery apps offer",
        "problem_solved": "students either skip meals or overspend on delivery because cooking takes too much time between classes",
        "strongest_opportunity": "a captive, walkable campus audience with predictable weekly demand and low delivery distance",
        "biggest_uncertainty": "whether students will commit to a weekly subscription instead of ordering ad hoc",
        "personalized_first_action": "Sell 10 trial subscriptions to students in one dorm this week before building anything else.",
        "procurement_items": [],
        "source": "llm",
    }

    deck_with_profile = planning.pitch_deck(
        "CampusEats",
        "A meal-kit subscription for students.",
        None,
        funding,
        segment,
        [],
        venture_profile=venture_profile,
    )
    deck_without_profile = planning.pitch_deck(
        "CampusEats",
        "A meal-kit subscription for students.",
        None,
        funding,
        segment,
        [],
        venture_profile=None,
    )

    titles = [slide["title"] for slide in deck_with_profile]
    assert titles == [slide["title"] for slide in deck_without_profile]
    assert len(titles) == 8

    who_will_buy = next(
        slide for slide in deck_with_profile if slide["title"] == "Who Will Buy"
    )
    assert "college students living off-campus" in who_will_buy["content"][0]
    assert who_will_buy["evidence_status"] == "verified evidence"

    why_this_can_work = next(
        slide for slide in deck_with_profile if slide["title"] == "Why This Can Work"
    )
    assert "captive, walkable campus audience" in why_this_can_work["content"][0]
    assert why_this_can_work["evidence_status"] == "verified evidence"

    problem_slide = next(
        slide for slide in deck_with_profile if slide["title"] == "The Problem"
    )
    assert "skip meals or overspend" in problem_slide["content"][0]

    for slide in deck_with_profile:
        assert len(slide["content"]) <= 3


def test_segmentation_artifact_can_be_loaded_and_rejected_when_version_is_wrong(
    tmp_path,
):
    artifact_path = tmp_path / "segmentation_artifact.joblib"
    scaler = RobustScaler().fit([[0, 0, 0], [1, 1, 1]])
    model = KMeans(n_clusters=2, random_state=42, n_init=1).fit([[0, 0, 0], [1, 1, 1]])
    payload = {
        "schema_version": "1.0",
        "model_version": "v1",
        "feature_order": ["recency_days", "frequency", "monetary"],
        "selected_model_name": "kmeans",
        "selected_n_clusters": 4,
        "segment_label_mapping": {0: "Cluster 0", 1: "Cluster 1"},
        "scaler": scaler,
        "clustering_model": model,
        "cluster_profiles": [{"cluster_id": 0}, {"cluster_id": 1}],
    }
    joblib.dump(payload, artifact_path)

    loaded = load_segmentation_artifact(artifact_path)
    assert loaded["model_version"] == "v1"

    incompatible = dict(payload)
    incompatible["schema_version"] = "2.0"
    incompatible_path = tmp_path / "incompatible.joblib"
    joblib.dump(incompatible, incompatible_path)

    with pytest.raises(SegmentationArtifactUnavailable, match="schema version"):
        load_segmentation_artifact(incompatible_path)


def test_customer_segment_degrades_gracefully_without_customer_rfm():
    funding = assess_funding_readiness(
        {"problem_clarity": {"state": "confirmed_positive", "severity": 2}}
    )
    segment = planning.customer_segment(None, funding, customer_rfm=None)

    assert segment["method"] == "unavailable"
    assert "not supplied" in segment["limitations"][0]


def test_customer_segment_adds_prospective_heuristic_hypotheses_when_archetype_confident():
    """Forensic Cleanup + A brand-new venture's `customer_segment`
    used to return completely empty `characteristics` for every single idea-stage submission
    (real RFM data never exists at this stage) — making the feature dead weight in the normal
    product flow. This pins the fix: a confident business_archetype now populates 2 clearly-labeled
    non-ML hypotheses, while `method` stays "unavailable" (no clustering actually ran) so the
    feature is never mistaken for real data-driven segmentation."""
    funding = assess_funding_readiness({})
    segment = planning.customer_segment(
        None,
        funding,
        business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE,
        customer_type="College students and office workers",
    )
    assert segment["method"] == "unavailable"
    assert any(
        "College students and office workers" in c for c in segment["characteristics"]
    )
    assert any("Unverified hypothesis" in c for c in segment["characteristics"])
    assert any("non-ML" in e for e in segment["evidence_basis"])
    assert any("no clustering algorithm ran" in lim for lim in segment["limitations"])


def test_customer_segment_hypotheses_differ_by_business_archetype():
    funding = assess_funding_readiness({})
    juice_shop = planning.customer_segment(
        None, funding, business_archetype=_CONFIDENT_JUICE_SHOP_ARCHETYPE
    )
    saas = planning.customer_segment(
        None,
        funding,
        business_archetype={
            "archetype": "software_saas",
            "label": "Software / SaaS",
            "confidence": 0.9,
            "is_uncertain": False,
        },
    )
    assert juice_shop["characteristics"] != saas["characteristics"]


def test_ranking_changes_when_inputs_change():
    funding = assess_funding_readiness(
        {
            "problem_clarity": {"state": "confirmed_positive", "severity": 2},
            "traction": {"state": "confirmed_positive", "severity": 1},
        }
    )
    baseline_segment = planning.customer_segment(None, funding, customer_rfm=None)
    baseline_actions = planning.ranked_actions(funding, None, baseline_segment)

    richer_funding = assess_funding_readiness(
        {
            "problem_clarity": {"state": "confirmed_positive", "severity": 2},
            "traction": {"state": "confirmed_positive", "severity": 2},
            "revenue_model_clarity": {"state": "confirmed_positive", "severity": 2},
        }
    )
    richer_segment = planning.customer_segment(None, richer_funding, customer_rfm=None)
    richer_actions = planning.ranked_actions(richer_funding, None, richer_segment)

    assert baseline_actions[0]["title"] != richer_actions[0]["title"]
