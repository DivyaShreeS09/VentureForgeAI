"""Searches answered from the imported map data, without any network. Business listings come
from two sources, OpenStreetMap and Overture Maps; a business in both is counted once.

Each function returns None when the extract cannot answer (nothing imported, or the request
reaches outside its boundary), so the caller can use a public service instead. A search that
finds nothing inside the boundary is a real answer: nothing of that kind is mapped there."""

import math
import re
import unicodedata
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.location_evidence import distance_m
from app.core.config import settings
from app.geo.categories import not_a_shop
from app.models.geo import GeoDataset, GeoName, GeoPlace

# Larger settlements first when several places share a name.
PLACE_RANK = (
    "city",
    "town",
    "suburb",
    "neighbourhood",
    "quarter",
    "village",
    "locality",
    "hamlet",
    "street",
)
OPENSTREETMAP = "openstreetmap"
OVERTURE = "overture"
# Words that narrow nothing inside an extract of southern India.
_REGION_WORDS = {
    "india",
    "tamil nadu",
    "kerala",
    "karnataka",
    "andhra pradesh",
    "telangana",
    "puducherry",
}
# A locality must be this close to the city or town named after it.
_NEAR_PARENT_M = 60_000
_ENDINGS = {
    "st": "street",
    "str": "street",
    "rd": "road",
    "ave": "avenue",
    "ln": "lane",
}
# Two listings of one name this close together are one business.
_SAME_PLACE_M = 250
# Closer still, a name with a word more or less is enough.
_SAME_DOOR_M = 60


def name_key(name: str) -> str:
    """How names are compared: case, dots, spacing and "St" for "Street" do not matter."""
    merged: list[str] = []
    for word in re.sub(r"[^\w]+", " ", name.casefold()).split():
        # "K K Nagar", "K.K. Nagar" and "KK Nagar" are one name.
        if merged and len(word) == 1 and len(merged[-1]) <= 3 and merged[-1].isalpha():
            merged[-1] += word
        else:
            merged.append(word)
    if len(merged) > 1:
        merged[-1] = _ENDINGS.get(merged[-1], merged[-1])
    return " ".join(merged)


def active_dataset(db: Session, provider: str = OPENSTREETMAP) -> GeoDataset | None:
    return db.scalars(
        select(GeoDataset).where(
            GeoDataset.status == "active", GeoDataset.provider == provider
        )
    ).one_or_none()


def _inside_ring(lon: float, lat: float, ring: list) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) / (y2 - y1) * (x2 - x1):
            inside = not inside
    return inside


def covers(boundary: list, lat: float, lon: float, radius_m: int = 0) -> bool:
    """Whether the whole circle lies inside the extract's boundary (checked at its centre
    and eight points on its edge)."""
    points = [(lon, lat)]
    if radius_m:
        dlat = radius_m / 111_320
        dlon = dlat / max(math.cos(math.radians(lat)), 0.01)
        points += [
            (lon + dlon * math.sin(a), lat + dlat * math.cos(a))
            for a in (i * math.pi / 4 for i in range(8))
        ]

    def within(x: float, y: float) -> bool:
        outer = any(_inside_ring(x, y, r) for hole, r in boundary if not hole)
        return outer and not any(_inside_ring(x, y, r) for hole, r in boundary if hole)

    return all(within(x, y) for x, y in points)


def places(
    db: Session, lat: float, lon: float, radius_m: int, category_ids: list[str]
) -> tuple[list[GeoDataset], list[dict], bool] | None:
    """(datasets searched, places nearest first, whether the list was cut off)."""
    dataset = active_dataset(db)
    if dataset is None or not covers(dataset.boundary, lat, lon, radius_m):
        return None
    listings = active_dataset(db, OVERTURE)
    used = [dataset, listings] if listings else [dataset]
    found = _within(db, [d.id for d in used], lat, lon, radius_m, category_ids)
    if listings:
        found = merge_same(found)
    ordered = sorted(found, key=lambda p: (p["distance"], p["id"]))
    limit = settings.geo_local_max_elements
    return used, ordered[:limit], len(ordered) > limit


def listings_beyond(
    db: Session, lat: float, lon: float, radius_m: int, category_ids: list[str]
) -> tuple[GeoDataset, list[dict]] | None:
    """Business listings around a point outside the map extract. They were downloaded for the
    whole rectangle around it, so they reach further than its boundary."""
    listings = active_dataset(db, OVERTURE)
    if listings is None or not covers(listings.boundary, lat, lon):
        return None
    return listings, _within(db, [listings.id], lat, lon, radius_m, category_ids)


def _within(
    db: Session,
    dataset_ids: list[uuid.UUID],
    lat: float,
    lon: float,
    radius_m: int,
    category_ids: list[str],
) -> list[dict]:
    dlat = radius_m / 111_320
    dlon = dlat / max(math.cos(math.radians(lat)), 0.01)
    west, east, south, north = lon - dlon, lon + dlon, lat - dlat, lat + dlat
    if db.get_bind().dialect.name == "postgresql":
        # Uses the GiST index.
        box = func.box(func.point(west, south), func.point(east, north))
        nearby = [func.point(GeoPlace.lon, GeoPlace.lat).op("<@")(box)]
    else:
        nearby = [GeoPlace.lat.between(south, north), GeoPlace.lon.between(west, east)]
    rows = db.execute(
        select(
            GeoPlace.osm_ref,
            GeoPlace.category,
            GeoPlace.lat,
            GeoPlace.lon,
            GeoPlace.tags,
        ).where(
            GeoPlace.dataset_id.in_(dataset_ids),
            GeoPlace.category.in_(category_ids),
            *nearby,
        )
    )
    found: dict[str, dict] = {}
    for ref, category, plat, plon, tags in rows:
        away = distance_m(lat, lon, plat, plon)
        if away > radius_m or not_a_shop(ref, category, tags.get("name", "")):
            continue
        place = found.setdefault(
            ref,
            {
                "id": ref,
                "lat": plat,
                "lon": plon,
                "tags": tags,
                "categories": [],
                "distance": away,
            },
        )
        place["categories"].append(category)
    return list(found.values())


