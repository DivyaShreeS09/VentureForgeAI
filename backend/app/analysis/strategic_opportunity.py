"""Derive evidence-labelled strategic opportunities from the venture assessment."""

from __future__ import annotations

from app.analysis.confidence_engine import CONFIRMED as _CONFIRMED
from app.analysis.confidence_engine import HYPOTHESIS as _HYPOTHESIS
from app.analysis.confidence_engine import SPECULATIVE as _SPECULATIVE
from app.analysis.regulatory_context import classify_regulatory_context
from app.analysis.vocabulary import is_confident_archetype
from app.ml.business_archetype import track_of

STRATEGIC_OPPORTUNITY_VERSION = "v1"

# Curated, versioned adjacent-market reasoning per controlled taxonomy primary_domain — mirrors the
# hand-curated, never-invented-per-input approach already used by app.ml.capability_library. Each
# entry explains the SHARED workflow/problem/buyer, never just a market name.
_ADJACENT_REASONING: dict[str, list[tuple[str, str]]] = {
    "Smart Facilities Technology": [
        (
            "Hospitals",
            "Hospitals require continuous monitoring of distributed facilities, similar to universities and campuses.",
        ),
        (
            "Hotels",
            "Hotels manage occupancy, maintenance, and utilities at building scale — the same core workflow this venture already serves.",
        ),
        (
            "Airports",
            "Airports operate large, always-on facilities with the same utility- and occupancy-monitoring needs, just at greater scale.",
        ),
        (
            "Corporate Campuses",
            "Corporate campuses face the same multi-building utility and occupancy management problem as a university campus.",
        ),
    ],
    "PropTech": [
        (
            "Hotels",
            "Hotels manage occupancy, maintenance, and utilities at building scale — the same core workflow this venture already serves.",
        ),
        (
            "Corporate Campuses",
            "Corporate campuses face the same multi-building management problem as a commercial property portfolio.",
        ),
    ],
    "Sustainability Technology": [
        (
            "Hotels",
            "Hotels track the same energy, water, and waste metrics for sustainability reporting.",
        ),
        (
            "Government Facilities",
            "Government facilities face similar carbon-accounting and emissions-reporting requirements at scale.",
        ),
        (
            "Corporate Campuses",
            "Corporate ESG reporting requires the same underlying sustainability-metric tracking as a campus does.",
        ),
    ],
    "Clinical Decision Support": [
        (
            "Insurance",
            "Insurers share the same underlying need to assess risk signals from health data for underwriting and claims.",
        ),
        (
            "Telemedicine providers",
            "Telemedicine platforms already handle remote patient interactions and need the same triage/risk-flagging workflow.",
        ),
        (
            "Clinical Research Organizations",
            "Clinical research relies on the same structured patient-data review and longitudinal tracking workflow.",
        ),
        (
            "Workplace Wellness Programs",
            "Workplace wellness programs need the same continuous health-signal monitoring, just for a healthy population.",
        ),
    ],
    "Remote Patient Monitoring": [
        (
            "Insurance",
            "Insurers share the same underlying need to assess risk signals from patient data for underwriting and claims.",
        ),
        (
            "Telemedicine providers",
            "Telemedicine platforms already handle remote patient interactions and need the same monitoring workflow.",
        ),
        (
            "Workplace Wellness Programs",
            "Workplace wellness programs need the same continuous health-signal monitoring, just for a healthy population.",
        ),
    ],
    "HealthTech Diagnostics": [
        (
            "Insurance",
            "Insurers share the same underlying need to assess risk signals from health data for underwriting and claims.",
        ),
        (
            "Clinical Research Organizations",
            "Clinical research relies on the same structured, longitudinal review of diagnostic signals.",
        ),
        (
            "Telemedicine providers",
            "Telemedicine platforms need the same triage/risk-flagging workflow this venture already provides.",
        ),
    ],
    "Restaurant Operations Technology": [
        (
            "Hotels",
            "Hotel kitchens face the same food-cost and inventory-waste problem restaurants do, just at larger scale.",
        ),
        (
            "Catering companies",
            "Catering operations share the same perishable-inventory and waste-tracking workflow.",
        ),
        (
            "Grocery/Convenience retail",
            "Grocery retailers manage the same spoilage and shrink problem for perishable inventory.",
        ),
    ],
    "Food-Cost Management": [
        (
            "Hotels",
            "Hotel kitchens face the same food-cost and inventory-waste problem restaurants do, just at larger scale.",
        ),
        (
            "Catering companies",
            "Catering operations share the same perishable-inventory and waste-tracking workflow.",
        ),
        (
            "Grocery/Convenience retail",
            "Grocery retailers manage the same spoilage and shrink problem for perishable inventory.",
        ),
    ],
    "Campus & Student Services": [
        (
            "Corporate onboarding programs",
            "Corporate onboarding faces the same need to match new members into groups quickly.",
        ),
        (
            "Professional communities/conferences",
            "Conferences need the same short-window matching/team-formation workflow as a hackathon.",
        ),
    ],
    "Peer Collaboration Marketplaces": [
        (
            "Corporate onboarding programs",
            "Corporate onboarding faces the same need to match new members into groups quickly.",
        ),
        (
            "Professional communities/conferences",
            "Conferences need the same short-window matching/team-formation workflow as a hackathon.",
        ),
    ],
    "EdTech": [
        (
            "Corporate training programs",
            "Corporate training faces the same structured-curriculum and progress-tracking need as a classroom.",
        ),
        (
            "Professional certification providers",
            "Certification providers need the same content-delivery and assessment workflow.",
        ),
    ],
}

