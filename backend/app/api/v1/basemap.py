"""The offline street map built by scripts/build_basemap.py, if this computer has one."""

import json
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

from app.api.deps import current_user
from app.models.user import User

FOLDER = Path(__file__).resolve().parents[3] / "basemap"

router = APIRouter(prefix="/basemap", tags=["basemap"])


@router.get("")
def coverage(_: User = Depends(current_user)) -> dict:
    """Which areas have a street map here. Search coverage is wider and separate."""
    areas = []
    for meta in sorted(FOLDER.glob("*.json")):
        info = json.loads(meta.read_text(encoding="utf8"))
        areas.append({k: info[k] for k in ("name", "bbox", "source", "attribution")})
    return {"areas": areas}


@router.get("/{name}")
def street_map(name: str, _: User = Depends(current_user)) -> FileResponse:
    path = FOLDER / f"{name}.geojson.gz"
    if not re.fullmatch(r"[a-z]{2,30}", name) or not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No offline map for that area.")
    return FileResponse(
        path,
        media_type="application/geo+json",
        headers={"Content-Encoding": "gzip", "Cache-Control": "private, max-age=86400"},
    )
