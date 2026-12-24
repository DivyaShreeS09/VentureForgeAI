"""Founder dashboard."""

from __future__ import annotations

FOUNDER_DASHBOARD_VERSION = "v1"

_STAGE_READINESS_BASE: dict[str, int] = {
    "Idea": 30,
    "Validating": 45,
    "Building": 55,
    "Early Customers": 72,
    "Growing": 85,
}

_STAGE_GROWTH_BASE: dict[str, int] = {
    "Idea": 55,
    "Validating": 58,
    "Building": 60,
    "Early Customers": 68,
    "Growing": 75,
}


def _clamp(value: float, lo: int = 30, hi: int = 92) -> int:
    """Never show a founder a discouraging near-zero score for a genuinely reasonable idea, and
    never claim near-certainty either — every score stays inside a believable, non-alarming band."""
    return int(round(min(hi, max(lo, value))))


def _opportunity_score(
    track: str,
    location_context: str | None,
    why_this_could_work: list[dict],
    target_customer: str | None,
) -> int:
    score = 55.0
    if track != "general":
        score += 8  # a resolved, specific business type is itself a real (small) positive signal
    if location_context:
        score += 6
    if (
        target_customer
        and target_customer != "Not yet specified — add who this is for."
    ):
        score += 6
    score += min(len(why_this_could_work), 3) * 4
    return _clamp(score)


def _budget_fit_score(launch_feasibility: str, capital_amount: float | None) -> int:
    if capital_amount is None:
        return _clamp(38, lo=30, hi=55)
    if launch_feasibility == "enough_info":
        return _clamp(78)
    if launch_feasibility == "lean_pilot_recommended":
        return _clamp(62)
    return _clamp(40, lo=30, hi=55)


def _launch_readiness_score(stage_label: str | None, risks: list[dict]) -> int:
    base = _STAGE_READINESS_BASE.get(stage_label or "", 40)
    # Fewer open, high-severity risks at a given stage = somewhat more ready than the stage baseline
    # alone implies; never a large swing, since this product doesn't track a real completion ratio.
    adjustment = max(-8, 6 - 2 * len(risks))
    return _clamp(base + adjustment, lo=20, hi=95)


def _growth_potential_score(
    track: str, stage_label: str | None, is_established: bool
) -> int:
    base = _STAGE_GROWTH_BASE.get(stage_label or "", 58)
    if is_established:
        base += 8  # an existing, repeatable customer base is real evidence growth levers will work
    if track in ("digital", "ecommerce"):
        base += 4  # structurally lower marginal cost to reach additional customers
    return _clamp(base)


def _funding_potential_score(
    stage_label: str | None, is_established: bool, capital_amount: float | None
) -> int:
    base = 50.0
    if is_established:
        base += 18
    elif stage_label in ("Validating", "Building"):
        base += 8
    if capital_amount:
        base += 4  # a founder who has already put in their own capital is itself a small positive
    return _clamp(base, lo=35, hi=90)


_FUNDING_ROUTE_BY_TRACK: dict[str, str] = {
    "physical_local": "Funding it yourself — savings, family, or a small local/business loan (bootstrapping) — this kind of business rarely needs outside equity investors to get started.",
    "ecommerce": "Funding it yourself or a small business loan to start (bootstrapping); outside investment usually only makes sense once you have repeatable order volume.",
    "service": "Funding it yourself from early revenue (bootstrapping) is the natural fit — a service business is usually funded by its own income, not outside capital.",
    "digital": "Funding it yourself or a small friends-and-family round (bootstrapping) to build a first version; angel or incubator funding becomes realistic once you have real usage evidence.",
    "general": "Funding it yourself first (bootstrapping) — most outside funding routes only make sense once there's real evidence the idea works.",
}