_GENERIC_ADJACENT = [
    (
        "Adjacent teams within the same buyer organization",
        "The same core workflow already solved for one team is usually needed by adjacent teams facing an identical problem, without requiring a new buyer relationship.",
    ),
]


# Five-year growth paths by kind of business: (opportunity, reason, evidence, signal).
# The kind decides the set, so a restaurant is not offered a developer API and an online shop
# is not offered a franchise. `signal` says what raises the tier from speculative: "sectors"
# (two or more deployment sectors; the listed evidence is used until then), "capability"
# (a capability is known), or None.
_GROWTH_PATHS: dict[str, tuple[str, list[tuple[str, str, str, str | None]]]] = {
    "physical": (
        "Revisit once the first location/offering has proven it can run profitably and repeatably — not a near-term build priority.",
        [
            (
                "Additional Locations",
                "Once one {domain} location proves it can run profitably and repeatably, opening a second location in a similar area is the most direct way to grow — reusing the same playbook rather than inventing a new one.",
                "No second-location signal yet — a forward-looking possibility, not a confirmed plan.",
                "sectors",
            ),
            (
                "Franchise or License Model",
                "If the operating playbook becomes reliable and well-documented, licensing it to someone else to run under your brand can scale reach without you funding every new location yourself.",
                "No franchise/license interest confirmed yet — a distant, speculative possibility.",
                None,
            ),
            (
                "Delivery, Catering, or B2B Supply",
                "Once {capability} is proven for walk-in customers, the same core offering can often reach a second channel — delivery, catering, or supplying other businesses — without duplicating the whole operation.",
                "Builds on {capability}, already part of what this venture does today.",
                "capability",
            ),
            (
                "Adjacent Product or Service Line",
                "Customers who already trust this {domain} venture for one thing are often receptive to a closely related product or service sold alongside it.",
                "Depends on demand signals beyond what's confirmed present today.",
                None,
            ),
            (
                "Membership or Subscription Loyalty Program",
                "Once a base of repeat customers exists, a paid membership or subscription tier (discounts, priority access, bundled visits) can turn occasional buyers into predictable recurring revenue without changing the core offering.",
                "No repeat-customer base confirmed yet — worth revisiting once one exists.",
                None,
            ),
        ],
    ),
    "food_beverage": (
        "Revisit once the first location/menu has proven it can run profitably and repeatably — not a near-term build priority.",
        [
            (
                "Additional Locations",
                "Once one {domain} location proves it can run profitably and repeatably, opening a second location in a similar area is the most direct way to grow — reusing the same recipes, suppliers, and operating playbook rather than inventing a new one.",
                "No second-location signal yet — a forward-looking possibility, not a confirmed plan.",
                "sectors",
            ),
            (
                "Catering and Event Contracts",
                "Once {capability} is reliable for walk-in customers, the same kitchen/prep capacity can often serve a second, higher-margin channel — catering for offices, colleges, or events — without duplicating the whole operation.",
                "Builds on {capability}, already part of what this venture does today.",
                "capability",
            ),
            (
                "Delivery and Online Ordering",
                "Once in-store demand is proven, offering the same menu through delivery or online pre-ordering reaches customers who wouldn't otherwise walk in, using the kitchen capacity that already exists.",
                "No delivery/online-ordering channel confirmed yet — a near-term, testable possibility.",
                None,
            ),
            (
                "A Packaged or Retail Product Line",
                "A dish or item that already sells well in-house at this {domain} can sometimes be bottled, packaged, or boxed for takeaway/retail sale — turning a single popular item into a second, shelf-stable revenue line.",
                "Depends on which specific item proves popular enough to justify packaging.",
                None,
            ),
            (
                "Pre-Order or Subscription Program",
                "Once a base of repeat customers exists, a weekly pre-order or subscription option (a standing order, a meal plan, a monthly box) can turn occasional visits into predictable recurring revenue without changing what's actually made.",
                "No repeat-customer base confirmed yet — worth revisiting once one exists.",
                None,
            ),
        ],
    ),
    "service": (
        "Revisit once the current service has proven it can run profitably and repeatably for its first clients — not a near-term build priority.",
        [
            (
                "A Structured Referral Program",
                "Once a few clients are genuinely satisfied with this {domain} service, a simple referral incentive turns word-of-mouth (already the cheapest way to find new clients) into a repeatable source of new business instead of something that only happens by chance.",
                "No referral program confirmed yet — a near-term, low-cost possibility.",
                None,
            ),
            (
                "Fixed Packages Instead of One-Off Bookings",
                "Once {capability} is proven client by client, bundling it into a fixed package (a set number of sessions, a defined scope) makes pricing predictable for clients and revenue predictable for the business, instead of negotiating each engagement from scratch.",
                "Builds on {capability}, already part of what this venture does today.",
                "capability",
            ),
            (
                "A Recurring or Retainer Plan",
                "Once a client relationship is proven valuable beyond a single engagement, a monthly retainer or ongoing plan converts one-off income into predictable recurring revenue.",
                "No repeat-client relationship confirmed yet — worth revisiting once one exists.",
                None,
            ),
            (
                "Automating the Repetitive Parts of Delivery",
                "Once the service itself is proven, the scheduling, reminders, or paperwork around delivering it are usually the first things worth automating — freeing time to serve more clients without doing more of the manual work per client.",
                "Depends on which specific administrative step is currently taking the most manual time.",
                None,
            ),
            (
                "Serving a Nearby Area or an Adjacent Client Type",
                "Once this {domain} service is reliable for its current clients, the same delivery model often transfers directly to a nearby area or a closely related type of client without needing to redesign the service itself.",
                "No second-area/segment signal yet — a forward-looking possibility, not a confirmed plan.",
                "sectors",
            ),
        ],
    ),
    "healthcare": (
        "Revisit once current patient care and safety are already reliable and repeatable — not a near-term build priority.",
        [
            (
                "Serving More Patients Within Existing Capacity",
                "Once {capability} is proven safe and reliable, improving scheduling and appointment throughput often lets this same setup serve meaningfully more patients before any new hire or new site is needed.",
                "Builds on {capability}, already part of what this venture does today.",
                "capability",
            ),
            (
                "Recurring or Follow-Up Care Programs",
                "Once trust is established with a base of {domain} patients, a structured follow-up or ongoing-care program turns a single visit into a recurring relationship, which is usually better for the patient and for revenue predictability.",
                "No recurring-care program confirmed yet — worth revisiting once a stable patient base exists.",
                None,
            ),
            (
                "Referral Partnerships With Related Providers",
                "Once outcomes are consistent, formal referral relationships with nearby practitioners, pharmacies, or related specialists can become a steady source of new patients without direct marketing spend.",
                "No referral partnerships confirmed yet — a near-term, low-cost possibility.",
                None,
            ),
            (
                "A Second Location or Extended Hours",
                "Once demand consistently exceeds capacity at the current {domain} site, extending hours or opening a second location are the direct ways to serve more patients — but only once that demand signal is real, not before.",
                "No over-capacity signal yet — a forward-looking possibility, not a confirmed plan.",
                "sectors",
            ),
            (
                "Meeting the Next Regulatory or Accreditation Milestone",
                "Healthcare growth is often gated by compliance, not just demand — the next licensing, accreditation, or certification milestone can be what actually unlocks serving more patients or a new category of care.",
                "Depends on which specific regulatory milestone applies to this venture's exact service.",
                None,
            ),
        ],
    ),
    "logistics": (
        "Revisit once current routes are already reliable and profitable — not a near-term build priority.",
        [
            (
                "Higher Delivery Density on Existing Routes",
                "Once {capability} is reliable, adding more stops per route in the same area usually improves margin faster than adding new vehicles or new coverage area.",
                "Builds on {capability}, already part of what this venture does today.",
                "capability",
            ),
            (
                "Recurring B2B Contracts",
                "Once {domain} delivery is proven reliable for individual jobs, a standing contract with a business that needs regular deliveries turns one-off jobs into predictable, schedulable volume.",
                "No recurring B2B contract confirmed yet — worth pursuing once reliability is proven.",
                None,
            ),
            (
                "Expanding Coverage Area",
                "Once routes in the current area are consistently full and profitable, extending into an adjacent area reuses the same operating playbook rather than inventing a new one.",
                "No multi-area signal yet — a forward-looking possibility, not a confirmed plan.",
                "sectors",
            ),
            (
                "A Local Warehouse or Hub Partnership",
                "Once delivery volume is consistent, a small local storage/staging point (owned or shared with a partner) can cut travel time per delivery and support more volume without proportionally more driving.",
                "Depends on whether current delivery volume actually justifies a fixed staging point yet.",
                None,
            ),
            (
                "Automating Dispatch and Route Planning",
                "Once there's enough delivery volume that manual scheduling is the bottleneck, automating dispatch/route planning is usually what unlocks handling more volume without proportionally more coordination effort.",
                "Depends on whether manual scheduling is already the limiting factor day-to-day.",
                None,
            ),
        ],
    ),
    "manufacturing": (
        "Revisit once current production is already consistent and profitable — not a near-term build priority.",
        [
            (
                "Increasing Production Capacity on the Proven Process",
                "Once {capability} produces consistent, quality output, investing in more capacity for that same process is usually lower-risk than adding a new product line.",
                "Builds on {capability}, already part of what this venture does today.",
                "capability",
            ),
            (
                "Contract Manufacturing for Other Businesses",
                "Once the {domain} production process is reliable, running it for other businesses' orders (contract/white-label manufacturing) can add volume without needing a new consumer-facing brand.",
                "No contract-manufacturing relationship confirmed yet — a near-term possibility once quality is proven.",
                None,
            ),
            (
                "Diversifying Suppliers to Reduce Risk",
                "Once production is running, depending on a single supplier for a key input is a real risk to capacity — qualifying a second supplier protects growth already achieved, not just future growth.",
                "Depends on whether a single point of failure currently exists in the supply chain.",
                None,
            ),
            (
                "Reaching New Distribution Channels",
                "Once product quality and output are consistent, adding a new distributor, retailer, or direct channel extends reach without changing what's actually being made.",
                "No multi-channel signal yet — a forward-looking possibility, not a confirmed plan.",
                "sectors",
            ),
            (
                "Working Capital for Larger Orders",
                "Manufacturing growth is often limited by cash tied up in materials before payment arrives, not by demand — securing working capital (credit line, advance-payment terms) is often what actually unlocks taking on larger orders.",
                "Depends on whether larger orders are currently being turned down for cash-flow reasons.",
                None,
            ),
        ],
    ),
    "ecommerce": (
        "Revisit once the current catalog/channel has proven it can sell profitably and repeatably — not a near-term build priority.",
        [
            (
                "Additional Sales Channels or Marketplaces",
                "Once one channel proves {domain} sells at a workable margin, listing the same catalog on additional marketplaces or social-commerce channels is usually the fastest way to reach more buyers without rebuilding the product.",
                "No second-channel signal yet — a forward-looking possibility, not a confirmed plan.",
                "sectors",
            ),
            (
                "Private Label or Owned Sourcing",
                "Once demand for a specific product is proven through resale, moving to a private-label or directly-sourced version of the same product can improve margin without changing what's actually being sold.",
                "No sourcing-margin data confirmed yet — a distant, speculative possibility.",
                None,
            ),
            (
                "Wholesale or Bulk B2B Supply",
                "Once {capability} is proven with individual buyers, supplying the same catalog in bulk to other small retailers or businesses can add a second revenue line on top of direct-to-consumer sales.",
                "Builds on {capability}, already part of what this venture does today.",
                "capability",
            ),
            (
                "Adjacent Product Line",
                "Customers who already trust this {domain} brand for one product are often receptive to a closely related product sold alongside it.",
                "Depends on demand signals beyond what's confirmed present today.",
                None,
            ),
            (
                "Subscription or Loyalty Box",
                "Once a base of repeat buyers exists, a recurring subscription or loyalty box built from the same catalog can turn occasional buyers into predictable recurring revenue.",
                "No repeat-buyer base confirmed yet — worth revisiting once one exists.",
                None,
            ),
        ],
    ),
    "general": (
        "Revisit once the first customers have paid and come back, not before.",
        [
            (
                "New Customer Groups",
                "Once {capability} is proven with one kind of customer, a neighbouring group with the same need is usually the cheapest way to grow.",
                "Depends on who the first customers turn out to be.",
                "sectors",
            ),
            (
                "New Areas or Partners",
                "The same offer can be carried to another area by you, or by a partner who already serves people there.",
                "No partner or second area confirmed yet.",
                None,
            ),
            (
                "Related Offer",
                "Customers who trust this {domain} venture for one thing are often open to a closely related one.",
                "Depends on demand signals beyond what's confirmed present today.",
                None,
            ),
            (
                "Licensing or Training",
                "If the method becomes reliable and written down, others can be licensed or trained to use it.",
                "No licensing interest confirmed yet: a distant possibility.",
                None,
            ),
        ],
    ),
    "digital": (
        "Revisit once the core product has multiple proven deployments — not a near-term build priority.",
        [
            (
                "Platform",
                "As more {domain} sites adopt this, a platform serving many sites/organizations at once becomes viable, rather than one deployment per customer.",
                "No multi-sector deployment signal yet — this is a forward-looking possibility, not a confirmed trend.",
                "sectors",
            ),
            (
                "Marketplace",
                "If two distinct sides of this market emerge (e.g. buyers and independent service providers), a marketplace connecting them could follow the core workflow already proven.",
                "No two-sided market signal confirmed yet — a five-year-horizon possibility.",
                None,
            ),
            (
                "Developer API",
                "Once {capability} is proven, exposing it as an API lets other software integrate it directly rather than requiring a full standalone product.",
                "Builds on {capability}, already part of this venture's capability set.",
                None,
            ),
            (
                "Enterprise Suite",
                "Bundling {capability} into one suite becomes viable once each capability is proven individually across more than one deployment.",
                "Depends on capabilities beyond what's confirmed present today.",
                None,
            ),
            (
                "Analytics Platform",
                "The operational data this product already collects (via {capability}) is a natural foundation for a standalone analytics/reporting product.",
                "Grounded in {capability}, already part of this venture's capability set.",
                "capability",
            ),
            (
                "Compliance Platform",
                "If {domain} adoption pushes into more regulated segments, packaging the underlying data trail as a compliance/reporting product could follow.",
                "No regulatory requirement confirmed yet — a distant, speculative possibility.",
                None,
            ),
        ],
    ),
}
_SECTOR_EVIDENCE = "Already relevant across {count} contexts ({sectors})."
_SECTOR_EVIDENCE_BY_KIND = {
    "digital": "Already relevant to {count} distinct deployment sectors ({sectors})."
}

