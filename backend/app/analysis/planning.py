"""Evidence-based customer segmentation, action ranking, risk, growth and pitch planning."""

from __future__ import annotations

from app.analysis.business_plan import founder_priority_label
from app.analysis.founder_stage import is_established_stage
from app.analysis.vocabulary import confident_archetype_label, with_article
from app.ml.business_archetype import track_of
from app.ml.segmentation import (
    SegmentationArtifactUnavailable,
    predict_customer_segment,
)
from app.schemas.planning import (
    CustomerSegment,
    GrowthItem,
    InnovationOpportunity,
    PitchSlide,
    RankedAction,
    RiskItem,
)


def _display_domain(
    industry: dict | None, business_archetype: dict | None, fallback: str
) -> str:
    """Display domain."""
    label = confident_archetype_label(business_archetype)
    if label:
        return label.lower()
    return (industry or {}).get("predicted_industry", "").replace("_", " ") or fallback


_DIMENSION_ACTIONS = {
    "customer_pain_evidence": ("Interview prospective customers", "high", "low", "now"),
    "market_size_evidence": (
        "Find and write down a real number for how big this market could be, with a source",
        "high",
        "medium",
        "now",
    ),
    "product_maturity": (
        "Test a small first version with real users (an MVP)",
        "high",
        "medium",
        "now",
    ),
    "traction": (
        "Find a small group of real customers and track how they actually respond (a pilot)",
        "high",
        "medium",
        "now",
    ),
    "revenue_model_clarity": (
        "Test whether people will actually pay your planned price",
        "high",
        "medium",
        "next",
    ),
    "team_completeness": (
        "Fill the biggest gap in what your team can currently do",
        "medium",
        "high",
        "next",
    ),
    "competitive_differentiation": (
        "Compare yourself to the alternatives and find a clear reason customers would pick you (differentiation)",
        "high",
        "medium",
        "now",
    ),
    "problem_clarity": (
        "Rewrite the problem in the exact words your customers use",
        "high",
        "low",
        "now",
    ),
}

_PRODUCT_MATURITY_ACTION_BY_TRACK: dict[str, tuple[str, str, str, str]] = {
    "physical_local": (
        "Run a small, real in-person trial with actual customers",
        "high",
        "medium",
        "now",
    ),
    "ecommerce": (
        "List the product and get real orders, even at a small scale",
        "high",
        "medium",
        "now",
    ),
    "service": (
        "Deliver the service to one real client end-to-end",
        "high",
        "medium",
        "now",
    ),
}

_TRACTION_ACTION_ESTABLISHED = (
    "Get structured feedback from your existing customers to strengthen the evidence that people actually use and pay for this (traction)",
    "high",
    "medium",
    "now",
)


_PROSPECTIVE_SEGMENT_HYPOTHESES: dict[str, list[str]] = {
    "restaurant_food_beverage": [
        "Nearby walk-in customers drawn primarily by convenience and location",
        "Repeat local regulars who value consistency, speed, and price over novelty",
    ],
    "retail_ecommerce": [
        "Online shoppers comparing price and reviews before a first purchase",
        "Repeat buyers acquired through word-of-mouth or social content",
    ],
    "physical_local_business": [
        "Local, convenience-driven customers within easy reach of the location",
    ],
    "professional_service": [
        "First-time clients solving an urgent, one-off need",
        "Referral-based repeat clients who already trust the provider",
    ],
    "manufacturing_hardware": [
        "Early technical buyers willing to tolerate an unpolished first version for the core capability",
    ],
    "logistics_delivery": [
        "Businesses currently relying on an unreliable or expensive existing delivery option",
    ],
    "marketplace": [
        "Supply-side participants looking for more/better demand than their current channel",
        "Demand-side participants dissatisfied with the fragmentation of existing options",
    ],
    "software_saas": [
        "Early adopters actively searching for a solution to this specific problem today",
        "Teams currently relying on a manual workaround or a competitor's tool",
    ],
    "healthcare_service": [
        "Patients or clients seeking more convenient or faster access than their current provider",
    ],
    "education": [
        "Learners actively struggling with a specific topic close to an exam or deadline",
        "Self-directed learners who prefer independent practice over classroom pace",
    ],
    "creator_media": [
        "An existing audience already following the creator across another channel",
    ],
}


