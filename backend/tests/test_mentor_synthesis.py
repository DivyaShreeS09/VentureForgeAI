from app.analysis.founder_guidance import build_founder_guidance_items
from app.analysis.mentor_schemas import MentorInterpretation
from app.analysis.mentor_synthesis import build_deterministic_mentor

_FUNDING_ASSESSMENT = {
    "rubric_version": "v1",
    "overall_score": 35.0,
    "level": "early_stage",
    "breakdown": [
        {
            "dimension": "problem_clarity",
            "label": "Problem Clarity",
            "state": "confirmed_positive",
            "raw_score": 2,
            "max_score": 2,
            "weight": 0.14,
            "weighted_contribution": 14.0,
            "scale_description": "Specific, well-defined problem",
        },
        {
            "dimension": "traction",
            "label": "Traction",
            "state": "confirmed_negative",
            "raw_score": 0,
            "max_score": 2,
            "weight": 0.14,
            "weighted_contribution": 0.0,
            "scale_description": "No users/customers",
        },
        {
            "dimension": "customer_pain_evidence",
            "label": "Evidence of Customer Pain",
            "state": "confirmed_negative",
            "raw_score": 0,
            "max_score": 2,
            "weight": 0.13,
            "weighted_contribution": 0.0,
            "scale_description": "No evidence provided",
        },
        {
            "dimension": "revenue_model_clarity",
            "label": "Revenue Model Clarity",
            "state": "not_sure_yet",
            "raw_score": 0,
            "max_score": 2,
            "weight": 0.11,
            "weighted_contribution": 0.0,
            "scale_description": "Not defined",
        },
        {
            "dimension": "market_size_evidence",
            "label": "Market Size Evidence",
            "state": "not_sure_yet",
            "raw_score": 0,
            "max_score": 2,
            "weight": 0.12,
            "weighted_contribution": 0.0,
            "scale_description": "No sizing provided",
        },
    ],
    "missing_evidence": ["revenue_model_clarity", "market_size_evidence"],
    "disclaimer": "deterministic rubric",
}

_JUDGE_SUMMARY = {
    "strengths": ["Problem Clarity: Specific, well-defined problem"],
    "weaknesses": [
        "Traction: No users/customers",
        "Evidence of Customer Pain: No evidence provided",
    ],
    "missing_evidence": ["Market Size Evidence", "Revenue Model Clarity"],
    "suggested_possibilities": [
        {
            "source_dimension": "revenue_model_clarity",
            "suggestion_label": "possibility",
            "starting_hypothesis": "x",
            "assumptions": [],
            "alternatives": [],
            "validation_task": "y",
        },
    ],
    "model_category": {
        "label": "b2b",
        "confidence": 0.5,
        "top_3": [],
        "local_explanation": None,
        "is_uncertain": False,
    },
    "venture_positioning": {
        "primary_domain": "Restaurant Operations Technology",
        "secondary_domains": [],
        "deployment_sectors": ["Restaurants"],
        "confidence": 0.8,
        "is_low_confidence": False,
        "resolution_source": "taxonomy_dominant",
    },
    "founder_guidance_items": build_founder_guidance_items(_FUNDING_ASSESSMENT),
}


def _build(**overrides):
    kwargs = dict(
        startup_name="WasteLess",
        startup_description="Software that helps small restaurants track inventory and reduce food waste.",
        judge_summary=_JUDGE_SUMMARY,
        funding_assessment=_FUNDING_ASSESSMENT,
    )
    kwargs.update(overrides)
    return build_deterministic_mentor(**kwargs)


def test_output_validates_against_the_mentor_schema():
    result = _build()
    validated = MentorInterpretation.model_validate(result)
    assert validated.source == "deterministic"


def test_idea_understanding_uses_submitted_fields():
    result = _build()
    assert "WasteLess" in result["idea_understanding"]["summary"]
    assert (
        "Restaurant Operations Technology"
        in result["idea_understanding"]["business_context"]
    )


def test_notices_a_real_customer_contradiction():
    """The mentor should politely flag it when the founder's own submitted fields name
    two different target customers — but never over a mere word-form difference."""
    result = _build(market_evidence={"customer_type": "Universities"})
    assert (
        "noticing two slightly different customers"
        in result["idea_understanding"]["business_context"]
    )
    assert "Universities" in result["idea_understanding"]["business_context"]