_FUNDING_IMPROVEMENTS_BY_TRACK: dict[str, list[str]] = {
    "physical_local": [
        "Prove how many people pass by daily (footfall) and that they come back, with a real trial run",
        "Track supply and setup cost against actual sales for a few weeks",
        "Show a consistent, repeatable daily profit margin",
    ],
    "ecommerce": [
        "Show real orders and repeat purchase rate, not just interest",
        "Confirm supplier cost and lead time at your real order volume",
        "Track a consistent margin after shipping and packaging",
    ],
    "service": [
        "Deliver the service for several real, paying clients",
        "Show a repeatable way of getting new clients (acquisition source), not one-off referrals",
        "Track your real profit per hour or per client",
    ],
    "digital": [
        "Get real users using the product repeatedly, not just signing up",
        "Show early evidence people would pay for this",
        "Track a basic measure of how many users keep coming back (retention) or keep using it over a few weeks",
    ],
    "general": [
        "Get real customers to test the core idea",
        "Track basic cost and revenue for a few weeks",
        "Show the same result is repeatable, not a one-off",
    ],
}


def _opportunity_details(
    track: str,
    location_context: str | None,
    why_this_could_work: list[dict],
    target_customer: str | None,
) -> dict:
    has_target = (
        bool(target_customer)
        and target_customer != "Not yet specified — add who this is for."
    )
    factors = [
        {
            "name": "Business type",
            "value": "Resolved" if track != "general" else "Not yet resolved",
        },
        {"name": "Location known", "value": "Yes" if location_context else "Not yet"},
        {"name": "Target customer known", "value": "Yes" if has_target else "Not yet"},
        {
            "name": "Potential strengths found",
            "value": str(min(len(why_this_could_work), 3)),
        },
    ]
    missing = [
        f["name"].lower()
        for f in factors
        if f["value"] in ("Not yet", "Not yet resolved")
    ]
    why = (
        "Opportunity is higher because your business type, location, and target customer are all specified, which sharpens every other section."
        if not missing
        else f"Opportunity is lower mainly because {', '.join(missing)} still isn't specified."
    )
    improve = (
        f"Add {missing[0]} to your plan — that alone would move this score up."
        if missing
        else "Keep validating with real customers — this score already reflects a well-specified idea."
    )
    return {"factors": factors, "why": why, "improve": improve}


def _budget_fit_details(launch_feasibility: str, capital_amount: float | None) -> dict:
    factors = [
        {
            "name": "Stated budget",
            "value": f"{capital_amount:,.0f}" if capital_amount else "Not shared yet",
        },
        {
            "name": "Cost fit",
            "value": {
                "enough_info": "Comfortable",
                "lean_pilot_recommended": "Lean pilot only",
                "needs_more_cost_info": "Not enough info",
            }.get(launch_feasibility, "Unknown"),
        },
    ]
    if capital_amount is None:
        why = "Budget Fit is limited because no starting budget has been shared yet, so this can't be assessed properly."
        improve = "Add roughly how much you have available to start with — this score depends directly on it."
    elif launch_feasibility == "enough_info":
        why = "Budget Fit is strong because your stated budget comfortably covers a realistic first version of this business."
        improve = "No action needed here — focus your energy on proving demand instead."
    elif launch_feasibility == "lean_pilot_recommended":
        why = "Budget Fit is moderate because your stated budget fits a lean pilot, but likely not a full launch yet."
        improve = "Plan for the smallest version that fits your budget rather than the full build-out."
    else:
        why = "Budget Fit is limited because this business type usually needs more capital than a lean pilot allows."
        improve = "Look for ways to shrink your first version further, or plan to raise more before committing."
    return {"factors": factors, "why": why, "improve": improve}


def _launch_readiness_details(stage_label: str | None, risks: list[dict]) -> dict:
    factors = [
        {"name": "Current stage", "value": stage_label or "Not specified"},
        {"name": "Open risk areas", "value": str(len(risks))},
    ]
    why = (
        f"Launch Readiness reflects being at the {stage_label.lower()} stage"
        if stage_label
        else "Launch Readiness reflects that your stage isn't specified yet"
    ) + (
        f", with {len(risks)} open risk area{'s' if len(risks) != 1 else ''} still to close."
        if risks
        else ", with no major open risk areas currently flagged."
    )
    improve = (
        "Close your top open risk (see the Risks section) — that's the fastest way to move this up."
        if risks
        else "Keep moving through your roadmap — readiness rises as you reach the next stage."
    )
    return {"factors": factors, "why": why, "improve": improve}