def _plain(name: str) -> str:
    """ "Café" and "Cafe" are one spelling. Marks of Indian scripts are kept."""
    parts = unicodedata.normalize("NFKD", name.casefold())
    return "".join(c for c in parts if not "\u0300" <= c <= "\u036f")


def _business_key(name: str) -> str:
    return re.sub(r"[^\w]|(?<=\w)['’]s\b", "", _plain(name))


def _same_words(one: str, other: str) -> bool:
    """ "Velan Tea Desk" and "Velan Kaappi Tea Desk": one name inside the other."""
    a, b = (set(re.findall(r"\w+", _plain(x))) for x in (one, other))
    return min(len(a), len(b)) >= 2 and (a <= b or b <= a)


def _same_business(key: str, place: dict, known: str, other: dict) -> bool:
    away = distance_m(place["lat"], place["lon"], other["lat"], other["lon"])
    return (
        away <= _SAME_PLACE_M and (known.startswith(key) or key.startswith(known))
    ) or (
        away <= _SAME_DOOR_M
        and _same_words(place["tags"]["name"], other["tags"]["name"])
    )


def merge_same(places: list[dict]) -> list[dict]:
    """One entry for a business listed more than once. OpenStreetMap's entry is kept, then
    the listing Overture is surest of; `also_listed` records the agreement."""
    order = sorted(
        places,
        key=lambda p: (
            p["id"].startswith("overture/"),
            -float(p["tags"].get("confidence", 0)),
            p["id"],
        ),
    )
    kept: list[dict] = []
    by_start: dict[str, list[tuple[str, dict]]] = {}
    for place in order:
        key = _business_key(place["tags"].get("name", ""))
        if len(key) < 4:
            kept.append(place)
            continue
        alike = by_start.setdefault(key[:4], [])
        twin = next(
            (
                other
                for known, other in alike
                if _same_business(key, place, known, other)
            ),
            None,
        )
        if twin is None:
            kept.append(place)
            alike.append((key, place))
            continue
        extra = [c for c in place["categories"] if c not in twin["categories"]]
        twin["categories"] += extra
        twin["tags"] = {
            **place["tags"],
            **twin["tags"],
            "also_listed": place["tags"].get("listed_by", "OpenStreetMap"),
        }
    return kept


def _named(db: Session, dataset: GeoDataset, term: str) -> list[GeoName]:
    rows = db.scalars(
        select(GeoName).where(
            GeoName.dataset_id == dataset.id,
            GeoName.name_key == name_key(term),
            GeoName.kind != "postcode",
        )
    ).all()
    return sorted(rows, key=lambda r: (PLACE_RANK.index(r.kind), r.id))


def find(
    db: Session, terms: list[str], postal_code: str = ""
) -> tuple[GeoDataset, list[GeoName]] | None:
    """Places matching what was typed, most likely first. `terms` run from the most specific
    ("Adyar") to the widest ("Chennai", "India"): each later one must be known and nearby,
    so a name outside the extract is never answered with a namesake inside it."""
    dataset = active_dataset(db)
    if dataset is None:
        return None
    terms = [t for t in terms if t and name_key(t) not in _REGION_WORDS]
    postal_code = re.sub(r"\s", "", postal_code)
    if not terms:
        rows = db.scalars(
            select(GeoName).where(
                GeoName.dataset_id == dataset.id,
                GeoName.kind == "postcode",
                GeoName.name_key == postal_code,
            )
        ).all()
        return (dataset, list(rows)) if rows else None
    candidates = _named(db, dataset, terms[0])
    away: dict[int, int] = {}
    for parent_term in terms[1:]:
        parents = _named(db, dataset, parent_term)
        near = []
        for c in candidates:
            gap = min(
                (distance_m(c.lat, c.lon, p.lat, p.lon) for p in parents),
                default=_NEAR_PARENT_M + 1,
            )
            if gap <= _NEAR_PARENT_M:
                near.append(c)
                away.setdefault(c.id, gap)
        candidates = near
    if len(terms) == 1 and len(candidates) > 1 and candidates[0].kind == "street":
        return None  # many towns have a street of this name; nothing says which
    # A street is told apart from its namesakes by how near it is to the area named.
    candidates.sort(
        key=lambda c: (
            c.kind == "street",
            away.get(c.id, 0) if c.kind == "street" else 0,
        )
    )
    return (dataset, candidates[:5]) if candidates else None


def area_of(db: Session, dataset: GeoDataset, street: GeoName) -> str:
    """The nearest named suburb or town to a street, to say which street is meant."""
    reach = 0.03
    rows = db.scalars(
        select(GeoName).where(
            GeoName.dataset_id == dataset.id,
            GeoName.kind.in_(("suburb", "neighbourhood", "quarter", "town", "city")),
            GeoName.lat.between(street.lat - reach, street.lat + reach),
            GeoName.lon.between(street.lon - reach, street.lon + reach),
        )
    ).all()
    nearest = min(
        rows,
        key=lambda r: distance_m(street.lat, street.lon, r.lat, r.lon),
        default=None,
    )
    return nearest.name if nearest else ""
