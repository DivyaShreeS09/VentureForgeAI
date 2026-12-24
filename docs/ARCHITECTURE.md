# Architecture

## Runtime flow

The React/Vite client starts at `frontend/src/main.tsx`. Its routes cover the landing page, sign-in and account, idea submission, live analysis status, results and history, ventures with their assistant and planning workspaces, and the network; `/new/evidence` redirects to the combined form for saved bookmarks. `services/api.ts` is the typed API client. Contexts provide the interface language, the signed-in person and analysis submission.

FastAPI starts at `backend/app/main.py`. `api/v1/router.py` registers accounts, ventures and analyses, industry preview, taxonomy, health and status, the assistant and memory, planning, location, research, design, execution, network, voice and basemap routes. Startup reconciliation releases analyses left RUNNING by a stopped process. The diagram below is the saved-analysis path.

```mermaid
flowchart LR
    UI[React frontend] --> API[FastAPI routes]
    API --> Service[Analysis service]
    Service --> Graph[Fixed analysis pipeline]
    Graph --> ML[Classifier and historical outcome models]
    Graph --> Rules[Finance, evidence and domain functions]
    Graph --> AI[Optional validated Ollama output]
    Service --> DB[(PostgreSQL)]
    DB --> Progress[Polling and server-sent events]
    Progress --> UI
```

The service launches a local background thread and persists each workflow delta. The pipeline (`PIPELINE` in `analysis/orchestrator.py`, an ordered list of steps; LangGraph was removed because the flow is a straight line with one branch) has no autonomous planner or multi-agent conversation. It validates input, classifies industry, resolves positioning, optionally builds a provider-authored profile, assesses funding, predicts applicable historical outcomes, calculates revenue and builds market/competitor/persona/business-model outputs. Planning, evidence checks and evaluation follow. Mentor interpretation, expanded ideas, strategic opportunities and the business plan feed decisions, causal explanation and counterfactual scenarios before terminal persistence. Invalid input follows a short failure/persistence path. Synchronous and streaming execution share one graph.

Legacy trace labels and JSON/database fields such as `judge_summary`, `student3_outputs`, `decision_synthesis` and `output_quality_gate` remain compatible. Internal module and schema class names use ordinary responsibilities instead. All 13 earlier Alembic revision IDs are retained; 0014 adds accounts, 0015 persistent rate limits and 0016 the assistant tables. ORM metadata now matches the migrations' timezone-aware timestamps and both analysis indexes, including the partial unique RUNNING-per-startup index.

## Analysis module classification

All 52 former `agents` modules remain ordinary functions or schemas under `app/analysis`; the package initializer is excluded from this count. Moving them is not evidence of deleting 52 independent agents. Actual autonomous agents before and after: zero.

| Classification | Modules | Decision |
| --- | --- | --- |
| Workflow controller/nodes | `orchestrator`, `nodes`, `ai_orchestration` | REWRITE naming/documentation; keep the shared execution graph |
| Schemas | `state`, `mentor_schemas` | KEEP typed state and contracts |
| Provider review/validation boundaries | `competitor_reviewer`, `idea_expansion_reviewer`, `mentor_reviewer`, `positioning_reviewer`, `strategic_opportunity_reviewer`, `venture_profile` | KEEP distinct response contracts and safety filters; optional provider tasks, not independent agents |
| Knowledge sources | `industry_knowledge_packs`, `regulatory_context`, `startup_benchmark` | KEEP provenance and limitations; Ollama has no live search grounding |
| Evidence, hypotheses and explanation services | `causal_reasoning`, `confidence_engine`, `contradiction_engine`, `counterfactual_simulation`, `decisions`, `evidence_ledger`, `explanations`, `hypothesis_engine`, `hypothesis_set`, `venture_frame` | KEEP used reasoning; separate probabilities, evidence confidence and scenarios |
| Validators | `consistency_audit`, `knowledge_audit`, `validation` | MERGE repeated tokenization mechanism; KEEP distinct validation rules |
| Domain/planning services | `business_model`, `competitors`, `competitor_intelligence`, `feature_intelligence`, `founder_guidance`, `founder_intelligence`, `go_to_market_intelligence`, `idea_expansion`, `market`, `personas`, `planning`, `pricing_intelligence`, `strategic_opportunity`, `venture_positioning` | KEEP runtime consumers and deterministic calculations; rename misleading agent/student labels |
| Reporting utilities | `assessment`, `business_plan`, `evaluation`, `founder_dashboard`, `founder_report`, `mentor_synthesis` | KEEP different output contracts; no duplicate competing scoring system was introduced |
| Shared labels/vocabulary | `confidence_tier`, `founder_stage`, `stage_labels`, `vocabulary` | KEEP shared terminology; MERGE tokenization with caller-specific stopwords |