def _growth_potential_details(
    track: str, stage_label: str | None, is_established: bool
) -> dict:
    factors = [
        {"name": "Current stage", "value": stage_label or "Not specified"},
        {
            "name": "Repeatable customer base",
            "value": "Yes" if is_established else "Not yet",
        },
        {
            "name": "Cost to reach more customers",
            "value": "Lower" if track in ("digital", "ecommerce") else "Typical",
        },
    ]
    why = (
        "Growth Potential is higher because you already have a repeatable customer base to build from."
        if is_established
        else "Growth Potential reflects real upside once demand is proven, but there's no repeatable customer base yet."
    )
    if track in ("digital", "ecommerce"):
        why += " Reaching additional customers also costs relatively less for this business type."
    improve = (
        "Focus on retention and referrals from your existing customers — that's usually the highest-leverage lever now."
        if is_established
        else "Prove repeat demand with your first real customers before assuming this will scale."
    )
    return {"factors": factors, "why": why, "improve": improve}


def build_founder_dashboard(business_plan: dict) -> dict:
    """Build the four founder-facing dashboard scores plus a plain-language verdict. Reads only
    fields `business_plan` already computed — no new classification, no fabricated numbers."""
    track = business_plan.get("track") or "general"
    stage_label = business_plan.get("current_stage_label")
    location_context = business_plan.get("location_context")
    why_this_could_work = business_plan.get("why_this_could_work") or []
    blueprint = business_plan.get("blueprint") or {}
    target_customer = blueprint.get("target_customer")
    money_plan = business_plan.get("money_plan") or {}
    capital = money_plan.get("available_capital") or {}
    capital_amount = capital.get("amount")
    launch_feasibility = money_plan.get("launch_feasibility")
    risks = business_plan.get("risks") or []
    is_established = stage_label in ("Early Customers", "Growing")

    opportunity = _opportunity_score(
        track, location_context, why_this_could_work, target_customer
    )
    budget_fit = _budget_fit_score(launch_feasibility, capital_amount)
    launch_readiness = _launch_readiness_score(stage_label, risks)
    growth_potential = _growth_potential_score(track, stage_label, is_established)
    funding_potential = _funding_potential_score(
        stage_label, is_established, capital_amount
    )

    strengths = [item["advantage"] for item in why_this_could_work[:3]]
    top_risks = [r.get("risk", "") for r in risks[:3] if r.get("risk")]

    if is_established:
        verdict = "This is already a running business, not just an idea — the focus now is improving what's already working, not proving it can work at all."
    elif opportunity >= 65 and budget_fit >= 60:
        verdict = "This idea looks practical to test at a small scale with what you have available — the main thing left to prove is real demand, not whether the concept makes sense."
    elif budget_fit < 55 and capital_amount is not None:
        verdict = "The idea itself looks reasonable, but your stated budget likely only supports a very lean first test — plan for the smallest version, not the full one."
    else:
        verdict = "This is a genuinely testable idea — the next step is turning your assumptions into a small, real test rather than more planning."

    return {
        "founder_dashboard_version": FOUNDER_DASHBOARD_VERSION,
        "label": "Business Assessment",
        "label_note": "Calculated from your business details — not a guaranteed prediction.",
        "opportunity_score": opportunity,
        "budget_fit_score": budget_fit,
        "launch_readiness_score": launch_readiness,
        "growth_potential_score": growth_potential,
        "score_details": {
            "opportunity_score": _opportunity_details(
                track, location_context, why_this_could_work, target_customer
            ),
            "budget_fit_score": _budget_fit_details(launch_feasibility, capital_amount),
            "launch_readiness_score": _launch_readiness_details(stage_label, risks),
            "growth_potential_score": _growth_potential_details(
                track, stage_label, is_established
            ),
        },
        "funding_potential_score": funding_potential,
        "funding_potential_note": (
            "Reflects how fundable this could become as evidence builds — not whether it's fundable today."
        ),
        "funding_route": _FUNDING_ROUTE_BY_TRACK.get(
            track, _FUNDING_ROUTE_BY_TRACK["general"]
        ),
        "funding_improvements": _FUNDING_IMPROVEMENTS_BY_TRACK.get(
            track, _FUNDING_IMPROVEMENTS_BY_TRACK["general"]
        ),
        "verdict": verdict,
        "strengths": strengths,
        "risks": top_risks,
    }
