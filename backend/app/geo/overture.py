"""Import business listings from Overture Maps, an open dataset built from the public pages
of Meta, Microsoft, Foursquare and others.

OpenStreetMap maps few small shops in India, so its counts miss most of them. Overture lists
far more, with addresses and a confidence figure for whether the place exists. Both are kept
on this computer and searched together (`app.geo.local`). Phone numbers, e-mail addresses and
social links in the source are not read."""

import re
import uuid
from collections.abc import Iterator

import httpx
from sqlalchemy.orm import Session

from app.geo import categories, local
from app.geo.ingest import Report, activate, clear_abandoned, insert_places
from app.models.geo import GeoDataset
from app.services.auth_service import utcnow

BUCKET = "overturemaps-us-west-2"
LICENCE = "CDLA-Permissive-2.0, Apache-2.0 and CC0-1.0, by contributing source"
ATTRIBUTION = "Overture Maps Foundation, overturemaps.org"
# Overture's own estimate that a place exists; below this too many listings are wrong.
MIN_CONFIDENCE = 0.5
_BATCH = 5000

_QUERY = """
SELECT id, names.primary, names.common['en'], taxonomy.primary, taxonomy.hierarchy,
       confidence, bbox.ymin, bbox.xmin, addresses[1].freeform, addresses[1].locality,
       addresses[1].postcode, websites[1], sources[1].dataset
FROM read_parquet(?, hive_partitioning=1)
WHERE bbox.xmin BETWEEN ? AND ? AND bbox.ymin BETWEEN ? AND ?
  AND confidence >= ? AND names.primary IS NOT NULL
  AND coalesce(operating_status, 'open') = 'open'
"""


def newest_release() -> str:
    url = f"https://{BUCKET}.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/"
    listing = httpx.get(url, timeout=30).raise_for_status().text
    return max(re.findall(r"release/(\d{4}-\d\d-\d\d\.\d+)/", listing))


def read_places(files: str, box: tuple[float, float, float, float]) -> Iterator[tuple]:
    """Rows of the Overture places files inside (west, east, south, north)."""
    import duckdb  # only the import needs it

    with duckdb.connect() as con:
        if files.startswith("s3://"):
            con.sql("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2'")
        found = con.execute(_QUERY, [files, *box, MIN_CONFIDENCE])
        while rows := found.fetchmany(_BATCH):
            yield from rows


def _plain(text: str) -> str:
    """Some contributed addresses carry escaped characters, such as \\U002F for a slash."""
    return re.sub(r"\\[uU]([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), text)


def to_place(row: tuple) -> dict | None:
    """One row as a stored place, or None when it is in no category of the app."""
    ref, name, english, kind, levels, sure, lat, lon, street, city, code, site, by = row
    found = categories.classify_overture(kind or "", levels or [], english or name)
    if not found:
        return None
    tags = {
        "name": name,
        "name:en": english,
        "addr:street": street,
        "addr:city": city,
        "addr:postcode": code,
        "website": site,
        "listed_by": by,
        "confidence": f"{sure:.2f}",
    }
    return {
        "osm_ref": f"overture/{ref}",
        "lat": lat,
        "lon": lon,
        "categories": found,
        "tags": {k: _plain(str(v))[:200] for k, v in tags.items() if v},
    }


def import_places(
    db: Session, report: Report = print, files: str = "", release: str = ""
) -> GeoDataset:
    """Import the area covered by the OpenStreetMap extract and switch searches over to it."""
    covered = local.active_dataset(db)
    if covered is None:
        raise RuntimeError("Import the OpenStreetMap extract first.")
    release = release or newest_release()
    current = local.active_dataset(db, local.OVERTURE)
    if current and current.md5 == release:
        report("This release is already imported; nothing to do.")
        return current
    clear_abandoned(db, local.OVERTURE, report)
    files = (
        files or f"s3://{BUCKET}/release/{release}/theme=places/type=place/*.parquet"
    )
    points = [p for hole, ring in covered.boundary if not hole for p in ring]
    lons, lats = [p[0] for p in points], [p[1] for p in points]
    box = (min(lons), max(lons), min(lats), max(lats))
    west, east, south, north = box
    dataset = GeoDataset(
        id=uuid.uuid4(),
        provider=local.OVERTURE,
        name=f"Overture Maps places {release}",
        source_url="https://docs.overturemaps.org/guides/places/",
        licence=LICENCE,
        attribution=ATTRIBUTION,
        file_bytes=0,
        md5=release,
        data_as_of=release.split(".")[0],
        boundary=[
            [False, [[west, south], [east, south], [east, north], [west, north]]]
        ],
        status="importing",
        place_count=0,
        name_count=0,
        started_at=utcnow(),
    )
    db.add(dataset)
    db.commit()
    report(f"reading {files}")
    batch: list[dict] = []
    for row in read_places(files, box):
        place = to_place(row)
        if place:
            batch.append(place)
        if len(batch) >= _BATCH:
            insert_places(db, dataset, batch, report)
            batch = []
    insert_places(db, dataset, batch, report)
    return activate(db, dataset)