_PHYSICAL_KINDS = {
    "restaurant_food_beverage": "food_beverage",
    "healthcare_service": "healthcare",
    "logistics_delivery": "logistics",
    "manufacturing_hardware": "manufacturing",
}


def _growth_kind(business_archetype: dict | None) -> str:
    if not business_archetype:
        return "digital"
    if not is_confident_archetype(business_archetype):
        return "general"
    name = business_archetype.get("archetype", "")
    track = track_of(business_archetype)
    if track in ("physical_local", "general") and name in _PHYSICAL_KINDS:
        return _PHYSICAL_KINDS[name]
    if track == "physical_local":
        return "physical"
    return track if track in ("ecommerce", "service", "general") else "digital"


def _future_expansion_items(
    primary_domain: str | None,
    deployment_sectors: list[str],
    capability_labels: list[str],
    business_archetype: dict | None,
) -> list[dict]:
    kind = _growth_kind(business_archetype)
    next_step, paths = _GROWTH_PATHS[kind]
    fallback = "its core workflow" if kind == "digital" else "what's already working"
    values = {
        "domain": primary_domain or "this space",
        "capability": ", ".join(capability_labels[:3]) or fallback,
        "count": len(deployment_sectors),
        "sectors": ", ".join(deployment_sectors),
    }
    sector_evidence = _SECTOR_EVIDENCE_BY_KIND.get(kind, _SECTOR_EVIDENCE)
    items = []
    for opportunity, reason, evidence, signal in paths:
        supported = (signal == "sectors" and len(deployment_sectors) >= 2) or (
            signal == "capability" and bool(capability_labels)
        )
        if signal == "sectors" and supported:
            evidence = sector_evidence
        items.append(
            {
                "opportunity": opportunity,
                "reason": reason.format(**values),
                "evidence": evidence.format(**values),
                "confidence_tier": _HYPOTHESIS if supported else _SPECULATIVE,
                "recommended_next_step": next_step,
                "source": "deterministic",
            }
        )
    return items


