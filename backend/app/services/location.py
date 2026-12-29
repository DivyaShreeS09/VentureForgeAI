"""Running a location search: look up each candidate area, fetch what is mapped around it,
and turn that into profiles, a comparison and competitor lists.

One area failing does not lose the others: its failure is reported next to the results that
did arrive. If nothing arrives the first error is raised."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.analysis import location_evidence as evidence
from app.analysis.location_evidence import Area
from app.geo import categories
from app.geo.client import (
    ATTRIBUTION,
    GeoError,
    PlaceQuery,
    geocode,
    places_around,
)
from app.schemas.venture_plans import AreaSpec, LocationSearch, Preferences
from app.services import documents
from app.services.auth_service import utcnow

# A saved search older than this is shown as out of date.
OUTDATED_AFTER = timedelta(days=14)
# How far to look for the nearest competitors when the chosen radius holds none.
_WIDER_M = 5000


def _resolve(db: Session, spec: AreaSpec) -> tuple[Area, dict, dict | None]:
    """The area's coordinates, how they were found, and the lookup's provenance."""
    if spec.lat is not None and spec.lon is not None:
        return (
            Area(label=spec.label, lat=spec.lat, lon=spec.lon),
            {"method": "coordinates entered"},
            None,
        )
    found = geocode(db, spec.query)
    if not found.candidates:
        raise GeoError(
            "not_found", f"No place matching '{spec.label}' was found on the map."
        )
    best = found.candidates[0]
    info = {
        "method": "place search",
        "matched": best.name,
        "osm_url": best.osm_url,
        "ambiguous": len(found.candidates) > 1,
        "alternatives": [c.name for c in found.candidates[1:]],
    }
    source = {
        "provider": f"{found.source} (place search)",
        "retrieved_at": found.retrieved_at.isoformat(),
        "from_cache": found.from_cache,
        "stale": found.stale,
    }
    return Area(label=spec.label, lat=best.lat, lon=best.lon), info, source


def _travel_start(db: Session, prefs: Preferences) -> Area | None:
    """The place the person travels from. Not finding it is an error: ignoring the
    preference would look like meeting it."""
    if not prefs.travel_from.strip() or prefs.max_travel_km is None:
        return None
    spec = AreaSpec(
        label=prefs.travel_from[:120], query=PlaceQuery(text=prefs.travel_from)
    )
    return _resolve(db, spec)[0]


def _nearest_beyond(db: Session, area: Area, search: LocationSearch) -> list[dict]:
    """The nearest competitors outside a radius that holds none, so that an empty circle is
    not mistaken for an empty market."""
    if not search.signals.competitors or search.radius_m >= _WIDER_M:
        return []
    try:
        found = places_around(
            db, area.lat, area.lon, _WIDER_M, search.signals.competitors
        )
    except GeoError:
        return []
    return evidence.competitor_list(
        found.elements, (area.lat, area.lon), search.signals, limit=5
    )


def run_search(db: Session, search: LocationSearch) -> dict:
    prefs = search.preferences
    # Competitors come first: a slower fallback may not get to every kind of place.
    wanted = list(
        dict.fromkeys(
            [*search.signals.competitors, *search.signals.demand]
            + search.signals.all_categories()
        )
    )
    if prefs.max_transport_m:
        wanted = list(dict.fromkeys([*wanted, *evidence.TRANSPORT]))
    start = _travel_start(db, prefs)
    profiles, areas_out, sources, errors = [], [], [], []
    attribution = ATTRIBUTION
    listings_only, by_place_search = [], []
    answered = []
    for spec in search.areas:
        try:
            area, resolved, geocode_source = _resolve(db, spec)
            fetched = places_around(db, area.lat, area.lon, search.radius_m, wanted)
        except GeoError as exc:
            errors.append(
                {"area": spec.label, "kind": exc.kind, "message": exc.message}
            )
            continue
        answered.append((spec, area, resolved, geocode_source, fetched))
    # A kind one area was not searched for is left out everywhere: it is not a count of none.
    skipped = {c for *_, fetched in answered for c in fetched.not_searched}
    unsearched = ", ".join(sorted(categories.label(c) for c in skipped))
    signals = search.signals.model_copy(
        update={
            role: [c for c in getattr(search.signals, role) if c not in skipped]
            for role in categories.ROLES
        }
    )
    for spec, area, resolved, geocode_source, fetched in answered:
        attribution = fetched.attribution
        if fetched.listings_only:
            listings_only.append(spec.label)
        if fetched.by_place_search:
            by_place_search.append(spec.label)
        if geocode_source:
            sources.append(geocode_source)
        sources.append(
            {
                "provider": f"{fetched.source} (nearby places)",
                "retrieved_at": fetched.retrieved_at.isoformat(),
                "data_as_of": fetched.data_as_of,
                "from_cache": fetched.from_cache,
                "stale": fetched.stale,
                "truncated": fetched.truncated,
                "offline": fetched.offline,
            }
        )
        freshness = {
            "retrieved_at": fetched.retrieved_at.isoformat(),
            "data_as_of": fetched.data_as_of,
            "from_cache": fetched.from_cache,
            "stale": fetched.stale,
            "truncated": fetched.truncated,
        }
        # Stops fetched only for a preference must not change the counts being compared.
        relevant = [e for e in fetched.elements if signals.roles_of(e.categories)]
        profile = evidence.profile(area, relevant, fetched.radius_m, signals, freshness)
        profiles.append(profile)
        areas_out.append(
            {
                "label": spec.label,
                "resolved": resolved,
                "profile": profile,
                "preferences": [
                    check
                    for check in (
                        evidence.travel_check(area, start, prefs.max_travel_km),
                        evidence.transport_check(
                            area,
                            fetched.elements,
                            prefs.max_transport_m,
                            fetched.radius_m,
                        ),
                        *(
                            evidence.accessibility_check(fetched.elements, need)
                            for need in prefs.accessibility
                        ),
                    )
                    if check
                ],
                "competitors": evidence.competitor_list(
                    fetched.elements,
                    (area.lat, area.lon),
                    signals,
                    search.competitor_notes,
                ),
                "beyond": (
                    []
                    if profile["roles"].get("competitors", {}).get("count")
                    else _nearest_beyond(db, area, search)
                ),
                "places": [
                    {
                        "id": e.id,
                        "name": e.name,
                        "lat": e.lat,
                        "lon": e.lon,
                        "roles": signals.roles_of(e.categories),
                        "categories": [categories.label(c) for c in e.categories],
                    }
                    for e in relevant
                ],
            }
        )
    if not profiles:
        first = errors[0]
        raise GeoError(first["kind"], first["message"])
    return {
        "radius_m": search.radius_m,
        "signals": search.signals.model_dump(),
        "areas": areas_out,
        "comparison": evidence.compare(profiles, search.weights),
        "observations": evidence.observations(profiles),
        "errors": errors,
        "sources": sources,
        "attribution": attribution,
        "limitations": [
            *(
                f"The public map service could not be reached for {label}: only business "
                "listings are shown there, so stops, schools and parks may be missing."
                for label in listings_only
            ),
            *(
                f"The public map service was busy for {label}, so place search was used "
                "instead: it returns at most 40 places of each kind."
                for label in by_place_search
            ),
            *(
                [
                    f"Not looked for this time: {unsearched}. Search again later for these."
                ]
                if skipped
                else []
            ),
            evidence.MEASUREMENT_NOTE,
            "Open map data misses many small shops and can list closed ones; coverage "
            "differs between places.",
            "Prices appear only where you entered them.",
            "A business that is not on the map may still exist; mapped places measure "
            "neither demand nor sales.",
        ],
        "generated_at": utcnow().isoformat(),
    }


def _one(row: dict) -> str:
    address = f", {row['address']}" if row["address"] else ""
    return f"{row['name']}{address} ({row['distance_m']} m)"


def describe(result: dict) -> str:
    """A plain-text reading of a search result, for the assistant and for people."""
    lines = []
    for area in result["areas"]:
        roles = area["profile"]["roles"]
        bits = []
        for role, info in roles.items():
            bit = f"{info['count']} {evidence.ROLE_TITLES[role]}"
            if role == "competitors" and info["to_check"]:
                bit += f" ({info['to_check']} of them may no longer exist)"
            bits.append(bit)
        where = area["resolved"].get("matched") or area["label"]
        lines.append(f"{where} (within {result['radius_m']} m): {'; '.join(bits)}.")
        near = area["competitors"][:6]
        if near:
            lines.append("Nearest competitors: " + "; ".join(map(_one, near)) + ".")
        elif area["beyond"]:
            lines.append(
                f"None is listed within {result['radius_m']} m; the nearest outside it: "
                + "; ".join(map(_one, area["beyond"]))
                + "."
            )
    ranked = result["comparison"]["areas"]
    if len(ranked) > 1:
        lines.append(
            "Comparison on the chosen factors, relative to these areas only: "
            + " > ".join(f"{r['label']} ({r['score']:+.2f})" for r in ranked)
            + "."
        )
    warnings = list(
        dict.fromkeys(w for a in result["areas"] for w in a["profile"]["warnings"])
    )
    lines += warnings[:4]
    for err in result["errors"]:
        lines.append(f"{err['area']}: {err['message']}")
    first = result["sources"][-1]
    lines.append(
        f"Source: {result['attribution']}, data as of "
        f"{(first.get('data_as_of') or first['retrieved_at'])[:10]}"
        + (
            " (a saved copy; the service could not be reached)"
            if first.get("stale")
            else ""
        )
        + ". "
        + evidence.MEASUREMENT_NOTE
    )
    return " ".join(lines)


# --- saved searches -------------------------------------------------------------------------------


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=utcnow().tzinfo)


def saved_view(db: Session, startup_id: uuid.UUID, name: str) -> dict | None:
    """A saved search with its map snapshot, a flag for age, and the person's price notes
    applied to the competitor rows."""
    saved = documents.current(db, startup_id, "location_search", name)
    if saved is None:
        return None
    request = LocationSearch.model_validate(saved.data["request"])
    snapshot = saved.data["snapshot"]
    for area in snapshot["areas"]:
        for row in area["competitors"]:
            note = request.competitor_notes.get(row["id"])
            row["price_note"] = (
                {"text": note, "source": "entered by you"} if note else None
            )
    age = utcnow() - _aware(saved.created_at)
    return {
        "name": name,
        "version": saved.version,
        "saved_at": saved.created_at,
        "request": request.model_dump(),
        "snapshot": snapshot,
        "outdated": age > OUTDATED_AFTER,
        "age_days": age.days,
        "versions": [
            {"version": d.version, "created_at": d.created_at}
            for d in documents.history(db, startup_id, "location_search", name)
        ],
    }
