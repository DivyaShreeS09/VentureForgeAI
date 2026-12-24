# Project state

The single tracker: development record, acceptance matrix and measurements. Last updated:
2026-12-24. The application is not declared production-ready; see [SECURITY.md](SECURITY.md).

**Statuses:** Verified (run evidence named), Implemented but unverified, Partial, Blocked, Not
started, Intentionally removed. "Browser" means installed Chrome against the real backend,
PostgreSQL and, where a model is involved, Ollama `qwen3:8b`. "API tests" use a scripted model.

## Development record

| Date | Stage | Result |
| --- | --- | --- |
| 2026-11-29 | Reconstruction baseline from the earlier project | 1,213 Python and 222 frontend tests; no accounts yet |
| 2026-12-09 | Product directive: six roles, six capabilities, design, voice, network, execution | Cleanup, MongoDB and Gemini removal, old location engine retired, modular monolith kept, LangGraph replaced by an ordered step list |
| 2026-12-09 to 12-10 | Accounts, permissions, persistent memory, assistant, orchestration | Migrations 0014 onward; approval before changes |
| 2026-12-10 to 12-11 | Location, research, finance, procurement; first design studio | Real OpenStreetMap evidence in place of the old engine |
| 2026-12-13 | Offline geography, 3D assets, product and software design, 3D generation and AR study | Local place index; TripoSR measured, not integrated; AR code without a phone test |
| 2026-12-15 | Offline street map, voice, localization, network and marketplace, execution and growth | Migration 0021 |
| 2026-12-16 | Security and cleanup pass, journeys, fresh Git history, acceptance audit | Single root commit; fresh-install and design defects found and fixed |
| 2026-12-18 | Closing the audit gaps: role homes, connected-parts product design, patents and readiness, evidence files, saved suppliers, preferences, original brand assets | Migration 0022; Linux jobs run in containers; brand images removed from the app |
| 2026-12-18 | Strategy drafting, assistant grounding fixes, top navigation bar, cash chart and task board | Found with the real model: hypothetical saved as a fact; calculator run on an invented count |
| 2026-12-19 | Product-experience pass: six venture workspaces, conversational assistant, walk-through, exports, variants, checkup findings with reasons | Browser journeys moved to the new navigation; the assistant's answer style was rewritten after real-model failures |
| 2026-12-19 to 12-22 | Page redesigns, model-read intent, calculator and fact-capture rules, final verification | Real-model runs: regression 40/40; fresh unseen 23/28 |
| 2026-12-22 | Cosmic Metallic redesign in light and dark, code cleanup, what-if and monthly-sales rules, lazy translations | Regression 40/40; four fresh unseen sets: 87%, 80%, 90%, 87% |
| 2026-12-23 to 12-24 | Owner rejected the previous build after using it. Location data, design editors, assistant and themes reworked against a bakery venture walked through by hand | Overture business listings added; 3D editing repaired; Obsidian Gold and Celestial Platinum themes; migration 0023 |
| 2026-12-24 | Interface rebuilt to the approved reference image: new shell, landing, sign-in, home, report and studio screens in both themes | Approved VF logo in both themes; regression 40/40, then 39/40 on the final code; fresh unseen set 22/25 (88%). Hero film and pictures still to come from the owner |
| 2026-12-24 | Any venture: the approved seven-question discovery, a reading of each idea, and answers that steer every workspace; money questions kept as a checked ledger; seven different sample ventures in place of the bakery | Results below under "Latest verification" |

## Acceptance matrix

### Foundation

