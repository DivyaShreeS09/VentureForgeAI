"""Map data from OpenStreetMap: place search and nearby places.

Inside the region of an imported extract (`app.geo.local`) both are answered from PostgreSQL
and nothing is sent anywhere. Elsewhere the public Nominatim and Overpass services are used.
These are shared, volunteer-run services, so every call here is throttled, bounded, cached in
PostgreSQL and attributed. Failure is an ordinary outcome: a call that cannot be made falls
back to a saved copy (marked stale) when there is one, and otherwise raises a GeoError whose
`kind` says why (offline, busy, provider error, switched off).

What is sent: a place name or coordinates, a radius and map category tags. Nothing about the
person or the venture. Phone numbers, e-mail addresses and mapper names in the returned data
are dropped, not stored.
"""

import math
import time
from datetime import datetime, timedelta

import httpx
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analysis.location_evidence import distance_m
from app.core.config import settings
from app.geo import categories, local
from app.models.geo import GeoDataset
from app.services import source_cache
from app.services.source_cache import SourceError

ATTRIBUTION = "© OpenStreetMap contributors (ODbL)"
LOCAL_SOURCE = "Imported OpenStreetMap extract"
# A failed lookup; the kinds are explained in app.services.source_cache.
GeoError = SourceError

# Tags kept from a mapped place. Phone, e-mail and mapper details are deliberately absent.
KEPT_TAGS = (
    "name",
    "name:en",
    "brand",
    "website",
    "contact:website",
    "opening_hours",
    "addr:street",
    "addr:suburb",
    "addr:city",
    "addr:postcode",
    "wheelchair",
    "toilets:wheelchair",
    "tactile_paving",
    "match",  # set when only the name says what a shop sells
)


class PlaceQuery(BaseModel):
    """Where to look, as the person typed it. At least one field is needed."""

    text: str = Field(default="", max_length=150)
    locality: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=100)
    state: str = Field(default="", max_length=100)
    country: str = Field(default="", max_length=100)
    postal_code: str = Field(default="", max_length=20)

    def is_empty(self) -> bool:
        return not any(v.strip() for v in self.model_dump().values())

    def params(self) -> dict[str, str]:
        if self.postal_code and not (self.text or self.locality or self.city):
            found = {"postalcode": self.postal_code.strip()}
            if self.country:
                found["country"] = self.country.strip()
            return found
        parts = [
            self.text,
            self.locality,
            self.city,
            self.postal_code,
            self.state,
            self.country,
        ]
        return {"q": ", ".join(p.strip() for p in parts if p.strip())}


class Candidate(BaseModel):
    name: str
    lat: float
    lon: float
    kind: str = ""
    bbox: list[float] | None = None
    osm_url: str = ""


class GeocodeResult(BaseModel):
    candidates: list[Candidate]
    retrieved_at: datetime
    from_cache: bool = False
    stale: bool = False
    source: str = "Nominatim"
    attribution: str = ATTRIBUTION
    offline: bool = False  # answered from the imported extract


class Element(BaseModel):
    id: str  # "node/123"
    lat: float
    lon: float
    name: str = ""
    categories: list[str]
    tags: dict[str, str] = Field(default_factory=dict)

    @property
    def osm_url(self) -> str:
        return f"https://www.openstreetmap.org/{self.id}"


class PlacesResult(BaseModel):
    elements: list[Element]
    center: tuple[float, float]
    radius_m: int
    retrieved_at: datetime
    # When OpenStreetMap's own copy of the data was last updated, if the service says.
    data_as_of: str | None = None
    truncated: bool = False
    from_cache: bool = False
    stale: bool = False
    source: str = "Overpass API"
    attribution: str = ATTRIBUTION
    offline: bool = False  # answered from the imported extract
    listings_only: bool = False  # the map service failed; only stored listings are here
    # The map service failed and place search answered instead: at most 40 of each kind, and
    # these kinds were not looked for at all.
    by_place_search: bool = False
    not_searched: list[str] = Field(default_factory=list)


# --- plumbing ---------------------------------------------------------------------------------


