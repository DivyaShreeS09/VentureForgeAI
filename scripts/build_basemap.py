"""Cut a small offline street map out of an already-downloaded OpenStreetMap extract.

    python scripts/build_basemap.py backend/.local/geo/southern-zone-261214.osm.pbf

Roads, rail, water, parks and locality names inside one bounding box (Chennai by default) are
written as compressed GeoJSON to backend/basemap/. The data is
© OpenStreetMap contributors, ODbL. No map tiles are downloaded from anyone."""

import argparse
import gzip
import json
import time
from pathlib import Path

import osmium

OUTPUT = Path(__file__).resolve().parents[1] / "backend" / "basemap"
# west, south, east, north
AREAS = {"chennai": (80.05, 12.80, 80.35, 13.25)}
MAJOR = {"motorway", "trunk", "primary", "secondary", "tertiary"}
MINOR = {"residential", "unclassified", "living_street", "pedestrian"}
PLACES = {"city", "town", "suburb", "neighbourhood"}


def layer_of(tags) -> str | None:
    highway = tags.get("highway", "").removesuffix("_link")
    if highway in MAJOR:
        return "major"
    if highway in MINOR:
        return "minor"
    if tags.get("railway") == "rail":
        return "rail"
    if tags.get("waterway") in ("river", "canal"):
        return "river"
    if tags.get("natural") in ("water", "coastline"):
        return "water"
    if tags.get("leisure") == "park":
        return "park"
    return None


def inside(box, lon: float, lat: float) -> bool:
    return box[0] <= lon <= box[2] and box[1] <= lat <= box[3]


def build(pbf: Path, name: str) -> dict:
    box = AREAS[name]
    features = []
    for item in osmium.FileProcessor(str(pbf)).with_locations():
        if item.is_node():
            place = item.tags.get("place")
            label = item.tags.get("name:en") or item.tags.get("name")
            if place in PLACES and label and inside(box, item.lon, item.lat):
                point = [round(item.lon, 5), round(item.lat, 5)]
                features.append(_feature("Point", point, "place", label))
            continue
        if not item.is_way():
            continue
        layer = layer_of(item.tags)
        if layer is None:
            continue
        line: list[list[float]] = []
        for node in item.nodes:
            if node.location.valid():
                point = [round(node.lon, 5), round(node.lat, 5)]
                if not line or line[-1] != point:
                    line.append(point)
        if len(line) < 2 or not any(inside(box, *p) for p in line):
            continue
        closed = len(line) > 3 and line[0] == line[-1]
        if layer in ("water", "park") and closed:
            features.append(_feature("Polygon", [line], layer))
        else:
            features.append(_feature("LineString", line, layer))
    return {"type": "FeatureCollection", "features": features}


def _feature(kind: str, coordinates, layer: str, name: str | None = None) -> dict:
    properties = {"layer": layer, **({"name": name} if name else {})}
    geometry = {"type": kind, "coordinates": coordinates}
    return {"type": "Feature", "properties": properties, "geometry": geometry}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pbf", type=Path)
    parser.add_argument("--area", choices=sorted(AREAS), default="chennai")
    args = parser.parse_args()
    started = time.time()
    collection = build(args.pbf, args.area)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    target = OUTPUT / f"{args.area}.geojson.gz"
    with gzip.open(target, "wt", encoding="utf8", compresslevel=6) as out:
        json.dump(collection, out, ensure_ascii=False, separators=(",", ":"))
    meta = {
        "name": args.area,
        "bbox": AREAS[args.area],
        "source": args.pbf.name,
        "features": len(collection["features"]),
        "bytes": target.stat().st_size,
        "seconds": round(time.time() - started),
        "attribution": "© OpenStreetMap contributors (ODbL)",
    }
    (OUTPUT / f"{args.area}.json").write_text(json.dumps(meta), encoding="utf8")
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
