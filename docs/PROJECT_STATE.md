# Project state

What is implemented, how it was checked and what is still open. Last updated: 2026-12-29. The application is not declared production-ready; see [SECURITY.md](SECURITY.md). Decisions and fixed defects are in the [engineering record](CLEANUP_REPORT.md).

**Statuses:** Verified (run evidence named), Implemented but unverified, Partial, Blocked, Intentionally removed. "Browser" means installed Chrome against the real backend, PostgreSQL and, where a model is involved, Ollama `qwen3:8b`. "API tests" use a scripted model. The browser journeys are in `frontend/e2e/`.

## Acceptance matrix

### Foundation

| Requirement | Implemented | Files | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- | --- |
| Local-first, no paid service | Ollama and PostgreSQL; the hosted model is optional and used only by the public site | `backend/app/core/config.py` | Journeys with outside connections refused | Publication search, live geography and map tiles use free public services | Verified |
| MongoDB, the earlier cloud model provider, public translation, old location engine, LangGraph | Removed; business-plan location guidance kept | | Tests; search of tracked files | Some stored field names are kept so existing records load | Intentionally removed |
| Modular, simple source | Capability modules; repeated blocks reduced | `backend/app/analysis`, `assistant`, `services` | | Several large modules and long functions remain | Partial |
| Registration, login, sessions, recovery, CSRF, rate limits, account deletion | Yes | `api/v1/auth.py`, `services/auth_service.py` | Browser `auth-flow` 22/22; API tests | No email service; see SECURITY.md | Verified |
| Ownership, viewer and editor sharing | Yes | `services/sharing_service.py` | Browser journey A5; route sweep test | | Verified |
| Age safeguards for minors | Investor and supplier roles refused | `models/user.py` | API tests | Self-declared age | Implemented but unverified |
| PostgreSQL migrations | 0001 to 0023 | `backend/alembic` | `alembic check`: no drift; 0022 run on a fresh database and on an existing one with data, with downgrade and re-upgrade | | Verified |

### Discovery and fit to any venture

| Requirement | Files | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- |
| Seven questions with conditional fields, skip, edit, save, resume and an editable summary | `pages/IdeaSubmissionPage.tsx`, `discovery/`, `schemas/discovery.py` | `IdeaSubmissionPage.test.tsx`, `test_discovery.py`; browser in both themes and at phone width | Translations of the new text have no native review | Verified |
| Answers change next steps, workspaces, checkup, finance notes, location areas, launch goals and the assistant | `services/guidance.py`, `analysis/discovery.py` | `test_discovery.py`; ten ideas run with the real model | | Verified |
| Works for ideas outside any list | `analysis/nature.py` | Twenty unusual ideas in two sets with the real model; each was named in its own terms | The model's reading is an estimate and can suggest a workspace too many. Room layouts have nine recipes, with a general one for the rest | Verified |

### Six role experiences

All roles use one home page (`/home`, `frontend/src/pages/HomePage.tsx`) whose sections the server builds from saved records (`backend/app/services/role_home.py`). Roles still share the Network and the venture workspaces; permissions come from role rules in `analysis/network.py` and venture membership.

| Role | Implemented | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- |
| Founder | Ventures and plans saved, waiting requests and quotes, mentor feedback to act on, approved funding summaries, saved suppliers, export | Browser `roles-flow`; API tests | | Verified |
| Collaborator | Open opportunities, requests, shared ventures (view or edit), tasks assigned by name | `roles-flow`, `test_role_home.py` | Assignment matches the display name typed in a task; no team channel | Verified |
| Researcher | Profile and publications, opportunities ranked by shared expertise, research requests, shared ventures | `roles-flow`, `test_role_home.py` | No dedicated research-project record | Verified |
| Mentor | Requests, view-only ventures, feedback and whether the founder acted on it | `roles-flow`, API tests | No progress metrics beyond tasks and feedback | Verified |
| Investor | Founder-approved summaries; after acceptance, a founder-approved copy of finance figures and chosen files | `roles-flow`, API tests | No money handled; figures are the founder's assumptions | Verified |
| Supplier | Listings, quotation requests, quotes, accepted quotes that reached a procurement plan | `roles-flow`, journey A3 | Listings are unverified | Verified |