`business_plan` composes practical execution/money/operating-scope guidance, including the serialized `location_intelligence` block that feeds customer-discovery and sourcing text; it is unrelated to the retired geographic endpoint. `mentor_synthesis` reconciles the assessment and domain outputs. `founder_report` composes tagged reporting sections; `founder_intelligence` derives blind spots, funding-stage and investor questions. `strategic_opportunity` supplies explicitly labelled adjacent opportunities. `planning` handles segments, action ranking, risk, growth and pitch slides. These are different consumers/contracts, not interchangeable agent implementations.

The competitor baseline, five-bucket intelligence and optional provider review serve different roles. Numeric evidence confidence and symbolic provenance tiers must not be merged. Reviewers share provider resolution, prompt builders and response caching while preserving their section-specific validators. A failed unified request can still fall back to individual requests; bounded retries/model fallback remain for compatibility and can increase latency.

## Conversational assistant

A separate path from the analysis workflow. `api/v1/assistant.py` exposes ventures' memory, conversations, a streamed `POST /conversations/{id}/messages`, `POST .../cancel` and tool approvals. `app/assistant/` holds the logic.

```mermaid
flowchart LR
    UI[Assistant page] -->|SSE| Route[assistant routes]
    Route --> Gate[current_user + venture access]
    Gate --> Turn[chat.run_turn]
    Turn --> Extract[extraction: facts with quotes]
    Extract --> Memory[(venture_facts, versioned)]
    Turn --> Prompt[prompt: rules + memory + summary + recent messages]
    Prompt --> Ollama[Local Ollama stream]
    Ollama --> Tools[typed tool registry]
    Tools --> Finance[analysis/finance.py]
    Tools --> Memory
    Turn --> Messages[(conversations, messages)]
```

A turn runs: extract facts from the user's message, validate and write them, build the prompt within a token budget, stream the reply, run at most two rounds of tool calls, save the message. One semaphore admits one turn at a time (a single GPU); waiting turns time out as "busy". Cancel and a dropped connection save the partial text as cancelled. The model never touches the database: memory writes go through `memory.py`, which owns provenance and versioning, and tools go through a registry that validates arguments, checks access and requires approval for destructive actions. Memory is separate from the analysis tables; the assistant reads a venture's latest completed analysis through the `venture_analysis_summary` tool, but memory and analysis do not otherwise feed each other.

### Orchestration

`app/assistant/orchestrator.py` is the layer between a message and the model. The six capabilities are named sets of tools with a status, not agents:

| Capability | Built | Tools | Existing code behind it |
| --- | --- | --- | --- |
| Strategy | yes | `venture_analysis_summary` (runs before the answer) | saved analysis: `analysis/mentor_synthesis`, `planning`, `strategic_opportunity`, `founder_report` |
| Finance | yes | `money_statement` (run by the turn itself, never offered to the model), `saved_plans`, `break_even`, `monthly_revenue_scenario`, `plan_finances` | `analysis/finance.py`, `analysis/financial_model.py` |
| Research | yes | `area_evidence`, `search_publications` | `geo/`, `research/`, `analysis/location_evidence.py` |
| Design | yes | `saved_design`, `design_layout`, `edit_design` | `analysis/design_*.py` |
| Network | yes | `network_overview`, `network_matches` | `analysis/network.py`, `services/network.py` |
| Execution | yes | `execution_overview`, `edit_execution` | `analysis/execution.py` |

A turn: extract facts -> note what a correction made out of date (adapt) -> route (one small enum-constrained model call) -> plan (the capabilities, the allowed tools, the capabilities that are not built) -> run the plan's read-only tools -> answer with at most two further tool rounds, offering and accepting only the plan's tools -> check money figures in the reply -> persist. If routing is unusable, every working tool is allowed and the plan says so. A `RunRecorder` writes one `assistant_runs` row per turn (plan, ordered steps, notes, status) as it goes and streams each step to the client; at startup, runs still marked running are closed as interrupted. Turns execute inside the request, so a restart ends a turn rather than resuming it; there is no background job queue.

