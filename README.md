<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/src/assets/brand/emblem-dark.webp" />
  <img src="frontend/src/assets/brand/emblem-light.webp" alt="VentureForgeAI" width="200" />
</picture>

# VentureForgeAI

**Imagine. Engineer. Venture Beyond.**

**From the first idea to an executable venture.**

Research markets, engineer products, design spaces, validate finances and plan a launch — within one connected workspace.

[![Explore VentureForgeAI](https://img.shields.io/badge/Explore_VentureForgeAI-Launch_application-C9A227?style=for-the-badge)](https://ventureforgeai-app.vercel.app)

[Live application](https://ventureforgeai-app.vercel.app) · [Screenshot gallery](docs/SHOWCASE.md) · [Architecture](docs/ARCHITECTURE.md) · [Deployment](docs/DEPLOYMENT.md)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-C9A227)

</div>

| Obsidian Gold | Celestial Platinum |
| --- | --- |
| ![Dark theme](docs/screenshots/landing-dark.jpg) | ![Light theme](docs/screenshots/landing.jpg) |

## A connected venture workspace

A business plan is rarely a single document. A change in location affects costs; a change in design affects procurement; a change in budget affects the launch plan. VentureForgeAI keeps these decisions together: each venture has its own saved records, editable designs and calculations, and an assistant that can read them and propose changes, but cannot alter a plan or design until the founder approves.

It covers physical businesses, manufactured products, software, services and combinations of these.

<img src="docs/screenshots/home-founder.jpg" alt="Founder dashboard with the current venture, progress, workspaces, finance snapshot and assistant" width="100%" />

**Founder dashboard.** The current venture, its progress, every workspace and the latest saved figures. All dashboard content comes from saved records.

> **[Open the full screenshot gallery →](docs/SHOWCASE.md)**
> Every workspace, role, studio and theme, including phone layouts. All images show the running application with sample ventures. Mapped businesses are real records; prices and plans are illustrative.

## What it does

### Understand the venture

Discovery asks seven questions, answered mostly by choosing, and shows follow-ups only where they apply. Before anything is created, the founder sees what was understood, marked as confirmed, wished for or estimated, and can correct it. The result is an editable **blueprint** and an **overview** with next steps and a rule-based **checkup** of funding gaps, missing evidence and execution risks.

The **assistant** works from those records across strategy, finance, research, design, network and execution. It remembers confirmed facts together with the words they came from, keeps hypothetical figures out of that memory, and drafts tasks and design changes for review. Messages can also be dictated.

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/idea-summary.jpg" alt="Discovery summary separating confirmed answers from preferences and estimates" width="100%" /><br/><b>Discovery</b><br/>Each answer is marked as confirmed or wished for; the model's own reading is labelled an estimate.</td>
<td width="50%" valign="top"><img src="docs/screenshots/assistant.jpg" alt="Assistant listing mapped clothing shops with distance and source" width="100%" /><br/><b>Assistant</b><br/>An answer about local competitors, listing each shop with its distance and data source.</td>
</tr>
</table>

### Examine the market and the evidence

**Location** finds mapped competitors, customers, suppliers and transport around an address, and compares two areas side by side. **Research** searches scholarly publications and patent documents, and shows whether a patent record is a granted patent or only an application. **Technology readiness** is a structured self-assessment in which a level counts only when its criteria are ticked and evidence is attached. Supporting files stay in a private **evidence library**.

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/location-map.jpg" alt="Map of competitors and nearby places around Pondy Bazaar, Chennai" width="100%" /><br/><b>Location</b><br/>Businesses and nearby places within 1.5 km of a Chennai market, on an offline street map.</td>
<td width="50%" valign="top"><img src="docs/screenshots/publications.jpg" alt="Publication search results with authors, year and DOI" width="100%" /><br/><b>Research</b><br/>Publications with authors, year and DOI. The page states what the search does not prove.</td>
</tr>
</table>

### Design what will be built

Three studios share one approach: the assistant drafts, the founder edits by hand, and every saved version can be reopened.

- **Physical space:** draft a room, then move, resize, turn, raise and measure objects, or walk through it in first person. Overlaps and blocked doors are reported.
- **Product:** build a concept from connected parts driven by named dimensions, with an exploded view, assembly steps, a bill of materials and variants to compare.
- **Software:** edit screens, try the clickable prototype, and review requirements, data model, services and a build plan with hour estimates.

<img src="docs/screenshots/design-studio.jpg" alt="Physical space studio showing a shared workspace in 3D" width="100%" />

**Physical space studio.** A shared workspace with real dimensions, an object library and layout checks.

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/product-design.jpg" alt="Product studio showing a desk lamp made of connected parts" width="100%" /><br/><b>Product studio</b><br/>A desk lamp as a tree of connected parts, resized through named parameters.</td>
<td width="50%" valign="top"><img src="docs/screenshots/software-design.jpg" alt="Software studio showing an editable mobile screen" width="100%" /><br/><b>Software studio</b><br/>Screens for a shift-planning app, with components, device sizes and user journeys.</td>
</tr>
</table>

### Plan the money and the launch

**Finance** calculates capital needed, break-even and three cash-flow scenarios from the founder's figures. **Procurement** turns a design into equipment lines, compares quotations and passes approved items on to the plan. The **launch plan** holds tasks, milestones, dependencies, risks and actual results against the forecast.

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/finance.jpg" alt="Finance page with capital, break-even and three cash-flow scenarios" width="100%" /><br/><b>Finance</b><br/>Break-even and cash at the end of each month in three scenarios.</td>
<td width="50%" valign="top"><img src="docs/screenshots/execution.jpg" alt="Launch plan with task board, milestones and blocked work" width="100%" /><br/><b>Launch plan</b><br/>Tasks by status, with this week's work, milestones and what is blocked.</td>
</tr>
</table>

### Work with other people

Ventures are private until the owner shares them, with view or edit access. Six roles each have their own home page:

| Role | What they can do |
| --- | --- |
| Founder | Run ventures, approve proposals and decide what is shared |
| Collaborator | Work on shared ventures and assigned tasks |
| Researcher | Publish a profile and find research requests that match it |
| Mentor | Review a venture and see whether the founder acted on the feedback |
| Investor | Read founder-approved summaries, never the private records |
| Supplier | List services, receive quotation requests and send quotes |

The interface is available in English, Tamil, Hindi and Telugu, in dark and light themes, and on phone-sized screens.

## Architecture

```mermaid
flowchart TD
    UI[React / TypeScript] <-->|HTTP / SSE| API[FastAPI]
    UI --> Studio[Three.js design studios]
    API --> Auth[Authentication and permissions]
    Auth --> Services[Domain services]
    Auth --> Assistant[AI assistant]
    Assistant --> Tools[Validated tools]
    Tools --> Services
    Assistant <--> Model[Ollama / Workers AI]
    Services --> DB[(PostgreSQL)]
    Services --> ML[ML and analytical methods]
    Services --> Sources[Geographic and research sources]
```

The backend is one modular application, not a set of microservices or autonomous agents. The language model sits at the edge of the system: it interprets requests and drafts proposals. Arithmetic, permissions, validation and storage are ordinary code that runs the same way with or without it.

### How a message is handled

1. Facts in the message are extracted, checked and stored with the words they came from.
2. One short, constrained model call selects the relevant capabilities. Only their tools are offered.
3. The server checks every tool argument and the person's access to the venture. The model never touches the database.
4. The reply streams to the browser, and money figures in it are checked before it is saved.
5. A change to a design or plan becomes a proposal. It is applied only on approval, and refused if the saved design has changed since it was drafted.

### Engineering decisions

- **The model does not do the sums.** For figures in a message it only labels each one, such as income or cost, per day or per month. Code confirms that every figure is accounted for before adding anything up. If the labels still fail after two retries, the assistant asks and shows no total.
- **Designs are data, not pictures.** A room is a set of objects in metres; a product is a tree of parts joined face to face, so resizing one keeps the others attached. The model names parts and relationships, and code works out positions. The browser and server share test cases for the geometry.
- **Geographic search runs on stored data.** 490,165 OpenStreetMap places and 718,774 Overture business listings (1,208,939 records) are held in PostgreSQL. A business listed by both appears once, with its sources. Outside the imported southern Indian area, a public map service fills in when it responds. Counts are never presented as demand.
- **Outside services can fail safely.** Lookups go through a PostgreSQL cache that merges identical requests and backs off after repeated failures. A failed search is reported as a failure, not as "nothing found".
- **Limits hold under simultaneous requests.** Attempts are counted under a database lock. In a test of 20 wrong passwords sent together, exactly five were checked before the account locked.
- **Local first, hosted for free.** Qwen3 8B runs through Ollama without a paid API. The public site uses the same code with a hosted model, a daily allowance and a storage cap.
- **Learned models have a narrow role.** scikit-learn models classify industry and compare against historical outcomes. The venture checkup is rule-based and does not predict success.

More detail: [architecture](docs/ARCHITECTURE.md) · [security](docs/SECURITY.md) · [engineering record](docs/CLEANUP_REPORT.md)

## Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend | Python, FastAPI, SQLAlchemy, Alembic |
| Database | PostgreSQL 17 |
| AI | Ollama (Qwen3 8B), Cloudflare Workers AI (Gemma 4 26B) |
| ML | scikit-learn |
| 3D | Three.js, React Three Fiber, GLB assets |
| Maps | MapLibre, OpenStreetMap, Overture Maps |
| Research | OpenAlex, Crossref, Europe PMC |
| Local speech | faster-whisper |
| Hosting | Vercel, Render, Neon |
| Testing | pytest, frontend tests, Chrome browser journeys |

## Run locally

Requirements: Git, Python 3.12, Node.js 22, Docker, PostgreSQL and Ollama. The tested development machine has approximately 16 GB RAM and an RTX 5060 Laptop GPU; this is not a minimum hardware specification.

The following commands use Windows PowerShell.

```powershell
git clone https://github.com/DivyaShreeS09/VentureForgeAI.git
cd VentureForgeAI
ollama pull qwen3:8b
docker compose up -d --wait postgres
```

Start Ollama, then configure the backend:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r requirements-dev.txt -r ml/requirements.txt
cd backend
Copy-Item .env.example .env
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a separate terminal, from the repository root:

```powershell
cd frontend
Copy-Item .env.example .env
npm ci
npm run dev
```

Open http://localhost:5173. API documentation is available at http://127.0.0.1:8000/docs.

### Optional local data

From the repository root, import geographic data and prepare local speech recognition if needed:

```powershell
backend/.venv/Scripts/python.exe scripts/geo_import.py
py -3.12 backend/scripts/voice_setup.py
```

The initial downloads require internet access and disk space. See the [deployment guide](docs/DEPLOYMENT.md) and [architecture documentation](docs/ARCHITECTURE.md) for configuration details. Keep credentials outside Git.

## Testing and evaluation

Recorded on December 25, 2026, on Windows and against the public site, before the final location, voice and security fixes. Those were checked with focused tests, and GitHub Actions runs the full suites on Linux for every push.

| Check | Result |
| --- | --- |
| Backend, ML and integration tests | 1,968 passed, 1 skipped (its reference dataset is not included) |
| Frontend tests, lint, type check and production build | 412 passed; clean |
| Public site: one venture from sign-up and discovery to launch plan and return on a phone-sized screen | 13/13 steps |
| Public site: accounts, planning, product and software studios | 22/22, 14/14 and 13/13 steps |
| Public site: eight cross-workspace scenarios | 8/8, two of them after a fix |
| Public site: physical design studio | 28/29 steps; drafting a restaurant layout exceeded its 20 s limit and takes 11 s since the fix |
| Hosted assistant, 12 new scenarios in five languages or scripts | 12/12, two of them on a second attempt |
| Local assistant (Qwen3 8B), December 24: 40 regression scenarios | 40/40 |
| Local assistant, December 24: newest unseen set / its critical scenarios | 25/30 / 13/16, below the 90% and 100% targets |

These are developer-reported results, not independent certification. Reliability on new requests remains the main area for improvement. Check important figures against the Finance page.

```powershell
$env:APP_ENV='test'
$env:AI_REASONING_MODE='deterministic'
$env:DISABLE_EXTERNAL_AI='true'
backend/.venv/Scripts/python.exe -m pytest backend/tests -c backend/pytest.ini --basetemp="$env:TEMP/vfai-backend"
backend/.venv/Scripts/python.exe -m pytest ml/tests tests/integration --basetemp="$env:TEMP/vfai-ml"
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

Further results and methodology: [ML evaluation](ml/ML_AUDIT.md), [project status](docs/PROJECT_STATE.md) and [security documentation](docs/SECURITY.md).

## Project structure

```text
VentureForgeAI/
├── backend/     API, domain services, migrations and tests
├── frontend/    Interface, design editors and browser tests
├── ml/          Model artifacts, training and evaluation
├── scripts/     Data preparation and development utilities
└── docs/        Architecture, deployment and technical records
```

## Current limitations

- The hosted demonstration runs on free services, with cold starts, shared AI quotas and storage limits.
- Geographic coverage depends on the imported datasets and public map services. Missing listings do not establish a business opportunity.
- Financial projections depend on user-supplied assumptions. No business outcome is guaranteed.
- The design studios produce editable concepts, not manufacturing-ready CAD or certified building plans.
- Some historical ML training datasets are unavailable; their results have not been independently reproduced. Native-language review, mobile AR validation and independent security review remain pending.
- Private evidence files have content, type and size checks but are not virus-scanned.

## Data and licensing

The original source code is available under the [MIT License](LICENSE). Third-party data, models and assets retain their respective licenses. Brand artwork and films are excluded from the code license.

Geographic data is sourced from [OpenStreetMap](https://www.openstreetmap.org/copyright), [Geofabrik](https://download.geofabrik.de/) and [Overture Maps Foundation](https://overturemaps.org/). Selected 3D assets are from [Poly Haven](https://polyhaven.com/). See [Attribution](docs/ATTRIBUTION.md) for source-specific licenses and provenance.

## Developer

**Divya Shree S**  
B.E. Computer Science and Engineering (AI & ML)

