"""The offline street map is served only to signed-in users and only for built areas."""

import gzip
import json

from app.api.v1 import basemap


def test_coverage_and_download(client, anonymous_client, monkeypatch, tmp_path):
    monkeypatch.setattr(basemap, "FOLDER", tmp_path)
    assert client.get("/api/v1/basemap").json() == {"areas": []}
    assert client.get("/api/v1/basemap/chennai").status_code == 404
    info = {"name": "chennai", "bbox": [80.0, 12.8, 80.3, 13.2], "source": "x.pbf"}
    (tmp_path / "chennai.json").write_text(
        json.dumps({**info, "attribution": "© OpenStreetMap contributors"}), "utf8"
    )
    with gzip.open(tmp_path / "chennai.geojson.gz", "wt", encoding="utf8") as out:
        json.dump({"type": "FeatureCollection", "features": []}, out)
    assert client.get("/api/v1/basemap").json()["areas"][0]["name"] == "chennai"
    served = client.get("/api/v1/basemap/chennai")
    assert served.json()["type"] == "FeatureCollection"
    assert client.get("/api/v1/basemap/..%2Fsecrets").status_code == 404
    assert anonymous_client.get("/api/v1/basemap/chennai").status_code == 401