def test_no_false_positive_contradiction_for_matching_customer():
    result = _build(market_evidence={"customer_type": "restaurant owners"})
    assert (
        "noticing two slightly different customers"
        not in result["idea_understanding"]["business_context"]
    )


def test_idea_understanding_never_reads_as_raw_field_concatenation():
    """Product Intelligence pass regression: a real localhost test showed 'What We Understood'
    rendering as the literal concatenation "departmental store everyone Already testing or
    selling" — because the frontend used to append the target-customer and stage answers directly
    into `startup_description`. That duplication is now removed at the source
    (NewAnalysisContext.buildDescription only returns the raw idea), so `startup_description`
    reaching this function is always just the founder's own idea text — this test locks in that
    the terse, worst-case input from that live bug can never again render as a bare field dump."""
    result = _build(
        startup_name="grace supermarket",
        startup_description="departmental store",
        market_evidence={
            "customer_type": "everyone",
            "startup_stage": "Early customers",
        },
    )
    summary = result["idea_understanding"]["summary"]
    assert "everyone Already testing or selling" not in summary
    assert "departmental store everyone" not in summary


def test_idea_understanding_prefers_the_validated_llm_venture_profile_when_present():
    """The deterministic 'summary'/'target_user'/'problem' fields used
    to be built purely from raw text/archetype tables, never the validated LLM venture profile
    (app.analysis.venture_profile) even when one existed. A real synthesized executive_abstract must
    now be preferred over the raw-echo deterministic fallback."""
    venture_profile = {
        "executive_abstract": "A neighbourhood departmental store focused on everyday groceries and household essentials.",
        "who_its_for": "nearby households and walk-in customers looking for convenient daily essentials",
        "problem_solved": "local customers need a convenient, reliable place to buy household essentials without traveling far",
        "strongest_opportunity": "steady repeat purchases from a nearby residential customer base",
        "biggest_uncertainty": "whether enough nearby households will choose this over an existing option",
        "personalized_first_action": "Walk the immediate neighbourhood and count how many households pass daily.",
        "procurement_items": [],
        "source": "llm",
    }
    result = _build(
        startup_name="grace supermarket",
        startup_description="departmental store",
        market_evidence={"customer_type": "everyone"},
        venture_profile=venture_profile,
    )
    idea_understanding = result["idea_understanding"]
    assert "neighbourhood departmental store" in idea_understanding["summary"]
    assert (
        "nearby households and walk-in customers" in idea_understanding["target_user"]
    )
    assert "convenient, reliable place" in idea_understanding["problem"]


def test_idea_understanding_discloses_a_hybrid_business_form_as_an_assumption_not_a_forced_track():
    result = _build(market_evidence={"founder_declared_business_type": "hybrid"})
    assert "mix of business forms" in result["idea_understanding"]["business_context"]


def test_idea_understanding_discloses_an_unsure_business_form_as_an_inferred_assumption():
    result = _build(market_evidence={"founder_declared_business_type": "unsure"})
    assert (
        "weren't sure what kind of venture"
        in result["idea_understanding"]["business_context"]
    )


def test_no_contradiction_check_when_customer_type_is_absent():
    result = _build(market_evidence={})
    assert (
        "noticing two slightly different customers"
        not in result["idea_understanding"]["business_context"]
    )


def test_confirmed_strengths_carry_through_unchanged():
    result = _build()
    assert result["strengths"] == ["Problem Clarity: Specific, well-defined problem"]


def test_real_weaknesses_is_a_deprecated_passthrough_not_merged():
    """`real_weaknesses` is deprecated/backward-compat only — no merging, no
    coaching logic lives here anymore. See founder_guidance_items for the structured replacement.
    """
    result = _build()
    assert result["real_weaknesses"] == _JUDGE_SUMMARY["weaknesses"]


def test_hypotheses_become_suggested_possibilities_not_weaknesses():
    result = _build()
    assert (
        result["suggested_possibilities"] == _JUDGE_SUMMARY["suggested_possibilities"]
    )
    assert not any("Revenue Model Clarity" in w for w in result["real_weaknesses"])