### Six assistant capabilities

Files: `backend/app/assistant/orchestrator.py`, `tools.py`, `chat.py`.

| Capability | Tools | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- |
| Strategy | Reads the saved idea analysis and drafts a strategy (customer, offer, differentiation, channels, experiments; guesses marked as assumptions; existing pitch text kept) as an approvable proposal | Unit tests; real model, 2026-12-18: a study cafe and a habit app produced approvable drafts | Model sometimes needs a retry; unseen-scenario coverage is small (two software and research cases checked by hand) | Verified (narrow) |
| Research | Area evidence, publication search | API tests; the assistant searched the map with the hosted model | Publication search through the assistant was not seen with the real model | Verified (narrow) |
| Design | Read, draft and edit a layout | Browser `design-flow` | Model choice and wording affect drafts | Verified |
| Finance | Saved plans, break-even, revenue range, plan finances, a finance change saved only on approval | Browser; live check 16/16 | | Verified |
| Network | Requests overview, matches | Browser `network-flow` | | Verified |
| Execution | Overview, drafted changes | Browser `network-flow`, journey A4 | | Verified |

### Assistant and memory

| Requirement | Files | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- |
| Conversation, streaming, cancel, resume an interrupted run | `assistant/chat.py` | Browser `assistant-flow` 19/19; API tests | Turns run inside the request; resume is started by the person | Verified |
| Venture memory with source, correction, history, deletion, isolation | `assistant/memory.py` | Live checks 16/16 and 7/7 after a restart | Extraction is a model decision | Verified |
| Honest behaviour with the model stopped | `assistant/llm.py` | Live check 7/7 | | Verified |
| Adaptive questions, skipping, beginner or experienced wording | `assistant/chat.py` | Controls exist; API tests | Quality of questioning not evaluated | Implemented but unverified |
| Export of a venture and memory | `api/v1/startups.py`, Ventures page | API tests; browser `roles-flow` | Evidence details are included, not the files | Verified |
| Evidence files | `services/evidence.py`, `components/evidence/` | `test_evidence.py` (types, sizes, macros, paths, roles, isolation, rate limit); browser `roles-flow` | Content sniffing, not a virus scan; stored in the database; 10 MB per file | Verified |

### Intelligence and planning

| Requirement | Files | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- |
| Idea analysis, plan, risks, growth | `analysis/` | API and ML tests; browser tour | Rules and templates; not validated on outcomes | Verified |
| Venture Blueprint: one document built from the saved records, with the basis of each statement, editable introduction, versions, print to PDF and text export | `services/blueprint.py`, `components/planning/Blueprint.tsx` | `test_blueprint.py`; browser; printed page viewed | Sentences written by the server are in English | Verified |
| Records that disagree are pointed out (a cost entered twice, a design and its purchase list, a budget told to the assistant) | `services/blueprint.py` | `test_blueprint.py` | Only these kinds of disagreement | Verified |
| Saved versions of every plan, newest first | `GET /history`, `pages/HistoryPage.tsx` | API tests; browser `auth-flow` | | Verified |
| Mapped places, area comparison, adjustable weights, saved searches (with delete) | `geo/`, `analysis/location_evidence.py` | Journeys, `planning-flow`, `roles-flow` | Southern India local data; no interface for competitor notes on saved searches | Verified |
| Offline street map | `scripts/build_basemap.py` | Browser `offline-map` | Chennai only | Verified |
| Travel and accessibility preferences in location search | `analysis/location_evidence.py`, `LocationPanel.tsx` | `test_location_api.py`; browser `roles-flow` | Straight-line distances; accessibility is reported from OpenStreetMap `wheelchair` tags, which few places carry, and an area is never called accessible | Verified |
| Publication search (OpenAlex, Crossref) | `research/` | Browser: real Crossref results | Needs internet | Verified |
| Patent documents | `research/patents.py` | `test_research.py`; real Europe PMC results in the browser | Europe PMC covers mainly life sciences, health, food and chemistry; stage is read from codes; no legal-status or freedom-to-operate view; no arXiv | Verified |
| Technology readiness 1 to 9 | `analysis/readiness.py`, `ReadinessPanel.tsx` | `test_research.py`; browser `roles-flow` | A self-assessment, not certification; evidence is not examined | Verified |
| Finance: break-even, scenarios, sensitivity, tax rate | `analysis/financial_model.py` | Browser and tests | The person's own figures | Verified |
| Procurement comparison; design to procurement to finance | `analysis/procurement.py` | Journeys A3, B7 | No price lookup | Verified |
| Readiness indicators | `analysis/evaluation.py`, `founder_dashboard.py` | Tests | Funding and launch readiness only, not the nine areas asked for. Stored with the analysis; the interface shows the rule-based checkup and no overall score | Partial |
| ML audit, model cards, provenance | `ml/` | Documents and hashes | Training data absent; metrics not reproduced | Partial |

