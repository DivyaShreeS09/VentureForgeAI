"""Build the deterministic mentor interpretation before optional provider enhancement."""

from __future__ import annotations

from app.analysis.competitor_intelligence import build_competitor_intelligence
from app.analysis.consistency_audit import audit_founder_report
from app.analysis.feature_intelligence import build_feature_intelligence
from app.analysis.founder_guidance import finalize_priority, impact_for_category
from app.analysis.founder_intelligence import (
    build_critical_blind_spots,
    build_explainability_index,
    build_feature_gap_vs_market,
    build_founder_challenge_mode,
    build_founder_iq_report,
    build_funding_stage_ladder,
    build_investor_intelligence,
    build_investor_questions,
    build_moat_intelligence,
)
from app.analysis.founder_report import build_founder_report
from app.analysis.founder_stage import is_established_stage, normalize_founder_stage
from app.analysis.go_to_market_intelligence import build_go_to_market_intelligence
from app.analysis.industry_knowledge_packs import get_industry_knowledge_pack
from app.analysis.knowledge_audit import audit_knowledge_sources
from app.analysis.mentor_schemas import MENTOR_SCHEMA_VERSION
from app.analysis.pricing_intelligence import build_pricing_intelligence
from app.analysis.regulatory_context import classify_regulatory_context
from app.analysis.startup_benchmark import build_startup_benchmark
from app.analysis.vocabulary import significant_words, with_article
from app.ml.business_archetype import track_of
from app.ml.capability_library import CAPABILITY_LIBRARY_VERSION, classify_capabilities
from app.ml.success_predictor_applicability import assess_prediction_applicability
from app.ml.venture_retrieval import retrieve_similar_ventures

MENTOR_SYNTHESIS_VERSION = "v1"

# Capability-derived items get a modest, fixed internal weight so they generally rank behind
# rubric-derived items of the same category (resolving core evidence gaps first) while still
# competing fairly within `finalize_priority`'s single shared ordering.
_CAPABILITY_ITEM_WEIGHT = 0.05

_ACTIONABLE_CATEGORIES = (
    "confirmed_risk",
    "validation_opportunity",
    "discovery_question",
)

# A reasonable starting guess for who typically buys/uses a venture in this domain, used only when
# the founder supplied no market_evidence.customer_type — always framed as a guess to confirm, never
# presented as a fact about this specific founder's customer.
_DOMAIN_TYPICAL_CUSTOMER: dict[str, str] = {
    "Smart Facilities Technology": "facilities managers at campuses, hotels, or commercial buildings",
    "PropTech": "property managers",
    "Sustainability Technology": "facilities or sustainability managers",
    "Clinical Decision Support": "clinicians reviewing flagged cases",
    "Remote Patient Monitoring": "clinicians and care teams monitoring patients remotely",
    "HealthTech Diagnostics": "clinicians reviewing flagged diagnostic cases",
    "Restaurant Operations Technology": "independent restaurant owners and kitchen managers",
    "Food-Cost Management": "independent restaurant owners and kitchen managers",
    "Campus & Student Services": "students on one campus",
    "Peer Collaboration Marketplaces": "students on one campus or at one event",
    "EdTech": "students and educators",
}

_STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "for",
    "to",
    "of",
    "in",
    "on",
    "with",
    "that",
    "this",
    "at",
    "your",
    "you",
}


def _contradiction_note(startup_description: str, market_evidence: dict) -> str | None:
    """Contradiction note."""
    customer_type = (market_evidence or {}).get("customer_type")
    if not customer_type or len(customer_type.split()) > 6:
        return None
    customer_words = significant_words(customer_type, _STOPWORDS)
    description_words = significant_words(startup_description, _STOPWORDS)
    if not customer_words or not description_words:
        return None
    # Substring containment (not exact token equality) so ordinary word-form differences —
    # "restaurant" in a customer_type answer vs. "restaurants" in the description — never count
    # as a contradiction; only genuinely unrelated words do.
    overlaps = any(
        cw in dw or dw in cw for cw in customer_words for dw in description_words
    )
    if overlaps:
        return None
    return (
        f"I'm noticing two slightly different customers here — your description reads like one "
        f'group, but you named "{customer_type}" as the target customer elsewhere. Before building '
        "further, I'd clarify which one feels like the first real buyer. It's fine to serve both "
        "eventually — the first pilot just needs one clear answer."
    )


def _capability_guidance_items(feature_gap: dict) -> list[dict]:
    """Build founder_guidance_items for capability-library signals not already covered by the
    funding-readiness rubric — `recommended_capabilities` become `improvement_opportunity` items,
    `premature_capabilities` become `future_enhancement` items (see app.analysis.founder_guidance for
    the shared category/priority model these merge into).
    """
    items: list[dict] = []
    for cap in feature_gap.get("recommended_capabilities", []):
        items.append(
            {
                "dimension": f"capability:{cap['id']}",
                "category": "improvement_opportunity",
                "status": "Good start — can be strengthened",
                "title": f"Worth adding eventually: {cap['label']}.",
                "observation": cap["description"],
                "why_it_matters": cap["reason"],
                "next_step": f"Before you build it, answer this: {cap['validation_question']}",
                "example": cap["description"],
                "priority": 0,
                "evidence_state": "not_applicable",
                "source": "deterministic",
                "_weight": _CAPABILITY_ITEM_WEIGHT,
            }
        )
    for cap in feature_gap.get("premature_capabilities", []):
        items.append(
            {
                "dimension": f"capability:{cap['id']}",
                "category": "future_enhancement",
                "status": "Future enhancement",
                "title": f"Not yet — {cap['label']} would be premature right now.",
                "observation": cap["description"],
                "why_it_matters": cap["reason"],
                "next_step": f"Revisit this once its prerequisite is real: {cap['validation_question']}",
                "example": cap["description"],
                "priority": 0,
                "evidence_state": "not_applicable",
                "source": "deterministic",
                "_weight": _CAPABILITY_ITEM_WEIGHT,
            }
        )
    return items


_PARTICIPANTS_BY_DIMENSION: dict[str, str] = {
    "problem_clarity": "3-5 people in the target group",
    "customer_pain_evidence": "5+ people in the target group",
    "market_size_evidence": "N/A (secondary research)",
    "product_maturity": "1 real user or site",
    "traction": "1 pilot site/customer",
    "revenue_model_clarity": "3 prospective customers",
    "team_completeness": "N/A (internal)",
    "competitive_differentiation": "2-3 closest alternatives",
}

