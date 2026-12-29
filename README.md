<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/src/assets/brand/emblem-dark.webp" />
  <img src="frontend/src/assets/brand/emblem-light.webp" alt="VentureForgeAI" width="200" />
</picture>

# VentureForgeAI

**Imagine. Engineer. Venture Beyond.**

An AI-assisted workspace for researching, designing, costing and launching a venture, across physical businesses, manufactured products, software and services.

[![Explore VentureForgeAI](https://img.shields.io/badge/Explore_VentureForgeAI-Launch_application-C9A227?style=for-the-badge)](https://ventureforgeai-app.vercel.app)

[Live application](https://ventureforgeai-app.vercel.app) · [Showcase](docs/SHOWCASE.md) · [Architecture](docs/ARCHITECTURE.md) · [Getting started](#getting-started) · [Documentation](#documentation)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-C9A227)

</div>

| Obsidian Gold | Celestial Platinum |
| --- | --- |
| ![Dark theme](docs/screenshots/landing-dark.jpg) | ![Light theme](docs/screenshots/landing.jpg) |

## Platform at a Glance

| Capability | Scope |
| --- | --- |
| **Discovery and assistant** | Guided intake, one Venture Blueprint, memory and approval-based changes |
| **Market and research** | Mapped competitors, area comparison, publications and patent documents |
| **Financial planning** | Capital, break-even and three cash-flow scenarios |
| **Design studios** | Editable 3D spaces, product concepts and software prototypes |
| **Execution** | Procurement, tasks, milestones, risks and actual results |
| **Collaboration** | Six roles, private by default, with view or edit sharing |

| Engineering metric | Value |
| --- | --- |
| Automated tests | 2,103 backend, ML and integration; 346 frontend <sup>1</sup> |
| Local geographic records | 1,208,939 from OpenStreetMap and Overture Maps <sup>2</sup> |
| Interface languages | English, Tamil, Hindi and Telugu <sup>3</sup> |

<sub><sup>1</sup> Counted December 29, 2026; run by GitHub Actions on every push. <sup>2</sup> Imported southern Indian area. <sup>3</sup> No native-language review.</sub>

## Product Walkthrough

Screenshots show the running application with fictional demonstration ventures. Mapped businesses and publications are real records. **[View the full showcase →](docs/SHOWCASE.md)**

### Founder Dashboard

A single view of the current venture, built entirely from saved records.

<img src="docs/screenshots/home-founder.jpg" alt="Founder dashboard with the current venture, progress, suggested steps and upcoming tasks" width="100%" />

**Founder dashboard.** The current venture, its progress, suggested next steps and upcoming tasks.

### AI Discovery & Assistant

Seven guided questions turn a short description into an editable venture blueprint. The assistant then works from the venture's saved records.

- Separates confirmed answers, preferences and AI estimates
- Brings saved records together in one Venture Blueprint, which opens with an executive summary, prints to PDF with a pitch deck, labels what each statement rests on and points out records that disagree
- Reports funding gaps, missing evidence and execution risks through a rule-based checkup
- Stores confirmed facts with their source wording; memory can be corrected or deleted
- Requires approval before applying proposed plan or design changes

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/idea-summary.jpg" alt="Discovery summary separating confirmed answers from preferences and estimates" width="100%" /><br/><b>Discovery summary</b><br/>Answers and AI estimates, reviewed before a venture is created.</td>
<td width="50%" valign="top"><img src="docs/screenshots/assistant.jpg" alt="Assistant naming the riskiest assumption in a fictional clinic app and how to test it" width="100%" /><br/><b>Venture assistant</b><br/>Answers from the saved plan, asks before changing it, and says when it is switched off.</td>
</tr>
</table>

### Market & Location Intelligence

Location analysis covers mapped competitors, customer locations, suppliers and transport around an address.

- Side-by-side comparison of two areas with adjustable weights
- Source attribution on every listing

### Research Intelligence

Publication and patent search sits alongside a private library of supporting evidence.

- Scholarly records with authors, year and DOI where available
- Patent documents labelled as granted or application where the record states it
- Technology readiness self-assessment, supported by attached evidence

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/location-map.jpg" alt="Map comparing nearby places around two areas of Coimbatore" width="100%" /><br/><b>Location intelligence</b><br/>Two areas of Coimbatore compared on mapped places. Map © OpenStreetMap contributors.</td>
<td width="50%" valign="top"><img src="docs/screenshots/publications.jpg" alt="Publication search results with authors, year and DOI" width="100%" /><br/><b>Publication search</b><br/>Scholarly records with publication status and citation counts.</td>
</tr>
</table>

### Financial & Launch Planning

Financial results are calculated from the founder's own figures. The launch plan tracks delivery against them.

- Capital requirement, break-even and conservative, expected and optimistic cash flow
- Tasks, milestones, dependencies and risks
- Actual results compared with the financial plan

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/finance.jpg" alt="Finance page with capital, break-even and three cash-flow scenarios" width="100%" /><br/><b>Financial planning</b><br/>Capital, break-even and 12-month cash-flow scenarios.</td>
<td width="50%" valign="top"><img src="docs/screenshots/execution.jpg" alt="Launch plan with task board, milestones and blocked work" width="100%" /><br/><b>Launch plan</b><br/>Task board with milestones, weekly priorities and blocked work.</td>
</tr>
</table>

### Procurement & Collaboration

Designs generate equipment lines, which are compared across quotations and added to the financial plan on approval. Ventures remain private until the owner shares them.

| Role | Access and contribution |
| --- | --- |
| **Founder** | Manages ventures, approvals and sharing |
| **Collaborator** | Works on shared ventures and assigned tasks |
| **Researcher** | Publishes a profile and responds to matching requests |
| **Mentor** | Reviews ventures and tracks action on feedback |
| **Investor** | Reads founder-approved summaries, not private records |
| **Supplier** | Lists services and submits quotations |

## Interactive Design Studios

Three editors support AI-drafted and manual design, with undo and saved versions.

<img src="docs/screenshots/design-studio.jpg" alt="Physical space studio showing a garden café in 3D" width="100%" />

**Physical space studio.** A garden café modelled in metres, with an object library, room properties and layout checks.

<table>
<tr>
<td width="50%" valign="top"><img src="docs/screenshots/product-design.jpg" alt="Product studio showing a solar charging bench made of connected parts" width="100%" /><br/><b>Product studio</b><br/>A solar bench built from connected parts, with what it still needs to work.</td>
<td width="50%" valign="top"><img src="docs/screenshots/software-design.jpg" alt="Software studio showing an editable mobile screen" width="100%" /><br/><b>Software studio</b><br/>An editable mobile screen with components and user journeys.</td>
</tr>
</table>

| Studio | Design and review | Checks and output |
| --- | --- | --- |
| **Physical space** | Move, turn, resize and measure objects; 3D, floor plan and first-person views | Overlaps and blocked doors; equipment lines |
| **Product** | Named dimensions, connected parts, variants, exploded view and assembly steps | Geometry and missing costs; bill of materials |
| **Software** | Mobile, tablet and desktop screens; clickable prototype | Broken links and unreachable screens; requirements, data model and build plan |

The studios produce editable concepts and wireframes, not manufacturing-ready CAD or certified building plans.

## System Architecture

A modular FastAPI application with one tool-using assistant. It does not use autonomous agents or microservices.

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

| Component | Responsibility |
| --- | --- |
| **Language model** | Interprets requests, labels figures, selects capabilities and drafts proposals |
| **Validated tools** | Check every argument and the user's access; the model never reaches the database directly |
| **Deterministic code** | Performs calculations, geometry, permission checks, validation and storage |

<details>
<summary><b>Message processing sequence</b></summary>

1. Facts in the message are extracted, checked and stored with the words they came from.
2. One short, constrained model call selects the relevant capabilities. Only their tools are offered.
3. The server checks every tool argument and the person's access to the venture. The model never touches the database.
4. The reply streams to the browser, and money figures in it are checked before it is saved.
5. A change to a design or plan becomes a proposal. It is applied only on approval, and refused if the saved design has changed since it was drafted.

</details>

## Engineering Highlights

| Area | Implementation |
| --- | --- |
| **AI reasoning and validation** | The model labels figures; code verifies that each is accounted for and calculates the total. After two failed retries, the assistant requests clarification and shows no total. |
| **Geographic data infrastructure** | 490,165 OpenStreetMap places and 718,774 Overture listings in PostgreSQL, with duplicates merged in results. A public map service covers other areas when available. |
| **Interactive geometry** | Designs are stored as structured data. Browser and server geometry are tested against shared cases. |
| **Security and access control** | Server-side ownership checks, scrypt password hashing, hashed session tokens, CSRF protection and database-locked rate limits. In a test of 20 simultaneous wrong passwords, exactly five were checked before lockout. |
| **Machine learning** | scikit-learn models classify industry and compare historical outcomes. The venture checkup is rule-based and does not predict success. |
| **Local and hosted inference** | Qwen3 8B through Ollama locally, without a paid API. The public site uses Cloudflare Workers AI with a daily allowance. |

External lookups use a PostgreSQL cache with request merging and failure back-off. Failed searches are reported as failures, not as empty results.

## Technology Stack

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

## Testing & Validation

Browser journeys and assistant results were recorded on December 27, 2026 on one Windows laptop, unless a row says otherwise; what was repeated on the release candidate is in the [release review](docs/RELEASE_REVIEW.md). GitHub Actions runs the full suites on Linux for every push.

| Suite | Result |
| --- | --- |
| Backend, ML and integration | 2,103 tests; a test is skipped where its reference dataset is not included |
| Frontend tests, lint, types and build | 346 passed; clean (December 29) |
| Browser journeys (accounts, planning, network, roles, discovery, studios, assistant) | 114/114 steps |
| Local assistant (Qwen3 8B), 30 new unseen scenarios | 21/30 graded by hand (27/30 by the automatic checks) |
| Local assistant, earlier unseen set (December 24) | 25/30; 13/16 critical |
| Public site, complete venture journey (December 25, earlier version) | 13/13 steps |

The assistant does not meet its targets of 90% overall and 100% on critical scenarios. Reliability on new requests is the main area for improvement. All results are developer-reported, not independently certified.

<details>
<summary><b>Run the test suites</b></summary>

From the repository root:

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

</details>

## Getting Started

**Requirements:** Git, Python 3.12, Node.js 22, Docker and Ollama. Commands use Windows PowerShell; the tested machine has approximately 16 GB RAM and an RTX 5060 Laptop GPU, which is not a minimum specification.

1. **Clone the repository, download the model and start PostgreSQL**

   ```powershell
   git clone https://github.com/DivyaShreeS09/VentureForgeAI.git
   cd VentureForgeAI
   ollama pull qwen3:8b
   docker compose up -d --wait postgres
   ```

2. **Start Ollama, then configure and run the backend**

   ```powershell
   python -m venv backend/.venv
   backend/.venv/Scripts/python.exe -m pip install -r requirements-dev.txt -r ml/requirements.txt
   cd backend
   Copy-Item .env.example .env
   .venv/Scripts/python.exe -m alembic upgrade head
   .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

3. **Run the frontend** in a separate terminal, from the repository root

   ```powershell
   cd frontend
   Copy-Item .env.example .env
   npm ci
   npm run dev
   ```

4. **Open** http://localhost:5173. API documentation is served at http://127.0.0.1:8000/docs.

<details>
<summary><b>Optional: map data and local speech recognition</b></summary>

From the repository root, import geographic data and prepare local speech recognition if needed:

```powershell
backend/.venv/Scripts/python.exe scripts/geo_import.py
py -3.12 backend/scripts/voice_setup.py
```

The initial downloads require internet access and disk space. See the [deployment guide](docs/DEPLOYMENT.md) and [architecture documentation](docs/ARCHITECTURE.md) for configuration details. Keep credentials outside Git.

</details>

<details>
<summary><b>Repository structure</b></summary>

```text
VentureForgeAI/
├── backend/     API, domain services, migrations and tests
├── frontend/    Interface, design editors and browser tests
├── ml/          Model artifacts, training and evaluation
├── scripts/     Data preparation and development utilities
└── docs/        Architecture, deployment and technical records
```

</details>

## Documentation

| Document | Contents |
| --- | --- |
| [Release review](docs/RELEASE_REVIEW.md) | Defects corrected, what was verified and what was not |
| [Architecture](docs/ARCHITECTURE.md) | Runtime flow, assistant, modules and data services |
| [Security](docs/SECURITY.md) | Implemented controls and known gaps |
| [Deployment](docs/DEPLOYMENT.md) | Hosting, configuration and free-plan limits |
| [Project status](docs/PROJECT_STATE.md) | Feature status, evidence and performance |
| [ML evaluation](ml/ML_AUDIT.md) | Model provenance and results |
| [Engineering record](docs/CLEANUP_REPORT.md) | Decisions and corrected defects |
| [Showcase](docs/SHOWCASE.md) | Complete screenshot gallery |

## Limitations

- **Status:** not declared production-ready; no independent security review.
- **Hosting:** free services with cold starts, shared AI quotas and storage limits. The first request after an idle period can take about a minute.
- **Privacy:** the public site sends assistant messages and venture context to Cloudflare Workers AI. Local inference through Ollama stays on the machine.
- **Files:** evidence uploads are checked for type, content and size, but not scanned for viruses.
- **Data:** map coverage depends on the source datasets. Place counts do not measure demand, and missing listings do not establish a business opportunity.
- **Finance:** projections depend on user-supplied assumptions. No business outcome is guaranteed; verify important figures on the Finance page.
- **Experimental:** AR preview is not validated on mobile devices. Local speech recognition is verified in English only and weak in Hindi and Tamil.
- **Models:** some historical training datasets are unavailable, so their results have not been independently reproduced.

## Licensing & Attribution

The original source code is available under the [MIT License](LICENSE). Third-party data, models and assets retain their respective licenses. Brand artwork and films are excluded from the code license.

Geographic data is sourced from [OpenStreetMap](https://www.openstreetmap.org/copyright), [Geofabrik](https://download.geofabrik.de/) and [Overture Maps Foundation](https://overturemaps.org/). Selected 3D assets are from [Poly Haven](https://polyhaven.com/). See [Attribution](docs/ATTRIBUTION.md) for source-specific licenses and provenance.

## Developer

**Divya Shree S**  
B.E. Computer Science and Engineering (AI & ML)