_RISK_CATEGORIES = (
    "market",
    "timing",
    "regulatory",
    "technology",
    "competition",
    "adoption",
)


def _strategic_risks(
    startup_description: str,
    primary_domain: str | None,
    deployment_sectors: list[str],
    competitor_analysis: dict | None,
    feature_gap: dict,
    founder_guidance_items: list[dict],
) -> list[dict]:
    risks: list[dict] = []

    # Market risk — always applicable, generically framed, never claims confirmed evidence.
    risks.append(
        {
            "risk": "This market could turn out smaller than it looks",
            "category": "market",
            "why": f"If {primary_domain or 'this'} adoption stays niche, the real addressable market may be smaller than the current positioning assumes.",
            "likelihood": "medium",
            "impact": "medium",
            "mitigation": "Validate demand in a second and third sub-segment before assuming market-wide demand.",
            "confidence_tier": _HYPOTHESIS,
            "source": "deterministic",
        }
    )

    # Timing risk — generic budget-cycle framing.
    risks.append(
        {
            "risk": "You could hit the buyer at the wrong point in their budget cycle",
            "category": "timing",
            "why": "If your buyer's budget for this category runs annually, a mistimed pitch can stall adoption by a full year.",
            "likelihood": "medium",
            "impact": "medium",
            "mitigation": "Learn your target buyer's budgeting calendar during discovery and time outreach around it.",
            "confidence_tier": _HYPOTHESIS,
            "source": "deterministic",
        }
    )

    # Regulatory / responsible-use risk — Critical Fix #1 (context-aware mentor judgment): a single
    # deterministic classifier covers healthcare, insurance, finance, legal, minors/consent,
    # surveillance/privacy, safety-critical, and dual-use ventures (see
    # app.analysis.regulatory_context), not just the 3 health taxonomy domains this used to hardcode.
    # `mentor_synthesis._build_mentor_verdict` runs the identical classifier so the Risk scene's
    # headline (`biggest_risk`) and this supporting detail never contradict each other.
    reg_context = classify_regulatory_context(
        startup_description, primary_domain, deployment_sectors
    )
    if reg_context:
        risks.append(
            {
                "risk": reg_context["headline"],
                "category": "regulatory",
                "why": reg_context["note"],
                "likelihood": reg_context["likelihood"],
                "impact": reg_context["impact"],
                "mitigation": reg_context["mitigation"],
                "confidence_tier": _CONFIRMED,
                "source": "deterministic",
            }
        )
    else:
        risks.append(
            {
                "risk": "Regulation isn't a real concern for you right now",
                "category": "regulatory",
                "why": "Nothing in this space currently requires a regulatory pathway, though that could change if you expand into a regulated sector later.",
                "likelihood": "low",
                "impact": "low",
                "mitigation": "Revisit this if you ever move into a regulated sector — healthcare, finance, or government, for example.",
                "confidence_tier": _HYPOTHESIS,
                "source": "deterministic",
            }
        )

    # Technology risk — from feature_gap's premature capabilities (unbuilt prerequisites).
    premature = feature_gap.get("premature_capabilities", [])
    if premature:
        labels = ", ".join(c["label"] for c in premature[:3])
        risks.append(
            {
                "risk": "Some of your bigger plans depend on things you haven't built yet",
                "category": "technology",
                "why": f"{labels} all depend on groundwork that isn't built yet — planning around them too early is where technical risk creeps in.",
                "likelihood": "medium",
                "impact": "medium",
                "mitigation": "Sequence your roadmap so each of these has its prerequisite proven before you build it.",
                "confidence_tier": _CONFIRMED,
                "source": "deterministic",
            }
        )

    # Competition risk — from competitor_analysis.
    verified = (competitor_analysis or {}).get("verified_competitors") or []
    if verified:
        names = ", ".join(c["name"] for c in verified[:3])
        risks.append(
            {
                "risk": "Real alternatives already exist",
                "category": "competition",
                "why": f"You've already named real alternatives ({names}) — your reason customers should pick you over them (differentiation) needs to be concrete, not assumed.",
                "likelihood": "high",
                "impact": "medium",
                "mitigation": "Nail down one specific, hard-to-copy reason customers would choose you over each one (differentiation) before you scale spend.",
                "confidence_tier": _CONFIRMED,
                "source": "deterministic",
            }
        )
    else:
        risks.append(
            {
                "risk": '"Doing nothing" is still your real competition',
                "category": "competition",
                "why": "You haven't named a competitor yet, but manual workarounds and simply doing nothing are still real alternatives a buyer will weigh against you.",
                "likelihood": "medium",
                "impact": "medium",
                "mitigation": "Validate that people will actually switch away from what they do today — not just that they find your product interesting.",
                "confidence_tier": _HYPOTHESIS,
                "source": "deterministic",
            }
        )

    # Adoption risk — from founder_guidance validation/discovery items on traction/customer pain.
    adoption_gap = next(
        (
            item
            for item in founder_guidance_items
            if item["dimension"] in ("traction", "customer_pain_evidence")
            and item["category"]
            in ("validation_opportunity", "discovery_question", "confirmed_risk")
        ),
        None,
    )
    if adoption_gap:
        risks.append(
            {
                "risk": "Adoption itself isn't confirmed yet",
                "category": "adoption",
                "why": f"{adoption_gap['title']} Until a real pilot validates demand, this stays an open risk rather than a settled one.",
                "likelihood": "medium",
                "impact": "high",
                "mitigation": adoption_gap["next_step"],
                "confidence_tier": _HYPOTHESIS,
                "source": "deterministic",
            }
        )

    return risks