_EFFORT_BY_DIMENSION: dict[str, tuple[str, str]] = {
    "problem_clarity": ("Easy", "3-5 days"),
    "customer_pain_evidence": ("Easy", "1 week"),
    "market_size_evidence": ("Easy", "2-3 days"),
    "product_maturity": ("Medium", "2-4 weeks"),
    "traction": ("Medium", "2-4 weeks"),
    "revenue_model_clarity": ("Easy", "1 week"),
    "team_completeness": ("Hard", "2-6 weeks"),
    "competitive_differentiation": ("Easy", "3-5 days"),
}
_DEFAULT_EFFORT = ("Medium", "1-2 weeks")

# Founder Report Experience Redesign — a concrete "done means X, not Y" completion bar per
# dimension, so a founder can't quietly mark an action complete after doing something adjacent but
# easier (e.g. recruiting a pilot instead of actually running one). Reuses the same dimension set
# as everything else above; no new evidence, just a sharper definition of "finished."
_DONE_MEANS_BY_DIMENSION: dict[str, str] = {
    "problem_clarity": "Done means the one-sentence problem statement survived contact with 3 real people, not that you wrote it down.",
    "customer_pain_evidence": "Done means 5 real conversations happened about their current behavior, not that you sent 5 messages.",
    "market_size_evidence": "Done means a sourced number exists, not a confident guess.",
    "product_maturity": "Done means one real person used it, not that it works in a demo.",
    "traction": "Done means a real person actually bought or used it once, not a verbal 'sounds interesting.'",
    "revenue_model_clarity": "Done means 3 real people reacted to a real price, not that you picked a number.",
    "team_completeness": "Done means the specific gap has someone clearly responsible for it, not just an acknowledgment that it exists.",
    "competitive_differentiation": "Done means you can name the one dimension that actually wins, not a list of features.",
}
_DEFAULT_DONE_MEANS = (
    "Done means the concrete evidence exists, not that the task was attempted."
)


def _build_idea_understanding(
    startup_name: str,
    startup_description: str,
    market_evidence: dict,
    venture_positioning: dict,
    venture_profile: dict | None = None,
) -> dict:
    domain = venture_positioning.get("primary_domain") or "an unresolved space"
    sectors = venture_positioning.get("deployment_sectors") or []

    archetype = venture_positioning.get("business_archetype") or {}
    has_confident_archetype = (
        archetype.get("archetype") not in (None, "other")
        and (archetype.get("confidence") or 0) >= 0.6
        and not archetype.get("is_uncertain")
    )
    if has_confident_archetype and archetype.get("label"):
        business_context = f"This reads as {with_article(archetype['label'])} business."
        if domain and domain != "an unresolved space":
            business_context += f" A secondary model signal also reads it as {with_article(domain)} play"
            if sectors:
                business_context += f", most relevant to {', '.join(sectors)}"
            business_context += " — a weaker, more general-purpose signal than your declared business type above."
    else:
        business_context = f"I'd place this as {with_article(domain)} play"
        if sectors:
            business_context += f", most relevant to {', '.join(sectors)}"
        business_context += "."
    contradiction = _contradiction_note(startup_description, market_evidence)
    if contradiction:
        business_context += f" {contradiction}"

    declared_form = market_evidence.get("founder_declared_business_type")
    if declared_form == "hybrid":
        business_context += (
            " You told me this is a mix of business forms, so I'm treating it as a hybrid venture "
            "rather than forcing it into a single track — some guidance below may need to be "
            "read in combination rather than as one clean fit."
        )
    elif declared_form == "unsure":
        business_context += (
            f" You weren't sure what kind of venture this is yet, so I inferred {with_article(domain)} "
            "read from your idea itself — treat that as a starting assumption, not a settled fact."
        )

    typical_customer = _DOMAIN_TYPICAL_CUSTOMER.get(domain)
    if market_evidence.get("customer_type"):
        target_user = market_evidence["customer_type"]
    elif typical_customer:
        target_user = (
            f"You haven't named a specific buyer yet, so my working guess — based on who usually "
            f"buys into this kind of venture — is {typical_customer}. Confirm that with a real "
            "conversation before you commit to it."
        )
    else:
        target_user = (
            "Most founders haven't nailed this down yet at this stage, and that's completely "
            "normal. Here's how I'd answer it over the next two weeks: talk to five people you "
            "*think* might be the buyer, and let their reaction tell you if you found the right one."
        )

    if market_evidence.get("target_market"):
        problem = market_evidence["target_market"]
    else:
        problem = (
            "You haven't spelled this out yet, which is common this early. I'd write one sentence "
            "naming exactly who feels this problem and what it costs them — that sentence alone "
            "will sharpen everything else in this plan."
        )

    # Prefer the model's validated venture profile (app.ai.schemas rejects placeholder
    # answers). The fallback uses the founder's own idea text, never joined form fields.
    summary = (
        f"Here's what I understand you're building, {startup_name}: {venture_profile['executive_abstract']}"
        if venture_profile and venture_profile.get("executive_abstract")
        else f"Here's what I understand you're building, {startup_name}: {startup_description.strip()}"
    )
    if venture_profile and venture_profile.get("who_its_for"):
        target_user = venture_profile["who_its_for"]
    if venture_profile and venture_profile.get("problem_solved"):
        problem = venture_profile["problem_solved"]

    return {
        "summary": summary,
        "target_user": target_user,
        "problem": problem,
        "proposed_solution": startup_description.strip(),
        "business_context": business_context,
    }


def _summarize_customer_and_market(
    market_intelligence: dict | None, customer_personas: dict | None
) -> str:
    if not market_intelligence:
        return (
            "I don't have enough submitted evidence yet to say anything concrete about your "
            "market — that's the first gap worth closing."
        )
    parts = [market_intelligence.get("market_summary", "")]
    personas = (customer_personas or {}).get("personas") or []
    if personas:
        names = ", ".join(p["persona_name"] for p in personas)
        parts.append(
            f"My best working guesses for who you're building for: {names} — treat these as "
            "starting points to test, not confirmed segments."
        )
    return " ".join(p for p in parts if p)


def _summarize_business_model(business_model: dict | None) -> str:
    if not business_model:
        return "There's no business-model read for this run yet."
    text = business_model.get("value_proposition", "")
    if business_model.get("revenue_streams"):
        text += (
            f" On pricing, here's where I'd start: {business_model['revenue_streams']}."
        )
    return text