### Design, AR, voice, language

| Requirement | Files | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- |
| Editable 3D space: add, move, resize, colour, doors, windows, measure, snap, undo, versions, collision and passage checks | `analysis/design_scene.py`, `components/design/` | Browser `design-flow` | No export of a physical layout; no code compliance | Verified |
| Licensed 3D assets | `frontend/public/assets3d/` | 22 Poly Haven CC0 models | Counters and several appliances are simple shapes | Partial |
| Product design and bill of materials | `analysis/design_product.py` | Browser `studios-flow`; `roles-flow` drafted a lamp, chair, cabinet, bottle, enclosure and bird feeder with the real model | Simple shapes only, concept geometry not CAD; the model arranges unusual products less well; no strength or manufacturing checks | Verified |
| Software screens and clickable prototype | `analysis/design_software.py` | Browser `studios-flow` | Wireframes | Verified |
| Image to 3D (TripoSR) | | Experiment measured | Not integrated | Partial |
| AR (WebXR) with 3D fallback | `components/design/ArPreview.tsx` | Desktop reports unsupported | Needs an ARCore phone over https | Blocked |
| Speech to text, editable, never auto-sent | `backend/scripts/stt_worker.py` | Browser `voice-flow` 5/5 | English only verified | Verified |
| Hindi and Tamil speech | same | FLEURS benchmark, word error 0.369 and 0.482 | Weak | Partial |
| Tanglish and Hinglish | | | No recordings to test with | Blocked |
| Read aloud | `components/assistant/Voice.tsx` | Speech engine reports completion | No listening check; no Tamil or Hindi voice installed | Partial |
| Interface in English, Hindi, Tamil, Telugu | `frontend/src/context/`, translations | `language-flow` at phone width | No native review; server text such as place categories stays English | Implemented but unverified |
| Local translation of free text | | | Gated model needs your acceptance of its terms | Blocked |

### Network, marketplace, execution

| Requirement | Files | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- |
| Profiles, matching by overlap without scores, requests, private messages | `services/network.py` | Browser and API tests | | Verified |
| Listings: search, filters, ownership, archive | `services/network.py` | Browser and API tests | Empty until people list | Verified |
| Blocking, reporting, moderation | `services/network.py` | API tests | Not driven in the browser | Implemented but unverified |
| Saved suppliers | `services/network.py`, `SuppliersTab.tsx` | `test_role_home.py`; browser `roles-flow` | Listings are labelled unverified; there is no verification process | Verified |
| Mentor feedback follow-up; investor review packs | `services/network.py` | `test_role_home.py`; browser `roles-flow` | | Verified |
| Tasks, milestones, dependencies, risks, actuals, experiments, decisions, feedback | `analysis/execution.py` | Journeys A1, A4 | | Verified |
| Legal pointers to official sources | `analysis/execution.py` | API tests | Not reviewed by a qualified person | Implemented but unverified |
| Editable pitch with Markdown export | `components/execution/ExecutionPanel.tsx` | Workspace tests | Exported file not checked; no slide or PDF deck | Implemented but unverified |
| Overview and Pitch & Funding as separate workspaces | | | Overview is its own workspace; the pitch is inside the launch plan | Partial |

