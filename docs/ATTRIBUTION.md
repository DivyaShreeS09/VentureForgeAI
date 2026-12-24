# Attribution and provenance

VentureForgeAI is created and developed by DivyaShreeS09, with AI coding assistance (Claude Code). It grew from an earlier team project; DivyaShreeS09 states that they wrote its code, including commits made there from team members' accounts and laptops.

The original project code is under the [MIT licence](../LICENSE). It does not cover the third-party material below, which keeps its own terms, or the brand artwork and films.

## Data and assets

- Datasets and trained models: licences and provenance are in [ml/DATASETS.md](../ml/DATASETS.md), `ml/dataset_manifest.json`, the model cards and artifact metadata.
- Map data: © OpenStreetMap contributors, Open Database Licence 1.0; extract by Geofabrik.
- Street map: `backend/basemap/chennai.geojson.gz` is an extract of OpenStreetMap, © OpenStreetMap contributors, and is itself under the Open Database Licence 1.0.
- Business listings: Overture Maps Foundation, overturemaps.org, under CDLA-Permissive-2.0, Apache-2.0 and CC0-1.0 by contributing source. Each listing keeps the name of the source that contributed it. Downloaded by `scripts/geo_import.py`, not committed.
- 3D models in `frontend/public/assets3d/`: Poly Haven, CC0 1.0 (names and pages in `manifest.json`).
- Speech recognition: faster-whisper and OpenAI's Whisper weights (MIT), downloaded by `backend/scripts/voice_setup.py` and not committed. The speech benchmark used clips from Google's FLEURS dataset (CC BY 4.0), which are not in the repository.
- Patent documents: abstracts and bibliographic data republished by Europe PMC from the European Patent Office, fetched on request and cached; no patent text is committed.
- Publication metadata: OpenAlex (CC0) and Crossref.
- Brand artwork: the VF emblem (`frontend/src/assets/brand/`) and the favicon cut from it were supplied and approved by DivyaShreeS09 on 2026-12-24 as the project's logo; the tool or artist that made it is not recorded here. The light trails and backdrops are SVG and CSS. Four earlier raster images (two backgrounds, an emblem and a favicon) were removed from the application because their source could not be established; copies are kept outside the repository.
- Hero films and their stills (`frontend/src/assets/media/`, `frontend/public/social.jpg`): supplied by DivyaShreeS09 on 2026-12-24, made with an AI video tool whose mark is still visible in the frame. They are not covered by the MIT licence.
- Third-party packages remain under their own licences.