def _summarize_competitors(competitor_analysis: dict | None) -> str:
    if not competitor_analysis:
        return "No competitive read exists yet for this run."
    verified = competitor_analysis.get("verified_competitors") or []
    if verified:
        names = ", ".join(c["name"] for c in verified)
        base = (
            f"You named {names} yourself — I haven't independently verified these, but they're "
            "your own read on the field, and worth taking seriously."
        )
    else:
        base = (
            "You haven't named a competitor yet, and I'm not going to invent one — that's worth "
            "naming honestly before you go much further."
        )
    manual = (competitor_analysis.get("manual_process_alternative") or {}).get(
        "description"
    )
    do_nothing = (competitor_analysis.get("do_nothing_alternative") or {}).get(
        "description"
    )
    if manual:
        base += (
            f" Realistically, most people in this position get by today with: {manual}."
        )
    if do_nothing:
        base += f" And the honest baseline — doing nothing at all — looks like: {do_nothing}."
    return base


def _summarize_revenue(revenue_estimate: dict | None) -> str:
    if not revenue_estimate or not revenue_estimate.get("scenarios"):
        return "There's no revenue scenario to show yet for this run."
    missing = revenue_estimate.get("missing_assumptions") or []
    assumptions = revenue_estimate.get("assumptions") or {}
    if not missing:
        basis = "using the numbers you gave me"
    elif len(missing) == len(assumptions):
        return (
            "You haven't given a price or volume yet, so there is no revenue figure. "
            "Enter them in Finance and it is calculated from your own numbers."
        )
    else:
        basis = "using a mix of your numbers and a few placeholders"
    base_scenario = revenue_estimate["scenarios"]["base"]
    currency = (revenue_estimate.get("founder_currency") or "INR").upper()
    symbol = {"INR": "₹", "USD": "$"}.get(currency, f"{currency} ")
    return (
        f"The middle case for your first 12 months, {basis}: about "
        f"{symbol}{base_scenario['annual_revenue_usd']:,.0f} in annual revenue. Treat this as a starting "
        "estimate to sharpen, not a forecast."
    )


def _build_mvp_recommendation(
    primary_domain: str | None,
    feature_gap: dict,
    market_evidence: dict,
    is_low_confidence: bool,
) -> dict:
    if is_low_confidence and not is_established_stage(
        market_evidence.get("startup_stage")
    ):
        return {
            "target_user": "Not yet — the positioning itself is still too unsettled to name a specific first user honestly.",
            "single_core_problem": "Not yet — narrow down the space itself before locking in a single problem to solve.",
            "minimum_workflow": "Hold off on scoping a workflow until the target user and problem are clearer.",
            "included_capabilities": [],
            "excluded_for_now": [
                c["id"]
                for c in feature_gap["recommended_capabilities"]
                + feature_gap["premature_capabilities"]
            ],
            "success_metric": "Not applicable until you've validated a specific user/problem pair.",
            "pilot_environment": "Not applicable yet.",
            "reasons": [
                "I'd rather tell you honestly that this isn't settled yet than hand you a specific "
                "MVP that only looks confident because I made something up."
            ],
        }

    if is_established_stage(market_evidence.get("startup_stage")):
        target_user = market_evidence.get("customer_type") or "your existing customers"
        return {
            "target_user": f"You're already past this — {target_user} are already using/buying the real thing, not a hypothetical first user.",
            "single_core_problem": "Already validated by real usage — the open question now is what to prove next (a new segment, location, or offering), not what the first version should be.",
            "minimum_workflow": "Your current, already-operating workflow is the baseline — the next test is whether it holds up in a new segment/location, not a from-scratch MVP.",
            "included_capabilities": [
                c["id"] for c in feature_gap["present_capabilities"]
            ],
            "excluded_for_now": [
                c["id"] for c in feature_gap["premature_capabilities"]
            ],
            "success_metric": "Whether the next segment/location/offering repeats the same result your current one already proved.",
            "pilot_environment": "The specific new segment, location, or offering you're actually considering expanding into.",
            "reasons": [
                "MVP framing is for proving a first version works — you've already proven that; treating this like a fresh MVP would ignore real evidence you already have.",
            ],
        }

    core_candidates = [
        c
        for c in feature_gap["present_capabilities"]
        + feature_gap["recommended_capabilities"]
        if c["importance"] == "core"
    ]
    included = (
        core_candidates[:2]
        or feature_gap["present_capabilities"][:1]
        or feature_gap["recommended_capabilities"][:1]
    )
    included_ids = {c["id"] for c in included}
    excluded_for_now = [
        c["id"]
        for c in feature_gap["recommended_capabilities"]
        + feature_gap["premature_capabilities"]
        if c["id"] not in included_ids
    ]

    workflow_labels = (
        ", ".join(c["label"] for c in included) or "your single core workflow"
    )
    target_user = (
        market_evidence.get("customer_type")
        or _DOMAIN_TYPICAL_CUSTOMER.get(primary_domain or "")
        or "one specific early-adopter segment you haven't named yet"
    )

    return {
        "target_user": f"Start with {target_user}, and only that one segment.",
        "single_core_problem": (
            f"The narrowest possible version of the problem you're solving in the {primary_domain} "
            "space — resist the urge to solve the whole thing at once."
        ),
        "minimum_workflow": (
            f"{workflow_labels}, running for one pilot only (one building, restaurant, clinic, or "
            "event) — not a broad launch."
        ),
        "included_capabilities": [c["id"] for c in included],
        "excluded_for_now": excluded_for_now,
        "success_metric": "One number that tells you the pilot worked — usage, retention, or a real willingness-to-pay signal.",
        "pilot_environment": "One real site, customer, or segment — not a broad launch.",
        "reasons": [
            "Narrowing to one segment and one workflow is how you de-risk this cheaply — it's a strength, not a limitation.",
            "Anything gated on a capability you don't have yet stays out of scope until that dependency is real.",
        ],
    }