def customer_segment(
    industry: dict | None,
    funding: dict,
    *,
    customer_rfm: dict[str, float] | None = None,
    business_archetype: dict | None = None,
    customer_type: str | None = None,
) -> dict:
    """Assign a segment only when an artifact and customer-level RFM vector are available."""
    if customer_rfm is None:
        unavailable_reason = "customer RFM input was not supplied"
    else:
        try:
            prediction = predict_customer_segment(customer_rfm)
            profile = prediction["profile"]
            return CustomerSegment(
                segment_id=f"cluster_{prediction['cluster_id']}",
                segment_name=prediction["segment_name"],
                fit_score=None,
                characteristics=[
                    f"Median recency: {profile['median_recency_days']:.0f} days",
                    f"Median purchase frequency: {profile['median_frequency']:.0f}",
                    f"Median monetary value: {profile['median_monetary']:.2f}",
                ],
                pain_points=[],
                recommended_channels=[],
                evidence_basis=[
                    f"Trained {prediction['selected_model_name']} artifact",
                    f"Dataset version: {prediction['dataset_version']}",
                ],
                limitations=[
                    "This assignment uses supplied customer RFM values and does not infer startup-market fit."
                ],
                model_version=prediction["model_version"],
                method="clustering_model",
            ).model_dump()
        except SegmentationArtifactUnavailable as exc:
            unavailable_reason = str(exc)

    characteristics: list[str] = []
    evidence_basis = ["No trained customer-segment assignment was produced."]
    if customer_type:
        characteristics.append(f"Founder-stated target customer: {customer_type}")
        evidence_basis.append("Founder-submitted target-customer description")
    if confident_archetype_label(business_archetype):
        hypotheses = _PROSPECTIVE_SEGMENT_HYPOTHESES.get(
            business_archetype["archetype"], []
        )
        if hypotheses:
            characteristics.extend(f"Unverified hypothesis: {h}" for h in hypotheses)
            evidence_basis.append(
                f"Deterministic, non-ML hypothesis derived from the '{business_archetype['label']}' business type "
                "— not measured customer data."
            )

    limitations = [unavailable_reason]
    if characteristics:
        limitations.append(
            "The items above are unverified hypotheses, not a data-driven segmentation — no clustering "
            "algorithm ran. Validate them with real customer interviews before acting on them."
        )

    return CustomerSegment(
        segment_id="unavailable",
        segment_name="Customer segmentation unavailable",
        fit_score=None,
        characteristics=characteristics,
        pain_points=[],
        recommended_channels=[],
        evidence_basis=evidence_basis,
        limitations=limitations,
        model_version="unavailable",
        method="unavailable",
    ).model_dump()


def ranked_actions(
    funding: dict,
    industry: dict | None,
    segment: dict,
    business_archetype: dict | None = None,
    startup_stage: str | None = None,
) -> list[dict]:
    missing = set(funding.get("missing_evidence", []))
    stage = funding.get("level", "unknown").replace("_", " ")
    established = is_established_stage(startup_stage)
    confident_archetype = bool(confident_archetype_label(business_archetype))
    uncertainty = (
        bool((industry or {}).get("is_uncertain", True)) and not confident_archetype
    )
    industry_basis = (
        "I'm not confident yet which industry this fits, so I'd focus on general evidence-gathering "
        "before anything industry-specific."
        if uncertainty
        else f"This fits what I'm already reading as {with_article(_display_domain(industry, business_archetype, 'unclear'))} venture."
    )
    has_segment = segment.get("segment_name") not in (
        None,
        "Customer segmentation unavailable",
    )
    track = None
    if business_archetype:
        track = track_of(business_archetype)
    actions: list[RankedAction] = []
    for item in funding.get("breakdown", []):
        dimension = item["dimension"]
        if item.get("raw_score") == 2 or dimension not in _DIMENSION_ACTIONS:
            continue
        if (
            dimension == "product_maturity"
            and track in _PRODUCT_MATURITY_ACTION_BY_TRACK
        ):
            title, impact, effort, urgency = _PRODUCT_MATURITY_ACTION_BY_TRACK[track]
        elif dimension == "traction" and established:
            title, impact, effort, urgency = _TRACTION_ACTION_ESTABLISHED
        else:
            title, impact, effort, urgency = _DIMENSION_ACTIONS[dimension]
        score = 90 if dimension in missing else 72
        if uncertainty and dimension in {
            "customer_pain_evidence",
            "market_size_evidence",
            "competitive_differentiation",
        }:
            score = min(100, score + 5)
        if dimension == "traction" and item.get("raw_score") == 1 and not established:
            score = 96
        evidence_basis = [
            f"You haven't fully confirmed {item['label'].lower()} yet — that's exactly why this is worth strengthening next."
            if established
            else f"You haven't confirmed {item['label'].lower()} yet — that's exactly why this is worth doing next.",
            f"You're at the {stage} stage right now, which is exactly when this matters most.",
            f"This fits {segment['segment_name'].lower()}."
            if has_segment
            else "No specific customer segment is confirmed yet, so this applies broadly.",
            industry_basis,
        ]
        actions.append(
            RankedAction(
                title=title,
                priority_score=score,
                impact=impact,
                effort=effort,
                urgency=urgency,
                evidence_basis=evidence_basis,
                dependency="Get real customer evidence before you scale this."
                if dimension != "customer_pain_evidence"
                else "Recruit relevant interview participants.",
                readiness_dimension=dimension,
                ranking_version="next-action-rules-v1",
            )
        )
    return [
        item.model_dump()
        for item in sorted(
            actions, key=lambda action: action.priority_score, reverse=True
        )[:5]
    ]