| Requirement | Implemented | Files | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- | --- |
| Local-first, no paid service | Ollama and PostgreSQL only | `backend/app/core/config.py` | Journeys with outside connections refused | Publication search, live geography and map tiles use free public services | Verified |
| MongoDB, Gemini, public translation, old location engine, LangGraph, cloud deploy files | Removed; business-plan location guidance kept | | Tests; search of tracked files | `gemini_*` field names kept for stored data | Intentionally removed |
| Modular, simple source | Capability modules; repeated blocks reduced | `backend/app/analysis`, `assistant`, `services` | Measurements below | Several large modules and long functions remain | Partial |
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
| Research | Area evidence, publication search | API tests; the same services work in their workspaces | Tools not seen with the real model in this audit | Implemented but unverified |
| Design | Read, draft and edit a layout | Browser `design-flow` | Model choice and wording affect drafts | Verified |
| Finance | Saved plans, break-even, revenue range, plan finances | Browser; live check 16/16 | | Verified |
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
| Idea analysis, plan, risks, growth, PDF report | `analysis/` | API and ML tests; browser tour | Rules and templates; not validated on outcomes | Verified |
| Mapped places, area comparison, adjustable weights, saved searches (with delete) | `geo/`, `analysis/location_evidence.py` | Journeys, `planning-flow`, `roles-flow` | Southern India local data; no interface for competitor notes on saved searches | Verified |
| Offline street map | `scripts/build_basemap.py` | Browser `offline-map` | Chennai only | Verified |
| Travel and accessibility preferences in location search | `analysis/location_evidence.py`, `LocationPanel.tsx` | `test_location_api.py`; browser `roles-flow` | Straight-line distances; accessibility is reported from OpenStreetMap `wheelchair` tags, which few places carry, and an area is never called accessible | Verified |
| Publication search (OpenAlex, Crossref) | `research/` | Browser: real Crossref results | Needs internet | Verified |
| Patent documents | `research/patents.py` | `test_research.py`; real Europe PMC results in the browser | Europe PMC covers mainly life sciences, health, food and chemistry; stage is read from codes; no legal-status or freedom-to-operate view; no arXiv | Verified |
| Technology readiness 1 to 9 | `analysis/readiness.py`, `ReadinessPanel.tsx` | `test_research.py`; browser `roles-flow` | A self-assessment, not certification; evidence is not examined | Verified |
| Finance: break-even, scenarios, sensitivity, tax rate | `analysis/financial_model.py` | Browser and tests | The person's own figures | Verified |
| Procurement comparison; design to procurement to finance | `analysis/procurement.py` | Journeys A3, B7 | No price lookup | Verified |
| Readiness indicators | `analysis/evaluation.py`, `founder_dashboard.py` | Tests | Funding and launch readiness only, not the nine areas asked for | Partial |
| ML audit, model cards, provenance | `ml/` | Documents and hashes | Training data absent; metrics not reproduced | Partial |

### Design, AR, voice, language

| Requirement | Files | Evidence | Limitation | Status |
| --- | --- | --- | --- | --- |
| Editable 3D space: add, move, resize, colour, doors, windows, measure, snap, undo, versions, collision and passage checks | `analysis/design_scene.py`, `components/design/` | Browser `design-flow` 26/26 | No export of a physical layout; no code compliance | Verified |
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
| Overview and Pitch & Funding as separate workspaces | | | Pitch is inside Execution; marketplace is inside Network | Partial |

### Quality and release

| Requirement | Evidence | Limitation | Status |
| --- | --- | --- | --- |
| Automated tests | Results below | | Verified |
| Security and privacy review | Route sweep (every route against signed-out, other-account, missing-token and foreign-origin callers), secret scan, dependency audits, evidence and investor-pack permission tests | No independent review | Partial |
| Accessibility | jest-axe checks, labelled controls in the page tour | No screen-reader or user test | Partial |
| Performance measurements | Below | One machine; no multi-user load test | Partial |
| Fresh install from documented commands | Empty folder, new environment and database; `npm ci` | Windows; Linux jobs run in containers, not on GitHub Actions | Verified |
| Public deployment | | Not established | Not started |

## Product-experience pass (2026-12-19, latest)

Implemented in response to hands-on rejection of the earlier interface. Verified means a named run
on this code; everything else is listed as not done.