def _build_validation_plan(guidance_items: list[dict]) -> list[dict]:
    """Build validation plan."""
    relevant = [
        item
        for item in guidance_items
        if item["category"] in (*_ACTIONABLE_CATEGORIES, "future_enhancement")
    ]
    if not relevant:
        relevant = [
            item
            for item in guidance_items
            if item["category"] == "improvement_opportunity"
        ]
    actions: list[dict] = []
    for item in relevant:
        is_capability = item["dimension"].startswith("capability:")
        source_gap = item["dimension"].removeprefix("capability:")
        participants = (
            "N/A"
            if is_capability
            else _PARTICIPANTS_BY_DIMENSION.get(item["dimension"], "N/A")
        )
        difficulty, duration = (
            _DEFAULT_EFFORT
            if is_capability
            else _EFFORT_BY_DIMENSION.get(item["dimension"], _DEFAULT_EFFORT)
        )
        actions.append(
            {
                "priority": len(actions) + 1,
                "question_to_answer": item["title"],
                "method": item["next_step"],
                "target_participants": participants,
                "success_criterion": (
                    f"You'll know this is answered once you have real evidence here — right now "
                    f"what you have is: {item['observation']}."
                ),
                "source_gap": source_gap,
                "build_dependency": "Resolve this before you scale past your first pilot — everything after leans on it.",
                "reason": item["why_it_matters"],
                "impact": impact_for_category(item["category"]),
                "difficulty": difficulty,
                "estimated_duration": duration,
                "first_step": item["next_step"],
                "definition_of_done": _DONE_MEANS_BY_DIMENSION.get(
                    source_gap, _DEFAULT_DONE_MEANS
                ),
            }
        )
    return actions


def _build_roadmap(
    funding_assessment: dict,
    is_low_confidence: bool,
    validation_plan: list[dict],
    mvp_recommendation: dict,
    primary_domain: str | None,
    top_next_actions: list[str] | None = None,
) -> list[dict]:
    # `is_ready` (readiness level alone) drives the roadmap's headline framing — a venture the
    # verdict already called "genuinely investor-ready" must never see a Day-1-30 focus labeled
    # "Discovery" underneath that verdict; that direct contradiction was Critical Fix #3's roadmap
    # bug. `has_strong_evidence` (readiness + confident positioning) is reserved for the more
    # nuanced rationale text, which legitimately wants both signals before claiming "you're ahead of
    # most founders at this stage."
    is_ready = funding_assessment.get("level") == "ready"
    has_strong_evidence = is_ready and not is_low_confidence
    domain_label = primary_domain or "your space"

    if is_ready and top_next_actions:
        # A venture with little left in `validation_plan` (mostly gate-checked
        # future_enhancement filler) still needs substantive days-1-30 activities — the same
        # broadened, forward-looking list `top_next_actions` already surfaces (Critical Fix #3).
        period_1_activities = top_next_actions[:3]
    else:
        period_1_activities = [a["method"] for a in validation_plan[:3]] or [
            "Talk to enough real prospective users to confirm the problem is real, not assumed."
        ]
    period_1 = {
        "period": "days_1_30",
        "focus": (
            "Sharpening — confirming what's already working before you scale it further"
            if is_ready
            else "Discovery — confirming the problem and the buyer before building further"
        ),
        "activities": period_1_activities,
        "rationale": (
            f"You already have solid evidence for {domain_label} — a short confirmation pass here "
            "still de-risks the next 60 days cheaply, even though you're ahead of most founders at "
            "this stage."
            if has_strong_evidence
            else "Everything you build after this depends on these answers, so validating comes first, not last."
        ),
    }
    period_2_focus = mvp_recommendation.get(
        "minimum_workflow", "the minimum workflow for your first pilot"
    )
    period_2 = {
        "period": "days_31_60",
        "focus": "Building the smallest real version — one workflow, one pilot",
        "activities": [
            f"Build only what days 1-30 confirmed you need: {period_2_focus}",
            "Line up the pilot itself, and decide in advance what success will actually look like.",
        ],
        "rationale": (
            "Since the evidence already points the right way, you can start building sooner than a "
            "typical early-stage venture would."
            if has_strong_evidence
            else "Hold off on building anything beyond this until days 1-30 has answered the open questions above."
        ),
    }
    period_3 = {
        "period": "days_61_90",
        "focus": "Running the pilot and letting real usage tell you what's next",
        "activities": [
            "Run the pilot with the one segment you scoped it for.",
            "Measure the specific outcome you defined, and let the result — not your instinct — decide what changes next.",
        ],
        "rationale": "This is where your assumptions meet reality — treat whatever you learn here as more reliable than anything from days 1-60.",
    }
    return [period_1, period_2, period_3]


def _build_pilot_roadmap(
    mvp_recommendation: dict,
    validation_plan: list[dict],
    venture_signals: dict,
    is_low_confidence: bool,
) -> dict:
    """Build pilot roadmap."""
    if is_low_confidence:
        return {
            "weeks": [],
            "pilot_customers": "Not yet — settle on a specific target user and problem first (see mvp_recommendation).",
            "validation_metrics": "Not applicable until the positioning itself is settled.",
            "success_criteria": "Not applicable yet.",
            "pivot_conditions": "Not applicable yet.",
            "go_no_go_decision": "Too early for a go/no-go gate — the first gate is narrowing the positioning itself.",
        }

    target_user = mvp_recommendation.get("target_user", "your first target user")
    workflow = mvp_recommendation.get("minimum_workflow", "the minimum workflow")
    metric = mvp_recommendation.get(
        "success_metric", "one clear usage or willingness-to-pay signal"
    )
    validation_methods = [v["method"] for v in validation_plan[:2]]

    weeks = [
        {
            "week": 1,
            "focus": "Confirm the target user and problem are real",
            "activities": [f"Talk to real people who fit: {target_user}"]
            + validation_methods[:1],
        },
        {
            "week": 2,
            "focus": "Line up one real pilot site or customer",
            "activities": [
                "Recruit exactly one pilot site/customer — not a broad list, one real commitment.",
                (
                    validation_methods[1]
                    if len(validation_methods) > 1
                    else "Confirm the pilot site agrees on what success will look like before you build anything further."
                ),
            ],
        },
        {
            "week": 3,
            "focus": "Deploy the minimum workflow with that one pilot",
            "activities": [
                f"Get {workflow} running for real with your one pilot site — not a demo.",
                "Start measuring from day one, not at the end of the pilot.",
            ],
        },
        {
            "week": 4,
            "focus": "Measure and decide",
            "activities": [
                f"Review the result against your own target for: {metric}",
                "Make the go/no-go call below based on the real number, not on how the pilot felt.",
            ],
        },
    ]

    return {
        "weeks": weeks,
        "pilot_customers": f"One real site or customer matching: {target_user}. Resist recruiting more than one until this one produces a real result.",
        "validation_metrics": metric,
        "success_criteria": (
            f"Before you start, write down the specific number that would make you say '{metric}' "
            "was met — a number decided in week 4 after seeing the result isn't a real bar."
        ),
        "pivot_conditions": (
            "If, by the end of week 4, the pilot site would not pay or continue without you actively "
            "pushing them to, that's a pivot signal on the problem or customer — not just a signal to "
            "try harder with the same plan."
        ),
        "go_no_go_decision": (
            "GO if the pilot site shows real, unprompted usage or a genuine willingness-to-pay signal. "
            "NO-GO (meaning: revisit the target user or problem, not necessarily abandon the venture) "
            "if the pilot site needed convincing at every step."
        ),
    }