def _build_primary_opportunity(
    venture_positioning: dict,
    market_intelligence: dict | None,
    customer_personas: dict | None,
    business_model: dict | None,
    competitor_analysis: dict | None,
    feature_gap: dict,
    founder_guidance_items: list[dict],
    funding_assessment: dict,
) -> dict:
    primary_domain = (
        venture_positioning.get("primary_domain") or "the current positioning"
    )

    demand = (
        (market_intelligence or {}).get("market_summary")
        or "You haven't given me market evidence yet, so I can't say how much real demand exists."
    )
    personas = (customer_personas or {}).get("personas") or []
    buyer = (
        personas[0]["role_or_context"]
        if personas
        else "You haven't named a specific buyer yet."
    )

    traction_item = next(
        (i for i in founder_guidance_items if i["dimension"] == "traction"), None
    )
    urgency = (
        "You've already shown real evidence that people are using and paying for this (traction), which is the strongest sign of urgency there is."
        if traction_item and traction_item["category"] == "strength"
        else "There's no evidence yet that people are using or paying for this (traction), so it's unclear how urgently buyers want this."
    )

    revenue_streams = (business_model or {}).get("revenue_streams")
    willingness_to_pay = (
        revenue_streams
        if revenue_streams and "unknown" not in revenue_streams.lower()
        else "You haven't shown evidence yet that anyone will actually pay for this."
    )

    verified_competitors = (competitor_analysis or {}).get("verified_competitors") or []
    competition = (
        f"You've already named real alternatives: {', '.join(c['name'] for c in verified_competitors[:3])}."
        if verified_competitors
        else "No verified competitor yet — right now you're really only up against people doing this the old way."
    )

    premature_count = len(feature_gap.get("premature_capabilities", []))
    present_count = len(feature_gap.get("present_capabilities", []))
    if present_count and not premature_count:
        implementation_difficulty = "low"
    elif premature_count <= 1:
        implementation_difficulty = "medium"
    else:
        implementation_difficulty = "high"

    confirmed_signals = sum(
        [
            bool(market_intelligence),
            bool(personas),
            bool(traction_item and traction_item["category"] == "strength"),
        ]
    )
    confidence_tier = _CONFIRMED if confirmed_signals >= 2 else _HYPOTHESIS

    level = funding_assessment.get("level", "early_stage")
    suitable_stage = {
        "ready": "growth",
        "developing": "pilot",
        "early_stage": "prototype",
    }.get(level, "idea")

    top_actionable = next(
        (
            i
            for i in founder_guidance_items
            if i["category"]
            in ("confirmed_risk", "validation_opportunity", "discovery_question")
        ),
        None,
    )
    recommended_next_step = (
        top_actionable["next_step"]
        if top_actionable
        else "Continue validating demand with a concrete pilot commitment."
    )

    return {
        "opportunity": primary_domain,
        "reason": (
            f"{primary_domain} is where I'd focus right now — it's the one place your own evidence, "
            "your named buyer, and what you've actually built all point the same direction."
        ),
        "evidence": (
            f"On demand: {demand} On your buyer: {buyer} On urgency: {urgency} On willingness to pay: "
            f"{willingness_to_pay} On competition: {competition}"
        ),
        "confidence_tier": confidence_tier,
        "recommended_next_step": recommended_next_step,
        "potential_revenue": "Not yet quantified — see the revenue scenarios below for a real range."
        if not revenue_streams
        else revenue_streams,
        "difficulty": implementation_difficulty,
        "time_to_market": {
            "low": "1-3 months",
            "medium": "3-6 months",
            "high": "6-12+ months",
        }[implementation_difficulty],
        "validation_effort": "One concrete pilot commitment"
        if suitable_stage in ("idea", "prototype")
        else "Ongoing measurement across existing pilots",
        "suitable_stage": suitable_stage,
        "source": "deterministic",
        "demand": demand,
        "buyer": buyer,
        "urgency": urgency,
        "willingness_to_pay": willingness_to_pay,
        "competition": competition,
        "implementation_difficulty": implementation_difficulty,
    }


