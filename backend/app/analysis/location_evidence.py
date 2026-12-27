"""What the map shows around candidate areas, and a transparent way to compare them.

Everything here is arithmetic on mapped places: distances, counts and densities. It does not
know about footfall, rent, prices, customers or sales, and it says so. A count is the number
of places listed in open map data; zero can mean "none exist" or "nobody has
mapped them", and the profile warns about that rather than reading it as an opportunity.

The comparison ranks areas against each other on factors the person can weight. Its numbers
are relative to the areas being compared; they are not a probability of success and should not
be read as one.
"""

import math
from collections.abc import Sequence
from typing import Literal, Protocol

from pydantic import BaseModel, Field, field_validator

from app.geo import categories

ROLE_TITLES = {
    "competitors": "mapped competitors",
    "substitutes": "mapped indirect competitors",
    "complements": "mapped complementary businesses",
    "demand": "mapped customer sources",
    "access": "mapped transport and access points",
    "suppliers": "mapped suppliers",
}

# Positive weights favour more of a thing, negative ones fewer. The person can change these.
DEFAULT_WEIGHTS = {
    "demand": 1.0,
    "complements": 0.5,
    "access": 0.5,
    "suppliers": 0.5,
    "competitors": -1.0,
    "substitutes": -0.25,
}

MEASUREMENT_NOTE = (
    "These are counts of places listed in open map data. They do not measure footfall, "
    "demand, rent, prices or sales, and an area with nothing mapped is not thereby an "
    "opportunity."
)


# need -> (OpenStreetMap tag, what it records)
ACCESSIBILITY_TAGS = {
    "wheelchair": ("wheelchair", "wheelchair access"),
    "accessible_toilet": ("toilets:wheelchair", "a wheelchair-accessible toilet"),
    "tactile_paving": ("tactile_paving", "tactile paving"),
}
AccessibilityNeed = Literal["wheelchair", "accessible_toilet", "tactile_paving"]
TRANSPORT = ["bus_stop", "rail_station"]


class MappedPlace(Protocol):
    id: str
    lat: float
    lon: float
    name: str
    categories: list[str]
    tags: dict[str, str]


class Signals(BaseModel):
    """Which map categories play which part for this venture."""

    competitors: list[str] = Field(default_factory=list)
    substitutes: list[str] = Field(default_factory=list)
    complements: list[str] = Field(default_factory=list)
    demand: list[str] = Field(default_factory=list)
    access: list[str] = Field(default_factory=list)
    suppliers: list[str] = Field(default_factory=list)

    @field_validator("*")
    @classmethod
    def _known_categories(cls, ids: list[str]) -> list[str]:
        unknown = [c for c in ids if c not in categories.CATEGORIES]
        if unknown:
            raise ValueError(f"unknown place categories: {', '.join(unknown)}")
        return list(dict.fromkeys(ids))

    def all_categories(self) -> list[str]:
        return sorted({c for role in categories.ROLES for c in getattr(self, role)})

    def roles_of(self, place_categories: Sequence[str]) -> list[str]:
        return [
            role
            for role in categories.ROLES
            if set(place_categories) & set(getattr(self, role))
        ]