_INNOVATION_TRACK_OVERRIDES: dict[str, dict[str, dict[str, str]]] = {
    "physical_local": {
        "operational": {
            "opportunity": "Design a repeatable daily routine — sourcing, prep, serving, cleanup — before assuming your setup can handle real customer volume.",
            "validation_requirement": "Run the full daily routine for one real day and document what actually breaks or bottlenecks.",
        },
        "defensibility": {
            "opportunity": "Give customers a lasting reason to keep choosing you (defensibility) — your location, consistency, and speed — not a claim to intellectual property a walk-in business doesn't have.",
            "validation_requirement": "Document why a customer would choose you over the nearest similar shop or stall they already pass.",
        },
    },
    "ecommerce": {
        "operational": {
            "opportunity": "Design a repeatable fulfillment workflow — packaging, shipping, and returns — before assuming it holds up at order volume.",
            "validation_requirement": "Fulfill one batch of real or test orders end-to-end and document failure points.",
        },
        "defensibility": {
            "opportunity": "Give buyers a lasting reason to keep choosing you (defensibility) — your product curation, sourcing relationships, or brand — not a claim to intellectual property a retail product usually doesn't have.",
            "validation_requirement": "Document why a buyer would choose your listing over a similar one already available online.",
        },
    },
    "service": {
        "operational": {
            "opportunity": "Design a repeatable service-delivery routine — booking, delivery, follow-up — before assuming it holds up across multiple clients.",
            "validation_requirement": "Deliver the service end-to-end for one real client and document what actually breaks or needs rework.",
        },
        "defensibility": {
            "opportunity": "Give clients a lasting reason to keep choosing you (defensibility) — your outcome quality, specialization, or trust — not a claim to intellectual property a service business usually doesn't have.",
            "validation_requirement": "Document why a client would choose you over another provider offering the same service nearby.",
        },
    },
}


def innovation(
    industry: dict | None,
    funding: dict,
    business_archetype: dict | None = None,
    startup_stage: str | None = None,
) -> list[dict]:
    domain = _display_domain(industry, business_archetype, "your space")
    missing = funding.get("missing_evidence", [])
    track_overrides = {}
    if business_archetype:
        track = track_of(business_archetype)
        track_overrides = _INNOVATION_TRACK_OVERRIDES.get(track, {})
    operational = track_overrides.get("operational", {})
    defensibility = track_overrides.get("defensibility", {})
    first_opportunity = (
        InnovationOpportunity(
            category="feature",
            opportunity="Find which part of what you already offer customers value most, and double down on it.",
            rationale=f"You're operating in what I'm reading as {domain} — since you already have real customers, the fastest improvement usually comes from sharpening what's already working rather than defining something new.",
            validation_requirement="Ask your most frequent customers what specifically brings them back, and compare that to what you assumed they valued.",
            assumptions=["Existing customers are reachable for feedback."],
        )
        if is_established_stage(startup_stage)
        else InnovationOpportunity(
            category="feature",
            opportunity="Pick one specific thing users should be able to do, and a clear way to tell if it worked.",
            rationale=f"You're building in what I'm reading as {domain} — a focused outcome is what will let you actually test the reason customers should pick you over alternatives (your differentiation).",
            validation_requirement="Observe target users completing that one thing, start to finish.",
            assumptions=[
                "The submitted description identifies a recurring user problem."
            ],
        )
    )
    opportunities = [
        first_opportunity,
        InnovationOpportunity(
            category="operational",
            opportunity=operational.get(
                "opportunity",
                "Design the first customer workflow for repeatable delivery.",
            ),
            rationale="You haven't shown me yet how this actually gets delivered day-to-day — that's worth designing before you scale.",
            validation_requirement=operational.get(
                "validation_requirement",
                "Run one pilot end-to-end and document manual steps, failure modes, and handoffs.",
            ),
            assumptions=["A pilot workflow can be observed."],
        ),
        InnovationOpportunity(
            category="defensibility",
            opportunity=defensibility.get(
                "opportunity",
                "Give customers a lasting reason to keep choosing you (defensibility) — from what you actually learn running the workflow, not an unsupported claim to intellectual property.",
            ),
            rationale="You haven't shown me a patent or proprietary data yet, and that's fine — a lasting reason to keep choosing you usually comes from what you learn running the workflow, not a claim on paper.",
            validation_requirement=defensibility.get(
                "validation_requirement",
                "Document why users choose the workflow over named alternatives.",
            ),
            assumptions=["Customer feedback can be collected."],
        ),
        InnovationOpportunity(
            category="ip_direction",
            opportunity="Keep a simple, dated record of what you build and any data you collect, in case you need to prove ownership later.",
            rationale="This just keeps your future options open — it's not a claim that anything here is novel or patentable yet.",
            validation_requirement="Seek qualified legal advice on intellectual property only after documenting a concrete technical contribution.",
            assumptions=["The team can maintain dated product records."],
        ),
    ]
    track = None
    if business_archetype:
        track = track_of(business_archetype)
    if "product_maturity" in missing:
        if track in ("physical_local", "ecommerce", "service"):
            opportunities.append(
                InnovationOpportunity(
                    category="technical",
                    opportunity="Run the smallest real-world version of your offering before investing further.",
                    rationale="You haven't shown me a live trial yet — testing the riskiest assumption in person is the cheapest way to find out if this works.",
                    validation_requirement="Run a time-boxed real trial against one predefined success criterion.",
                    assumptions=[
                        "A small real-world trial is feasible with available resources."
                    ],
                )
            )
        elif is_established_stage(startup_stage):
            opportunities.append(
                InnovationOpportunity(
                    category="technical",
                    opportunity="Get your current product in front of the real users/customers you already have and close the riskiest open question from their feedback.",
                    rationale="Product maturity evidence isn't confirmed yet, but you've already told me you have real users — use their feedback, not a from-scratch prototype, to close this gap.",
                    validation_requirement="Run a time-boxed test with your existing users against one predefined success criterion.",
                    assumptions=[
                        "Existing users/customers are reachable for feedback."
                    ],
                )
            )
        else:
            opportunities.append(
                InnovationOpportunity(
                    category="technical",
                    opportunity="Prototype the smallest technical uncertainty first.",
                    rationale="You haven't shown me a working prototype yet — proving the riskiest technical piece first is the cheapest way to find out if this works.",
                    validation_requirement="Run a time-boxed prototype test against one acceptance criterion.",
                    assumptions=["A prototype is feasible with available resources."],
                )
            )
    return [item.model_dump() for item in opportunities]