def test_founder_guidance_items_never_use_confirmed_risk_for_todays_dimensions():
    """confirmed_negative must never automatically mean confirmed_risk — see
    app.analysis.founder_guidance. None of today's 8 rubric dimensions ever produce that category."""
    result = _build()
    categories = {item["category"] for item in result["founder_guidance_items"]}
    assert "confirmed_risk" not in categories


def test_founder_guidance_items_stage_aware_examples():
    """Locks in the four explicit stage-aware examples from the corrected plan."""
    result = _build()
    by_dimension = {
        item["dimension"]: item for item in result["founder_guidance_items"]
    }
    # No traction at idea/prototype stage -> validation opportunity, not a bare risk label.
    assert by_dimension["traction"]["category"] == "validation_opportunity"
    # Unknown/undefined pricing -> a discovery/pricing task.
    assert by_dimension["revenue_model_clarity"]["category"] == "discovery_question"


def test_founder_guidance_item_has_required_fields():
    result = _build()
    required = {
        "dimension",
        "category",
        "status",
        "title",
        "observation",
        "why_it_matters",
        "next_step",
        "example",
        "priority",
        "evidence_state",
        "source",
    }
    for item in result["founder_guidance_items"]:
        assert required <= set(item)
        assert "_weight" not in item
        assert item["category"] in {
            "strength",
            "improvement_opportunity",
            "discovery_question",
            "validation_opportunity",
            "confirmed_risk",
            "future_enhancement",
        }


def test_feature_gap_analysis_from_controlled_library():
    result = _build()
    gap = result["feature_gap_analysis"]
    assert {
        "present_capabilities",
        "recommended_capabilities",
        "premature_capabilities",
        "not_relevant_capabilities",
    } <= set(gap)


def test_mvp_recommendation_is_dependency_aware_and_scoped():
    result = _build()
    mvp = result["mvp_recommendation"]
    assert "pos_integration" not in mvp["included_capabilities"]
    assert len(mvp["included_capabilities"]) <= 2


def test_low_confidence_positioning_produces_no_premature_mvp():
    low_confidence_judge = {
        **_JUDGE_SUMMARY,
        "venture_positioning": {
            **_JUDGE_SUMMARY["venture_positioning"],
            "is_low_confidence": True,
        },
    }
    result = _build(judge_summary=low_confidence_judge)
    assert result["mvp_recommendation"]["included_capabilities"] == []


def test_validation_actions_precede_implementation_when_evidence_is_weak():
    result = _build()
    assert len(result["validation_plan"]) >= 1
    assert result["validation_plan"][0]["priority"] == 1
    # Confirmed-negative gaps (traction/customer_pain) must be validated ahead of not_sure_yet gaps.
    dims = [a["source_gap"] for a in result["validation_plan"]]
    assert dims.index("traction") < dims.index("market_size_evidence")


def test_roadmap_has_three_dependency_aware_periods():
    result = _build()
    periods = [p["period"] for p in result["roadmap_30_60_90"]]
    assert periods == ["days_1_30", "days_31_60", "days_61_90"]
    assert "discovery" in result["roadmap_30_60_90"][0]["focus"].lower()


def test_top_next_actions_between_3_and_5():
    result = _build()
    assert 3 <= len(result["top_next_actions"]) <= 5


def test_evidence_and_uncertainty_includes_all_required_caveats():
    result = _build()
    evidence = result["evidence_and_uncertainty"]
    assert evidence["model_category_caveat"]
    assert evidence["historical_pattern_signal_caveat"]
    assert isinstance(evidence["low_confidence_flags"], list)
    assert evidence["user_supplied_vs_suggested_summary"]
    assert evidence["unresolved_questions"] == [
        "Market Size Evidence",
        "Revenue Model Clarity",
    ]


def test_business_context_never_has_an_a_an_grammar_bug():
    low_confidence_judge = {
        **_JUDGE_SUMMARY,
        "venture_positioning": {
            **_JUDGE_SUMMARY["venture_positioning"],
            "primary_domain": "Enterprise AI",
            "deployment_sectors": [],
        },
    }
    result = _build(judge_summary=low_confidence_judge)
    assert (
        "as an Enterprise AI play" in result["idea_understanding"]["business_context"]
    )
    assert (
        "as a Enterprise AI play"
        not in result["idea_understanding"]["business_context"]
    )


