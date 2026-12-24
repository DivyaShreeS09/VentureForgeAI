"""Download a Geofabrik extract and import the parts the app searches.

The file is read as a stream (node positions are kept in a temporary file on disk, not in
memory). Rows are written in batches under a dataset marked `importing`; only when everything
is in does it become `active` and the previous one get removed. An interrupted import is
therefore invisible to searches, and the next run clears it and starts again."""

import hashlib
import re
import tempfile
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import osmium
from sqlalchemy import delete, insert, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.geo import categories, local
from app.geo.client import KEPT_TAGS
from app.models.geo import GeoDataset, GeoName, GeoPlace
from app.services.auth_service import utcnow

EXTRACTS = "https://download.geofabrik.de/asia/india"
LICENCE = "Open Database Licence (ODbL) 1.0"
ATTRIBUTION = "© OpenStreetMap contributors (ODbL); extract by Geofabrik"
_BATCH = 5000
_LOCK_ID = 8_021_311  # any fixed number: one import at a time
Report = Callable[[str], None]


def parse_boundary(poly: str) -> list:
    """Geofabrik's .poly format as [is_hole, [[lon, lat], ...]] rings."""
    rings: list = []
    ring: list | None = None
    for line in poly.splitlines()[1:]:
        line = line.strip()
        if line == "END":
            if ring is None:
                break
            rings[-1][1] = ring
            ring = None
        elif ring is None and line:
            rings.append([line.startswith("!"), []])
            ring = []
        elif line:
            lon, lat = line.split()[:2]
            ring.append([float(lon), float(lat)])
    return rings