_RISK_TRACK_OVERRIDES: dict[str, dict[str, dict[str, str]]] = {
    "physical_local": {
        "market": {
            "why_it_matters": "whether enough people will actually walk in and buy at your specific location and price point",
            "mitigation": "Spend a few hours actually observing foot traffic at your intended location before committing to it.",
        },
        "competition": {
            "why_it_matters": "whether someone would choose you over the nearest similar shop or stall they already pass",
            "mitigation": "Visit or call the nearest similar shops/stalls and compare their price, offering, and hours before finalizing yours.",
        },
        "financial": {
            "why_it_matters": "whether your planned selling price covers materials, rent, and daily running costs with real margin left over",
            "mitigation": "Price one item, cost out what actually goes into it, and confirm the margin holds after rent and daily running costs.",
        },
        "regulatory_legal": {
            "why_it_matters": "whether your specific location and offering needs a trade licence or permit you haven't checked on yet",
            "mitigation": "Check the municipal trade licence and any permit your activity needs before committing to a location.",
        },
        "operations": {
            "why_it_matters": "whether you can deliver the same quality every day once real customers show up, not just in a one-off test",
            "mitigation": "Run the full daily routine, from opening to closing, for one real day before assuming your setup can handle it.",
        },
    },
    "ecommerce": {
        "market": {
            "why_it_matters": "whether strangers, not just people who already know you, will actually order at your price",
            "mitigation": "Run a small paid-ad or pre-order test to see if strangers will actually buy at your listed price.",
        },
        "financial": {
            "why_it_matters": "whether your margin survives packaging, shipping, and marketplace/payment fees",
            "mitigation": "Price one unit including packaging and shipping, and confirm the margin holds after marketplace/payment fees.",
        },
        "regulatory_legal": {
            "why_it_matters": "whether your online-selling setup needs tax registration or consumer-protection/return-policy compliance you haven't checked on yet",
            "mitigation": "Check tax-registration and consumer-protection/return-policy requirements for selling online in your region.",
        },
        "operations": {
            "why_it_matters": "whether your packaging and delivery process holds up once you're fulfilling real orders at volume",
            "mitigation": "Fulfil and ship a handful of real orders yourself before assuming your packaging and delivery process will hold up at volume.",
        },
    },
    "service": {
        "financial": {
            "why_it_matters": "whether a real prospective client will actually pay your target rate, not just express interest",
            "mitigation": "Quote your real target rate to one prospective client and see if they say yes before assuming that price works.",
        },
        "regulatory_legal": {
            "why_it_matters": "whether your specific service needs a license, certification, or insurance in your region you haven't checked on yet",
            "mitigation": "Check whether your specific service needs a license, certification, or insurance in your region before taking on clients.",
        },
        "operations": {
            "why_it_matters": "whether you can deliver the full service reliably once you're serving real clients, not just in a one-off test",
            "mitigation": "Deliver the full service for one real client start-to-finish before assuming you can repeat it profitably.",
        },
    },
    "digital": {
        "financial": {
            "why_it_matters": "whether users would actually pay your planned subscription/price point, not just use it for free",
            "mitigation": "Test whether users would actually pay your planned price point before building out the ways you plan to charge for it (monetization features).",
        },
        "regulatory_legal": {
            "why_it_matters": "whether the data you plan to collect triggers privacy/terms-of-service obligations you haven't checked on yet",
            "mitigation": "Check data-privacy and terms-of-service obligations relevant to your specific user base before launching broadly.",
        },
        "operations": {
            "why_it_matters": "whether the first-time setup process new users go through (onboarding flow) actually works once real users, not just you, go through it",
            "mitigation": "Run the first-time setup process (onboarding flow) with a handful of real users end-to-end before assuming it scales.",
        },
    },
}


