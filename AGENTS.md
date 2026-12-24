# Engineering rules

- Keep changes scoped to the requested work. Preserve active public endpoints, database revision IDs and serialized fields unless an intentional change is documented. The retired geographic endpoint must remain absent; preserve the separate business-plan location guidance.
- Never commit environments, caches, private configuration or credentials.
- Use Python 3.12 and Node 22. Keep manifests and lockfiles consistent. Python formatting targets 88 columns; TypeScript targets 100 where practical. Review functions over 50 lines and modules over 400 lines without creating artificial layers merely to meet a number.
- Analysis workflow nodes and deterministic domain functions live in `backend/app/analysis`. Do not call every module an AI agent. Keep evidence confidence, model probabilities and categorical provenance distinct.
- Training and inference share preprocessing. Treat committed model artifacts as immutable baselines. Do not train over them or download large models during ordinary cleanup/tests.
- Automated tests must use deterministic mode, block provider networking and use isolated databases. Windows pytest runs need a fresh temporary `--basetemp` outside the repository.
- Ollama is the default inference provider and the only one used locally. The hosted provider (`AI_PROVIDER=hosted`) exists for the public deployment and must stay on a free plan. Never read or commit actual environment secrets. PostgreSQL is the only application database server.
- Preserve frontend accessibility, appearance, responsive behavior and language support when cleaning code. Keep API calculations authoritative on the backend; client calculators remain clearly labelled scenarios.
- Use focused behavioural tests during edits and complete suites at meaningful checkpoints. Do not weaken assertions, invent metrics, or add unconditional skips to make checks pass.
- Record meaningful decisions and actual verification in `docs/CLEANUP_REPORT.md`, kept short; maintain a concise `docs/PROJECT_STATE.md` checkpoint. Do not claim production readiness while ownership/authentication gaps remain.
- Do not push or deploy without a user request. Routine reversible edits and local verification do not require additional confirmation.
