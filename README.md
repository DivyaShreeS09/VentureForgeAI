<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/src/assets/brand/emblem-dark.webp" />
  <img src="frontend/src/assets/brand/emblem-light.webp" alt="VentureForgeAI emblem" width="220" />
</picture>

# VentureForgeAI

**Imagine. Engineer. Venture Beyond.**

A workspace for turning a business idea into a researched, designed, costed and scheduled plan.

[Features](#strongest-capabilities) · [Architecture](#system-architecture) · [Run locally](#local-development) · [Deployment](docs/DEPLOYMENT.md) · [Screenshots](docs/SHOWCASE.md)

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![React and TypeScript](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![MIT licence](https://img.shields.io/badge/Licence-MIT-C9A227)

</div>

| Dark | Light |
|---|---|
| ![Landing page, dark theme](docs/screenshots/landing-dark.jpg) | ![Landing page, light theme](docs/screenshots/landing.jpg) |

## The problem

Starting something means making linked decisions across tools that do not talk to each other: where the customers are, what the space and equipment cost, whether the numbers work, who to ask for help, and what to do on Monday. Changing one answer quietly breaks the others.

## The solution

VentureForgeAI keeps those decisions in one workspace that can run entirely on your own computer. An AI assistant remembers the venture, reads real evidence (mapped places, publications, patent documents, your own files), drafts plans and designs, and waits for your approval before anything is saved. Arithmetic is done by code, never by the model, and every claim says whether it is evidence, something you said, a prediction or an assumption.

It is not built around a list of industries. Seven questions, answered mostly by choosing, and a short description are enough to work out what a venture involves: a place, a product, software, goods to buy, or several at once. The workspaces, advice and next steps follow from that, "Not sure yet" is always an answer, and nothing is locked or assumed.

## Strongest capabilities

| | |
|---|---|
| **Discovery that adapts** | Seven steps with conditional follow-ups, saved as you go, then an editable summary that separates what you confirmed, what you would like, what is estimated and what is still open. The answers set the suggested next steps, the workspaces shown first, the studio that opens, the areas to compare, the budget check, the launch goals and the assistant's context, and can be changed at any time. |
| **Assistant with memory** | Answers greetings and simple questions in a sentence or two, states saved facts from memory, and does not start a business analysis unless asked. Six capabilities (strategy, research, finance, design, network, execution) chosen per question and combined when needed. Hypotheticals are not saved as facts; a calculation will not run on numbers you never gave; guesses are labelled assumptions. |
| **Strategy to action** | Drafts target customer, offer, differentiation, channels and cheap experiments from the venture's memory, keeps text you already wrote, and turns them into pitch sections and experiments you approve. |
| **Offline location intelligence** | 490,165 OpenStreetMap places and 718,774 Overture Maps business listings for southern India, searched on your computer. Ask for "clothing shops near Pondy Bazaar, T. Nagar" and get names, addresses where recorded, distances, a map and the source and date of each listing. No listings is reported as a gap in the data, never as a market opportunity, and counts are never presented as demand. |
| **One workspace per venture** | Overview, Research, Design studio, Finance, Network and Launch plan. The overview shows the concept, the next step and the checkup findings; procurement, the market map and evidence sit inside Finance and Research. Figures, the procurement list and the roadmap export as CSV, and procurement items can become launch-plan tasks you confirm. |
| **Three design studios** | Full-width editors. Physical spaces (drag handles to resize, raise and turn objects, and a first-person walk-through), connected-part products (with separately editable variants compared side by side) and software prototypes, all editable by hand or by asking the assistant, versioned and linked to procurement. Concept geometry, not manufacturing CAD. |
| **Research and evidence** | Publications, patent documents (Europe PMC), a technology readiness self-assessment and private evidence files. |
| **Venture checkup** | A rule-based review of the venture's own saved records: funding gap, planned volume against break-even, cash in the cautious case, margin, overdue tasks, evidence, procurement and design. It makes no score or success prediction and says where nothing is recorded yet. |
| **Finance and execution** | Deterministic break-even and cash-flow scenarios; a task board, milestones, risks and actual-versus-plan tracking. |
| **Light and dark themes** | Celestial Platinum and Obsidian Gold, or follow the system setting; the choice is remembered. Pages, maps, charts and editors support both, and motion stops when the system asks for reduced motion. |
| **Six role homes** | Founder, collaborator, researcher, mentor, investor and supplier each see their own records, with founder-approved investor packs and privacy preserved. |

| Role | Primary purpose |
|---|---|
| Founder | Own a venture; see waiting requests, mentor feedback to act on, approved funding summaries and saved suppliers. |
| Collaborator | Open opportunities, collaboration requests, shared ventures and assigned tasks. |
| Researcher | Research profile and publications, matching opportunities, research requests. |
| Mentor | Mentorship requests, view-only venture reviews, and what became of the feedback. |
| Investor | Founder-approved summaries, expressions of interest, and only what the founder chose to share. |
| Supplier | Listings, quotation requests and accepted quotes. |

## Product tour

<table>
<tr><td width="50%"><img src="docs/screenshots/assistant.jpg" alt="The assistant listing clothing shops near Pondy Bazaar, T. Nagar, Chennai" /><br/><sub><b>Assistant</b>: mapped businesses with distance and source</sub></td>
<td width="50%"><img src="docs/screenshots/location.jpg" alt="Mapped competitors and customer sources around an area" /><br/><sub><b>Market and location</b> evidence with sources</sub></td></tr>
<tr><td><img src="docs/screenshots/finance.jpg" alt="Break-even and three cash-flow scenarios" /><br/><sub><b>Finance</b> scenarios</sub></td>
<td><img src="docs/screenshots/execution.jpg" alt="A task board by status" /><br/><sub><b>Execution</b> board</sub></td></tr>
<tr><td><img src="docs/screenshots/product-design.jpg" alt="A connected-parts desk lamp" /><br/><sub><b>Product design</b>: connected parts, concept geometry</sub></td>
<td><img src="docs/screenshots/home-founder.jpg" alt="The founder home" /><br/><sub><b>Founder home</b></sub></td></tr>
</table>

All screenshots use clearly labelled sample records; the gallery shows both themes. The full gallery is in [docs/SHOWCASE.md](docs/SHOWCASE.md).

## System architecture

VentureForgeAI uses a modular application architecture rather than separate services for every AI capability. PostgreSQL holds persistent application state; Ollama provides local inference. Numerical calculations, authorization and data validation remain application responsibilities.

```mermaid
flowchart TD
    U[React and TypeScript workspaces] <-->|HTTP and server-sent events| A[FastAPI]
    U --> V[Three.js editors and prototype views]
    V --> AS[Licensed 3D assets served with the frontend]
    A --> P[Authentication and venture permissions]
    P --> W[Workspace routes]
    P --> O[Assistant]
    P --> I[Idea analysis pipeline]
    O --> T[Typed, checked tools]
    I --> ML[scikit-learn models]
    subgraph S [Domain services]
        D[Strategy, research and evidence, design, finance, procurement, network, execution, role homes]
    end
    W --> D
    T --> D
    I --> D
    O <--> L[Local Ollama]
    I <--> L
    W <-->|drafts for review| L
    D --> DB[(PostgreSQL: records, versions, private evidence files)]
    D --> GEO[Local OpenStreetMap places and Overture listings]
    D --> EXT[OpenAlex, Crossref, Europe PMC, Nominatim, Overpass]
    W --> STT[Local speech worker]
```

The diagram describes logical responsibilities, not a separate deployment unit for each domain.

## AI orchestration

Each message is routed to the capabilities it needs, which limits the tools the model may call. Explicit cues for research or finance are added to whatever the model chose, so a strategy request cannot suppress them, and the plan runs in dependency order (research, then finance, then strategy, design, execution, network) with the results combined into one answer.

Tool inputs are validated against each tool's schema. When arguments are empty or malformed, the model gets one schema-constrained repair attempt, and a refused design brief gets one corrected retry; after that the assistant explains instead of looping. Calculators refuse numbers the user never supplied, replies are checked so money figures and web addresses trace to the user, a calculation or a source, and an empty model answer becomes an explicit error rather than silence. Changes to saved plans and designs are proposals the user approves; facts are saved only when the user states them, and what-if figures are checked for and kept out of memory.

```mermaid
sequenceDiagram
    actor User
    participant UI as Workspace
    participant API as Backend
    participant DB as PostgreSQL
    participant AI as Ollama
    User->>UI: Request a change
    UI->>API: Send request and venture context
    API->>DB: Check access and load saved context
    API->>AI: Request structured interpretation
    AI-->>API: Proposed action
    API->>API: Validate tool input and permissions
    API->>DB: Store the pending proposal
    API-->>UI: Return proposal for review
    User->>UI: Approve
    UI->>API: Submit approval
    API->>API: Recheck authorization and version
    API->>DB: Save validated changes
    API-->>UI: Return updated record
```

The approval sequence illustrates consequential editable plans; read-only questions do not require the same approval step.

## Integrated startup workflow

```mermaid
flowchart LR
    A[Idea or existing business] --> B[Context and assumptions]
    B --> C[Market, research and patent evidence]
    C --> D[Strategy, design and finance]
    D --> E[Review and approval]
    E --> F[Procurement and milestones]
    F --> G[Track actual results]
    G --> B
```

```mermaid
flowchart TD
    A[Answer seven questions] --> B[See what the venture involves]
    B --> C[Design the space, product or software it needs]
    C --> D[Review what must be bought]
    D --> E[Approve procurement changes]
    E --> F[Calculate costs and break-even]
    F --> G[Approve launch milestones]
    G --> H[Track progress and actuals]
    H -->|Revise assumptions| C
```

A venture skips the steps it does not need: an online service is not sent to a floor plan or a shopping list.

## Technology stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend | Python, FastAPI, SQLAlchemy, Alembic |
| Database | PostgreSQL |
| AI | Ollama with Qwen3 8B locally; Cloudflare Workers AI (Gemma 4 26B) in the hosted version |
| Machine learning | scikit-learn and deterministic analytical methods |
| 3D | Three.js (React Three Fiber) editors, GLB assets |
| Geography | OpenStreetMap, Overture Maps, PostgreSQL spatial indexing, MapLibre |
| Speech | faster-whisper, run locally |
| Development | Docker, Git, Node.js 22, Python 3.12 |
| Verification | pytest, frontend tests and Chrome browser journeys |

## Engineering validation

Local results on December 24, 2026.

| Check | Result |
|---|---:|
| Backend, ML and integration tests (Windows) | 2,044 passed; 1 skipped (needs an absent reference dataset) |
| Frontend tests, lint, type check and production build | 412 passed; clean |
| Browser journeys in Chrome: discovery, accounts, planning, design, studios, network, roles, scenarios, assistant | All passed |
| Voice clip, offline map with other hosts blocked, language layout at phone width | Passed |
| API in a Linux container limited to 512 MB, one full analysis | Passed; 276 MB peak |
| Real-model assistant, 40 regression scenarios | 40/40 |
| Newest unseen set of 30 scenarios, first run | 25/30 (83%): below the 90% target |
| Critical scenarios within that set | 13/16: below the 100% target |

The browser journeys and model scenarios ran just before the hosted-AI option was added, against the local model. Each unseen set was written before it was run and counts as unseen only once; earlier sets scored 80% to 87%. Treat 80% to 90% as the honest range for new requests to an 8B local model, and check any "what is left" answer against the finance page. The scenarios and harness are in `scripts/`; model evaluation is in `ml/ML_AUDIT.md`. These are developer-reported results, not independent certification.

### Local performance

| Measurement | Result |
|---|---:|
| Assistant reply, 40 regression scenarios (median / slowest) | 13 s / 66 s |
| 3D rooms of 9 to 22 objects, RTX 5060 | 105 to 142 FPS |
| 3D scene of 110 / 220 mixed objects, RTX 5060 | 118 / 55 FPS |
| 3D scene of 110 / 220 mixed objects, integrated Intel graphics | 85 / 68 FPS |
| Main script, compressed | 122 kB |
| Production page, first paint (December 22 build) | 0.16 s (landing), 0.12 s (sign-in) |
| Landing page on integrated Intel graphics, scrolling / at rest | 133 / 91 to 102 FPS, no layout shift |
| Imported OpenStreetMap places / searchable names | 490,165 / 217,143 |
| Imported Overture business listings | 718,774 |
| Median local place search, 500 m / 1.5 km / 5 km | 3.5 / 4.1 / 8.4 ms |

Geographic timings measure local database queries, not complete browser requests. Search timings are medians of 20 queries around one point in Chennai for three kinds of place. Except for the import counts and the script size, these measurements are from the December 22 build; search was timed before the business listings were added. 3D was measured with Windows in its Silent power mode and the language model loaded in graphics memory, on a 144 Hz display; an earlier run under other conditions reached 144 FPS throughout. The offline browser scenario refused external connections rather than physically disconnecting the machine.

## Local development

Requirements: Git, Python 3.12, Node.js 22, npm, PostgreSQL (Docker recommended) and Ollama. The tested development machine has approximately 16 GB RAM and an RTX 5060 Laptop GPU. This is a reference configuration, not a measured minimum requirement.

```bash
git clone https://github.com/DivyaShreeS09/VentureForgeAI.git
cd VentureForgeAI
ollama pull qwen3:8b
```

Commands are for Windows PowerShell, the tested platform, and run from the repository root unless a step changes directory.

**1. Database.** PostgreSQL 17 in Docker, bound to `127.0.0.1:55433`.

```powershell
docker compose up -d --wait postgres
```

**2. Local model.** Start Ollama (the desktop app, or `ollama serve`).

**3. Backend.**

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r requirements-dev.txt -r ml/requirements.txt
cd backend
Copy-Item .env.example .env
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The defaults in `.env.example` work locally. The committed database password is a development placeholder; to change it, set `POSTGRES_PASSWORD` and `DATABASE_URL` together before the database volume is first created.

**4. Frontend**, in a second terminal with Node 22 active.

```powershell
cd frontend
Copy-Item .env.example .env
npm ci
npm run dev
```

Open http://localhost:5173 and create an account. API documentation is at http://127.0.0.1:8000/docs.

**5. Offline geographic data (optional).** The import downloads about 560 MB of OpenStreetMap data from Geofabrik, then reads Overture's business listings online. It took about 35 minutes on the development machine while other work was running. `--only map` or `--only listings` imports one of them, and `--status` shows what is loaded. The second command builds the Chennai street map; use the file name that the import saved.

```powershell
backend/.venv/Scripts/python.exe scripts/geo_import.py
backend/.venv/Scripts/python.exe scripts/build_basemap.py backend/.local/geo/<extract>.osm.pbf
```

**6. Speech-to-text (optional).** A one-time download of about 500 MB.

```powershell
py -3.12 backend/scripts/voice_setup.py
```

### Tests

```powershell
$env:APP_ENV='test'; $env:AI_REASONING_MODE='deterministic'; $env:DISABLE_EXTERNAL_AI='true'
backend/.venv/Scripts/python.exe -m pytest backend/tests -c backend/pytest.ini --basetemp="$env:TEMP/vfai-backend"
backend/.venv/Scripts/python.exe -m pytest ml/tests tests/integration --basetemp="$env:TEMP/vfai-ml"
backend/.venv/Scripts/python.exe -m ruff check backend/app ml/src
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

Browser journeys are in `frontend/e2e/`; each file states what it needs on its first lines.

Keep credentials outside Git. Local inference requires the Ollama service and downloaded model. Initial model and geographic data preparation require network access and disk space. Do not expose the local model service directly to the public internet.

## Project organization

| Directory | Responsibility |
|---|---|
| `backend/` | API, domain logic, persistence and backend tests |
| `frontend/` | User interfaces, design tools and browser tests |
| `ml/` | Model training, evaluation and provenance |
| `scripts/` | Setup and data preparation utilities |
| `docs/` | Architecture, deployment, project state, security and attribution |

See [Architecture](docs/ARCHITECTURE.md), [Project state](docs/PROJECT_STATE.md) and [Security](docs/SECURITY.md) for implementation details and limitations.

## Security and responsible use

The application uses authenticated sessions, venture membership checks, scoped permissions and validated operations. Saved proposals require review where consequential changes are involved. Evidence files are stored privately, never served as static files, and are downloaded only by people with access to the venture; investors see only what a founder approved. Local security testing is not a substitute for independent review.

Market evidence can be incomplete or outdated. Financial projections depend on assumptions. Legal and business guidance is informational. No startup outcome, investment return or funding decision is guaranteed.

## Current scope

| Capability | Status |
|---|---|
| Core planning, design, collaboration and execution | Locally implemented and exercised |
| Offline geographic search | Southern India index; Chennai offline basemap. Small shops missing from both sources are not found |
| Accessibility information | Reported only where OpenStreetMap records it; an area is never labelled accessible |
| Research | Publications from OpenAlex or Crossref; patent documents from Europe PMC, which covers mainly life sciences, health, food and chemistry; readiness is a self-assessment, not certification |
| Product design | Concept geometry from simple shapes, not manufacturing CAD; unusual products need manual correction |
| Evidence files | Private, checked by content, size and type; not virus-scanned |
| Voice | English recognition tested; Hindi and Tamil recognition weak; read-aloud runs, listening review pending |
| Localization | English, Tamil, Hindi and Telugu interface strings; native review pending |
| Dynamic local translation | Model access pending |
| Image-to-3D | Experimental feasibility study; not a production generation feature |
| AR | WebXR preview with a 3D fallback; not yet tried on a phone |
| Hosted version | A demonstration on free plans, with the limits in [Deployment](docs/DEPLOYMENT.md); independent security review pending |

## Data and attribution

Geographic data: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the ODbL. Regional extracts are obtained from [Geofabrik](https://download.geofabrik.de/). Business listings: [Overture Maps Foundation](https://overturemaps.org/), under CDLA-Permissive-2.0, Apache-2.0 and CC0-1.0 by contributing source. Selected 3D assets are sourced from [Poly Haven](https://polyhaven.com/) under CC0; consult the asset manifest for individual sources.

See [Attribution](docs/ATTRIBUTION.md) for source, model and asset provenance. 

## Licence

The original code is under the [MIT licence](LICENSE). Data, models and 3D assets keep their own licences, and the brand artwork and films are not covered.

## Creator

**Divya Shree S** — Project creator and lead developer

B.E. Computer Science and Engineering (AI & ML)

[GitHub](https://github.com/DivyaShreeS09)

<div align="center">

**Build with context. Decide with evidence. Move forward with a plan.**

</div>