def risks(
    funding: dict,
    industry: dict | None,
    business_archetype: dict | None = None,
    location: str | None = None,
) -> list[dict]:
    missing = set(funding.get("missing_evidence", []))
    # A dimension the founder has strongly confirmed is not a current risk, so it ranks
    # last.
    confirmed_strong = {
        b["dimension"]
        for b in funding.get("breakdown", [])
        if b.get("state") == "confirmed_positive" and (b.get("raw_score") or 0) >= 2
    }
    # Real `business_archetype` dicts (app.ml.business_archetype.detect_business_archetype) always
    # carry `question_track`, but fall back to deriving it from `archetype` so any caller that only
    # has the archetype name still gets business-type-aware risk text rather than silently no-op'ing.
    track = track_of(business_archetype)
    track_overrides = _RISK_TRACK_OVERRIDES.get(track, {})
    definitions = [
        (
            "market",
            "You haven't confirmed this problem is real yet",
            "customer_pain_evidence",
            "Interview target users before committing scope.",
            "Interviews do not describe a repeated costly problem.",
            "whether the need you're building for is real and urgent enough that people will actually pay to solve it",
        ),
        (
            "adoption",
            "It's not yet proven people will actually adopt this",
            "traction",
            "Run a small, bounded pilot with one clear moment that counts as a real 'yes' (a purchase, a sign-up, a repeat visit).",
            "Pilot participants do not reach activation.",
            "whether real people will actually start using or buying this once it's available, not just say they'd try it",
        ),
        (
            "competition",
            "You don't have a clear reason yet why customers would pick you over the alternatives (differentiation)",
            "competitive_differentiation",
            "Compare the proposed workflow with alternatives in customer interviews.",
            "Prospects cannot explain why they would switch.",
            "whether someone would pick you over what they already do today (an existing option, a habit, or doing nothing)",
        ),
        (
            "technical",
            "There's a core technical uncertainty you haven't resolved",
            "product_maturity",
            "Prototype the riskiest technical assumption before broadening scope.",
            "The prototype cannot meet its stated acceptance criterion.",
            "whether the riskiest technical piece of what you're building actually works before you build the rest around it",
        ),
        (
            "operations",
            "How you'll actually deliver this isn't proven yet",
            "product_maturity",
            "Document the first pilot workflow, owners, and operational handoffs.",
            "Pilot delivery repeatedly relies on unplanned manual work.",
            "whether you can reliably deliver this day-to-day once real customers show up, not just in a one-off test",
        ),
        (
            "financial",
            "You don't have pricing evidence yet",
            "revenue_model_clarity",
            "Test willingness to pay before forecasting revenue.",
            "Prospects decline a pricing conversation.",
            "whether your planned price actually covers your costs with enough margin to be worth running",
        ),
        (
            "regulatory_legal",
            "You haven't confirmed what regulatory or legal obligations apply",
            "product_maturity",
            "Identify the product's data, geography, and sector context and obtain qualified advice where appropriate.",
            "A target customer requires compliance evidence the team cannot provide.",
            "whether there's a licensing, safety, or legal requirement for this specific business that you haven't checked yet",
        ),
        (
            "execution_team",
            "It's not yet clear your team can execute this",
            "team_completeness",
            "Identify the capability owner for the highest-risk milestone.",
            "No accountable owner is named.",
            "whether the people running this can realistically cover everything it needs, given your current time and setup",
        ),
        (
            "privacy_security",
            "You haven't worked out your privacy and security needs yet",
            "product_maturity",
            "Identify data handled and seek appropriate professional review where needed.",
            "The early version requires sensitive data without controls.",
            "whether any customer data you'll handle needs real protection before you start collecting it",
        ),
    ]
    result = []
    for category, title, dimension, mitigation, warning, why_it_matters in definitions:
        absent = dimension in missing
        resolved = dimension in confirmed_strong
        severity = "high" if absent else ("low" if resolved else "medium")
        override = track_overrides.get(category)
        if override:
            mitigation = override["mitigation"]
            why_it_matters = override["why_it_matters"]
        if category == "operations" and track == "physical_local" and location:
            mitigation = f"{mitigation} ({location} specifics — how many people actually pass by (footfall) and what hours — still need your own on-the-ground check.)"
        result.append(
            RiskItem(
                title=title,
                category=category,
                probability_band="high"
                if absent
                else ("low" if resolved else "medium"),
                impact_band="high"
                if category in {"market", "financial", "privacy_security"}
                else "medium",
                severity=severity,
                evidence_basis=[
                    (
                        f"You haven't given me evidence on this yet — {why_it_matters}."
                        if absent
                        else (
                            f"You've already shown strong evidence here — {why_it_matters}."
                            if resolved
                            else f"You've already given me some evidence here, but keep it current — {why_it_matters}."
                        )
                    ),
                    "I'm not inferring any legal, security, revenue, or customer claim beyond what you've actually submitted.",
                ],
                mitigation=mitigation,
                early_warning_indicator=warning,
                assumptions=[
                    "This is a planning risk, not a legal or regulatory conclusion."
                ],
            ).model_dump()
        )
    return result


