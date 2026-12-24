# Machine learning

Three baseline artifacts are retained byte-for-byte: industry classifier v3, startup success predictor v1, and customer segmentation. SHA-256 values are in `docs/model-artifacts.json`. Serving code lives in `backend/app/ml`; deterministic finance and funding-readiness rules are separate from trained models.

Training, preprocessing, evaluation, calibration, leakage controls, corpus analysis and retrieval experiments live in `ml/src`. Training and serving now share `features/build_features.py`. `ml/tests` uses inline fixtures and temporary output; it does not replace baseline artifacts.

`requirements.txt` supplies the baseline scientific/test dependencies. `requirements-embeddings.txt` adds optional Torch and sentence-transformer experiments. Core inference and cache unit tests do not need these large packages. Scikit-learn is pinned to 1.9.0 to match the serialized artifacts; version warnings are not suppressed.

Raw, processed and gold datasets are absent from this repository. Historical evaluation metrics are preserved evidence, not results independently reproduced during cleanup. The real-dataset gold-exclusion test retains its existing conditional skip when those datasets are unavailable. The mentor prototype was omitted because its cases are already exercised through the real integration pipeline.

Keep `DATASETS.md`, `dataset_manifest.json`, `MODEL_CARDS.md`, `ML_AUDIT.md`, `CALIBRATION_DECISION.md` and `RERANKING_EXPERIMENT.md` as provenance and research records. They describe historical experiments; they do not mean optional retrieval is enabled. Historical startup outcomes are limited statistical estimates with applicability and timing/survivorship limitations, never guaranteed success probabilities for arbitrary new businesses.

No production model was trained or overwritten during reconstruction. Do not run training commands as part of application setup. Dataset downloading is an explicit, separately configured operation in `scripts/download_datasets.py`.