def test_regulated_industry_description_overrides_biggest_risk():
    result = _build(
        startup_name="PawPatrol",
        startup_description="We underwrite pet insurance policies directly to consumers nationwide.",
    )
    assert "regulated industry" in result["mentor_verdict"]["biggest_risk"].lower()


_STRONG_FUNDING_ASSESSMENT = {
    "rubric_version": "v1",
    "overall_score": 100.0,
    "level": "ready",
    "breakdown": [
        {
            "dimension": dim,
            "label": dim.replace("_", " ").title(),
            "state": "confirmed_positive",
            "raw_score": 2,
            "max_score": 2,
            "weight": 0.125,
            "weighted_contribution": 12.5,
            "scale_description": "Strong",
        }
        for dim in (
            "problem_clarity",
            "customer_pain_evidence",
            "market_size_evidence",
            "product_maturity",
            "traction",
            "revenue_model_clarity",
            "team_completeness",
            "competitive_differentiation",
        )
    ],
    "missing_evidence": [],
    "disclaimer": "deterministic rubric",
}


def test_top_next_actions_stay_substantive_even_when_no_open_gaps_remain():
    strong_judge = {
        **_JUDGE_SUMMARY,
        "founder_guidance_items": build_founder_guidance_items(
            _STRONG_FUNDING_ASSESSMENT
        ),
    }
    result = _build(
        judge_summary=strong_judge, funding_assessment=_STRONG_FUNDING_ASSESSMENT
    )
    assert all(
        item["category"] == "strength"
        for item in strong_judge["founder_guidance_items"]
    )
    assert len(result["top_next_actions"]) >= 3


def test_roadmap_focus_does_not_say_discovery_for_a_ready_venture():
    strong_judge = {
        **_JUDGE_SUMMARY,
        "founder_guidance_items": build_founder_guidance_items(
            _STRONG_FUNDING_ASSESSMENT
        ),
        "venture_positioning": {
            **_JUDGE_SUMMARY["venture_positioning"],
            "is_low_confidence": False,
        },
    }
    result = _build(
        judge_summary=strong_judge, funding_assessment=_STRONG_FUNDING_ASSESSMENT
    )
    assert "discovery" not in result["roadmap_30_60_90"][0]["focus"].lower()


_ALL_IMPROVEMENT_OPPORTUNITY_FUNDING_ASSESSMENT = {
    "rubric_version": "v1",
    "overall_score": 50.0,
    "level": "developing",
    "breakdown": [
        {
            "dimension": dim,
            "label": dim.replace("_", " ").title(),
            "state": "confirmed_positive",
            "raw_score": 1,
            "max_score": 2,
            "weight": 0.125,
            "weighted_contribution": 6.25,
            "scale_description": "Partial",
        }
        for dim in (
            "problem_clarity",
            "customer_pain_evidence",
            "market_size_evidence",
            "product_maturity",
            "traction",
            "revenue_model_clarity",
            "team_completeness",
            "competitive_differentiation",
        )
    ],
    "missing_evidence": [],
    "disclaimer": "deterministic rubric",
}