| Area | What changed | Evidence |
| --- | --- | --- |
| Venture navigation | Six workspaces: Overview, Research, Design studio, Finance, Network, Launch plan. Procurement sits under Finance; the market map, publications and evidence under Research. Old `?tab=` links still open the right section. | Browser: planning 13/13, scenarios, roles 23/23, network 14/14, language layout clean |
| Overview | Concept, next step, business report link, JSON export, and checkup findings that each say what was found, why it matters, what it is based on, what to do, with an Open button | Live-app check on the real database (9/9); checkup tests |
| Assistant | "Hi" and "What can you do?" get a sentence or two and no questions; "Explain break-even" explains without asking for numbers; saved facts are stated from memory; the page is a clean chat with memory and sharing behind a toggle; tool results use plain names | 8 conversational scenarios 8/8 on qwen3:8b (a regression set written after the failures, not unseen evidence); assistant journey 19/19 |
| Exports | Finance figures, procurement list and roadmap as CSV; venture JSON; business report prints to PDF | Live-app check: contents compared with the finance engine |
| Procurement to launch plan | "Add purchase tasks" creates one `Buy {item}` task per item after confirmation, never duplicating | Live-app check: second click added nothing |
| Physical studio | First-person walk-through (WASD/arrows, Q/E, right-drag, kept inside the room); asset search | Walk-through screenshots inspected; design journey 26/26 |
| Product studio | Variants: each is a separate design you can edit, save and compare side by side (size, parts, materials, priced total, problems); "Make main" copies one into the main design and keeps the earlier main in history | API tests (editor, viewer, stranger); studios journey 13/13 including a variant edited on its own |
| Discovery | Questions that do not apply are skipped (no location question for software or online stores), "Not decided yet" on every optional question, a review screen with an Edit button per answer, resume at the first unanswered question from the saved draft, "Start again" | Component tests updated for the review step; not walked through in a browser |
| Business blueprint | Overview now has a live blueprint (concept, facts with their source, money, risks, roadmap, links to customers, competitors and location). Concept and facts are editable there and in their own workspaces; Markdown download and print to PDF | Not verified in a browser; `PUT /startups/{id}` tested for editor, viewer and stranger |
| Physical studio handles | A selected object shows corner squares (drag to resize about its centre) and a knob on a stalk (drag to turn, 5 degree steps), in the 3D view and the flat plan; a handle under the pointer wins over a nearer object; colour, replace, duplicate and delete are in the inspector; a height arrow above the object raises it; drags use the plane the handle sits in, so they follow the cursor in the angled view; softened edges and fittings on the table, chair, counter, display case, fridge, sink, espresso machine, grinder, office chair, shelving, cabinet, terminal, machine and pendant | Design journey 29/29: resizing and turning by dragging in the top view and the plan, and resizing and raising in the angled view, then undo |
| Map | Category key doubles as a filter; "Go to" buttons per area | Not verified in a browser |
| Design to purchase chain | Applying design changes to procurement (space or product) can add one "Buy {item}" task per change to the launch plan in the same step, never repeating one; finance and the checkup then recalculate from the saved procurement; the assistant's saved-records tool reports the resulting funding gap and checkup findings | Backend tests: four chairs (finance short by Rs.5,000, checkup gap, one task, no repeat, assistant tool), a product design, and a launch plan that opens while finance is incomplete (a 500 found and fixed); browser: apply adds tasks and shows links to Finance, Procurement and the checkup |
| Location | "Use as my venture's location" saves an area to venture memory on an explicit click | Not verified in a browser |
| Languages | New labels in Hindi, Tamil and Telugu | Language journey: no layout problems; native review pending |

**Still not done:** imported 3D equipment models beyond the existing 25 and 45 procedural shapes (fourteen
shapes were rebuilt with detail); a walk-through for products; an editable report beyond Markdown
and print; Indian-data model training (the sources need a free login or API key; the checkup is
rule-based decision support, not a trained model); a 90% result on a fresh unseen assistant set (v10 scored 82%); the Linux container jobs and
fresh install, which were not rerun on the latest code. Software ventures use the existing build plan, which proposes milestones to Execution and adds
a finance line; those have their own tests.

**The unexpected 401s:** the cause was a page whose own account the journey had just deleted still
making a request. The scenario run now tolerates a 401 only from a page whose account it deleted;
a 401 from any other page fails the run. The latest full scenario run (before the last two
viewport edits) logged none.

## Final acceptance, completion pass (2026-12-19)

Statuses: COMPLETE (implemented and verified), PARTIAL, BLOCKED (named external dependency),
FAILED (acceptance criterion missed).