_FORWARD_LOOKING_CATEGORIES = ("improvement_opportunity", "future_enhancement")


def _prioritize_next_actions(guidance_items: list[dict]) -> list[str]:
    """Prioritize next actions."""
    actionable = [
        item for item in guidance_items if item["category"] in _ACTIONABLE_CATEGORIES
    ]
    actions = [item["next_step"] for item in actionable[:5]]
    if len(actions) < 3:
        forward_looking = [
            item["next_step"]
            for item in guidance_items
            if item["category"] in _FORWARD_LOOKING_CATEGORIES
            and item["next_step"] not in actions
        ]
        actions.extend(forward_looking[: 5 - len(actions)])
    if not actions:
        actions = [
            "Keep validating the target user and the problem itself before you build further — "
            "that foundation is what everything else here depends on."
        ]
    return actions


_FOUNDER_STAGE_TO_VERDICT_STAGE: dict[str, str] = {
    "idea": "idea",
    "validating": "idea",
    "building": "prototype",
    "early_customers": "pilot",
    "growing": "revenue",
}


_NO_STRENGTH_YET_BY_TRACK: dict[str, str] = {
    "physical_local": (
        "You don't have a confirmed strength yet — for a business like this, that would mean "
        "actual repeat customers at a real location, not just interest in the idea. That's "
        "expected this early, and it isn't a mark against the idea itself."
    ),
    "ecommerce": (
        "You don't have a confirmed strength yet — for an online store, that would mean real "
        "completed orders and a repeat-purchase rate, not just interest in the idea. That's "
        "expected this early, and it isn't a mark against the idea itself."
    ),
    "service": (
        "You don't have a confirmed strength yet — for a service business like this, that would "
        "mean a client who has actually paid for and used the service, not just interest in the "
        "idea. That's expected this early, and it isn't a mark against the idea itself."
    ),
    "digital": (
        "You don't have a confirmed strength yet — for a digital product like this, that would "
        "mean people actually using it repeatedly, not just interest in the idea. That's expected "
        "this early, and it isn't a mark against the idea itself."
    ),
}
_NO_RISK_YET_BY_TRACK: dict[str, str] = {
    "physical_local": (
        "Nothing here rises to a real risk yet — if anything, the open question is simply whether "
        "real foot traffic and repeat visits show up once this is actually running."
    ),
    "ecommerce": (
        "Nothing here rises to a real risk yet — if anything, the open question is simply whether "
        "real orders and repeat purchases show up once this is actually live."
    ),
    "service": (
        "Nothing here rises to a real risk yet — if anything, the open question is simply whether "
        "a real client is willing to pay for this once it's actually offered."
    ),
    "digital": (
        "Nothing here rises to a real risk yet — if anything, the open question is simply whether "
        "people keep using this once it's actually in their hands."
    ),
}


def _build_mentor_verdict(
    funding_assessment: dict,
    guidance_items: list[dict],
    top_next_actions: list[str],
    regulatory_context: dict | None = None,
    funding_stage_ladder: dict | None = None,
    founder_declared_stage_key: str | None = None,
    business_archetype: dict | None = None,
) -> dict:
    """Build mentor verdict."""
    stage_ladder = funding_stage_ladder or {}
    evidence_derived_stage = stage_ladder.get("current_stage") or "idea"
    declared_verdict_stage = _FOUNDER_STAGE_TO_VERDICT_STAGE.get(
        founder_declared_stage_key or ""
    )
    current_stage = declared_verdict_stage or evidence_derived_stage
    # Look up the requirement text for whichever stage the leading sentence actually describes
    # (`current_stage`, which may be founder-declared) rather than always the evidence-derived
    # stage's own text — see founder_intelligence.build_funding_stage_ladder's
    # `requirements_by_stage` for the live contradiction this fixes.
    requirements_by_stage = stage_ladder.get("requirements_by_stage") or {}
    what_moves_forward = requirements_by_stage.get(current_stage) or stage_ladder.get(
        "what_moves_you_to_next_stage", ""
    )
    # A stage-appropriate verdict, never a pass/fail read: an idea-stage founder is not expected to
    # have prototype/traction/revenue evidence, so the verdict says what's actually next instead of
    # what the venture "isn't" yet.
    stage_verdict_map = {
        "idea": (
            "You're at the idea stage, and the evidence here reflects that honestly — you're not "
            "expected to have a prototype, traction, or revenue yet. "
            f"{what_moves_forward}"
        ),
        "prototype": (
            "You've moved past a pure idea into something people can actually see or try. "
            f"{what_moves_forward}"
        ),
        "pilot": (
            "You have real people engaging with this, which most ideas never reach. "
            f"{what_moves_forward}"
        ),
        "revenue": (
            "You have real revenue, which changes the conversation — the underlying evidence "
            f"below reflects that. {what_moves_forward}"
        ),
        "seed": (f"You have consistent traction and revenue. {what_moves_forward}"),
        "series_a": (
            "This venture is operating beyond what this rubric was built to evaluate. "
            f"{what_moves_forward}"
        ),
    }
    level = funding_assessment.get("level", "early_stage")
    concise_verdict = stage_verdict_map.get(
        current_stage,
        f"You're at the {current_stage} stage. {what_moves_forward}",
    ).strip()
    strength_items = [item for item in guidance_items if item["category"] == "strength"]
    risk_items = [
        item for item in guidance_items if item["category"] in _ACTIONABLE_CATEGORIES
    ]
    track = track_of(business_archetype)

    if strength_items:
        top = strength_items[0]
        strongest_signal = f"{top['title']} {top['why_it_matters']}"
    else:
        strongest_signal = _NO_STRENGTH_YET_BY_TRACK.get(
            track,
            "You don't have a confirmed strength yet — that's expected this early, and it isn't a "
            "mark against the idea itself.",
        )

    if (
        regulatory_context
        and regulatory_context["likelihood"] == "high"
        and regulatory_context["impact"] == "high"
    ):
        biggest_risk = f"{regulatory_context['headline']} {regulatory_context['note']}"
    elif risk_items:
        top = risk_items[0]
        biggest_risk = f"{top['title']} {top['why_it_matters']}"
    else:
        biggest_risk = _NO_RISK_YET_BY_TRACK.get(
            track,
            "Nothing here rises to a real risk yet — if anything, the open question is simply how "
            "much you still have to validate.",
        )

    return {
        "readiness_level": level,
        "concise_verdict": concise_verdict,
        "strongest_signal": strongest_signal,
        "biggest_risk": biggest_risk,
        "immediate_priority": top_next_actions[0]
        if top_next_actions
        else "Define and validate exactly who your first real customer is.",
    }