def test_validation_plan_falls_back_to_improvement_items_for_a_confidently_physical_well_answered_venture():
    """Expo Acceptance Pass regression: a confidently physical business with every rubric
    dimension already answered reasonably (all improvement_opportunity, no open risk/discovery/
    validation gap) and — since capability suggestions are now suppressed for physical businesses
    (see app.ml.capability_library) — no capability-derived items either, previously produced a
    genuinely EMPTY validation_plan/founder_strategy, which rendered as an empty "Your Next Best
    Actions" section with nothing under its header. Must fall back to the real improvement_
    opportunity items rather than showing nothing."""
    physical_judge = {
        **_JUDGE_SUMMARY,
        "founder_guidance_items": build_founder_guidance_items(
            _ALL_IMPROVEMENT_OPPORTUNITY_FUNDING_ASSESSMENT
        ),
        "venture_positioning": {
            **_JUDGE_SUMMARY["venture_positioning"],
            "business_archetype": {
                "archetype": "restaurant_food_beverage",
                "confidence": 0.9,
                "is_uncertain": False,
                "physical_operations": True,
            },
        },
    }
    result = _build(
        judge_summary=physical_judge,
        funding_assessment=_ALL_IMPROVEMENT_OPPORTUNITY_FUNDING_ASSESSMENT,
        startup_description="I want to start a small restaurant near my college with a limited budget.",
    )
    assert result["feature_gap_analysis"]["present_capabilities"] == []
    assert result["feature_gap_analysis"]["recommended_capabilities"] == []
    assert result["validation_plan"], (
        "validation_plan must not be empty — the founder should never see a blank action section"
    )
    assert all(
        v["source_gap"]
        in dict.fromkeys(
            b["dimension"]
            for b in _ALL_IMPROVEMENT_OPPORTUNITY_FUNDING_ASSESSMENT["breakdown"]
        )
        for v in result["validation_plan"]
    )
    assert result["founder_report"]["founder_strategy"], (
        "founder_strategy (MissionControl's source) must not be empty either"
    )


def _breakdown_item(dimension: str, state: str, raw_score: int | None) -> dict:
    return {
        "dimension": dimension,
        "label": dimension.replace("_", " ").title(),
        "state": state,
        "raw_score": raw_score,
        "max_score": 2,
        "weight": 0.125,
        "weighted_contribution": 0.0,
        "scale_description": "test fixture",
    }


_ALL_DIMENSIONS = (
    "problem_clarity",
    "customer_pain_evidence",
    "market_size_evidence",
    "product_maturity",
    "traction",
    "revenue_model_clarity",
    "team_completeness",
    "competitive_differentiation",
)


def _stage_scenario_mentor(
    *,
    traction_state,
    traction_score,
    revenue_model_state,
    revenue_model_score,
    overall_score,
    level,
    product_maturity_state="confirmed_positive",
    product_maturity_score=1,
):
    """Expo Acceptance Pass, Priority 1 — builds a full funding_assessment/judge_summary fixture
    for one evidence-derived-stage scenario, deliberately never supplying `revenue_assumptions` or
    a `business_model`, so passing proves the stage ladder reads real rubric evidence
    (traction/revenue_model_clarity), not the separate optional numeric pricing field."""
    breakdown = [
        _breakdown_item(dim, "confirmed_positive", 1)
        for dim in _ALL_DIMENSIONS
        if dim not in ("traction", "revenue_model_clarity", "product_maturity")
    ]
    breakdown.append(_breakdown_item("traction", traction_state, traction_score))
    breakdown.append(
        _breakdown_item(
            "revenue_model_clarity", revenue_model_state, revenue_model_score
        )
    )
    breakdown.append(
        _breakdown_item(
            "product_maturity", product_maturity_state, product_maturity_score
        )
    )
    funding_assessment = {
        "rubric_version": "v1",
        "overall_score": overall_score,
        "level": level,
        "breakdown": breakdown,
        "missing_evidence": [],
        "disclaimer": "deterministic rubric",
    }
    judge_summary = {
        **_JUDGE_SUMMARY,
        "founder_guidance_items": build_founder_guidance_items(funding_assessment),
        "venture_positioning": {
            **_JUDGE_SUMMARY["venture_positioning"],
            "business_archetype": {
                "archetype": "restaurant_food_beverage",
                "confidence": 0.9,
                "is_uncertain": False,
                "physical_operations": True,
            },
        },
    }
    return build_deterministic_mentor(
        startup_name="Fresh Squeeze",
        startup_description="A juice shop near a college campus with a steady base of regular customers.",
        judge_summary=judge_summary,
        funding_assessment=funding_assessment,
        # Deliberately no revenue_estimate/business_model supplied — proves the ladder doesn't
        # depend on the separate numeric pricing field to recognize real evidence of revenue.
    )


def test_stage_scenario_A_idea_stage_no_customers_or_revenue():
    result = _stage_scenario_mentor(
        traction_state="confirmed_negative",
        traction_score=None,
        revenue_model_state="confirmed_negative",
        revenue_model_score=None,
        product_maturity_state="confirmed_negative",
        product_maturity_score=None,
        overall_score=20.0,
        level="early_stage",
    )
    assert result["funding_stage_ladder"]["current_stage"] == "idea"