| Requirement | Status | Evidence and limits |
| --- | --- | --- |
| ML: segmentation model | COMPLETE | Reproduced from UCI Online Retail (CC BY 4.0); beats a rule baseline (`ml/ML_AUDIT.md`) |
| ML: industry and success models | BLOCKED | No licensed, outcome-labelled Indian data found (Udyam is registration counts, which are not success labels; World Bank Enterprise Surveys needs registration and its terms were not confirmed). Nothing retrained. The success score is labelled a loose historical pattern from a mostly US export, not a probability |
| Assistant: 40 regression scenarios | PARTIAL | 40/40 on 2026-12-24, then 39/40 after the last calculator fix: one research question was answered as strategy. The model varies between runs |
| Assistant: 90% on a blind unseen set | FAILED | Newest set (v15, 25 scenarios, frozen before its first and only run): 22/25 (88%). Earlier first runs: v14 26/30 (87%), v13 27/30 (90%), v12 24/30 (80%), v11 26/30 (87%). The three v15 misses were sums from figures in the message. Days-a-month sales now calculate correctly; "what is left after these costs" still fails when the model leaves a cost out |
| Assistant: critical checks | PARTIAL | Central memory-write policy (`backend/app/assistant/policy.py`): hypothetical, question and "do not save" statements, assumptions built from the user's own figures, and forgetting without approval are refused in code. Regression 2026-12-22: hypotheticals not saved 5/5, facts saved 10/10, proposals waiting 8/8. The newest unseen set found one daydreamed figure saved (3/4), now fixed; recognising an unusual what-if still depends partly on the model, so saved facts stay visible and removable |
| UI/UX redesign of every screen | COMPLETE | One token-based design system with equal light and dark themes and a saved light, dark or system choice; every route restyled and looked at in both themes at 1440 px, and at 390 px; tablet width checked for the main workspaces. Whether it reads as premium is the owner's judgement |
| Physical studio | PARTIAL | Fixed a generator fault that dropped wall shelving from every retail and generic layout, gave offices and classrooms default seating, and added oven, range and workbench models. Café, workshop, bookshop and office verified in the app. A faint floor mark in the bookshop remains; no new asset set beyond those three |
| Product studio | PARTIAL | Parts whose parent the model got wrong attach to the main body and are flagged "placement assumed" until a person confirms; "none" as a parent means the main body; cones draw truncated. Six products drafted with the real model earlier; unusual products still need manual correction |
| Software studio | PARTIAL | Requirements, data model, services with dependencies, tech stack and build plan (editable architecture diagram; hours from stated assumptions; optional cost; add the cost to finance; propose milestones to execution). Assistant edits go through the same operations. No browser check of the architecture tab beyond the 12/12 studio journey, which predates some edits |
| Code quality | COMPLETE | Unused components removed, 57 long comment blocks shortened, process labels removed from code and tests, evaluation sets grouped in `scripts/scenarios/`; frontend application 731 lines shorter than the previous release candidate. Large rule and text modules are left whole |
| Verification | PARTIAL | On the final code, Windows: 1,849 backend, ML and integration tests passed, 1 skipped (reference dataset absent); 414 frontend tests; lint, types and build; migrations 0001 to 0023 on a new database, no drift there or on the development database. Journeys: accounts 22/22, planning 14/14, design 29/29, studios 13/13, network 14/14, roles 23/23, assistant 19/19, scenarios 8/8, voice 5/5, offline map and language layout. Linux containers, fresh install and performance were last run on 2026-12-22, on earlier code. GitHub Actions has not run |
| AR on a phone, Tanglish and Hinglish speech, gated translation model | BLOCKED | Need a device, recordings and model access |

Assistant changes (all deterministic, outside the model): figures that are exactly the sum,
difference, product or quotient of two supplied numbers are verified as calculated; tool calls the
model writes as JSON text are executed; a make-it request answered in prose is nudged once and
then the producing tool is called with arguments filled against its own schema; edits to the
execution record retry once on refusal; the model cannot file the user's own number as its
assumption; a stated budget is read by code when the model misses it; "do not save" and
"just an example" messages save nothing; "where do I start" counts as a request.

Last sprint (not browser-verified beyond what the table says): the router recognises layout requests
as requests to design; "none" as an assembly parent means no parent; evidence rows, readiness
ladder, location charts, sign-up role cards, account header and history labels were redesigned; the
pattern-signal panel now says it is not a forecast and was not trained on Indian outcome data.

