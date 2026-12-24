"""Business archetype."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.ml.positioning_taxonomy import normalize_phrase_text

BUSINESS_ARCHETYPE_VERSION = "v1"


@dataclass(frozen=True)
class ArchetypeSpec:
    name: str
    label: str
    keywords: frozenset[str]
    physical_operations: bool
    location_dependent: bool
    recurring_revenue_assumption_appropriate: bool


# Every keyword here is chosen to be unambiguous evidence of this specific kind of business, not
# a generic word that could plausibly describe several archetypes — that's what keeps a single
# match trustworthy. Order doesn't matter; `ARCHETYPES` is scored exhaustively every call.
ARCHETYPES: dict[str, ArchetypeSpec] = {
    "restaurant_food_beverage": ArchetypeSpec(
        name="restaurant_food_beverage",
        label="Restaurant / Food & Beverage",
        keywords=frozenset(
            {
                "restaurant",
                "cafe",
                "café",
                "diner",
                "menu",
                "cuisine",
                "dine in",
                "dine-in",
                "takeaway",
                "take away",
                "food truck",
                "bakery",
                "bar",
                "pub",
                "eatery",
                "kitchen",
                "catering",
                "canteen",
                "coffee shop",
                "bistro",
                "food stall",
                "street food",
                "food cost",
                "chef",
                "juice shop",
                "juice bar",
                "juice stall",
                "juice center",
                "smoothie bar",
                "smoothie shop",
                "tea stall",
                "chai stall",
                "ice cream shop",
                "ice cream parlor",
                "dessert shop",
                "sandwich shop",
                "food kiosk",
                "snack shop",
                "snack bar",
                "beverage stand",
                "beverage shop",
                "juice corner",
                # Bare "juice" and "smoothie" are clear evidence, as "bakery" is: "I
                # want to sell fresh juices" uses none of the compound phrases above.
                "juice",
                "juices",
                "fresh juice",
                "smoothie",
                "smoothies",
            }
        ),
        physical_operations=True,
        location_dependent=True,
        recurring_revenue_assumption_appropriate=False,
    ),
    "retail_ecommerce": ArchetypeSpec(
        name="retail_ecommerce",
        label="Retail / E-commerce",
        keywords=frozenset(
            {
                "online store",
                "ecommerce",
                "e-commerce",
                "storefront",
                "boutique",
                "retail store",
                "dropship",
                "online shop",
                "product catalog",
                "checkout",
                "direct to consumer",
                "direct to consumers",
                "d2c",
                "sell products online",
                "online brand",
                "ecommerce brand",
                "online boutique",
                "handmade",
                "handcrafted",
                "products online",
                "clothing store",
                "clothing brand",
                "apparel",
                "fashion store",
                "sell clothes",
                "sell clothing",
                "sell clothing online",
                "clothing business",
                "affordable fashion",
                "fashion brand",
                "online fashion",
                "clothing line",
            }
        ),
        physical_operations=True,
        location_dependent=False,
        recurring_revenue_assumption_appropriate=False,
    ),
    "physical_local_business": ArchetypeSpec(
        name="physical_local_business",
        label="Physical / Local Business",
        keywords=frozenset(
            {
                "salon",
                "spa",
                "gym",
                "fitness studio",
                "barbershop",
                "laundromat",
                "car wash",
                "hostel",
                "guesthouse",
                "bnb",
                "daycare",
                "tuition center",
                "coaching center",
                "repair shop",
                "garage",
                "pharmacy",
                "grocery store",
                "convenience store",
                "hair salon",
                "nail salon",
                # A mobile/at-home repair or handyman business ("comes
                # to the customer's home") never says "repair shop" — it has no shop at all. These
                # phrasings are equally unambiguous evidence of the same archetype.
                "repair service",
                "appliance repair",
                "phone repair",
                "handyman",
                "handyman service",
            }
        ),
        physical_operations=True,
        location_dependent=True,
        recurring_revenue_assumption_appropriate=False,
    ),
    "professional_service": ArchetypeSpec(
        name="professional_service",
        label="Professional Service",
        keywords=frozenset(
            {
                "consulting firm",
                "consultancy",
                "law firm",
                "accounting firm",
                "freelance",
                "design agency",
                "marketing agency",
                "tutoring service",
                "photography business",
                "bookkeeping service",
            }
        ),
        physical_operations=False,
        location_dependent=False,
        recurring_revenue_assumption_appropriate=False,
    ),
    "manufacturing_hardware": ArchetypeSpec(
        name="manufacturing_hardware",
        label="Manufacturing / Hardware",
        keywords=frozenset(
            {
                "manufacture",
                "manufacturing",
                "factory",
                "assembly line",
                "hardware device",
                "physical product",
                "injection molding",
                "3d printing",
                "circuit board",
                "pcb",
                "production line",
                "robot",
                "robotics",
                "robotic",
                "drone",
                "autonomous robot",
                "wearable device",
                "iot device",
                "sensor device",
            }
        ),
        physical_operations=True,
        location_dependent=False,
        recurring_revenue_assumption_appropriate=False,
    ),
    "logistics_delivery": ArchetypeSpec(
        name="logistics_delivery",
        label="Logistics / Delivery",
        keywords=frozenset(
            {
                "delivery service",
                "last mile",
                "last-mile",
                "courier",
                "fleet",
                "dispatch",
                "warehouse",
                "freight",
                "shipping service",
                "logistics company",
            }
        ),
        physical_operations=True,
        location_dependent=True,
        recurring_revenue_assumption_appropriate=False,
    ),
    "marketplace": ArchetypeSpec(
        name="marketplace",
        label="Marketplace",
        keywords=frozenset(
            {
                "marketplace",
                "two sided",
                "two-sided",
                "buyers and sellers",
                "connect buyers",
                "peer to peer",
                "peer-to-peer",
                "matchmaking platform",
            }
        ),
        physical_operations=False,
        location_dependent=False,
        recurring_revenue_assumption_appropriate=False,
    ),
    "software_saas": ArchetypeSpec(
        name="software_saas",
        label="Software / SaaS",
        keywords=frozenset(
            {
                "saas",
                "software as a service",
                "web app",
                "mobile app",
                "dashboard",
                "subscription software",
                "cloud platform",
                "software platform",
                "web application",
                "api platform",
                "software tool",
                "b2b software",
                "management software",
                "software solution",
                "digital tool",
                "management tool",
                "software product",
                "inventory management",
                "billing software",
                "erp software",
                "saas platform",
                # How people describe an app without SaaS vocabulary. Phrases only: a
                # restaurant can mention an "app" in passing.
                "app for",
                "app that",
                "tracking app",
                "mobile application",
            }
        ),
        physical_operations=False,
        location_dependent=False,
        recurring_revenue_assumption_appropriate=True,
    ),
    "healthcare_service": ArchetypeSpec(
        name="healthcare_service",
        label="Healthcare Service",
        keywords=frozenset(
            {
                "clinic",
                "hospital",
                "patient care",
                "telehealth",
                "therapy practice",
                "medical practice",
                "healthcare provider",
                "diagnostic center",
                "appointment booking",
            }
        ),
        physical_operations=True,
        location_dependent=True,
        recurring_revenue_assumption_appropriate=False,
    ),
    "education": ArchetypeSpec(
        name="education",
        label="Education",
        keywords=frozenset(
            {
                "school",
                "academy",
                "curriculum",
                "classroom",
                "learning platform",
                "edtech",
                "online course",
                "tutoring platform",
                "e-learning",
                "study assistant",
                "learning assistant",
                "exam preparation",
                "practice questions",
                "study platform",
                "ai tutor",
                "virtual tutor",
                "test prep",
            }
        ),
        physical_operations=False,
        location_dependent=False,
        recurring_revenue_assumption_appropriate=True,
    ),
    "creator_media": ArchetypeSpec(
        name="creator_media",
        label="Creator / Media",
        keywords=frozenset(
            {
                "content creator",
                "youtube channel",
                "podcast",
                "media brand",
                "newsletter",
                "influencer",
                "publishing house",
            }
        ),
        physical_operations=False,
        location_dependent=False,
        recurring_revenue_assumption_appropriate=True,
    ),
}

GENERIC_FALLBACK = "other"

_QUESTION_TRACK_BY_ARCHETYPE: dict[str, str] = {
    "restaurant_food_beverage": "physical_local",
    "physical_local_business": "physical_local",
    "healthcare_service": "physical_local",
    "logistics_delivery": "physical_local",
    "manufacturing_hardware": "physical_local",
    "retail_ecommerce": "ecommerce",
    "professional_service": "service",
    "marketplace": "digital",
    "software_saas": "digital",
    "education": "digital",
    "creator_media": "digital",
}
QUESTION_TRACK_GENERAL = "general"


def question_track_for(archetype: str) -> str:
    """One of "physical_local"/"ecommerce"/"service"/"digital"/"general" — "general" (never
    guessed toward digital) when the archetype is `"other"` or unrecognized."""
    return _QUESTION_TRACK_BY_ARCHETYPE.get(archetype, QUESTION_TRACK_GENERAL)


def track_of(business_archetype: dict | None) -> str | None:
    """The archetype's own track. Results saved without one get their sector's usual track."""
    if not business_archetype:
        return None
    return business_archetype.get("question_track") or question_track_for(
        business_archetype.get("archetype", "")
    )


def _matches(text_norm: str, keywords: frozenset[str]) -> list[str]:
    found = []
    for term in keywords:
        pattern = r"\b" + re.escape(term.replace("-", " ")) + r"\b"
        if re.search(pattern, text_norm):
            found.append(term)
    return sorted(found)


def detect_business_archetype(
    description: str, customer_context: str | None = None
) -> dict:
    """Deterministic, description-scoped archetype detection."""
    text_norm = normalize_phrase_text(description or "")
    customer_norm = normalize_phrase_text(customer_context or "")
    if customer_norm and customer_norm in text_norm:
        text_norm = text_norm.replace(customer_norm, " ")
    scored = [
        (spec, _matches(text_norm, spec.keywords)) for spec in ARCHETYPES.values()
    ]
    scored = [(spec, matched) for spec, matched in scored if matched]

    if not scored:
        return {
            "archetype": GENERIC_FALLBACK,
            "label": "Other / Unclassified",
            "confidence": 0.0,
            "key_evidence": [],
            "alternative_interpretations": [],
            "physical_operations": False,
            "location_dependent": False,
            # Nothing says customers would pay every month, so no such price is assumed.
            "recurring_revenue_assumption_appropriate": False,
            "is_uncertain": True,
            "question_track": QUESTION_TRACK_GENERAL,
            "business_archetype_version": BUSINESS_ARCHETYPE_VERSION,
        }

    # More distinct matches -> more confident. A single high-specificity keyword is already
    # sufficient to identify the archetype (every keyword here was deliberately chosen to be
    # unambiguous), unlike the broad industry classifier's bag-of-words vote.
    scored.sort(key=lambda pair: len(pair[1]), reverse=True)
    winner_spec, winner_matches = scored[0]
    alternatives = [spec.name for spec, _ in scored[1:3]]
    confidence = min(1.0, 0.6 + 0.15 * (len(winner_matches) - 1))
    # Uncertain only when a *different* archetype matched at least as strongly — not merely
    # because other archetypes matched at all (a restaurant description can legitimately also
    # brush against "retail" vocabulary without that making the restaurant read ambiguous).
    is_uncertain = len(scored) > 1 and len(scored[1][1]) >= len(winner_matches)

    return {
        "archetype": winner_spec.name,
        "label": winner_spec.label,
        "confidence": round(confidence, 2),
        "key_evidence": winner_matches,
        "alternative_interpretations": alternatives,
        "physical_operations": winner_spec.physical_operations,
        "location_dependent": winner_spec.location_dependent,
        "recurring_revenue_assumption_appropriate": winner_spec.recurring_revenue_assumption_appropriate,
        "is_uncertain": is_uncertain,
        "question_track": question_track_for(winner_spec.name),
        "business_archetype_version": BUSINESS_ARCHETYPE_VERSION,
    }


FOUNDER_TYPE_TO_ARCHETYPE: dict[str, str] = {
    "restaurant_food": "restaurant_food_beverage",
    "shop_retail": "retail_ecommerce",
    "software_saas": "software_saas",
    "service_business": "professional_service",
    "ecommerce_online": "retail_ecommerce",
    "product_manufacturing": "manufacturing_hardware",
    "agriculture_sustainability": "physical_local_business",
    "healthcare_wellness": "healthcare_service",
    "logistics_delivery": "logistics_delivery",
    # The discovery flow's coarser answers (BUSINESS_FORM_OPTIONS in
    # NewAnalysisContext.tsx). A founder's own answer always wins. "hybrid" and "unsure"
    # are left out so the classifier still decides those.
    "physical_local": "physical_local_business",
    "digital_product": "software_saas",
    "physical_product": "manufacturing_hardware",
    "ecommerce": "retail_ecommerce",
    "service": "professional_service",
    "marketplace": "marketplace",
}


def apply_founder_declared_type(
    archetype_result: dict, founder_declared_business_type: str | None
) -> dict:
    """Apply founder declared type."""
    mapped_name = FOUNDER_TYPE_TO_ARCHETYPE.get(founder_declared_business_type or "")
    if mapped_name is None:
        return archetype_result
    spec = ARCHETYPES[mapped_name]
    return {
        "archetype": spec.name,
        "label": spec.label,
        "confidence": 1.0,
        "key_evidence": ["founder-declared business type"],
        "alternative_interpretations": [],
        "physical_operations": spec.physical_operations,
        "location_dependent": spec.location_dependent,
        "recurring_revenue_assumption_appropriate": spec.recurring_revenue_assumption_appropriate,
        "is_uncertain": False,
        "question_track": question_track_for(spec.name),
        "business_archetype_version": BUSINESS_ARCHETYPE_VERSION,
        "founder_declared": True,
        "keyword_detected_archetype": archetype_result,
    }