def test_stage_scenario_B_pilot_stage_early_customers():
    result = _stage_scenario_mentor(
        traction_state="confirmed_positive",
        traction_score=1,  # "Early pilot users"
        revenue_model_state="not_sure_yet",
        revenue_model_score=None,
        overall_score=50.0,
        level="developing",
    )
    assert result["funding_stage_ladder"]["current_stage"] == "pilot"


def test_stage_scenario_C_existing_business_with_consistent_customers_and_revenue_reaches_revenue_stage():
    """The exact defect reported from live testing: a truthful founder with real paying customers
    (traction severity 2) and clear pricing/unit economics (revenue_model_clarity severity 2) must
    reach the 'revenue' stage — previously stuck at 'pilot' because no separate numeric price was
    supplied."""
    result = _stage_scenario_mentor(
        traction_state="confirmed_positive",
        traction_score=2,  # "Paying customers or recurring usage"
        revenue_model_state="confirmed_positive",
        revenue_model_score=2,  # "Clear pricing and unit economics"
        overall_score=93.0,
        level="ready",
    )
    assert result["funding_stage_ladder"]["current_stage"] == "revenue"
    assert result["funding_stage_ladder"]["current_stage_label"] == "Early Revenue"


def test_stage_scenario_D_growing_business_also_reaches_revenue_stage():
    """A 'Growing' self-reported founder with the same strong, consistent evidence as Scenario C
    must resolve identically — the evidence-derived ladder should agree with a business that
    genuinely has moved past a pilot, not contradict it."""
    result = _stage_scenario_mentor(
        traction_state="confirmed_positive",
        traction_score=2,
        revenue_model_state="confirmed_positive",
        revenue_model_score=2,
        overall_score=95.0,
        level="ready",
    )
    assert result["funding_stage_ladder"]["current_stage"] == "revenue"
    assert result["mentor_verdict"]["readiness_level"] == "ready"


def test_no_field_disappears_when_optional_agent_outputs_are_missing():
    result = _build(
        success_prediction=None,
        revenue_estimate=None,
        market_intelligence=None,
        competitor_analysis=None,
        customer_personas=None,
        business_model=None,
        market_evidence=None,
    )
    validated = MentorInterpretation.model_validate(result)
    assert validated.mvp_recommendation is not None
    assert validated.roadmap_30_60_90
    assert validated.evidence_and_uncertainty is not None


def test_verdict_next_step_matches_the_founder_declared_stage_not_the_weaker_evidence_derived_one():
    """The exact live-confirmed contradiction: an established juice shop (founder-declared 'Early
    customers'/'Growing') whose raw evidence signals hadn't independently confirmed revenue was
    told 'You have real revenue, which changes the conversation... Run a small, real-world trial of
    the core offering... not just a plan on paper' — the leading sentence correctly reflected the
    founder's declared stage, but the very next sentence contradicted it by using the idea-stage
    requirement text. Both sentences must now agree."""
    from app.analysis.mentor_synthesis import _build_mentor_verdict

    funding_assessment = {"overall_score": 20.0, "level": "early_stage"}
    # Evidence-derived stage stays "idea" (no traction/prototype/revenue signals set) even though
    # the founder declared this is an already-revenue-generating business.
    funding_stage_ladder = {
        "current_stage": "idea",
        "what_moves_you_to_next_stage": "Run a small, real-world trial of the core offering — a pop-up, a limited soft launch, or a single trial day — with real customers, not just a plan on paper.",
        "requirements_by_stage": {
            "idea": "Run a small, real-world trial of the core offering — a pop-up, a limited soft launch, or a single trial day — with real customers, not just a plan on paper.",
            "revenue": "Show the revenue is repeatable across more than one week or one customer segment, not a single good day.",
        },
    }
    result = _build_mentor_verdict(
        funding_assessment,
        [],
        [],
        None,
        funding_stage_ladder,
        founder_declared_stage_key="growing",
    )
    assert "You have real revenue" in result["concise_verdict"]
    assert "Run a small, real-world trial" not in result["concise_verdict"]
    assert "repeatable across more than one week" in result["concise_verdict"]