The saved-analysis workflow above is not yet reorganized under these capabilities, and overlapping reviewers and wrappers remain.

## Discovery and what a venture needs

- `schemas/discovery.py` defines the seven answers as codes and refuses contradictions. They are stored in the venture's `market_evidence`, so no table was added; ventures saved earlier keep their old fields and open in the same page.
- `analysis/discovery.py` turns answers into words with a standing (confirmed, preference, open), into the older evidence fields and into memory facts. "Not sure" gives no value. "Under" an amount gives no lower figure. Knowing investors is a contact, never money.
- `analysis/nature.py` reads the description once with the local model: what is made, sold or bought, whether there is a place and whether customers visit it. The founder's answers win over the reading, and the reading wins over the keyword archetypes. If none of them says anything, nothing is recommended and every workspace is offered equally.
- `services/guidance.py` combines both into the suggested next steps and fitting workspaces used by the home page, overview, blueprint, studios, launch plan, checkup and assistant (`GET /startups/{id}/guide`).
- Changing an answer rewrites only the facts it set. Facts corrected elsewhere are kept.

## Sums in a message: the ledger

When a message holds the figures of a sum, the model does not calculate. `assistant/money.py` asks it only to label each figure (income, cost, money in hand, target; per sale, day, week, month, year or once; how many). Code then checks the labels before anything is added up: every figure in the message must have a place, no amount may be used more often than it was given, and none may come from nowhere. A failed check is sent back at most twice; if it still fails, the person is asked about that figure and no total is shown. `analysis/ledger.py` does the arithmetic and writes an itemised statement. A plain sum in English is answered with that statement alone; otherwise the model writes around it and any total of its own is removed. A cost whose period nobody stated is shown with both answers, and costs already on record but not in the question are named. A sum the user called imaginary, or asked by a viewer, is not remembered.

## Market, finance and research tools (Phase 4)

Pure, deterministic computation lives in `analysis/`: `financial_model.py` (capital, break-even, cash-flow scenarios, sensitivity, fit-to-budget), `procurement.py` (option comparison, finance lines) and `location_evidence.py` (distance, profiles, relative comparison with adjustable weights). Network and cache access lives elsewhere so the maths can be tested without it: `geo/` (category whitelist, Nominatim and Overpass client with mirror cooldown), `research/openalex.py`, and `services/source_cache.py`, which holds the shared error type, throttle, PostgreSQL cache (`source_cache` table) and HTTP factory. `services/documents.py` stores versioned finance, procurement and saved-location documents (`venture_documents`, unique on venture, kind, key and version); `services/planning.py` and `services/location.py` assemble views. REST routes are in `api/v1/{planning,location,research}.py`; the assistant reaches the same functions through `plan_finances`, `saved_plans`, `area_evidence` and `search_publications`, so numbers come from one place.

Every location result carries its source, `data_as_of`, a stale flag and a note that counts of mapped places are not demand, footfall, rent or sales. Comparison scores are relative to the compared areas only. When a provider fails, the user gets an explanation and nothing is written to venture memory.

### Research tools, evidence and role homes

`research/patents.py` reads patent documents from Europe PMC (abstracts republished from the European Patent Office; only the search words are sent). A document's stage (application, granted, utility model, or not stated) is derived from its country and kind code, and anything ambiguous is reported as not stated. Coverage is mainly life sciences, health, food and chemistry, so an empty result proves nothing. `analysis/readiness.py` works out a technology readiness level from ticked criteria plus attached evidence; it is arithmetic over the person's statements, not a certification. Both sit behind `api/v1/research.py` with the publication search and share its cache, throttle and failure vocabulary.

`services/evidence.py` stores private evidence files in the `venture_evidence` table (migration 0022). The type is decided from the file's contents and must agree with its ending; HTML, SVG, scripts and macro-enabled Office files are refused, names are stripped of paths, and downloads are always attachments with `nosniff` and a sandbox policy. Access follows the venture (viewers read, editors add, the owner or uploader deletes). A founder can approve a snapshot of finance figures and chosen files for one published summary; an investor opens it only through an accepted expression of interest, and archiving the summary ends access.

`services/role_home.py` builds each role's home page from saved records into one shape of titled sections, so a single React page (`pages/HomePage.tsx`) shows all six roles. Nothing is generated: an empty section says what would fill it.