def _adjacent_opportunity_items(primary_domain: str | None) -> list[dict]:
    candidates = _ADJACENT_REASONING.get(primary_domain or "", _GENERIC_ADJACENT)
    items = []
    for market, reason in candidates:
        items.append(
            {
                "opportunity": market,
                "reason": reason,
                "evidence": f"This follows directly from what you're already positioned as ({primary_domain}) — the workflow transfers, even though no one in {market} has confirmed it yet.",
                "confidence_tier": _HYPOTHESIS,
                "recommended_next_step": f"Interview one potential buyer in {market} to confirm the shared problem actually holds.",
                "potential_revenue": "Not yet quantified — worth its own validation before you estimate revenue here.",
                "difficulty": "medium",
                "time_to_market": "3-6 months",
                "validation_effort": "1-2 discovery interviews in the adjacent segment",
                "suitable_stage": "pilot",
                "source": "deterministic",
            }
        )
    return items


def build_deterministic_strategic_opportunity(
    venture_positioning: dict,
    market_intelligence: dict | None,
    customer_personas: dict | None,
    business_model: dict | None,
    competitor_analysis: dict | None,
    feature_gap: dict,
    founder_guidance_items: list[dict],
    funding_assessment: dict,
    startup_description: str = "",
) -> dict:
    """Build the complete, always-available Strategic Opportunity Discovery baseline. Fully
    deterministic, no network call. Never changes venture_positioning, funding_assessment,
    mentor_verdict, classifier output, historical pattern signal, customer_personas, judge output,
    or idea_expansion — those remain authoritative and untouched (see
    app.analysis.strategic_opportunity_reviewer for the optional additive Generated layer on top).
    """
    primary_domain = venture_positioning.get("primary_domain")
    deployment_sectors = venture_positioning.get("deployment_sectors") or []
    present_capability_labels = [
        c["label"] for c in feature_gap.get("present_capabilities", [])
    ]

    return {
        "strategic_opportunity_version": STRATEGIC_OPPORTUNITY_VERSION,
        "source": "deterministic",
        "primary_opportunity": _build_primary_opportunity(
            venture_positioning,
            market_intelligence,
            customer_personas,
            business_model,
            competitor_analysis,
            feature_gap,
            founder_guidance_items,
            funding_assessment,
        ),
        "adjacent_opportunities": _adjacent_opportunity_items(primary_domain),
        "future_expansion": _future_expansion_items(
            primary_domain,
            deployment_sectors,
            present_capability_labels,
            venture_positioning.get("business_archetype"),
        ),
        "strategic_risks": _strategic_risks(
            startup_description,
            primary_domain,
            deployment_sectors,
            competitor_analysis,
            feature_gap,
            founder_guidance_items,
        ),
    }