def _describe(response: httpx.Response) -> GeoError:
    if response.status_code == 429:
        return GeoError(
            "rate_limited", "The map service is busy; try again in a few minutes."
        )
    if response.status_code in (400, 414):
        return GeoError("bad_request", "The map service could not read that request.")
    if response.status_code in (502, 503, 504):
        return GeoError(
            "provider_error",
            "The map service is at capacity right now. Try again in a few minutes.",
        )
    return GeoError(
        "provider_error",
        f"The map service answered with an error ({response.status_code}).",
    )


def _offline(exc: Exception) -> GeoError:
    return GeoError(
        "offline",
        "The map service could not be reached. Saved results can still be used.",
    )


# --- place search -----------------------------------------------------------------------------


def _parse_candidates(rows: list[dict]) -> list[Candidate]:
    found = []
    for row in rows[:5]:
        try:
            lat, lon = float(row["lat"]), float(row["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        box = row.get("boundingbox")
        found.append(
            Candidate(
                name=str(row.get("display_name", ""))[:300],
                lat=lat,
                lon=lon,
                kind=str(row.get("type", "")),
                bbox=[float(x) for x in box] if box and len(box) == 4 else None,
                osm_url=(
                    f"https://www.openstreetmap.org/{row['osm_type']}/{row['osm_id']}"
                    if row.get("osm_type") and row.get("osm_id")
                    else ""
                ),
            )
        )
    return found


def _shown_name(db: Session, dataset, row) -> str:
    if row.kind == "postcode":
        return f"{row.name} (middle of {row.addresses} mapped addresses)"
    if row.kind == "street":
        area = local.area_of(db, dataset, row)
        return f"{row.name}, near {area}" if area else row.name
    return row.name


def _local_geocode(db: Session, query: PlaceQuery) -> GeocodeResult | None:
    """The answer from the imported extract, or None to ask the public service."""
    terms = [*query.text.split(","), query.locality, query.city]
    terms = [t.strip() for t in terms if t.strip()]
    if terms:
        terms += [query.state.strip(), query.country.strip()]
    elif query.country.strip().casefold() not in ("", "india"):
        return None
    hit = local.find(db, terms, query.postal_code)
    if hit is None:
        return None
    dataset, rows = hit
    candidates = [
        Candidate(
            name=_shown_name(db, dataset, row),
            lat=row.lat,
            lon=row.lon,
            kind=row.kind,
        )
        for row in rows
    ]
    return GeocodeResult(
        candidates=candidates,
        retrieved_at=dataset.finished_at,
        source=LOCAL_SOURCE,
        attribution=dataset.attribution,
        offline=True,
    )


def geocode(db: Session, query: PlaceQuery) -> GeocodeResult:
    """Candidate places for what the person typed, best match first."""
    if query.is_empty():
        raise GeoError("bad_request", "Enter a place to search for.")
    if found := _local_geocode(db, query):
        return found
    params = {**query.params(), "format": "jsonv2", "limit": "5", "addressdetails": "0"}
    key = source_cache.cache_key("nominatim", params)
    with source_cache.single_flight(key):
        entry, fresh = source_cache.load(db, key)
        if entry and fresh:
            return GeocodeResult(
                candidates=_parse_candidates(entry.payload["rows"]),
                retrieved_at=entry.fetched_at,
                from_cache=True,
            )
        try:
            with source_cache.guarded("nominatim", "Place search"):
                rows = _fetch_nominatim(params)
        except GeoError as exc:
            if entry and exc.kind != "bad_request":
                return GeocodeResult(
                    candidates=_parse_candidates(entry.payload["rows"]),
                    retrieved_at=entry.fetched_at,
                    from_cache=True,
                    stale=True,
                )
            if exc.kind == "offline" and local.active_dataset(db):
                raise GeoError(
                    "offline",
                    "This name is not in the map data on this computer and the online "
                    "search could not be reached. Try the full name or a pincode.",
                ) from exc
            raise
        when = source_cache.save(
            db,
            key,
            "nominatim",
            {"rows": rows},
            timedelta(days=settings.geo_geocode_ttl_days),
        )
        return GeocodeResult(candidates=_parse_candidates(rows), retrieved_at=when)


def _fetch_nominatim(params: dict) -> list[dict]:
    if not settings.geo_enabled:
        raise GeoError("disabled", "Map lookups are switched off in this installation.")
    source_cache.wait_turn("nominatim", settings.geo_nominatim_interval_seconds)
    try:
        with source_cache.new_http() as http:
            response = http.get(settings.geo_nominatim_url, params=params)
    except httpx.HTTPError as exc:
        raise _offline(exc) from exc
    if response.status_code != 200:
        raise _describe(response)
    try:
        rows = response.json()
    except ValueError as exc:
        raise GeoError(
            "provider_error", "The map service sent an unreadable answer."
        ) from exc
    if not isinstance(rows, list):
        raise GeoError("provider_error", "The map service sent an unexpected answer.")
    return rows


# --- places around a point ---------------------------------------------------------------------


def build_query(lat: float, lon: float, radius_m: int, category_ids: list[str]) -> str:
    """The Overpass query for these categories. Only whitelisted tags can appear in it."""
    pairs = sorted({pair for cid in category_ids for pair in categories.osm_tags(cid)})
    around = f"(around:{int(radius_m)},{lat:.5f},{lon:.5f})"
    lines = [f'  nwr["{k}"="{v}"]{around};' for k, v in pairs]
    return (
        "[out:json][timeout:25];\n(\n"
        + "\n".join(lines)
        + f"\n);\nout center tags {settings.geo_max_elements};"
    )


def _parse_elements(data: dict) -> list[Element]:
    found = []
    for raw in data.get("elements", []):
        tags = raw.get("tags") or {}
        centre = raw.get("center") or raw
        try:
            lat, lon = float(centre["lat"]), float(centre["lon"])
            ident = f"{raw['type']}/{raw['id']}"
        except (KeyError, TypeError, ValueError):
            continue
        kept = {k: str(tags[k])[:200] for k in KEPT_TAGS if k in tags}
        found.append(
            Element(
                id=ident,
                lat=lat,
                lon=lon,
                name=kept.get("name") or kept.get("name:en") or "",
                categories=categories.classify(tags),
                tags=kept,
            )
        )
    return [e for e in found if e.categories]


_mirror_down_until: dict[str, float] = {}


def _usable_mirrors() -> list[str]:
    """Configured mirrors in order, leaving out any that failed a moment ago (unless all did)."""
    mirrors = [u.strip() for u in settings.geo_overpass_urls.split(",") if u.strip()]
    now = time.monotonic()
    up = [u for u in mirrors if _mirror_down_until.get(u, 0) <= now]
    return up or mirrors


def _fetch_overpass(query: str) -> dict:
    if not settings.geo_enabled:
        raise GeoError("disabled", "Map lookups are switched off in this installation.")
    last: GeoError | None = None
    for url in _usable_mirrors():
        source_cache.wait_turn("overpass", settings.geo_overpass_interval_seconds)
        try:
            data = _query_mirror(url, query)
        except GeoError as exc:
            if exc.kind == "bad_request":
                raise
            _mirror_down_until[url] = (
                time.monotonic() + settings.geo_mirror_cooldown_seconds
            )
            last = exc
            continue
        _mirror_down_until.pop(url, None)
        return data
    raise last or GeoError("provider_error", "No map service is configured.")


def _query_mirror(url: str, query: str) -> dict:
    try:
        with source_cache.new_http() as http:
            response = http.post(url, data={"data": query})
    except httpx.HTTPError as exc:
        raise _offline(exc) from exc
    if response.status_code != 200:
        raise _describe(response)
    try:
        data = response.json()
    except ValueError as exc:
        raise GeoError(
            "provider_error",
            "A map server sent an error page instead of data; it is probably "
            "overloaded or faulty. Try again in a few minutes.",
        ) from exc
    if "elements" not in data or "error" in str(data.get("remark", "")).lower():
        raise GeoError(
            "provider_error",
            "The map service could not finish the query (it may be overloaded).",
        )
    return data


def _element(row: dict) -> Element:
    return Element(
        id=row["id"],
        lat=row["lat"],
        lon=row["lon"],
        name=row["tags"].get("name") or row["tags"].get("name:en") or "",
        categories=row["categories"],
        tags=row["tags"],
    )


def _add_listings(
    result: PlacesResult, beyond: tuple[GeoDataset, list[dict]] | None
) -> PlacesResult:
    """The map service's places together with the stored business listings around them."""
    if beyond is None:
        return result
    dataset, rows = beyond
    lat, lon = result.center
    mapped = [
        {**e.model_dump(), "distance": distance_m(lat, lon, e.lat, e.lon)}
        for e in result.elements
    ]
    found = local.merge_same(mapped + rows)
    found.sort(key=lambda p: (p["distance"], p["id"]))
    limit = settings.geo_local_max_elements
    result.elements = [_element(row) for row in found[:limit]]
    result.truncated = result.truncated or len(found) > limit
    result.source = f"{result.source} and {dataset.name}"
    result.attribution = f"{result.attribution}; {dataset.attribution}"
    return result


def _local_places(
    db: Session, lat: float, lon: float, radius_m: int, category_ids: list[str]
) -> PlacesResult | None:
    hit = local.places(db, lat, lon, radius_m, category_ids)
    if hit is None:
        return None
    datasets, rows, truncated = hit
    dataset = datasets[0]
    return PlacesResult(
        elements=[_element(row) for row in rows],
        center=(lat, lon),
        radius_m=radius_m,
        retrieved_at=dataset.finished_at,
        data_as_of=dataset.data_as_of,
        truncated=truncated,
        source=" and ".join([LOCAL_SOURCE, *(d.name for d in datasets[1:])]),
        attribution="; ".join(d.attribution for d in datasets),
        offline=True,
    )


def places_around(
    db: Session, lat: float, lon: float, radius_m: int, category_ids: list[str]
) -> PlacesResult:
    """Mapped places of the chosen categories within `radius_m` of a point."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or not math.isfinite(lat + lon):
        raise GeoError("bad_request", "That location is not valid.")
    unknown = [c for c in category_ids if c not in categories.CATEGORIES]
    if unknown or not category_ids:
        raise GeoError("bad_request", "Choose at least one known place category.")
    radius = max(100, min(int(radius_m), settings.geo_max_radius_m))
    if found := _local_places(db, lat, lon, radius, category_ids):
        return found
    beyond = local.listings_beyond(db, lat, lon, radius, category_ids)
    query = build_query(lat, lon, radius, category_ids)
    key = source_cache.cache_key("overpass", {"query": query})
    entry, fresh = source_cache.load(db, key)

    def result(data: dict, when: datetime, **flags) -> PlacesResult:
        elements = _parse_elements(data)
        found = PlacesResult(
            elements=elements,
            center=(lat, lon),
            radius_m=radius,
            retrieved_at=when,
            data_as_of=(data.get("osm3s") or {}).get("timestamp_osm_base"),
            truncated=len(data.get("elements", [])) >= settings.geo_max_elements,
            **flags,
        )
        return _add_listings(found, beyond)

    with source_cache.single_flight(key):
        # Looked up again inside the lock: a caller just ahead may have saved it.
        entry, fresh = source_cache.load(db, key)
        if entry and fresh:
            return result(entry.payload, entry.fetched_at, from_cache=True)
        try:
            with source_cache.guarded("overpass", "The map service"):
                data = _fetch_overpass(query)
        except GeoError as exc:
            if entry and exc.kind != "bad_request":
                return result(
                    entry.payload, entry.fetched_at, from_cache=True, stale=True
                )
            if beyond and beyond[1]:
                dataset, rows = beyond
                return PlacesResult(
                    elements=[
                        _element(row)
                        for row in sorted(rows, key=lambda r: r["distance"])
                    ][: settings.geo_local_max_elements],
                    center=(lat, lon),
                    radius_m=radius,
                    retrieved_at=dataset.finished_at,
                    data_as_of=dataset.data_as_of,
                    truncated=len(rows) > settings.geo_local_max_elements,
                    source=f"{dataset.name} only",
                    attribution=dataset.attribution,
                    listings_only=True,
                )
            if exc.kind in ("bad_request", "disabled"):
                raise
            try:
                rows, left_out, when = _search_by_kind(
                    db, lat, lon, radius, category_ids
                )
            except GeoError:
                raise exc from None  # report the first choice's reason
            if not rows:  # an empty second choice does not show that nothing is there
                raise
            found = result({"elements": rows}, when)
            found.source = "Nominatim place search"
            found.truncated = True
            found.by_place_search, found.not_searched = True, left_out
            return found
        when = source_cache.save(
            db,
            key,
            "overpass",
            _slim(data),
            timedelta(hours=settings.geo_places_ttl_hours),
        )
        return result(data, when)


# One request a second is the service's rule, so a person waits at most this many seconds.
_MOST_KINDS = 8


def _search_by_kind(
    db: Session, lat: float, lon: float, radius: int, category_ids: list[str]
) -> tuple[list[dict], list[str], datetime]:
    """(places, categories not looked for, when) from place search, one kind of place at a
    time, for when the map service itself is down."""
    kinds: list[tuple[str, str]] = []
    left_out = []
    for cid in category_ids:
        new = [pair for pair in categories.osm_tags(cid) if pair not in kinds]
        if len(kinds) + len(new) > _MOST_KINDS:
            left_out.append(cid)
        else:
            kinds += new
    high = radius / 111_320
    wide = high / max(0.1, math.cos(math.radians(lat)))
    box = f"{lon - wide:.5f},{lat + high:.5f},{lon + wide:.5f},{lat - high:.5f}"
    rows: dict[str, dict] = {}
    when = None
    for k, v in kinds:
        params = {
            "q": f"[{k}={v}]", "format": "jsonv2", "limit": "40", "bounded": "1",
            "viewbox": box, "extratags": "1", "addressdetails": "0",
        }  # fmt: skip
        key = source_cache.cache_key("nominatim", params)
        entry, fresh = source_cache.load(db, key)
        if entry and fresh:
            found, at = entry.payload["rows"], entry.fetched_at
        else:
            with source_cache.guarded("nominatim", "Place search"):
                found = _slim({"elements": _as_elements(_fetch_nominatim(params))})
            found = found["elements"]
            ttl = timedelta(hours=settings.geo_places_ttl_hours)
            at = source_cache.save(db, key, "nominatim", {"rows": found}, ttl)
        rows |= {f"{row['type']}/{row['id']}": row for row in found}
        when = min(when or at, at)
    near = [
        r for r in rows.values() if distance_m(lat, lon, r["lat"], r["lon"]) <= radius
    ]
    return near, left_out, when


def _as_elements(rows: list[dict]) -> list[dict]:
    """Place-search rows in the shape the map service uses."""
    found = []
    for row in rows:
        try:
            found.append(
                {
                    "type": row["osm_type"],
                    "id": row["osm_id"],
                    "lat": float(row["lat"]),
                    "lon": float(row["lon"]),
                    "tags": {
                        **(row.get("extratags") or {}),
                        row["category"]: row["type"],
                        "name": row.get("name") or "",
                    },
                }
            )
        except (KeyError, TypeError, ValueError):
            continue
    return found


def _slim(data: dict) -> dict:
    """What is saved: the elements with only the tags we keep or classify by, plus the
    time OpenStreetMap's data was last updated."""
    slim = []
    for raw in data.get("elements", []):
        tags = raw.get("tags") or {}
        keep = {
            k: v
            for k, v in tags.items()
            if k in KEPT_TAGS or (k, v) in categories.OSM_PAIRS
        }
        slim.append(
            {
                **{
                    k: raw[k]
                    for k in ("type", "id", "lat", "lon", "center")
                    if k in raw
                },
                "tags": keep,
            }
        )
    stamp = (data.get("osm3s") or {}).get("timestamp_osm_base")
    return {"elements": slim, "osm3s": {"timestamp_osm_base": stamp}}
