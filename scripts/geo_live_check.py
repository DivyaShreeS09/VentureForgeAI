"""Live check of map searches against the imported extract and PostgreSQL.

Six unlike business types in cities of southern India run through the same code the API uses
(place search, nearby places, profiles, comparison) with every outgoing request made to fail,
so a result can only have come from this computer. Query times are then measured. With
`--online`, one search outside the covered region also tries the public services (it sends
only a place name and map categories).

Usage, from `backend`, after `python ../scripts/geo_import.py`:
    python ../scripts/geo_live_check.py [--online]
"""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.analysis.location_evidence import Signals  # noqa: E402
from app.database.session import get_session_factory  # noqa: E402
from app.geo import local  # noqa: E402
from app.geo.client import GeoError, PlaceQuery  # noqa: E402
from app.schemas.venture_plans import AreaSpec, LocationSearch  # noqa: E402
from app.services import location, source_cache  # noqa: E402

CASES = [
    (
        "cafe near a college (Chennai)",
        ["Adyar, Chennai, India", "Anna Nagar, Chennai, India"],
        Signals(
            competitors=["cafe"], demand=["college", "office"], access=["bus_stop"]
        ),
    ),
    (
        "coaching centre (Bengaluru)",
        ["Koramangala, Bengaluru, India", "Indiranagar, Bengaluru, India"],
        Signals(
            competitors=["tutoring"], demand=["school", "college"], access=["bus_stop"]
        ),
    ),
    (
        "gym (Coimbatore)",
        ["Peelamedu, Coimbatore, India", "R S Puram, Coimbatore, India"],
        Signals(competitors=["gym"], demand=["residential", "apartments", "office"]),
    ),
    (
        "pharmacy (Madurai)",
        ["Anna Nagar, Madurai, India", "K K Nagar, Madurai, India"],
        Signals(
            competitors=["pharmacy"],
            complements=["clinic", "hospital"],
            demand=["residential"],
        ),
    ),
    (
        "mobile repair shop (Hyderabad)",
        ["Ameerpet, Hyderabad, India", "Kukatpally, Hyderabad, India"],
        Signals(
            competitors=["mobile_phone"],
            demand=["college", "mall"],
            access=["rail_station"],
        ),
    ),
    (
        "pet clinic - not a hardcoded category (Kochi)",
        ["Edappally, Kochi, India", "Kakkanad, Kochi, India"],
        Signals(competitors=["veterinary"], demand=["residential", "apartments"]),
    ),
]


def _search(places, signals) -> LocationSearch:
    return LocationSearch(
        areas=[
            AreaSpec(label=p.split(",")[0], query=PlaceQuery(text=p)) for p in places
        ],
        radius_m=1500,
        signals=signals,
    )


def _no_network():
    raise AssertionError("a covered search tried to reach the network")


def _report(title: str, result: dict, took: float) -> None:
    print(f"\n## {title}  ({took:.2f}s)")
    for area in result["areas"]:
        roles = {r: v["count"] for r, v in area["profile"]["roles"].items()}
        cover = area["profile"]["coverage"]
        print(
            f"  {area['label']:<14} matched '{area['resolved']['matched'][:48]}' "
            f"counts={roles} found={cover['places_found']} named={cover['named_share']}"
        )
    for err in result["errors"]:
        print(f"  ERROR {err}")
    ranked = " > ".join(
        f"{a['label']} ({a['score']:+.2f})" for a in result["comparison"]["areas"]
    )
    print(f"  comparison: {ranked}")


def _latency(factory) -> None:
    centres = [
        (13.0067, 80.2570),
        (12.9352, 77.6245),
        (17.4375, 78.4483),
        (9.9312, 76.2673),
    ]
    wanted = ["cafe", "restaurant", "school", "residential", "bus_stop"]
    print("\nquery time for five categories (median / worst of 20):")
    with factory() as db:
        for radius in (500, 1500, 5000):
            times, sizes = [], []
            for lat, lon in centres * 5:
                started = time.perf_counter()
                _, rows, _ = local.places(db, lat, lon, radius, wanted)
                times.append((time.perf_counter() - started) * 1000)
                sizes.append(len(rows))
            print(
                f"  {radius:>5} m: {statistics.median(times):.1f} ms / {max(times):.1f} ms, "
                f"up to {max(sizes)} places"
            )


def main() -> int:
    factory = get_session_factory()
    with factory() as db:
        data = local.active_dataset(db)
        if data is None:
            print("Nothing is imported; run scripts/geo_import.py first.")
            return 1
        print(f"{data.name}: {data.place_count:,} places, data as of {data.data_as_of}")
    real_http, source_cache.new_http = source_cache.new_http, _no_network
    failures = 0
    for title, places, signals in CASES:
        started = time.perf_counter()
        try:
            with factory() as db:
                result = location.run_search(db, _search(places, signals))
        except (GeoError, AssertionError) as exc:
            failures += 1
            print(f"\n## {title}\n  FAILED: {exc}")
            continue
        _report(title, result, time.perf_counter() - started)
        failures += len(result["errors"])
    _latency(factory)
    source_cache.new_http = real_http
    if "--online" in sys.argv:
        print("\noutside the covered region (public services):")
        started = time.perf_counter()
        try:
            with factory() as db:
                result = location.run_search(
                    db, _search(["Kothrud, Pune, India"], Signals(competitors=["gym"]))
                )
            _report("gym (Pune)", result, time.perf_counter() - started)
        except GeoError as exc:
            print(f"  public service unavailable: {exc.kind}: {exc.message}")
    print(f"\ncovered-region failures: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