class Area(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    """Great-circle distance in metres (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * 6371008.8 * math.asin(math.sqrt(a)))


def _address(tags: dict[str, str]) -> str:
    parts = [tags.get(k, "") for k in ("addr:street", "addr:suburb", "addr:city")]
    return ", ".join(dict.fromkeys(p for p in parts if p))


TO_CHECK = "check it still exists"


def listing_source(place: MappedPlace) -> dict:
    """Where a listing comes from and how far to trust it."""
    tags = place.tags
    if not place.id.startswith("overture/"):
        also = tags.get("also_listed")
        return {
            "source": "OpenStreetMap"
            + (f" and Overture Maps ({also})" if also else ""),
            "confidence": "listed in two sources" if also else "mapped by volunteers",
            "url": f"https://www.openstreetmap.org/{place.id}",
        }
    sure = float(tags.get("confidence", 0))
    return {
        "source": f"Overture Maps ({tags.get('listed_by', 'open data')})",
        "confidence": "high confidence" if sure >= 0.8 else TO_CHECK,
        # Overture has no page for a single place, so this shows the spot on a map.
        "url": f"https://www.openstreetmap.org/?mlat={place.lat}&mlon={place.lon}"
        f"#map=18/{place.lat}/{place.lon}",
    }


def competitor_list(
    places: Sequence[MappedPlace],
    centre: tuple[float, float],
    signals: Signals,
    notes: dict[str, str] | None = None,
    limit: int = 50,
) -> list[dict]:
    """Mapped competitors nearest first. A price appears only if the person entered one."""
    notes = notes or {}
    rows = []
    for place in places:
        matched = set(place.categories) & set(signals.competitors)
        if not matched:
            continue
        kinds = [categories.label(c) for c in place.categories if c in matched]
        listing = listing_source(place)
        rows.append(
            {
                "id": place.id,
                "name": place.name or f"(unnamed {kinds[0].lower()})",
                "named": bool(place.name),
                "categories": kinds,
                "distance_m": distance_m(centre[0], centre[1], place.lat, place.lon),
                "lat": place.lat,
                "lon": place.lon,
                "address": _address(place.tags),
                "website": place.tags.get("website")
                or place.tags.get("contact:website", ""),
                "opening_hours": place.tags.get("opening_hours", ""),
                "osm_url": listing["url"],
                "source": listing["source"],
                "confidence": listing["confidence"],
                "matched_by_name": place.tags.get("match") == "name",
                "price_note": (
                    {"text": notes[place.id], "source": "entered by you"}
                    if place.id in notes
                    else None
                ),
            }
        )
    rows.sort(key=lambda r: (r["distance_m"], r["id"]))
    return rows[:limit]


def profile(
    area: Area,
    places: Sequence[MappedPlace],
    radius_m: int,
    signals: Signals,
    freshness: dict,
) -> dict:
    """What is mapped within `radius_m` of the area's centre, by role.

    `freshness` carries the retrieval time, the data's own timestamp and whether the result
    was truncated or came from a stale saved copy."""
    within = [
        (p, distance_m(area.lat, area.lon, p.lat, p.lon))
        for p in places
        if distance_m(area.lat, area.lon, p.lat, p.lon) <= radius_m
    ]
    km2 = math.pi * (radius_m / 1000) ** 2
    roles: dict[str, dict] = {}
    for role in categories.ROLES:
        wanted = set(getattr(signals, role))
        if not wanted:
            continue
        hits = [(p, d) for p, d in within if wanted & set(p.categories)]
        by_category = {
            categories.label(c): sum(1 for p, _ in hits if c in p.categories)
            for c in sorted(wanted)
        }
        nearest = min(hits, key=lambda h: (h[1], h[0].id), default=None)
        unsure = sum(listing_source(p)["confidence"] == TO_CHECK for p, _ in hits)
        roles[role] = {
            "count": len(hits),
            "to_check": unsure,
            "per_km2": round(len(hits) / km2, 1),
            "by_category": by_category,
            "nearest": (
                {"name": nearest[0].name or "(unnamed)", "distance_m": nearest[1]}
                if nearest
                else None
            ),
        }
    named = sum(1 for p, _ in within if p.name)
    result = {
        "area": area.model_dump(),
        "radius_m": radius_m,
        "roles": roles,
        "coverage": {
            "places_found": len(within),
            "named_share": round(named / len(within), 2) if within else None,
            "with_opening_hours_share": (
                round(
                    sum(1 for p, _ in within if p.tags.get("opening_hours"))
                    / len(within),
                    2,
                )
                if within
                else None
            ),
        },
        "freshness": freshness,
    }
    result["warnings"] = warnings(result, signals)
    return result


def travel_check(area: Area, start: Area | None, max_km: float | None) -> dict | None:
    """Straight-line distance from a place the person named, against their own limit."""
    if start is None or max_km is None:
        return None
    km = round(distance_m(start.lat, start.lon, area.lat, area.lon) / 1000, 1)
    return {
        "preference": f"Within {max_km:g} km of {start.label}",
        "status": "met" if km <= max_km else "not_met",
        "evidence": f"{km:g} km in a straight line; the road distance is longer.",
    }


def transport_check(
    area: Area, places: Sequence[MappedPlace], limit_m: int | None, radius_m: int
) -> dict | None:
    if limit_m is None:
        return None
    stops = [
        (distance_m(area.lat, area.lon, p.lat, p.lon), p.name or "an unnamed stop")
        for p in places
        if set(p.categories) & set(TRANSPORT)
    ]
    preference = f"Bus stop or station within {limit_m} m"
    if not stops:
        return {
            "preference": preference,
            "status": "unknown",
            "evidence": f"None is mapped within the {radius_m} m searched. It may be "
            "unmapped; check on the ground.",
        }
    metres, name = min(stops)
    return {
        "preference": preference,
        "status": "met" if metres <= limit_m else "not_met",
        "evidence": f"Nearest mapped: {name}, {metres} m in a straight line from the "
        "area's centre.",
    }


def accessibility_check(places: Sequence[MappedPlace], need: str) -> dict:
    """How many mapped places carry the tag. An area is never called accessible: untagged
    means unknown, and a tagged neighbour says nothing about the person's own premises."""
    tag, what = ACCESSIBILITY_TAGS[need]
    values = [p.tags[tag] for p in places if p.tags.get(tag)]
    yes = sum(v in ("yes", "designated") for v in values)
    limited, no = values.count("limited"), values.count("no")
    if not values:
        evidence = f"None of the {len(places)} places found records {what}."
    else:
        evidence = (
            f"Of {len(places)} places found, {yes} record {what}, {limited} limited, "
            f"{no} none, and {len(places) - len(values)} say nothing."
        )
    return {
        "preference": f"Places with {what}",
        "status": "unknown",
        "evidence": evidence + " Visit to check the premises, entrance and route.",
    }


def warnings(result: dict, signals: Signals) -> list[str]:
    found = []
    roles, cover, fresh = result["roles"], result["coverage"], result["freshness"]
    if "competitors" in roles and roles["competitors"]["count"] == 0:
        found.append(
            "No competitors are listed here. The map data misses many small businesses, so "
            "this is not evidence that there are none; check on the ground."
        )
    for role, info in roles.items():
        if role != "competitors" and info["count"] == 0:
            found.append(f"No {ROLE_TITLES[role]} found within the radius.")
    if cover["places_found"] < 5:
        found.append(
            "Very few places are mapped within this radius, so the map may be sparse here."
        )
    elif cover["named_share"] is not None and cover["named_share"] < 0.5:
        found.append("Fewer than half of the mapped places here have a name.")
    if fresh.get("truncated"):
        found.append(
            "The map query hit its size limit, so these counts are lower bounds."
        )
    if fresh.get("stale"):
        found.append(
            "This is a saved copy because the map service could not be reached; it may "
            "be out of date."
        )
    return found


def compare(profiles: list[dict], weights: dict[str, float] | None = None) -> dict:
    """Rank the profiled areas against each other, showing every factor's contribution.

    Each factor is the area's count divided by the largest count among the compared areas
    (0 to 1), times the weight. With one area there is nothing to compare, so no ranking."""
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    roles = [
        r
        for r in categories.ROLES
        if weights[r] != 0 and any(r in p["roles"] for p in profiles)
    ]
    peak = {
        r: max((p["roles"].get(r, {"count": 0})["count"] for p in profiles), default=0)
        for r in roles
    }
    ranked = []
    for p in profiles:
        factors, total = [], 0.0
        for r in roles:
            count = p["roles"].get(r, {"count": 0})["count"]
            share = count / peak[r] if peak[r] else 0.0
            exact = weights[r] * share
            contribution = round(exact, 3)
            total += exact
            factors.append(
                {
                    "role": r,
                    "title": ROLE_TITLES[r],
                    "count": count,
                    "weight": weights[r],
                    "share_of_highest": round(share, 3),
                    "contribution": contribution,
                }
            )
        ranked.append(
            {
                "label": p["area"]["label"],
                "score": round(total, 3),
                "factors": factors,
                "explanation": _explain(p["area"]["label"], factors),
            }
        )
    ranked.sort(key=lambda r: (-r["score"], r["label"]))
    for position, row in enumerate(ranked, 1):
        row["rank"] = position if len(profiles) > 1 else None
    return {
        "weights": weights,
        "areas": ranked,
        "method": (
            "Each factor is an area's count divided by the highest count among the areas "
            "compared, multiplied by its weight; the score is the sum. It is relative to "
            "these areas only and is not a forecast."
        ),
        "note": MEASUREMENT_NOTE,
    }


def _explain(label: str, factors: list[dict]) -> str:
    if not factors:
        return f"{label}: no factors to compare."
    helped = sorted(
        (f for f in factors if f["contribution"] > 0), key=lambda f: -f["contribution"]
    )
    cost = sorted(
        (f for f in factors if f["contribution"] < 0), key=lambda f: f["contribution"]
    )
    parts = []
    if helped:
        parts.append(
            "scores up for "
            + ", ".join(f"{f['count']} {f['title']}" for f in helped[:2])
        )
    if cost:
        parts.append(
            "scores down for "
            + ", ".join(f"{f['count']} {f['title']}" for f in cost[:2])
        )
    return (
        f"{label}: " + "; ".join(parts) + "."
        if parts
        else f"{label}: nothing mapped on these factors."
    )


def observations(profiles: list[dict]) -> list[str]:
    """Plain statements of what differs between areas, without drawing conclusions."""
    notes = []
    for p in profiles:
        comp = p["roles"].get("competitors")
        demand = p["roles"].get("demand")
        if comp and demand and comp["count"] and demand["count"]:
            notes.append(
                f"{p['area']['label']}: {demand['count']} mapped customer sources and "
                f"{comp['count']} mapped competitors within {p['radius_m']} m."
            )
    return notes
