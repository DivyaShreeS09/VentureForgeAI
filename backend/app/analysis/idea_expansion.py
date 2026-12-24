"""Idea expansion for venture assessment."""

from __future__ import annotations

from app.analysis.confidence_engine import CONFIRMED as _CONFIRMED
from app.analysis.confidence_engine import HYPOTHESIS as _HYPOTHESIS
from app.analysis.confidence_engine import SPECULATIVE as _SPECULATIVE

IDEA_EXPANSION_VERSION = "v1"

# Generic, domain-agnostic monetization patterns — well-established business knowledge, not a
# claim about this specific company. Always `reasonable_hypothesis`: every venture could in
# principle try any of these, but none is confirmed as right for this one.
_PRICING_MODELS = [
    {
        "title": "Subscription (flat recurring fee)",
        "reason": "Predictable recurring revenue and easy to forecast; best once the core workflow "
        "is proven and used repeatedly, not for a one-time or occasional-use product.",
    },
    {
        "title": "Freemium (free tier + paid upgrade)",
        "reason": "Lowers the barrier to first use and can build a user base quickly, but requires a "
        "clear, compelling reason to upgrade — risky before that upgrade trigger is validated.",
    },
    {
        "title": "Usage-based pricing",
        "reason": "Aligns price with the value actually delivered and feels fair to early, "
        "low-volume users, but makes revenue harder to forecast until usage patterns stabilize.",
    },
    {
        "title": "Enterprise licensing",
        "reason": "Can capture large per-deal revenue from bigger organizations, but usually requires "
        "a longer sales cycle and more proven credibility than an early-stage venture may have yet.",
    },
    {
        "title": "Marketplace / transaction fee",
        "reason": "Only earns revenue when a real transaction happens between two sides, so it scales "
        "naturally with usage — but requires enough two-sided volume to be worthwhile.",
    },
]

# Generic go-to-market moves, framed around whatever this venture's own MVP/pilot plan already
# established — not a claim about the company's actual traction.
_GENERIC_GTM_STEPS = [
    "Secure one concrete pilot site or customer before any broader launch.",
    "Ask the pilot's early users for a testimonial or referral once value is demonstrated.",
    "Publish the pilot's results as a short case study once there's a real outcome to report.",
]

# Generic partnership categories, loosely keyed by deployment sector — realistic categories of
# organization, not a claim that any specific one has agreed to anything.
_PARTNERSHIP_CATEGORIES_BY_SECTOR: dict[str, list[dict]] = {
    "Universities": [
        {
            "title": "University IT or facilities departments",
            "reason": "Often the budget holder and first adopter for campus-facing tools in this space.",
        }
    ],
    "Campuses": [
        {
            "title": "Campus operations or student-life offices",
            "reason": "Frequently own the budget and rollout process for campus-wide pilots.",
        }
    ],
    "Hospitals": [
        {
            "title": "Hospital IT and procurement teams",
            "reason": "Typically the gatekeeper for any tool touching clinical or facility workflows.",
        }
    ],
    "Clinics": [
        {
            "title": "Independent clinic networks",
            "reason": "Smaller and faster to pilot with than a full hospital system.",
        }
    ],
    "Hotels": [
        {
            "title": "Hospitality management groups",
            "reason": "Often manage several properties, making one relationship a path to several pilot sites.",
        }
    ],
    "Restaurants": [
        {
            "title": "Point-of-sale (POS) vendors",
            "reason": "A natural integration partner if the product already touches inventory or sales data.",
        }
    ],
    "Consumer Households": [
        {
            "title": "Consumer app distribution communities",
            "reason": "A low-cost channel to reach early individual users directly.",
        }
    ],
}
_GENERIC_PARTNERSHIPS = [
    {
        "title": "Cloud infrastructure providers (e.g. AWS, Google Cloud, Microsoft Azure)",
        "reason": "Startup credit programs can meaningfully extend runway at this stage.",
    },
    {
        "title": "Payment providers",
        "reason": "Relevant once a paid pricing model (see pricing_models) is being tested.",
    },
]


def _confirmed_item(title: str, reason: str) -> dict:
    return {
        "title": title,
        "reason": reason,
        "confidence_tier": _CONFIRMED,
        "source": "deterministic",
    }


def _hypothesis_item(title: str, reason: str) -> dict:
    return {
        "title": title,
        "reason": reason,
        "confidence_tier": _HYPOTHESIS,
        "source": "deterministic",
    }


def _customer_segments(
    deployment_sectors: list[str],
    current_target_user: str | None,
    is_physical_operations: bool,
) -> list[dict]:
    if is_physical_operations:
        return []
    return [
        _confirmed_item(
            sector,
            f"What you've already built likely transfers here too — even though "
            f"{current_target_user or 'your current target user'} is still the right first segment to prove it with.",
        )
        for sector in deployment_sectors
    ]


def _adjacent_industries(
    primary_domain: str | None, secondary_domains: list[str]
) -> list[dict]:
    if not primary_domain:
        return []
    return [
        _confirmed_item(
            domain,
            f"This overlaps with what you're already building in {primary_domain} — the same "
            "underlying need shows up here too, based on your own positioning.",
        )
        for domain in secondary_domains
    ]