## Design studio (Phase 5)

A scene is plain data in metres (`analysis/design_scene.py`): room, objects, doors and windows. The server owns the rules (bounds, overlap, door clearance, walkable passage) and every change from a model is a typed operation checked before it is applied. Layouts come from deterministic recipes (`analysis/design_layouts.py`); the model only fills in a brief or a list of operations, and a size the person typed is read by code. Positions the model invents for new objects are discarded.

Scenes and pending suggestions are versioned `venture_documents` (no migration). A suggestion is saved only when approved, and approval fails if the saved scene changed. The browser (`frontend/src/components/design/`) holds edits with undo and redo until Save, draws them with React Three Fiber or an SVG floor plan, and repeats only the overlap and bounds maths, tested against the same cases as the server. The 3D libraries load only when the studio opens.

Product design uses the same document, proposal and approval flow (`services/design_modes.py`). A product is a tree of parts (`analysis/design_product.py`): box, cylinder, sphere or cone, sized by numbers or formulas over named parameters. A part is either placed by an offset or mated to a face of its parent, so resizing or turning one part keeps what is mated to it in contact. The local model does not place anything: it proposes kinds of parts, what each is attached to, which side, a pattern (corners, left and right, a row) and a joint, and code builds the parts, repeats children with every copy of their parent, and fits stated overall sizes only when the person wrote them. A request that does not name a physical object returns a question and draws nothing. Checks name geometric and bookkeeping problems, including a part that touches nothing; they say nothing about strength, safety or manufacturability. The browser repeats the placement maths and is tested against cases the server writes (`frontend/tests/design/product-cases.json`).

## Public data services

Calls go through `services/source_cache.py`: a PostgreSQL cache, a minimum interval, one fetch for identical requests made together, and a pause with growing length after repeated failures. Publication search falls back from OpenAlex to Crossref; patent search uses Europe PMC only, and when it fails the answer says nothing was searched and links to official patent search pages.

## ML and persistence

`backend/app/ml` serves the trusted classifier v3, historical success predictor v1 and customer-segmentation artifact. Industry text preprocessing is imported from `ml/src/features/build_features.py` by both training and inference. Funding readiness and revenue scenarios are deterministic calculations, not learned models. Optional retrieval is disabled by default; research utilities remain reproducible but are not a required serving path.

PostgreSQL is authoritative for startups, analyses, progress and correction histories. SQLite test fixtures use the same ORM metadata, including the partial unique index. PostgreSQL is the only database server (MongoDB support was removed). Accounts (`users`, `auth_sessions`, `audit_events`) and venture sharing (`venture_members`, `startups.owner_id`) arrive in migration 0014. `app/api/deps.py` is the single authentication/CSRF/authorization gate; conversations, messages and versioned venture facts (migration 0016) follow the same ownership rules; `services/auth_service.py` and `services/sharing_service.py` hold the rules.

## Retained size

Several modules exceed 400 lines and some functions exceed 50, mostly curated domain text, rules and report assembly covered by scenario tests. They were reviewed and not split into artificial small modules. Measurements are in [project state](PROJECT_STATE.md).

## Network, execution, voice and offline map

Network (migration 0021, `models/network.py`) is separate from venture data: a venture becomes visible to another account only through a founder-written summary or an explicit share. Execution is one versioned `venture_documents` entry per venture, changed by typed operations that are validated before they are applied; the assistant can only propose them.

Speech-to-text runs `scripts/stt_worker.py` in its own virtual environment as a subprocess on the CPU, one clip at a time, so the web process carries no speech libraries. Read-aloud is the browser's local voices.

`scripts/geo_import.py` fills two local datasets, OpenStreetMap places and names (`geo/ingest.py`) and Overture Maps business listings (`geo/overture.py`); migration 0023 records which provider each came from. `geo/local.py` searches both together and keeps one entry when both list the same business.

When a message asks to change a saved design, `orchestrator.edit_saved_design` sends it to the matching editor tool (`edit_design`, `edit_product`, `edit_software`). The tool drafts operations for the studio's own validator and the reply is written from the result, so it cannot claim a change that was refused.

`scripts/build_basemap.py` turns the OpenStreetMap extract into a compressed GeoJSON file for one area; the map draws from it when every searched point is inside, and otherwise loads public tiles.