def _build_evidence_and_uncertainty(
    judge_summary: dict, success_prediction: dict | None, revenue_estimate: dict | None
) -> dict:
    model_category = judge_summary.get("model_category") or {}
    venture_positioning = judge_summary.get("venture_positioning") or {}

    low_confidence_flags = []
    if venture_positioning.get("is_low_confidence"):
        low_confidence_flags.append(
            "I'm not fully confident yet in how I've positioned this venture."
        )
    if model_category.get("is_uncertain"):
        low_confidence_flags.append(
            "The underlying industry read is uncertain — treat it as a rough guess, not a settled fact."
        )
    if success_prediction and success_prediction.get("is_uncertain"):
        low_confidence_flags.append(
            "The historical comparison below is too thin to lean on heavily yet."
        )

    missing = (revenue_estimate or {}).get("missing_assumptions") or []
    assumptions = (revenue_estimate or {}).get("assumptions") or {}
    if not revenue_estimate or not revenue_estimate.get("scenarios"):
        revenue_summary = "No revenue numbers exist for this run yet."
    elif not missing:
        revenue_summary = "Every revenue figure here came from you, not a guess."
    elif len(missing) == len(assumptions):
        revenue_summary = "No revenue figure is given, because you have not entered a price or volume yet."
    else:
        revenue_summary = "You're looking at a mix of founder-supplied numbers and placeholder estimates for the rest, until you confirm them."

    return {
        "model_category_caveat": (
            "There's a second, more technical industry label underneath all of this — the kind a "
            "spreadsheet would use. I've deliberately kept it out of your way; everything you've "
            "read so far uses the founder-facing read instead."
        ),
        "historical_pattern_signal_caveat": (success_prediction or {}).get(
            "disclaimer",
            "The historical comparison only draws on companies that had already raised funding — "
            "think of it as a loose reference point, not a prediction about you.",
        ),
        "low_confidence_flags": low_confidence_flags,
        "user_supplied_vs_suggested_summary": revenue_summary,
        "unresolved_questions": list(judge_summary.get("missing_evidence", [])),
    }


def _extract_venture_signals(
    funding_assessment: dict,
    market_evidence: dict,
    feature_gap: dict,
    business_model: dict | None,
    deployment_sectors: list[str] | None,
) -> dict:
    """Extract venture signals."""
    breakdown = {
        item.get("dimension"): item for item in funding_assessment.get("breakdown", [])
    }
    present = feature_gap.get("present_capabilities") or []
    recommended = feature_gap.get("recommended_capabilities") or []
    revenue_streams = (business_model or {}).get("revenue_streams")
    revenue_streams = (
        revenue_streams
        if revenue_streams and "placeholder" not in str(revenue_streams).lower()
        else None
    )
    traction_item = breakdown.get("traction") or {}
    revenue_model_item = breakdown.get("revenue_model_clarity") or {}
    rubric_confirms_revenue = (
        traction_item.get("state") == "confirmed_positive"
        and traction_item.get("raw_score") == 2
        and revenue_model_item.get("state") == "confirmed_positive"
        and revenue_model_item.get("raw_score") == 2
    )
    return {
        "has_prototype": (breakdown.get("product_maturity") or {}).get("state")
        == "confirmed_positive",
        "has_traction": (breakdown.get("traction") or {}).get("state")
        == "confirmed_positive",
        "customer_type": market_evidence.get("customer_type"),
        "startup_stage": market_evidence.get("startup_stage"),
        "known_competitors": market_evidence.get("known_competitors") or [],
        "deployment_sectors": deployment_sectors or [],
        "top_present_capability": present[0] if present else None,
        "top_recommended_capability": recommended[0] if recommended else None,
        "revenue_streams": revenue_streams,
        "has_confirmed_revenue": bool(revenue_streams) or rubric_confirms_revenue,
    }


