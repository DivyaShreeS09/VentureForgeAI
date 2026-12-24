"""Download a small set of CC0 Poly Haven models for the Design Studio and shrink them.

Each model is fetched at 1k texture size, then optimised with gltf-transform (meshopt,
512 px WebP textures) into frontend/public/assets3d/models/<catalogue id>.glb. The manifest
records where every file came from and its size. Poly Haven content is CC0 1.0.
Run from the repository root: python scripts/fetch_design_assets.py
"""

import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

API = "https://api.polyhaven.com/files/"
AGENT = {"User-Agent": "VentureForgeAI-asset-fetch"}
OUT = Path(__file__).resolve().parents[1] / "frontend" / "public" / "assets3d"
MODELS = {
    "chair": "painted_wooden_chair_01",
    "school_chair": "SchoolChair_01",
    "school_desk": "SchoolDesk_01",
    "armchair": "modern_arm_chair_01",
    "stool": "metal_stool_01",
    "sofa": "sofa_02",
    "bench": "painted_wooden_bench",
    "table_round": "round_wooden_table_02",
    "meeting_table": "painted_wooden_table",
    "coffee_table": "modern_coffee_table_01",
    "desk": "metal_office_desk",
    "shelf_wall": "wooden_bookshelf_worn",
    "gondola": "wooden_display_shelves_01",
    "rack": "steel_frame_shelves_01",
    "cabinet": "drawer_cabinet",
    "plant": "potted_plant_02",
    "pendant_light": "modern_ceiling_lamp_01",
    "pos_terminal": "CashRegister_01",
    "drill_press": "old_drill_press",
    "tool_cart": "tool_cart",
    "crate": "wooden_crate_01",
    "fire_extinguisher": "korean_fire_extinguisher_01",
    "oven": "electric_stove",
    "range": "electric_stove",
    "workbench": "WoodenTable_03",
}


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers=AGENT)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def safe(name: str) -> str:
    if not re.fullmatch(r"[\w./-]+", name) or ".." in name:
        raise ValueError(f"unexpected file name {name}")
    return name


def fetch(asset: str, work: Path) -> Path:
    info = json.loads(get(API + asset))["gltf"]["1k"]["gltf"]
    main = work / safe(Path(info["url"]).name)
    main.write_bytes(get(info["url"]))
    for rel, part in info.get("include", {}).items():
        target = work / safe(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(get(part["url"]))
    return main


def optimise(source: Path, dest: Path) -> None:
    command = [
        "npx", "--yes", "@gltf-transform/cli@4", "optimize", str(source), str(dest),
        "--compress", "meshopt", "--texture-compress", "webp",
        "--texture-size", "512", "--simplify-error", "0.002",
    ]  # fmt: skip
    subprocess.run(command, check=True, shell=sys.platform == "win32")


def main() -> int:
    models = OUT / "models"
    models.mkdir(parents=True, exist_ok=True)
    files = []
    for key, asset in MODELS.items():
        work = OUT / "_work" / asset
        work.mkdir(parents=True, exist_ok=True)
        dest = models / f"{key}.glb"
        try:
            optimise(fetch(asset, work), dest)
        except Exception as exc:  # one failed model should not stop the rest
            print(f"skipped {asset}: {exc}")
            continue
        size = dest.stat().st_size
        files.append(
            {
                "kind": "model",
                "id": key,
                "asset": asset,
                "page": f"https://polyhaven.com/a/{asset}",
                "file": f"models/{key}.glb",
                "bytes": size,
            }
        )
        print(f"{key}: {size // 1024} KB")
    shutil.rmtree(OUT / "_work", ignore_errors=True)
    manifest = {"source": "Poly Haven", "licence": "CC0 1.0", "files": files}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