_GROWTH_TRACK_OVERRIDES: dict[str, dict[str, str]] = {
    "physical_local": {
        "acquisition": "Test foot traffic and word-of-mouth from your immediate physical location before spending on any paid channel — for a walk-in business like this, proximity and visibility usually beat trying to find customers online early on (online acquisition).",
        "partnership": "Look for one nearby business or institution that already has the foot traffic you need (a college, office park, or residential complex) and test a simple co-location or referral arrangement.",
        "retention": "Define what makes someone a repeat walk-in customer — price consistency, speed, or quality — and track whether they come back within a week.",
    },
    "ecommerce": {
        "acquisition": "Test a small paid-social or marketplace listing budget before committing spend at scale — for an online retail product, the first question is whether strangers will buy at your listed price, not just people who already know you.",
        "partnership": "Look for one micro-influencer, local reseller, or affiliate whose audience already buys similar products, and test a small commission-based arrangement.",
        "retention": "Define what brings a buyer back for a second order — a discount, a new product drop, or a loyalty offer — and track your repeat-purchase rate.",
    },
    "service": {
        "acquisition": "Ask your first few interested clients for a direct referral before spending on any paid channel — for a service business, trust and word-of-mouth typically convert far better than cold acquisition.",
        "partnership": "Look for one adjacent professional or local institution whose clients already need your service, and test a simple referral arrangement.",
        "retention": "Define what makes a client rebook or renew — outcome quality, convenience, or price — and track your rebooking rate.",
    },
    "digital": {
        "acquisition": "Test one low-cost digital channel — a relevant online community, a small paid-search test, or direct outreach — before assuming which one will work at scale.",
        "retention": "Define the one specific thing inside your product that signals a user found real value (an in-product action), and track how many new users repeat it.",
    },
}


def growth_strategy(
    segment: dict,
    actions: list[dict],
    industry: dict | None,
    business_archetype: dict | None = None,
    startup_stage: str | None = None,
) -> list[dict]:
    primary = (
        actions[0]["title"]
        if actions
        else "Keep confirming your readiness evidence is still current"
    )
    domain = _display_domain(industry, business_archetype, "your space")
    channels = segment.get("recommended_channels") or []
    track_overrides = {}
    if business_archetype:
        track = track_of(business_archetype)
        track_overrides = _GROWTH_TRACK_OVERRIDES.get(track, {})
    acquisition = (
        f"Reach {segment['segment_name']} through {channels[0].lower()}."
        if channels
        else track_overrides.get(
            "acquisition",
            "You haven't given me a customer segment or channel yet — that's what to nail down before picking how you'll acquire customers.",
        )
    )
    partnership = track_overrides.get(
        "partnership",
        "Identify one ecosystem partner that already reaches the working segment and validate mutual value before proposing a partnership.",
    )
    retention = track_overrides.get(
        "retention",
        "Define the recurring value event that should bring pilot users back, then measure it during the pilot.",
    )
    established = is_established_stage(startup_stage)
    partnership_rationale = (
        "This is worth exploring alongside what's already working, not a replacement for it."
        if established
        else "You haven't shown me partnership evidence yet, so this is worth exploring, not something to bank on."
    )
    retention_rationale = (
        "You already have real customers — retention is usually the highest-leverage thing to define next."
        if established
        else "You haven't shown me retention evidence yet — that's the next thing worth defining."
    )
    expansion = (
        GrowthItem(
            area="expansion",
            recommendation="Expand into an adjacent segment or offering only after you can name what's actually keeping your current customers coming back (retention).",
            rationale="Expanding before you know what's working risks diluting the thing that's already succeeding.",
            dependency="A named retention driver in your current segment.",
            assumptions=["The current segment can be measured consistently."],
        )
        if established
        else GrowthItem(
            area="expansion",
            recommendation="Expand only after your first customer group repeatedly buys or signs up (activation) and keeps coming back (retention).",
            rationale="Your current segment is still a hypothesis — proving it first keeps you from over-extending too soon.",
            dependency="Evidence from the initial pilot cohort.",
            assumptions=["The initial segment can be measured consistently."],
        )
    )
    experiment = (
        GrowthItem(
            area="experiment",
            recommendation="Run one small, bounded test against your current customers with a pre-defined success metric and stopping point.",
            rationale="A small, measured test on real customers tells you more than a bigger change you can't attribute.",
            dependency="An existing customer base you can test changes against.",
            assumptions=["A small test can be run ethically."],
        )
        if established
        else GrowthItem(
            area="experiment",
            recommendation="Run one small, bounded test with a pre-defined success metric and stopping point.",
            rationale="You haven't shown me traction or conversion evidence yet, so a small, bounded test is the right next step.",
            dependency="An outreach effort, pilot run, or trial offer you can actually measure.",
            assumptions=["A small test can be run ethically."],
        )
    )
    kpi = (
        GrowthItem(
            area="kpi",
            recommendation="Track repeat-customer rate, referral rate, and revenue per customer — the numbers that show whether this is actually growing, not just staying busy.",
            rationale="These are the numbers that matter once revenue is already real.",
            dependency="A consistent event definition.",
            assumptions=["Customers consent to measurement."],
        )
        if established
        else GrowthItem(
            area="kpi",
            recommendation="Track how many interviews you've done, how many trial customers actually converted, and how many keep coming back; hold off on reporting revenue until it's real.",
            rationale="These are the numbers that show you're actually learning, not just staying busy.",
            dependency="A consistent event definition.",
            assumptions=["Pilot users consent to measurement."],
        )
    )
    items = [
        GrowthItem(
            area="validation",
            recommendation=primary,
            rationale="This is your highest-priority open question right now.",
            dependency="Access to your existing customers to strengthen this evidence."
            if established
            else "A defined interview or pilot cohort.",
            assumptions=["Readiness inputs remain current."],
        ),
        GrowthItem(
            area="acquisition",
            recommendation=acquisition,
            rationale="Picking a channel with confidence needs either a trained customer segment or real channel evidence — you don't have either yet.",
            dependency="A testable value proposition.",
            assumptions=[f"Being in {domain} is directionally useful context."],
        ),
        GrowthItem(
            area="partnership",
            recommendation=partnership,
            rationale=partnership_rationale,
            dependency="A clearly defined pilot outcome."
            if not established
            else "A clearly defined mutual-value proposition.",
            assumptions=["Relevant ecosystem intermediaries exist."],
        ),
        GrowthItem(
            area="retention",
            recommendation=retention,
            rationale=retention_rationale,
            dependency="An instrumented pilot workflow."
            if not established
            else "A way to measure existing customers over time.",
            assumptions=["The product has a repeat-use case."],
        ),
        expansion,
        experiment,
        kpi,
    ]
    return [item.model_dump() for item in items]