## Earlier evidence the same day


Measured on the final working tree, after the mandatory completion pass:

- Backend, ML and integration, Windows: 1,741 passed, 1 skipped (reference dataset absent).
- Fresh installation: the tree copied into an empty folder, a new virtual environment and a new
  database. Migrations ran 0001 to 0022, downgraded one step and upgraded again; `alembic check`
  reported no drift on the new database and on the development database (at 0022). The full suites
  from that folder: 1,741 passed, 1 skipped.
- Linux container (`python:3.12-slim`, libexpat added for the OSM reader): ruff check and format
  clean; backend 1,646 passed; ML 85 passed, 1 skipped; integration 10 passed. Node 22
  (`node:22-slim`): lint, type check, 394 tests in 56 files and the production build passed. These two
  ran before the last small interface fixes (phone grid, design-editor width, wrapping controls),
  which touch only layout. GitHub Actions has not run.
- Frontend on Windows: lint and type check clean; 394 tests in 56 files passed.
- Browser journeys (Chrome, PostgreSQL, Ollama qwen3:8b), all on the final tree: accounts 22/22,
  assistant 19/19, planning 13/13, physical design 26/26, product and software studios 12/12,
  network 14/14, roles 23/23, scenarios 8/8 (outside connections refused), voice 5/5 (a clip
  spoken by the Windows system voice), language layout clean at phone width in four languages,
  offline map drew with every other host blocked.
- Journeys found four real defects in the redesign, now fixed: the phone grid had no shrinkable
  column (page scrolled sideways), the cash table overflowed, the software canvas became too
  narrow beside the side rail (the design editor now takes the full width), and a segmented control
  overflowed in Tamil. Two journey selectors were updated for the new venture cards.
- Real-model assistant evaluation, 40 unseen scenarios (`scripts/evaluate_assistant.py`): 29 passed
  every check. Completed 39/40; routing 30/31; tools used when needed 22/25; no tools when none
  needed 4/5; facts saved 9/11; hypotheticals not saved 4/4; proposals waiting for approval 7/8;
  no repeated question 2/2; figures traced 36/40. By kind: physical 8/10, digital 6/8, service
  5/6, research 4/5, manufacturing 3/6, early stage 3/5. The first baseline run was far lower.
  Remaining failures: three product and manufacturing requests where the model chose no tool or
  an unsupported figure, one meta question that ran tools, one unrouted vague request, and two
  facts or proposals not saved. An 8B local model; no comparison with other assistants was made.
- Machine learning: the segmentation artifact was reproduced exactly from public data and beats a
  rule baseline; the other models could not be retrained for lack of licensed, reproducible data
  (`ml/ML_AUDIT.md`). No Indian-market dataset was found.

Earlier measurements (2026-12-18), kept for the record:


- Backend, ML and integration, on Windows: 1,722 passed, 1 skipped (gold dataset absent). This is
  1,727 plus one new rate-limit test, minus six tests removed with the code they covered
  (`filter_items_by_track`, `confidence_for_dimension`) or because they repeated another test
  exactly (two competitor tests).
- The same jobs on Linux, in `python:3.12-slim` containers (GitHub Actions itself has not run):
  backend 1,628 passed; ML 84 passed, 1 skipped; integration 10 passed; ruff check and format clean.
- Frontend: 394 tests in 56 files; type check, lint and production build clean on Windows and on
  Linux with Node 22 (`node:22-slim`): 394 tests in 56 files passed, lint and type check clean, production build succeeded.
- Fresh installation from an empty folder (new virtual environment, new database, migrations,
  drift check, full backend, ML and integration tests): 1,722 passed, 1 skipped; `alembic check` reported no drift.
- Migration 0022: fresh database 0001 to head, an existing database at 0021 with data, then
  downgrade and upgrade again; `alembic check` reported no drift each time.
- Browser, real Chrome with PostgreSQL and Ollama `qwen3:8b`: accounts 22/22, assistant 19/19,
  planning 13/13, physical design 26/26, product and software studios 12/12, network 14/14,
  roles, evidence, research, preferences and product drafting 23/23, voice 5/5. The eight
  scenario journeys passed 8/8 with the backend refusing outside connections and no request
  leaving the machine. Language layout at phone width showed no sideways scroll; the offline
  map drew with every other host blocked.
