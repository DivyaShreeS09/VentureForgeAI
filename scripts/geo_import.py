"""Download and import the offline map data: OpenStreetMap, then Overture business listings.

Usage, from `backend`, with the database migrated:
    python ../scripts/geo_import.py                 # southern India
    python ../scripts/geo_import.py --status
    python ../scripts/geo_import.py --force         # re-import the same file
    python ../scripts/geo_import.py --only listings # only the Overture business listings

Running it again later picks up a newer extract and switches to it only when it is complete.
The download goes to backend/.local/geo (not tracked by git).
"""

import argparse
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.database.session import get_session_factory  # noqa: E402
from app.geo import ingest, local, overture  # noqa: E402


def say(message: str) -> None:
    print(message, flush=True)


def show_status(db) -> None:
    for provider in (local.OPENSTREETMAP, local.OVERTURE):
        d = local.active_dataset(db, provider)
        if d is None:
            say(f"{provider}: nothing imported.")
            continue
        say(
            f"{d.name}: {d.place_count:,} places, {d.name_count:,} names, "
            f"data as of {d.data_as_of}, imported {d.finished_at:%Y-%m-%d}. "
            f"{d.attribution}"
        )


def import_osm(db, args) -> None:
    path, url, boundary = ingest.download(args.region, args.folder, say)
    done = ingest.import_extract(db, path, boundary, url, args.force, say)
    say(
        f"{done.place_count:,} places and {done.name_count:,} names; "
        f"data as of {done.data_as_of}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--region", default="southern-zone", help="Geofabrik India zone"
    )
    parser.add_argument("--folder", type=Path, default=BACKEND / ".local" / "geo")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", choices=("map", "listings"))
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    factory = get_session_factory()
    with factory() as db:
        if args.status:
            show_status(db)
            return 0
        started = time.perf_counter()
        with db.get_bind().connect() as lock:
            if not ingest.only_one_at_a_time(lock):
                say("Another import is running.")
                return 1
            if args.only != "listings":
                import_osm(db, args)
            if args.only != "map":
                done = overture.import_places(db, say)
                say(f"{done.place_count:,} listings; release {done.md5}")
        say(f"finished in {time.perf_counter() - started:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