# See `pitch_deck`'s "What We Need Next" slide. Mirrors
# `business_plan._build_goal_first_step`'s key_constraint vocabulary exactly (never a second,
# independently-invented set of goal labels), reworded as a single concise pitch-deck bullet.
_KEY_CONSTRAINT_NEXT_STEP: dict[str, str] = {
    "need_customers": "The next concrete step is getting this in front of real prospective customers to confirm demand — not more building or planning.",
    "limited_money": "The next concrete step is a clear, honest breakdown of real costs before spending anything else.",
    "dont_know_how_to_start": "The next concrete step is talking to 2-3 people already doing something similar to identify the smallest real first move.",
    "need_planning_help": "The next concrete step is validating with 5 real prospective customers whether they'd actually pay for this.",
    "improve_existing": "The next concrete step is identifying and doubling down on the one thing that's already working best.",
}

_PITCH_TRACK_OVERRIDES: dict[str, dict[str, str]] = {
    "physical_local": {
        "product": "What's still missing: a real, in-person trial day with actual customers to show — not a prototype, a working day of service.",
        "demo_script": "Show the actual physical setup, the customer's experience end-to-end, and the observable demand signal you're trying to validate.",
        "go_to_market_fallback": "You haven't tested a channel yet — for a walk-in business, foot traffic and word-of-mouth from your immediate location are usually the first thing to test, before any paid channel.",
        "business_model_unknown": "Unknown: no pricing or per-sale profit (unit economics) evidence has been given yet — the numbers that will matter here are average order value, how many people pass by each day (footfall), and repeat-visit rate.",
        "financial_outlook_unknown": "Unknown: no revenue, cost, or forecast evidence has been given yet — the key inputs to establish are rent/space cost, supply cost, and staffing, not a generic forecast.",
    },
    "ecommerce": {
        "product": "What's still missing: a live product listing with real orders to show — not a prototype, real transactions.",
        "demo_script": "Show the actual product listing, the checkout experience, and the observable signal that a visitor actually buys (conversion) you're trying to validate.",
        "go_to_market_fallback": "You haven't tested a channel yet — a small first listing on a marketplace or a targeted social post to a niche audience is usually a faster signal than broad ads.",
        "business_model_unknown": "Unknown: no pricing or per-sale profit (unit economics) evidence has been given yet — the numbers that will matter here are per-order margin, shipping cost, and return rate.",
        "financial_outlook_unknown": "Unknown: no revenue, cost, or forecast evidence has been given yet — the key inputs to establish are product margin, platform/marketplace fees, and returns, not a generic forecast.",
    },
    "service": {
        "product": "What's still missing: a completed service engagement with a real client to show — not a prototype, delivered work.",
        "demo_script": "Show the actual service delivered to a real client, the client's experience, and the observable outcome you're trying to validate.",
        "go_to_market_fallback": "You haven't tested a channel yet — a direct ask for referrals from your first few real clients usually works better than cold outreach to strangers for a service like this.",
        "business_model_unknown": "Unknown: no pricing or per-sale profit (unit economics) evidence has been given yet — the numbers that will matter here are price per session/client, your utilization (hours actually billable), and referral rate.",
        "financial_outlook_unknown": "Unknown: no revenue, cost, or forecast evidence has been given yet — the key inputs to establish are your realistic weekly capacity and price per engagement, not a generic forecast.",
    },
    "digital": {
        "go_to_market_fallback": "You haven't tested a channel yet — a relevant online community, a small paid-search test, or direct outreach to early users is usually faster to read than broad marketing.",
        "business_model_unknown": "Unknown: no pricing or per-sale profit (unit economics) evidence has been given yet — the numbers that will matter here are monthly subscription price, how many free users start paying (free-to-paid conversion), and how many stop using it (churn).",
        "financial_outlook_unknown": "Unknown: no revenue, cost, or forecast evidence has been given yet — the key inputs to establish are infrastructure/hosting cost and what it costs to win each new customer (customer acquisition cost), not a generic forecast.",
    },
}


