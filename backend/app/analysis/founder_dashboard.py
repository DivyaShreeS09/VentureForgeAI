"""What the analysis can say about a venture's standing without a score.

Earlier versions gave five numbers out of 100. They came from fixed points per filled-in field,
kept inside a flattering band, so they carried no information about the venture and were removed.
Older stored analyses still hold them; nothing displays them."""

from __future__ import annotations

FOUNDER_DASHBOARD_VERSION = "v2"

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


def _verdict(stage_label: str | None, launch_feasibility: str | None) -> str:
    if stage_label in ("Early Customers", "Growing"):
        return "This is already a running business, not just an idea — the focus now is improving what's already working, not proving it can work at all."
    if launch_feasibility == "lean_pilot_recommended":
        return "Your own figures cost more than the money you entered. Plan the smallest version that still tests demand, or close the gap in Finance first."
    if launch_feasibility == "enough_info":
        return "Your own figures say the money covers the plan. What is still unproven is demand: test it before you commit the larger costs."
    return "Nothing here shows yet that customers want this. The next step is a small, real test of that, rather than more planning."


def build_founder_dashboard(business_plan: dict) -> dict:
    """A verdict and a funding route, read only from fields `business_plan` already holds."""
    track = business_plan.get("track") or "general"
    money_plan = business_plan.get("money_plan") or {}
    risks = business_plan.get("risks") or []
    return {
        "founder_dashboard_version": FOUNDER_DASHBOARD_VERSION,
        "label": "Business Assessment",
        "label_note": "Read from your own answers and figures. It is not a prediction.",
        "funding_route": _FUNDING_ROUTE_BY_TRACK.get(
            track, _FUNDING_ROUTE_BY_TRACK["general"]
        ),
        "funding_improvements": _FUNDING_IMPROVEMENTS_BY_TRACK.get(
            track, _FUNDING_IMPROVEMENTS_BY_TRACK["general"]
        ),
        "verdict": _verdict(
            business_plan.get("current_stage_label"),
            money_plan.get("launch_feasibility"),
        ),
        "strengths": [
            item["advantage"]
            for item in (business_plan.get("why_this_could_work") or [])[:3]
        ],
        "risks": [r["risk"] for r in risks[:3] if r.get("risk")],
    }