### Quality and release

| Requirement | Evidence | Limitation | Status |
| --- | --- | --- | --- |
| Automated tests | Results below; GitHub Actions passes on Linux with Python 3.12 and Node 22 | | Verified |
| Security and privacy review | Route sweep (every route against signed-out, other-account, missing-token and foreign-origin callers), secret scan, dependency audits, evidence and investor-pack permission tests | No independent review | Partial |
| Accessibility | jest-axe checks, labelled controls in the page tour | No screen-reader or user test | Partial |
| Performance measurements | Below | One machine; no multi-user load test | Partial |
| Fresh install from documented commands | Empty folder, new environment and database; `npm ci` | Last run on Windows on 2026-12-22 | Verified |
| Public deployment | https://ventureforgeai-app.vercel.app; results below | Free plans; a demonstration, not a production service | Verified |

## Latest verification

2026-12-27, on the current code (one Windows laptop, not yet on the public site):

- 2,012 backend, ML and integration tests passed, 1 skipped (its reference dataset is absent). The five simultaneous-request tests ran against a real PostgreSQL server. Frontend: 327 tests, lint, type check and build. There are fewer frontend tests than on 2026-12-25 because the separate report page, its scores and the browser-stored history were removed with their tests.
- Browser journeys (accounts 22, network 14, studios 13, planning 14, discovery 9, roles 23, assistant 19): 114/114 steps. Several scripts still expected the earlier screens and were corrected; the corrections follow intended changes to wording and layout.
- Local model, 30 new unseen scenarios (`scripts/scenarios/unseen_22.json`): 27/30 by the automatic checks, 21/30 graded by hand, below the 90% target. Indian-language replies were useful in 2 of 6. Two code faults seen in that run were fixed afterwards and the set was not scored again.
- Screens viewed: both themes at desktop and phone width, light theme at tablet width. No sideways overflow or unnamed controls. The Blueprint's 8-page PDF was checked.
- Unfamiliar ventures in the studios: five products drafted with every named part; a pet salon and a cycle repair shop needed labelled stand-ins for equipment the library does not have, and their room layouts stay generic.

2026-12-25, on the version now public:

- Windows: 1,873 backend, 85 ML and 10 integration tests passed, 1 skipped. Frontend: 412 tests, lint, type check and build. GitHub Actions passed on Linux.
- Public site, in Chrome with temporary accounts that were deleted afterwards:
  - One venture from sign-up to launch plan, then sign-out and return at phone width in both themes: 13/13.
  - Accounts and isolation 22/22, planning 14/14, product and software studios 13/13.
  - Physical studio 28/29. The restaurant layout took 24 s; it takes 11 s since the fix.
  - Eight cross-workspace scenarios: six passed at first, and the two that failed at product drafting passed after the fix.
  - Hosted model: 12 new scenarios (money, Tamil, Hindi, Telugu, romanised Tamil, launch plan, location, what-ifs, honesty, app design). Ten passed at first and two on a second attempt.
  - With the daily AI allowance used up, the assistant and the studios say so, give the time it returns and invent nothing.
  - After 15 idle minutes the first request waits for the server to wake, and the page says so.
  - Of 28 stored places picked at random, 27 were found by the live search. The other is a bus stop merged with its twin of the same name.