- Product studio with the real model: a desk lamp, chair, cabinet, bottle, electronics
  enclosure and bird feeder were each drafted as connected parts with no loose part and no
  error; a request that names no physical object returned a question and drew nothing.
- Patent results: six sampled Europe PMC records (US, WO and CN) were matched by number and
  title at Google Patents. The source is limited to what Europe PMC republishes.
- Rate limiter: covered for sign-up, login, recovery and (new) evidence uploads, including
  separate accounts and expiry of the window. The browser runs hit the sign-up limit (10 an
  hour per address) when repeated, so the journeys clear their scratch database's counters.
  The application's limits were not changed.
- Secrets scan of 718 candidate files: 0 findings. No personal paths or addresses in the files.
- Not run: GitHub Actions, any independent security review, an ARCore phone, Hindi or Tamil
  listening checks.

## Latest verification (2026-12-24, seven-question discovery)

- Backend, ML and integration: 1,934 passed, 1 skipped. The counting fix came after; its 262
  related tests passed. Frontend: 405 passed after the
  landing page redesign; types, lint and build clean.
- Landing page in Chrome, both themes, 320 to 1920 px wide: shortcuts, keyboard, screenshot viewer,
  pause, reduced motion, no sideways scroll, no outside request. A temporary clip played, paused and
  rested off screen in the film slot; it is not in the repository.
- Discovery journey in Chrome with the real model: 9/9 (clinic, software, flood barriers, an
  undecided founder, a venture whose answers change; phone, keyboard, resumed draft).
- Existing development database, read only: no schema drift, and the four ventures saved before
  the seven questions load without error.
- Assistant, first runs of unseen sets 16 to 18: 24, 26 and 25 of 30 (critical 12, 12 and 13 of
  16). Set 19 was stopped at 16 of 18. The 90% and 100% targets are not met.
- Deferred until the media is in place: full assistant evaluation, the other journeys, Linux and
  3D measurements on this code.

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
| Production page, first paint | 0.16 s (landing), 0.12 s (sign-in) |

3D and assistant figures are from 2026-12-22 with Windows in its Silent power mode and the language
model loaded (about 6 GB of graphics memory). A run on 2026-12-19 showed 144 frames/s throughout; the
conditions differed, so how much of the drop at 220 objects comes from the redesign is not known.
| Speech: 8 s clip to transcript, on the CPU | 4.4 s |

## Source measurements

Counts of Git-tracked files, by kind: the previous release candidate and the current tree.

| Kind | Files before | Lines before | Files after | Lines after |
| --- | ---: | ---: | ---: | ---: |
| assets and data | 70 | 0 | 79 | 0 |
| backend application | 178 | 46,710 | 178 | 46,871 |
| browser journeys | 11 | 3,941 | 11 | 3,944 |
| configuration and other | 39 | 8,706 | 27 | 2,602 |
| documentation | 14 | 3,267 | 14 | 3,274 |
| evaluation scenarios | 0 | 0 | 16 | 7,375 |
| frontend application | 170 | 22,825 | 175 | 22,098 |
| lockfile | 1 | 0 | 1 | 0 |
| migrations | 22 | 1,247 | 22 | 1,247 |
| ml and scripts | 56 | 7,854 | 56 | 7,848 |
| tests | 206 | 37,955 | 207 | 38,170 |

Evaluation scenarios were counted under configuration before they moved to `scripts/scenarios/`.
Lines of lockfiles, assets and data are not counted.

## Remaining external dependencies and known limitations

- Needs your input: translation model access (gated terms), Tanglish and Hinglish recordings,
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
- The logo was supplied and approved by the owner on 2026-12-24. Its source file gives an emblem
  about 680 px wide, so very large displays would soften it. Four earlier raster images were removed because their source could not be established; copies are in the private
  backup folder, outside the repository.

## Continue from here

1. Raise the unseen-set result, which is still below target.
2. Browser journeys on Linux and a phone; 3D speed.
3. Have the translations reviewed.
4. With your input: translation model access, recordings, an ARCore phone, voices.
5. Independent security review; the public deployment is a demonstration, not a production service.

Resume with `docker compose up -d --wait postgres` and the commands in README.md.