def md5_of(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def download(
    region: str, folder: Path, report: Report = print
) -> tuple[Path, str, str]:
    """Fetch the newest `<region>-latest` extract, resuming a part-downloaded file, and check
    it against Geofabrik's MD5. Returns (file, dated URL, boundary file text)."""
    folder.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": settings.geo_user_agent}
    with httpx.Client(headers=headers, follow_redirects=True, timeout=60) as http:
        head = http.head(f"{EXTRACTS}/{region}-latest.osm.pbf")
        head.raise_for_status()
        url, size = str(head.url), int(head.headers["content-length"])
        expected = http.get(f"{url}.md5").raise_for_status().text.split()[0]
        boundary = http.get(f"{EXTRACTS}/{region}.poly").raise_for_status().text
        target = folder / url.rsplit("/", 1)[-1]
        if not (target.exists() and md5_of(target) == expected):
            part = target.with_suffix(".part")
            have = part.stat().st_size if part.exists() else 0
            if have < size:
                _fetch(http, url, part, have, size, report)
            if md5_of(part) != expected:
                part.unlink()
                raise RuntimeError(
                    "The downloaded file failed its MD5 check; run again."
                )
            part.replace(target)
        report(f"{target.name}: {size:,} bytes, MD5 verified")
    return target, url, boundary


def _fetch(http, url: str, part: Path, have: int, size: int, report: Report) -> None:
    extra = {"Range": f"bytes={have}-"} if have else {}
    with http.stream("GET", url, headers=extra) as response:
        response.raise_for_status()
        resumed = response.status_code == 206
        done, step = (have if resumed else 0), size // 10
        report(f"downloading {url} from byte {done:,} of {size:,}")
        with part.open("ab" if resumed else "wb") as out:
            for chunk in response.iter_bytes(1 << 20):
                out.write(chunk)
                if done // step != (done + len(chunk)) // step:
                    report(f"  {done + len(chunk):,} bytes")
                done += len(chunk)


def data_timestamp(path: Path) -> str | None:
    """When the OpenStreetMap data in the file was last updated, from its header."""
    reader = osmium.io.Reader(str(path), osmium.osm.osm_entity_bits.NOTHING)
    try:
        return reader.header().get("osmosis_replication_timestamp") or None
    finally:
        reader.close()


def _bbox_centre(points: Iterator) -> tuple[float, float] | None:
    lats, lons = [], []
    for node in points:
        if node.location.valid():
            lats.append(node.location.lat)
            lons.append(node.location.lon)
    if not lats:
        return None
    return (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2


def _position(obj) -> tuple[str, float, float] | None:
    """("node/1", lat, lon) for a node, way or multipolygon relation."""
    if obj.is_node():
        if not obj.location.valid():
            return None
        return f"node/{obj.id}", obj.location.lat, obj.location.lon
    if obj.is_way():
        centre = _bbox_centre(iter(obj.nodes))
        return (f"way/{obj.id}", *centre) if centre else None
    if obj.is_area() and not obj.from_way():  # closed ways were handled as ways
        centre = _bbox_centre(n for ring in obj.outer_rings() for n in ring)
        return (f"relation/{obj.orig_id()}", *centre) if centre else None
    return None


def read_extract(path: Path, scratch: Path) -> Iterator[tuple[str, float, float, dict]]:
    """Every object that is in an app category, is a named place or street, or has a postal
    code."""
    keys = {k for k, _ in categories.OSM_PAIRS} | {"place", "addr:postcode"}
    keys |= {"shop"}  # a vague shop tag can still be named as a trade
    wanted = osmium.filter.KeyFilter(*keys)
    stream = (
        osmium.FileProcessor(str(path))
        .with_locations(f"sparse_file_array,{scratch / 'nodes.idx'}")
        .with_areas(wanted)
        .with_filter(osmium.filter.KeyFilter(*keys, "highway"))
    )
    for obj in stream:
        if "highway" in obj.tags and "name" not in obj.tags:
            if obj.tags["highway"] != "bus_stop":
                continue
        where = _position(obj)
        if where:
            yield (*where, dict(obj.tags))


class _Writer:
    """Batches rows into the database and keeps the postal-code averages."""

    def __init__(self, db: Session, dataset: GeoDataset, report: Report):
        self.db, self.dataset, self.report = db, dataset, report
        self.places: list[dict] = []
        self.names: list[dict] = []
        self.postcodes: dict[str, list[float]] = {}
        self.streets: dict[str, list[list]] = {}

    def add(self, ref: str, lat: float, lon: float, tags: dict[str, str]) -> None:
        found = categories.classify(tags)
        by_name = categories.classify_by_name(tags, found)
        if found or by_name:
            kept = {k: tags[k][:200] for k in KEPT_TAGS if k in tags}
            if by_name:
                kept["match"] = "name"
            found += by_name
            for category in found:
                self.places.append(
                    {
                        "dataset_id": self.dataset.id,
                        "osm_ref": ref,
                        "category": category,
                        "lat": lat,
                        "lon": lon,
                        "tags": kept,
                    }
                )
        kind = tags.get("place")
        if kind in local.PLACE_RANK:
            self._add_names(kind, lat, lon, tags)
        if ref.startswith("way/") and "highway" in tags and tags.get("name"):
            self._add_street(tags.get("name:en") or tags["name"], lat, lon)
        code = re.sub(r"\s", "", tags.get("addr:postcode", ""))
        if re.fullmatch(r"[1-9]\d{5}", code):
            total = self.postcodes.setdefault(code, [0.0, 0.0, 0])
            total[0] += lat
            total[1] += lon
            total[2] += 1
        if len(self.places) >= _BATCH:
            self.flush()

    def _add_street(self, name: str, lat: float, lon: float) -> None:
        """A street is mapped as many short ways: join those within about a kilometre."""
        pieces = self.streets.setdefault(local.name_key(name), [])
        for piece in pieces:
            _, slat, slon, n = piece
            if abs(slat / n - lat) < 0.01 and abs(slon / n - lon) < 0.01:
                piece[1:] = [slat + lat, slon + lon, n + 1]
                return
        pieces.append([name[:200], lat, lon, 1])

    def _add_names(self, kind: str, lat: float, lon: float, tags: dict) -> None:
        shown = tags.get("name:en") or tags.get("name")
        if not shown:
            return
        spellings = [shown, tags.get("name", "")]
        for key in ("alt_name", "old_name", "alt_name:en"):
            spellings += tags.get(key, "").split(";")
        for name_key in {local.name_key(s) for s in spellings if s.strip()}:
            if name_key:
                self.names.append(self._name(kind, shown[:200], name_key, lat, lon, 0))

    def _name(self, kind, name, key, lat, lon, addresses) -> dict:
        return {
            "dataset_id": self.dataset.id,
            "kind": kind,
            "name": name,
            "name_key": key,
            "lat": lat,
            "lon": lon,
            "addresses": addresses,
        }

    def flush(self) -> None:
        if self.places:
            self.db.execute(insert(GeoPlace), self.places)
            self.dataset.place_count += len(self.places)
        if self.names:
            self.db.execute(insert(GeoName), self.names)
            self.dataset.name_count += len(self.names)
        before = self.dataset.place_count - len(self.places)
        if before // 100_000 != self.dataset.place_count // 100_000:
            self.report(f"  {self.dataset.place_count:,} places written")
        self.places, self.names = [], []
        self.db.commit()

    def finish(self) -> None:
        for key, pieces in self.streets.items():
            if not key:
                continue
            self.names += [
                self._name("street", name, key, lat / n, lon / n, 0)
                for name, lat, lon, n in pieces
            ]
            if len(self.names) >= _BATCH:
                self.flush()
        for code, (lat, lon, count) in self.postcodes.items():
            self.names.append(
                self._name("postcode", code, code, lat / count, lon / count, count)
            )
        self.flush()


def _remove(db: Session, ids: list[uuid.UUID]) -> None:
    for model in (GeoPlace, GeoName):
        db.execute(delete(model).where(model.dataset_id.in_(ids)))
    db.execute(delete(GeoDataset).where(GeoDataset.id.in_(ids)))
    db.commit()


def clear_abandoned(db: Session, provider: str, report: Report) -> None:
    abandoned = db.scalars(
        select(GeoDataset.id).where(
            GeoDataset.status == "importing", GeoDataset.provider == provider
        )
    ).all()
    if abandoned:
        report("Clearing an import that did not finish.")
        _remove(db, list(abandoned))


def insert_places(
    db: Session, dataset: GeoDataset, places: list[dict], report: Report
) -> None:
    """Write places given with a `categories` list, one row for each category."""
    rows = [
        {
            "dataset_id": dataset.id,
            "category": category,
            **{k: v for k, v in place.items() if k != "categories"},
        }
        for place in places
        for category in place["categories"]
    ]
    if rows:
        db.execute(insert(GeoPlace), rows)
    before = dataset.place_count
    dataset.place_count += len(rows)
    if before // 100_000 != dataset.place_count // 100_000:
        report(f"  {dataset.place_count:,} places written")
    db.commit()


def activate(db: Session, dataset: GeoDataset) -> GeoDataset:
    """Switch searches to a finished import and remove the one it replaces."""
    if not dataset.place_count:
        _remove(db, [dataset.id])
        raise RuntimeError("Nothing to import was found in that file.")
    old = db.scalars(
        select(GeoDataset).where(
            GeoDataset.status == "active", GeoDataset.provider == dataset.provider
        )
    ).all()
    for previous in old:
        previous.status = "superseded"
    dataset.status = "active"
    dataset.finished_at = utcnow()
    db.commit()
    if old:
        _remove(db, [d.id for d in old])
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("ANALYZE geo_places, geo_names"))
        db.commit()
    return dataset


def import_extract(
    db: Session,
    path: Path,
    boundary: str,
    source_url: str,
    force: bool = False,
    report: Report = print,
) -> GeoDataset:
    """Import a downloaded extract and switch searches over to it."""
    digest = md5_of(path)
    current = local.active_dataset(db)
    if current and current.md5 == digest and not force:
        report("This file is already imported; nothing to do.")
        return current
    clear_abandoned(db, local.OPENSTREETMAP, report)
    dataset = GeoDataset(
        id=uuid.uuid4(),
        provider=local.OPENSTREETMAP,
        name=path.name,
        source_url=source_url,
        licence=LICENCE,
        attribution=ATTRIBUTION,
        file_bytes=path.stat().st_size,
        md5=digest,
        data_as_of=data_timestamp(path),
        boundary=parse_boundary(boundary),
        status="importing",
        place_count=0,
        name_count=0,
        started_at=utcnow(),
    )
    db.add(dataset)
    db.commit()
    writer = _Writer(db, dataset, report)
    with tempfile.TemporaryDirectory(
        dir=path.parent, ignore_cleanup_errors=True
    ) as tmp:
        for ref, lat, lon, tags in read_extract(path, Path(tmp)):
            writer.add(ref, lat, lon, tags)
        writer.finish()
    return activate(db, dataset)


def only_one_at_a_time(connection) -> bool:
    """Hold a PostgreSQL advisory lock for the life of `connection`."""
    if connection.dialect.name != "postgresql":
        return True
    got = connection.execute(text(f"SELECT pg_try_advisory_lock({_LOCK_ID})"))
    return bool(got.scalar())