- Local model, 2026-12-24: regression 40/40; newest unseen set 25/30, critical 13/16. The 90% and 100% targets are not met.
- Not run against the public site: the voice, offline map, assistant, language, network and roles journeys as complete runs. Mentor feedback, a supplier quotation and an investor request were each completed there.

## Performance (one laptop: i7-14650HX, 16 GB, RTX 5060 8 GB, 144 Hz)

| Measure | Result |
| --- | --- |
| Local place search, median of 20 (500 m / 1.5 km / 5 km) | 3.5 / 4.1 / 8.4 ms; one cold 5 km query took 237 ms |
| 3D rooms of 9 to 22 objects, RTX 5060 / integrated Intel graphics | 105 to 142 / 84 to 128 frames/s |
| 3D scene of 110 / 220 mixed objects, RTX 5060 | 118 / 55 frames/s |
| 3D scene of 110 / 220 mixed objects, integrated Intel graphics | 85 / 68 frames/s |
| 3D open to first frame / JS heap (development server) | 1.7 to 8.2 s / up to 154 MiB |
| Assistant reply, 40 regression scenarios (median / 90th percentile / slowest) | 13 / 28 / 66 s |
| Main script, compressed | 118 kB (191 kB before translations were loaded on demand) |
| Speech: 8 s clip to transcript, on the CPU | 4.4 s |
| Production page, first paint | 0.16 s (landing), 0.12 s (sign-in) |

3D and assistant figures are from 2026-12-22 with Windows in its Silent power mode and the language
model loaded (about 6 GB of graphics memory). A run on 2026-12-19 showed 144 frames/s throughout; the
conditions differed, so how much of the drop at 220 objects comes from the redesign is not known.

## Known limitations

- Still needed: translation model access (gated terms), Tanglish and Hinglish recordings,
  an ARCore phone for AR, Hindi and Tamil voices for read-aloud, native-speaker review of the
  translations, and an independent security review.
- Patent search covers mainly life sciences, health, food and chemistry; it shows published
  documents and their stage, not legal status, claims analysis or freedom to operate.
- Technology readiness is a self-assessment; evidence files are not examined.
- Product designs are concept geometry from simple shapes, not CAD. The local model draws
  familiar products better than unusual ones and can need manual correction.
- Accessibility is reported only where OpenStreetMap records it, which few places do.
- Shops missing from both OpenStreetMap and Overture are not found, and some listings are closed or misplaced. An empty result is reported as a gap in the data.
- Evidence files are stored in PostgreSQL (10 MB each) and checked by content, not scanned for
  viruses. Investor packs copy finance figures at approval time; later edits stay private.
- No email service (recovery uses a one-time code), a single free API instance, no load test.
- The logo's source file gives an emblem about 680 px wide, so very large displays would soften it.

## Funding, pitch deck and café fixes (28 Dec 2026, local branch)

- Finance records carry `opening_cash_confirmed`: a 0 counts as no funds only when confirmed, so
  earlier saved zeros read as "Funding not yet confirmed". Deck slides carry `written`.
- Research > Publications opens its own tab. Café layouts add planting when the description asks.
- Pitch decks show a design picture, money charts and milestone progress.
- Checked: related backend suites, frontend tests, build, founder journey. The full backend suite
  was not rerun after the funding change.

## Final correction, state at the preview (29 Dec 2026)

- Changes and their causes are in the [engineering record](CLEANUP_REPORT.md).
- Assistant, hosted model, first run on unseen questions: set 24 passed 20 of 24 automatic checks and
  about 14 to 15 of 24 when read; set 25 passed 10 of 16, and 16 of 16 answered the question. Replies
  took 17 to 76 s.
- New-account journeys through the interface: physical business, physical product and service
  finished; digital finished except its software draft, which took longer than the test waited on the
  local model. Research and marketplace were not completed.
- Put off so the computer can be used for other research, and **not passed**: the full suites on
  this build on Windows, the remaining journeys, new unseen assistant runs, role journeys, tablet and
  keyboard sweeps, load and memory measurements, and refreshed README screenshots.