def _feature_ideas(feature_gap: dict) -> list[dict]:
    items = [
        _hypothesis_item(f"Build: {cap['label']}", cap["reason"])
        for cap in feature_gap.get("recommended_capabilities", [])
    ]
    items.extend(
        {
            "title": f"Later: {cap['label']}",
            "reason": cap["reason"],
            "confidence_tier": _SPECULATIVE,
            "source": "deterministic",
        }
        for cap in feature_gap.get("premature_capabilities", [])
    )
    return items


def _pivot_opportunities(
    primary_domain: str | None,
    secondary_domains: list[str],
    deployment_sectors: list[str],
    is_physical_operations: bool,
) -> list[dict]:
    if not primary_domain:
        return []
    candidates = secondary_domains or (
        [] if is_physical_operations else deployment_sectors
    )
    return [
        _hypothesis_item(
            candidate,
            f"If adoption in {primary_domain} is slower than expected, {candidate} may also fit — "
            "not a suggestion to abandon the current direction, just a related space worth knowing "
            "about.",
        )
        for candidate in candidates
    ]


def _partnerships(
    deployment_sectors: list[str], is_physical_operations: bool
) -> list[dict]:
    if is_physical_operations:
        return []
    items: list[dict] = []
    for sector in deployment_sectors:
        for cat in _PARTNERSHIP_CATEGORIES_BY_SECTOR.get(sector, []):
            items.append(_hypothesis_item(cat["title"], cat["reason"]))
    items.extend(
        _hypothesis_item(p["title"], p["reason"]) for p in _GENERIC_PARTNERSHIPS
    )
    return items


def _go_to_market(mvp_recommendation: dict, primary_domain: str | None) -> list[dict]:
    steps = list(_GENERIC_GTM_STEPS)
    if primary_domain:
        steps.append(
            f"Look for communities or directories relevant to {primary_domain} to list the pilot in."
        )
    pilot_environment = mvp_recommendation.get(
        "pilot_environment", "one real site, not a broad launch"
    )
    return [
        _hypothesis_item(
            step,
            f"This fits your pilot plan well: {pilot_environment}",
        )
        for step in steps
    ]


def _mvp_simplification(
    feature_gap: dict, mvp_recommendation: dict, non_digital_track: bool = False
) -> dict:
    all_capability_labels = [
        c["label"]
        for c in feature_gap.get("present_capabilities", [])
        + feature_gap.get("recommended_capabilities", [])
        + feature_gap.get("premature_capabilities", [])
    ]
    recommended_labels = [
        c["label"] for c in feature_gap.get("recommended_capabilities", [])
    ]
    premature_labels = [
        c["label"] for c in feature_gap.get("premature_capabilities", [])
    ]

    return {
        "current_vision": (
            f"Everything you've described so far touches: {', '.join(all_capability_labels)}."
            if all_capability_labels
            else "The full vision as you've described it, before scoping anything down."
        ),
        "simplest_mvp": mvp_recommendation.get("minimum_workflow", "Not yet defined."),
        "version_2": (
            f"Once the first pilot proves out, layer in {', '.join(recommended_labels[:2])}."
            if recommended_labels
            else (
                "Nothing further to recommend yet — prove out the first version with real customers first."
                if non_digital_track
                else "Nothing further to recommend yet — prove out the MVP first."
            )
        ),
        "version_3": (
            f"Further down the road, {', '.join(premature_labels[:2])} become worth building."
            if premature_labels
            else "No advanced capability identified yet."
        ),
        "confidence_tier": _CONFIRMED,
    }


def build_deterministic_idea_expansion(
    venture_positioning: dict,
    feature_gap: dict,
    mvp_recommendation: dict,
    market_evidence: dict | None = None,
) -> dict:
    """Build the complete, always-available Idea Expansion baseline. Fully deterministic, no
    network call — every field populated whether or not Generated is ever configured (see
    app.analysis.idea_expansion_reviewer for the optional additive Generated layer on top)."""
    market_evidence = market_evidence or {}
    primary_domain = venture_positioning.get("primary_domain")
    secondary_domains = venture_positioning.get("secondary_domains") or []
    deployment_sectors = venture_positioning.get("deployment_sectors") or []
    current_target_user = market_evidence.get("customer_type")
    business_archetype = venture_positioning.get("business_archetype") or {}
    is_physical_operations = bool(business_archetype.get("physical_operations"))
    non_digital_track = bool(
        business_archetype
        and not business_archetype.get("is_uncertain")
        and business_archetype.get("confidence", 0) >= 0.6
        and business_archetype.get("question_track") != "digital"
    )

    return {
        "idea_expansion_version": IDEA_EXPANSION_VERSION,
        "source": "deterministic",
        "customer_segments": _customer_segments(
            deployment_sectors, current_target_user, is_physical_operations
        ),
        "adjacent_industries": _adjacent_industries(primary_domain, secondary_domains),
        "feature_ideas": _feature_ideas(feature_gap),
        "pricing_models": [
            _hypothesis_item(p["title"], p["reason"]) for p in _PRICING_MODELS
        ],
        "mvp_simplification": _mvp_simplification(
            feature_gap, mvp_recommendation, non_digital_track
        ),
        "pivot_opportunities": _pivot_opportunities(
            primary_domain,
            secondary_domains,
            deployment_sectors,
            is_physical_operations,
        ),
        "partnerships": _partnerships(
            deployment_sectors, is_physical_operations or non_digital_track
        ),
        "go_to_market": _go_to_market(mvp_recommendation, primary_domain),
    }