_WHY_THIS_CAN_WORK_BY_TRACK: dict[str, str] = {
    "physical_local": "A physical, local business can be tested at small scale — a stall, pop-up, or limited offering — before any full build-out, keeping early risk low.",
    "ecommerce": "An online product reaches customers beyond one location from day one, and a small first batch can validate demand before a larger inventory commitment.",
    "service": "A service business can start with very low upfront cost — the founder's own time and skill are the main input — and one well-delivered engagement can lead directly to referrals.",
    "digital": "Software can reach and serve many users without a local business's physical constraints, and a minimum version can be tested with real users before heavy investment.",
    "general": "Starting small and testing with real customers keeps early risk low while still proving whether the idea actually works.",
}


def pitch_deck(
    name: str,
    description: str,
    industry: dict | None,
    funding: dict,
    segment: dict,
    actions: list[dict],
    business_archetype: dict | None = None,
    key_constraint: str | None = None,
    venture_profile: dict | None = None,
) -> list[dict]:
    """Pitch deck."""
    domain = _display_domain(industry, business_archetype, "an unclear space")
    next_milestone = (
        actions[0]["title"] if actions else "closing your next evidence gap"
    )
    channels = segment.get("recommended_channels") or []
    has_segment = segment.get("segment_name") not in (
        None,
        "Customer segmentation unavailable",
    )
    track = None
    track_overrides = {}
    if business_archetype:
        track = track_of(business_archetype)
        track_overrides = _PITCH_TRACK_OVERRIDES.get(track, {})
    why_this_can_work = _WHY_THIS_CAN_WORK_BY_TRACK.get(
        track or "general", _WHY_THIS_CAN_WORK_BY_TRACK["general"]
    )
    go_to_market = (
        f"Start with {channels[0].lower()} for {segment['segment_name'].lower()}."
        if channels
        else track_overrides.get(
            "go_to_market_fallback",
            "You haven't confirmed a segment or channel yet — that's the next thing to test, not something to guess at here.",
        )
    )
    product_content = track_overrides.get(
        "product",
        "What's still missing: a working small first version (an MVP) or prototype outcome to show.",
    )
    business_model_content = track_overrides.get(
        "business_model_unknown",
        "Unknown: no pricing or per-sale profit (unit economics) evidence has been given yet.",
    )

    # "What we need next" follows what the founder asked for help with, using the same
    # keys as the business plan and the AI advisor. Without an answer it falls back to
    # the largest evidence gap.
    priority_label = founder_priority_label(key_constraint)
    next_step_text = _KEY_CONSTRAINT_NEXT_STEP.get(key_constraint or "")
    priority_content = (
        f"You said your main need right now is: {priority_label.lower()}. {next_step_text}"
        if priority_label and next_step_text
        else f"Right now, the priority is: {next_milestone}."
    )

    llm_problem = (venture_profile or {}).get("problem_solved")
    llm_who_its_for = (venture_profile or {}).get("who_its_for")
    llm_opportunity = (venture_profile or {}).get("strongest_opportunity")

    problem_content = (
        [
            llm_problem,
            "Still needed: real conversations confirming how often this happens and what it costs people.",
        ]
        if llm_problem
        else [
            "This is the problem, based on what you described.",
            "Still needed: real conversations confirming how often this happens and what it costs people.",
        ]
    )
    who_will_buy_content = (
        [
            f"Likely first customers: {llm_who_its_for}.",
            "Still needs testing before you present this as settled.",
        ]
        if llm_who_its_for
        else (
            [
                f"Likely first customers: {segment['segment_name']}.",
                "Still needs testing before you present this as settled.",
            ]
            if has_segment
            else [
                "You haven't confirmed exactly who buys this yet — that's the next thing to test."
            ]
        )
    )
    why_this_can_work_lead = llm_opportunity or why_this_can_work

    slides = [
        PitchSlide(
            title="The Idea",
            content=[
                name,
                description,
                f"This fits the {domain} space."
                if domain != "an unclear space"
                else "We're still narrowing down the exact space this fits.",
            ],
            evidence_status="verified evidence",
        ),
        PitchSlide(
            title="The Problem",
            content=problem_content,
            evidence_status="verified evidence" if llm_problem else "evidence required",
        ),
        PitchSlide(
            title="The Solution",
            content=[description, product_content],
            evidence_status="verified evidence",
        ),
        PitchSlide(
            title="Who Will Buy",
            content=who_will_buy_content,
            evidence_status="verified evidence"
            if llm_who_its_for
            else ("deterministic assessment" if has_segment else "evidence required"),
        ),
        PitchSlide(
            title="How It Makes Money",
            content=[business_model_content],
            evidence_status="unknown",
        ),
        PitchSlide(
            title="Why This Can Work",
            content=[
                why_this_can_work_lead,
                "Still needed: a clear reason customers would pick this over what they already use, confirmed with real people.",
            ],
            evidence_status="verified evidence"
            if llm_opportunity
            else "deterministic assessment",
        ),
        PitchSlide(
            title="How We Start",
            content=[go_to_market, f"First milestone: {next_milestone}."],
            evidence_status="deterministic assessment"
            if channels
            else "evidence required",
        ),
        PitchSlide(
            title="What We Need Next",
            content=[
                priority_content,
                "No funding ask here — the next step is proving the idea works, not raising money.",
            ],
            evidence_status="deterministic assessment",
        ),
    ]
    return [item.model_dump() for item in slides]