def build_deterministic_mentor(
    startup_name: str,
    startup_description: str,
    judge_summary: dict,
    funding_assessment: dict,
    success_prediction: dict | None = None,
    revenue_estimate: dict | None = None,
    market_intelligence: dict | None = None,
    competitor_analysis: dict | None = None,
    customer_personas: dict | None = None,
    business_model: dict | None = None,
    market_evidence: dict | None = None,
    venture_profile: dict | None = None,
) -> dict:
    """Build the complete MentorInterpretation dict (see app.analysis.mentor_schemas), fully
    deterministic, no network call. This is the always-available fallback — every field is
    populated here whether or not the model is ever configured; nothing disappears without it.
    """
    market_evidence = market_evidence or {}
    venture_positioning = judge_summary.get("venture_positioning") or {}
    primary_domain = venture_positioning.get("primary_domain")
    is_low_confidence = bool(venture_positioning.get("is_low_confidence", True))

    # Deprecated, backward-compatibility only — kept populated so any external/technical consumer
    # of the old shape doesn't break, but nothing below reads them. See founder_guidance_items.
    strengths = list(judge_summary.get("strengths", []))
    real_weaknesses = list(judge_summary.get("weaknesses", []))
    suggested_possibilities = list(judge_summary.get("suggested_possibilities", []))

    feature_gap = classify_capabilities(
        startup_description,
        primary_domain,
        is_low_confidence,
        venture_positioning.get("business_archetype"),
    )

    # The single structured, coached list: funding-readiness-dimension items already built by
    # app.analysis.evaluation, merged with capability-library-derived items, re-ranked together so there
    # is exactly one prioritized ordering (see app.analysis.founder_guidance).
    founder_guidance_items = finalize_priority(
        list(judge_summary.get("founder_guidance_items", []))
        + _capability_guidance_items(feature_gap),
        strip_internal=True,
    )

    venture_signals = _extract_venture_signals(
        funding_assessment,
        market_evidence,
        feature_gap,
        business_model,
        venture_positioning.get("deployment_sectors"),
    )

    model_category_for_rerank = judge_summary.get("model_category") or {}
    known_industry_for_rerank = (
        model_category_for_rerank.get("label")
        if not model_category_for_rerank.get("is_uncertain")
        else None
    )
    venture_retrieval = retrieve_similar_ventures(
        startup_description, known_industry=known_industry_for_rerank
    )
    venture_signals["retrieved_ventures"] = venture_retrieval.get("neighbors", [])
    venture_signals["comparative_intelligence"] = venture_retrieval.get(
        "comparative_intelligence"
    )

    industry_knowledge_pack = get_industry_knowledge_pack(
        primary_domain,
        (judge_summary.get("model_category") or {}).get("label"),
        venture_positioning.get("deployment_sectors"),
        startup_description,
        business_archetype=venture_positioning.get("business_archetype"),
    )

    pricing_intelligence = build_pricing_intelligence(
        venture_positioning,
        judge_summary.get("model_category"),
        market_evidence,
        startup_description,
        venture_signals=venture_signals,
    )
    go_to_market_intelligence = build_go_to_market_intelligence(
        primary_domain,
        (judge_summary.get("model_category") or {}).get("label"),
        venture_positioning.get("deployment_sectors"),
        funding_assessment.get("level", "early_stage"),
        startup_description,
        venture_signals=venture_signals,
        knowledge_pack=industry_knowledge_pack,
        business_archetype=venture_positioning.get("business_archetype"),
    )
    _differentiation_state = next(
        (
            item.get("state")
            for item in funding_assessment.get("breakdown", [])
            if item.get("dimension") == "competitive_differentiation"
        ),
        None,
    )
    feature_intelligence = build_feature_intelligence(
        primary_domain,
        (judge_summary.get("model_category") or {}).get("label"),
        venture_positioning.get("deployment_sectors"),
        differentiation_is_weak=_differentiation_state
        in ("confirmed_negative", "not_sure_yet", None),
        startup_description=startup_description,
        venture_signals=venture_signals,
        business_archetype=venture_positioning.get("business_archetype"),
    )
    competitor_intelligence = build_competitor_intelligence(
        primary_domain,
        (judge_summary.get("model_category") or {}).get("label"),
        venture_positioning.get("deployment_sectors"),
        has_named_competitors=bool(
            (competitor_analysis or {}).get("verified_competitors")
        ),
        startup_description=startup_description,
        venture_signals=venture_signals,
        business_archetype=venture_positioning.get("business_archetype"),
    )
    mvp_recommendation = _build_mvp_recommendation(
        primary_domain, feature_gap, market_evidence, is_low_confidence
    )
    validation_plan = _build_validation_plan(founder_guidance_items)
    top_next_actions = _prioritize_next_actions(founder_guidance_items)
    roadmap = _build_roadmap(
        funding_assessment,
        is_low_confidence,
        validation_plan,
        mvp_recommendation,
        primary_domain,
        top_next_actions,
    )
    pilot_roadmap = _build_pilot_roadmap(
        mvp_recommendation, validation_plan, venture_signals, is_low_confidence
    )
    regulatory_context = classify_regulatory_context(
        startup_description,
        primary_domain,
        venture_positioning.get("deployment_sectors"),
    )
    # Computed here (rather than alongside the other founder_intelligence lenses below) because
    # `_build_mentor_verdict` needs its `current_stage`/`what_moves_you_to_next_stage` to frame the
    # verdict around evidence-derived progress instead of an investor-toned pass/fail read.
    funding_stage_ladder = build_funding_stage_ladder(
        funding_assessment,
        venture_signals,
        venture_positioning.get("business_archetype"),
    )
    mentor_verdict = _build_mentor_verdict(
        funding_assessment,
        founder_guidance_items,
        top_next_actions,
        regulatory_context,
        funding_stage_ladder,
        founder_declared_stage_key=normalize_founder_stage(
            market_evidence.get("startup_stage")
        ),
        business_archetype=venture_positioning.get("business_archetype"),
    )
    evidence_and_uncertainty = _build_evidence_and_uncertainty(
        judge_summary, success_prediction, revenue_estimate
    )
    success_predictor_applicability = assess_prediction_applicability(
        success_prediction,
        venture_positioning.get("business_archetype"),
        normalize_founder_stage(market_evidence.get("startup_stage")),
    )

    critical_blind_spots = build_critical_blind_spots(
        funding_assessment, venture_signals, go_to_market_intelligence
    )
    investor_questions = build_investor_questions(
        funding_assessment, venture_signals, competitor_analysis
    )
    founder_challenge_mode = build_founder_challenge_mode(funding_assessment)
    moat_intelligence = build_moat_intelligence(
        startup_description,
        venture_signals,
        primary_domain,
        venture_positioning.get("deployment_sectors"),
        business_archetype=venture_positioning.get("business_archetype"),
    )
    feature_gap_vs_market = build_feature_gap_vs_market(feature_gap, venture_signals)
    founder_iq_report = build_founder_iq_report(funding_assessment)

    startup_benchmark = build_startup_benchmark(
        venture_retrieval, industry_knowledge_pack
    )
    investor_intelligence = build_investor_intelligence(
        funding_assessment, investor_questions, industry_knowledge_pack
    )

    idea_understanding = _build_idea_understanding(
        startup_name,
        startup_description,
        market_evidence,
        venture_positioning,
        venture_profile,
    )
    venture_positioning_text = (
        f"{venture_positioning.get('primary_domain', 'Unresolved')}"
        + (
            f" — also worth watching: {', '.join(venture_positioning.get('secondary_domains', []))}"
            if venture_positioning.get("secondary_domains")
            else ""
        )
        + (
            " I'd treat this as a working guess rather than a settled identity for now."
            if is_low_confidence
            else "."
        )
    )

    mentor_result = {
        "mentor_schema_version": MENTOR_SCHEMA_VERSION,
        "source": "deterministic",
        "idea_understanding": idea_understanding,
        "venture_positioning": venture_positioning_text,
        "strengths": strengths,
        "real_weaknesses": real_weaknesses,
        "suggested_possibilities": suggested_possibilities,
        "founder_guidance_items": founder_guidance_items,
        "feature_gap_analysis": feature_gap,
        "customer_and_market": _summarize_customer_and_market(
            market_intelligence, customer_personas
        ),
        "business_model": _summarize_business_model(business_model),
        "competitor_landscape": _summarize_competitors(competitor_analysis),
        "revenue_scenarios": _summarize_revenue(revenue_estimate),
        "pricing_intelligence": pricing_intelligence,
        "go_to_market_intelligence": go_to_market_intelligence,
        "feature_intelligence": feature_intelligence,
        "competitor_intelligence": competitor_intelligence,
        "venture_retrieval": venture_retrieval,
        "mvp_recommendation": mvp_recommendation,
        "validation_plan": validation_plan,
        "roadmap_30_60_90": roadmap,
        "pilot_roadmap": pilot_roadmap,
        "top_next_actions": top_next_actions,
        "mentor_verdict": mentor_verdict,
        "evidence_and_uncertainty": evidence_and_uncertainty,
        "success_predictor_applicability": success_predictor_applicability,
        "critical_blind_spots": critical_blind_spots,
        "investor_questions": investor_questions,
        "founder_challenge_mode": founder_challenge_mode,
        "moat_intelligence": moat_intelligence,
        "feature_gap_vs_market": feature_gap_vs_market,
        "funding_stage_ladder": funding_stage_ladder,
        "founder_iq_report": founder_iq_report,
        "industry_knowledge_pack": industry_knowledge_pack,
        "startup_benchmark": startup_benchmark,
        "investor_intelligence": investor_intelligence,
        "source_attribution": {
            "idea_understanding": "derived from the founder's submitted name/description and market_evidence",
            "venture_positioning": "restates the Judge Agent's already-decided resolution — never a second decision",
            "strengths_real_weaknesses": "deprecated, backward-compatibility only — see founder_guidance_items",
            "suggested_possibilities": "deprecated, backward-compatibility only — see founder_guidance_items",
            "founder_guidance_items": "structured, coached items merging funding-readiness rubric states and capability-library signals into one deterministic priority order",
            "feature_gap_analysis": f"controlled capability library {CAPABILITY_LIBRARY_VERSION}, keyed by venture_positioning.primary_domain",
            "customer_and_market": "market intelligence + customer persona agent synthesis",
            "business_model": "business model agent synthesis",
            "competitor_landscape": "user-submitted competitor names (unverified) or generic categories — never a verified database",
            "revenue_scenarios": "deterministic revenue scenario calculator, not a trained model",
            "pricing_intelligence": "deterministic heuristic (domain comparator + disclosed currency/market adjustment) — see app.analysis.pricing_intelligence; never live market data or a cited study",
            "go_to_market_intelligence": "category-level deterministic go-to-market pattern — see app.analysis.go_to_market_intelligence; never a claim about this venture's actual customers",
            "feature_intelligence": "category-level deterministic feature/differentiation ideas — see app.analysis.feature_intelligence; concrete starting ideas, never a claim about this venture's existing capabilities",
            "competitor_intelligence": "category-level deterministic switching-behavior/how-to-win analysis — see app.analysis.competitor_intelligence; never a claim about a specific real competitor",
            "venture_retrieval": "semantic nearest-neighbor search over a real historical company dataset — see app.ml.venture_retrieval; retrieved companies are real but NOT verified as current competitors, may no longer operate, and are shown as historical pattern reference only",
            "mvp_recommendation": "derived from feature_gap_analysis + market_evidence",
            "validation_plan": "derived from founder_guidance_items (actionable categories only)",
            "roadmap_30_60_90": "derived from the validation plan, the funding-readiness level, and the MVP recommendation",
            "pilot_roadmap": "weekly refinement of roadmap_30_60_90's first period, derived from mvp_recommendation + validation_plan — see app.analysis.mentor_synthesis._build_pilot_roadmap",
            "top_next_actions": "derived from founder_guidance_items — the same single priority order as validation_plan, never Generated free text",
            "mentor_verdict": "derived from funding_assessment.level and founder_guidance_items",
            "evidence_and_uncertainty": "derived from model_category, venture_positioning, success_prediction, revenue_estimate",
            "critical_blind_spots": "re-presents funding_assessment.breakdown's own gap-state dimensions as founder-facing blind spots — see app.analysis.founder_intelligence",
            "investor_questions": "templated from real rubric gap dimensions and venture_signals fields — see app.analysis.founder_intelligence",
            "founder_challenge_mode": "templated objections from the same rubric gap dimensions, paired with the concrete next step to overcome each — see app.analysis.founder_intelligence",
            "moat_intelligence": "keyword/signal-based moat-type check against the founder's own description, plus app.analysis.regulatory_context reused for the regulation dimension — see app.analysis.founder_intelligence",
            "feature_gap_vs_market": "cross-references capability_library's recommended_capabilities against venture_retrieval's comparative_intelligence common_terminology — unavailable unless venture retrieval is enabled",
            "funding_stage_ladder": "derived from venture_signals (has_prototype/has_traction/revenue_streams) and funding_assessment.level — see app.analysis.founder_intelligence",
            "founder_iq_report": "re-scores the founder's OWN funding-readiness answers for demonstrated preparation, not venture quality — see app.analysis.founder_intelligence",
            "industry_knowledge_pack": "general, category-level startup-domain reference knowledge (qualitative, no invented statistics/prices/named companies) — see app.analysis.industry_knowledge_packs; feeds go_to_market_intelligence/startup_benchmark/investor_intelligence below rather than acting as a second recommendation engine",
            "startup_benchmark": "answers 'compared to what?' by combining real retrieved-venture evidence (industry positioning only) with industry_knowledge_pack for every other dimension, each explicitly labeled which — see app.analysis.startup_benchmark",
            "investor_intelligence": "reuses investor_questions (not re-derived) for objections, funding_assessment.breakdown for real milestones, and industry_knowledge_pack for general success/failure patterns — see app.analysis.founder_intelligence.build_investor_intelligence",
            "founder_report": "composed entirely from the sections above — see app.analysis.founder_report; adds no new facts, only presentation and per-item evidence/inference/ai_recommendation/market_assumption/experiment_suggestion tagging",
            "consistency_audit": "audits the assembled founder_report for invalid tags, near-duplicate sentences, generic boilerplate, unsupported claims, and contradictions — see app.analysis.consistency_audit; never rewrites content, only reports findings",
            "knowledge_audit": "classifies every tagged founder_report item's knowledge source (retrieved evidence / deterministic reasoning / AI reasoning / startup knowledge / unsupported generic advice) — see app.analysis.knowledge_audit; never rewrites content, only reports findings",
        },
    }
    mentor_result["explainability_index"] = build_explainability_index(
        mentor_result["source_attribution"], venture_retrieval.get("available", False)
    )
    mentor_result["founder_report"] = build_founder_report(
        startup_name,
        judge_summary,
        mentor_result,
        funding_assessment,
        revenue_estimate,
        success_prediction,
    )
    mentor_result["consistency_audit"] = audit_founder_report(
        mentor_result["founder_report"]
    )
    mentor_result["knowledge_audit"] = audit_knowledge_sources(
        mentor_result["founder_report"],
        consistency_audit_result=mentor_result["consistency_audit"],
    )
    return mentor_result
