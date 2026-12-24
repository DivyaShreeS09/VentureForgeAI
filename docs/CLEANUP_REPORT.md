# Engineering record

Decisions and measurements that the code does not show. Current status is in [PROJECT_STATE.md](PROJECT_STATE.md).

## Decisions

- Ollama is the only inference provider; MongoDB, cloud model providers and the public translation call were removed. Some stored field names (`gemini_*`, `student3_outputs`, `judge_summary`) and migration revision ids are kept so existing data still loads.
- The analysis steps are deterministic functions with optional, validated model calls, not autonomous agents.
- Fixed budget tables were removed from the business plan; money figures come from the person's own documents.
- Large analysis modules that remain are mostly rules and curated text. `industry_knowledge_packs.py`, `mentor_synthesis.py` and `planning.py` were checked for repeated blocks and left as they are.
- Committed model artifacts are baselines; their training data is not in the repository, so historical metrics have not been independently reproduced.

## Offline map data: measured (2026-12-15)

Southern Zone extract from Geofabrik (`southern-zone-261214.osm.pbf`), ODbL, MD5 verified.

| Measure | Result |
| --- | --- |
| Download | 561,657,627 bytes, 460 s including MD5 check |
| Import | 452,948 places and 123,190 searchable names in 603 s |
| Peak memory during import | 1,318 MiB working set, 197 MiB committed (node index is a disk file) |
| Database storage | places 137 MB, names 22 MB |
| Data as of | 2026-12-14 21:21 UTC (extract timestamp) |
| Query latency (nearby places, median / worst of 20) | 500 m 2.3/4.0 ms; 1.5 km 3.1/29.6 ms; 5 km 11.6/44.4 ms |

`scripts/geo_live_check.py` ran six categories in Chennai, Bengaluru, Coimbatore, Madurai,
Hyderabad and Kochi with every outgoing request forced to fail: all six answered from local data
(0 covered-region failures). The first run failed three cases because the names "T Nagar" are not
mapped as a place in OpenStreetMap and "K K Nagar"/"R S Puram" were spelt differently; name matching
now treats spaced initials as one word, and the Chennai case uses Anna Nagar instead.

Decisions and limits:
- Spatial index is a core PostgreSQL GiST index on `point(lon, lat)`. The PostgreSQL image is
  alpine without PostGIS, and swapping the image was not worth the risk to existing data.
- Counts are mapped places, not demand or sales; an unmapped business may still exist.
- A street map can be built for chosen areas (Chennai so far); elsewhere the picture needs the internet.
- Names stored by the first import keep their old keys (e.g. "K.K.Nagar"); a reimport with
  `--force` normalises them. Matching of the common spellings already works.

## Release pass (2026-12-16)

- One growth-path table replaced eight copied functions in `strategic_opportunity.py`; output unchanged on 432 cases. `founder_report.py` shares its price line, tagging and section builders.
- Security: every route is checked against signed-out callers, another account, a missing CSRF token and a foreign origin. React Router upgraded to 7.18.
- The product studio's parts can be applied to procurement; launch plans group steps into milestones with dependencies.
- Removed the unused cloud deployment files.
- Performance on one PC (RTX 5060, 144 Hz): 22 and 110 mixed models 144 frames/s, 220 at 136; first frame up to 3.5 s.

## Acceptance audit (2026-12-16)

Found by building from an empty environment and by using the design studio:

- Fresh installs failed: two requirement files asked for incompatible pytest versions, and the `psycopg` driver SQLAlchemy 2.1 uses was not declared.
- A product suggestion was discarded when the model wrote 0 for an unknown size.
- The stool template skipped assembly step 1.
- One journey expected only the OpenAlex source note and failed when Crossref answered.

## Closing pass (2026-12-18)

- Added role homes, connected-parts product design, patent search, technology readiness, private evidence files, saved suppliers, mentor-feedback follow-up, investor review packs, travel and accessibility preferences, and the venture export and saved-search delete buttons (migration 0022).
- Replaced the four unverified brand images with a vector emblem, an SVG favicon and a CSS backdrop.
- Refinement after an audit of the whole tree: removed `filter_items_by_track`, `confidence_for_dimension`, `memory.delete_all`, `design._summarize` and an unused wrapper in `services/network.py`, five unused design-token constants, two unused helpers in `founderDecision.ts`, an unused type and an unused API client function. Two duplicate status tables became one helper (`source_failure`). Two duplicate competitor tests were removed (identical assertions remain in `test_domain_services.py`). The one script that needed `psycopg2` was ported to psycopg 3 and run, so `psycopg2-binary` is no longer a dependency.
- Found while verifying: the sign-up rate limit (10 an hour per address) is hit by repeated browser runs; the journeys now clear the counters in their scratch database instead of the limit being changed.

## Intelligence and interface pass (2026-12-18)

- Strategy now drafts: `draft_strategy` turns a model-written strategy into pitch sections and planned experiments, keeps pitch text the user already wrote, and goes through the same approval as other execution changes. A study cafe and a habit app were drafted with the real model; the model sometimes sends empty arguments first, so an invalid call returns a hint to retry.
- Found with the real model and fixed: a "what if I charged 499?" message was saved as the user's price (a quote spanning two clauses skipped the hypothetical check), and the revenue calculator ran on a customer count the model invented. Calculator inputs of 10 or more must now appear in the user's messages or saved facts, otherwise the call is refused. One older test relied on the invented count and was changed to supply it.
- Interface: the floating dock became a top bar on every screen except the landing page; working screens lose the star field; Finance gained a cash-by-month chart; Execution gained a task board by status.
- Found by the browser journeys: the investor review-pack editor lost a ticked box when the saved pack arrived late.
- Not done: no change to the Three.js lighting, shadows or assets, no machine-learning retraining (no new defensible training data was found or sought), and the remaining workspaces keep their form layouts.

Second round, six unseen scenarios on the real model (tiffin delivery, handmade candles, clinic appointment software, soil-sensor commercialisation, a bakery with the budget skipped, a bare "help me with my startup"):

- Worked: a vague opener got one question and no tools; a skipped budget got first steps without asking again; "break even at 90 a tiffin, 45 cost, 8,000 rent" gave 178 sales a month (8,000 / 45, calculated by code); drafts marked guesses as assumptions.
- Fixed from this round: "...with 1.5 lakh" was not recognised as a budget, so the assistant asked for it again (a bare "with 20 seats" is still not a budget); the strategy tool now accepts the loose claim formats the 8B model sends (bare strings, other field names) and reads anything not labelled user_said or researched as an assumption; the model's summary now calls drafts "proposed", because it had labelled them "confirmed".
- Still weak: the model often sends empty arguments to `draft_strategy` first and succeeds on the retry; the soil-sensor request succeeded only after later changes and the research search it asked for was not run (the router chose strategy only); generic marketing lists appear when no draft is made. This is a small hand-graded sample, not a benchmark.
- ML re-check recorded in `ml/ML_AUDIT.md`: nothing retrained, nothing removed.
- Language selector moved into the top bar (it was a loose control above each page). The room viewport's key light was warmed; no other studio rendering was changed. The model still sometimes draws a lamp shade as a pointed cone despite the prompt asking for a tapered cylinder.

## Mandatory completion pass (2026-12-19)

- Assistant: the router adds explicit research and finance cues to the model's choice and orders the plan by dependency; a schema-constrained repair fills empty or malformed tool arguments once; refused design briefs are retried once; product and software briefs became tools; an empty model answer is an explicit error; the model is told the venture's name and description; invented web addresses and `Rs.` list-number false positives are handled in the reply check; a budget mixed with rent in one sentence is now saved.
- Real-model evaluation (`scripts/evaluate_assistant.py`, qwen3:8b): the 40 regression scenarios went from 29 to 32 passing every check after three fixes (meta questions no longer route to a capability; finance and execution hints stop the model doing arithmetic or only listing tasks; a quote the model joins from two sentences is cut back to the verbatim one) plus a one-time nudge when a make request is answered in prose. A separate set of 31 unseen scenarios (`scripts/assistant_scenarios_unseen.json`, written before running) passed 21 on its first, blind run (68%), short of the 90% target. A rerun after the nudge scored 18 and is not blind. `res-05` was reclassified from a saved fact to not saved, since a question about a grant is not a stated fact. Not a ChatGPT-level claim.
- Machine learning: the customer-segmentation artifact was reproduced exactly from the public UCI Online Retail data (CC BY 4.0) and compared with a rule-tier baseline (silhouette 0.43 against 0.28). The industry classifier and success predictor could not be retrained: their data is not in the repository, the Kaggle copy needs credentials the project does not hold, and the one public mirror found has no licence. No Indian-market dataset with a usable licence was found. Nothing was manufactured; see `ml/ML_AUDIT.md`.
- Interface: a shared workspace kit (side navigation, stat tiles, status pills, page header, empty state) now carries the role homes, venture list, workspace page, sign-in, account and network. Procurement gained cost bars and stat tiles. The design editor takes the full width with its navigation as a row. Found by the journeys and fixed: the phone layout overflowed because the workspace grid had no shrinkable column, and the cash table needed its own scroll box.
- Design: lamp shades and cups now render as truncated cones instead of pointed ones. The room viewport has a dark backdrop, soft contact shadows, a ceiling light and a front camera at eye height. Oven, range and workbench models were added (Poly Haven, CC0); the key light is warmer.
- Execution overview (milestone progress, this week, blocked) added. Not done: no new datasets or retraining, no Indian-market model, a sparse bookshop and office scene, and the market, research and software and product studio screens keep their existing layouts apart from the shared navigation.

## Final-code pass (2026-12-19, later)

- Assistant: derived figures verified by arithmetic; JSON-text tool calls executed; a make-request answered in prose is nudged then forced with schema-filled arguments; `edit_execution` retries once; user numbers cannot be filed as assumptions; a stated budget is read by code when the model misses it; "do not save" and "just an example" messages save nothing. Four unseen sets (68, 78, 69 and 75% on first blind runs) missed the 90% target; no run on the final code finished, so no final score is claimed. The evaluation harness now also sees product and software drafts waiting for approval (before, they were counted as not waiting).
- Studio: build plan for the software design (hours from stated assumptions, optional cost, proposable as execution tasks); product parts with an unknown parent attach to the main body; cones draw truncated; retail layouts keep their wall shelving (a bounds check had dropped it); offices and classrooms get default seating.
- Not done: machine-learning retraining, full page redesigns, software architecture and data-model planning, further 3D assets.

## Final sprint (2026-12-19, latest)

- Assistant: a central memory-write policy (`policy.py`) decides every fact, assumption and forget request, with scoped "do not save" handling; unsupported figures get one rewrite and are then redacted, and the stored reply matches what was shown; strategy questions route to strategy; layout requests count as design requests; "none" as an assembly parent means no parent (this was the cause of three of the four misses on the frozen v5 set, 27 of 31). The harness now counts design drafts as proposals waiting for approval (it had missed them).
- Studios and pages: software requirements, data model, services, stack and build plan; execution timeline; finance, home, ventures, procurement, patent, location, readiness, evidence, sign-up, account and history redesigns; the ground box under the room floor was moved below it (likely cause of the floor streak; not re-checked visually).
- Machine learning: Indian sources inspected (see `ml/ML_AUDIT.md`); no retraining. The pattern-signal panel states that it is not a forecast.
- Not done: assistant page, network tabs and studio-control redesigns; physical-studio asset changes beyond the existing 45 procedural models; the 90% unseen target; ML retraining. Final-code verification was stopped before it finished (see `PROJECT_STATE.md`).

## Product-experience pass (2026-12-19, latest)

- Venture page reduced from eight tabs to six workspaces; procurement, the market map and evidence became sections. Old `?tab=` links are still mapped, so saved links and the checkup's Open buttons keep working.
- Assistant: greetings, capability questions, term explanations and saved-fact questions are answered briefly and without a follow-up question. Found with the real model; the "explain" shortcut first swallowed "what is around Adyar?" (caught by a test) and now applies only to bare definitions.
- Evaluation harness: read-only prefetch tools no longer count as tools run (documented in `scripts/evaluate_assistant.py`); the 8 conversational scenarios in `scripts/scenarios/chat.json` are a regression set.
- Browser journeys updated for the new navigation (planning, roles, network, assistant, language, scenario, offline map). Their assertions were not weakened; only the way they reach a section changed.
- Dead code: none found by lint. Tool results now show plain names instead of identifiers such as `saved_plans`.
- Open: two unexpected 401 responses are logged on a researcher page in the full scenario run (not reproduced when that journey runs alone, and every journey step passes).

## Remaining-implementation pass (2026-12-19, latest)

- Product variants (separate editable designs with a side-by-side table), discovery review/resume/skip, a live business blueprint, map category filter, keyboard resizing, `PUT /startups/{id}` and links from design changes to Finance, Procurement and the checkup. Hindi, Tamil and Telugu text added for all of it.
- Checks on this code: backend 1,692 passed; ML and integration 95 passed, 1 skipped; frontend lint and type check clean, 401 tests passed, build succeeded; journeys planning 13/13, scenarios 8/8, roles 23/23, network 14/14, studios 13/13 (new variant step). The two stray 401s did not recur: the full scenario run logged no unexpected problems.
- Test change: the discovery component tests now click Continue on question 7 and then "Analyze my idea" on the review screen. No assertion was weakened.
- Not rerun: Linux jobs, fresh install, migration check, the 40-scenario regression and any unseen assistant set, performance measurements.

## Direct manipulation and approval chain (2026-12-19, latest)

- Physical studio: resize squares and a turn knob on the selected object, in the 3D view and the flat plan, sharing one `reshapeObject` function (unit-tested, including a turned object). A handle under the pointer now wins over a nearer object. Counter, display case and espresso machine detailed further.
- Procurement applied from a design can add deduplicated "Buy" tasks in the same step (`purchase_tasks`), and `POST /startups/{id}/procurement/purchase-tasks` does the same for the Procurement page, replacing its client-side copy of that logic. The checkup assembly moved to `planning.venture_checkup`, shared by the route and the assistant's `saved_plans` tool.
- Bug fixed: the launch plan returned 500 when finance was saved but incomplete (no cash flow yet). Regression test added.
- Journey change: the scenario journey's blanket 401 allowance became "a page whose own account was just deleted".
- Checks on this code: backend 1,695 passed; ML 85 and integration 10 passed with 1 skipped; ruff clean; frontend lint, type check and build clean, 403 tests passed; journeys design 28/28, planning 14/14 (new blueprint step), studios 13/13 and scenarios 8/8 on the code just before the last viewport edit, then design 28/28 after it.
- Not rerun: Linux jobs, fresh install, migration check, the 40-scenario regression, any unseen assistant set, performance measurements.

## Perspective handles and equipment detail (2026-12-19, latest)

- Physical studio: drags now follow the cursor in the angled 3D view (the pointer ray is cut with the plane the handle sits in, not the floor), and an arrow above the selected object sets its height. A drag that ended before React drew its last move committed one step short; the panel now commits from a ref.
- Fourteen procedural shapes were rebuilt with softened edges and fittings (table, round table, counter, display case, fridge, sink, espresso machine, grinder, office chair, terminal, machine, pendant, shelving, cabinet). The 25 imported models are unchanged.
- Assistant: edit verbs (move, remove, replace, resize, rotate...) and "can you add..." count as requests, so a design change is produced as a proposal rather than described; "what if" and plain questions still do not. Test added.
- Software studio: the active screen is marked with an accent bar.
- Checks on this code: backend 1,695 passed; frontend lint, type check and build clean, 403 tests passed; journeys design 29/29 (new angled-view step) and studios 13/13.
- Not rerun: ML and integration suites, other journeys, Linux jobs, fresh install, migration check, any assistant evaluation, performance measurements. No redesign beyond the above; the Indian-data question is unchanged.


## Previous release candidate (2026-12-22)

- Fixed during verification: a one-figure money question forced a calculator and produced a second, wrong break-even; "plan ..." orders were read as questions; the model's invented task fields made execution drafts fail; two cover tiles had unclear labels; three journeys had selectors behind the current screens.
- Checks: backend 1,798 passed, 1 skipped; frontend 403 tests, lint, type check, build; all browser journeys; `alembic check` clean on fresh and existing databases; real model 40/40 regression, 23/28 on a fresh unseen set (below the 90% target).
- Not rerun: Linux container jobs, fresh install, performance measurements.

## Cosmic Metallic redesign and refinement (2026-12-22)

- Themes are CSS variables in `frontend/src/index.css`; components use tokens only, so light, dark and system share one set of components. Motion is CSS and SVG, and stops under reduced motion. No dependency was added.
- The map has its own light and dark street style, built from the same local data.
- Translations load on demand, which cut the main script by about a third.
- What-if statements: the model first lists the sentences that are imagined or not for keeping, and a second focused check runs when a quote is not a plain statement. Code still decides what is saved. This replaced phrase rules that a fresh evaluation set had got past.
- Rupee amounts in server text now use Indian digit grouping; one test expectation changed with it (200,000 to 2,00,000).
- Journey steps changed: break-even is read from its tile instead of a sentence, with the same exact figures; one loose "Name" label match was made exact; the scenario quotation step names its listing.
- Found and fixed during verification: checkup area names stayed in English in the other languages.
- Checks: see the validation table in the README; the Windows suites ran from a fresh install, and Linux ran the same tree in containers. The assistant and scenario journeys were repeated on the final code; the other journeys ran before three small assistant fixes (a mis-filed memory item, what-if figures from earlier messages, "putting in" as a budget phrase), which the full suites and the 40-scenario run covered.

## Rework after the owner rejected the build (2026-12-24, latest)

- Location: "bakeries near Ballard Street" found nothing because OpenStreetMap maps few small shops in Chennai and the street name was matched too strictly. Overture Maps listings are now imported beside it (migration 0023), categories cover cake, pastry and sweet shops, and an empty result says the data has a gap.
- 3D editing: drag, handles, height and camera controls were repaired for angled views; the three studios share one full-width frame.
- Assistant: a request to change a saved room, product or app goes to that studio's own validated operations, and the reply is written from the result. Before, "add one more oven" redrew the room and "make the counter wider" could claim a change that had not happened.
- Memory: orders ("add two tables") and place searches are no longer saved as ideas, decisions or the venture's location. "Do not save" is enforced where facts are written.
- "500 square feet" was drafted as 500 square metres when the model dropped the unit; the unit is now read from the user's own words.
- Themes: Obsidian Gold (dark) and Celestial Platinum (light) replace the blue and purple ones.
- New dependency: `duckdb`, to read the Overture files.
- Test wording changed with intentional rewording of location messages. Journey steps changed where controls moved into folds, empty home sections became a list, and the variants table was turned so that designs are columns; the checked values are the same.
- The 40-scenario assistant regression was rerun on this code: 40/40.

## Interface rebuilt to the approved reference (2026-12-24)

- One shell: a labelled sidebar (a top bar on phones), venture workspaces listed by name, and page search with Ctrl K. Workspaces and studios have their own addresses (`?tab=`, `?studio=`).
- The landing page, sign-in, home, overview, report and studio starting screens were laid out again. The drawn city illustration was removed. Landing previews are screenshots of the application.
- The hero is ready for the owner's film and pictures; the names and prompts are in `frontend/src/assets/media/README.md`. Until then the page draws light trails in SVG.
- The drawn emblem was replaced by the approved VF logo: one picture per theme, cut from the supplied artwork at its own size (about 680 px), chosen in CSS. The favicon is its V and F. The serif font and its package (`@fontsource/fraunces`) were removed.
- Changing the theme recolours the map in place; before, it read the street data again and stayed blank for seconds.
- A structured model answer is capped at 2,048 tokens, and drafting requests wait up to 150 seconds. One software draft never ended and the browser gave up after 60; the usual time is about 2 seconds.
- An office asked for six desks in 8 x 6 m got three; the second row now fits, and a meeting table yields to requested desks.
- Journeys reach a place through the sidebar (`frontend/e2e/places.mjs`); the checks are the same. Landing page tests follow the new headline and links.

### Fixes from the final checks

- Room drafts keep the seat count the user stated, and an unnamed app takes the venture's name.
- Tasks can be drafted into a launch plan that has nothing saved yet; before, the request ended in an error. A software build plan can go there the same way; its test expected a refusal and now checks that the milestones wait for approval and are then saved.
- When the model says nothing after a tool has run, the reply is the tool's own result instead of an error.
- Monthly sales handle "60 a day, 26 days a month" exactly, and can subtract monthly costs when the model passes them. It does not always do so.
- The Telugu studio heading no longer runs off a phone screen. The sidebar search button is labelled "Search (Ctrl K)" so it is distinct from the search on the Network page.
- Journey steps follow the new layout: greeting, camera distance, phone navigation. Checked values are the same.
- Results are in the README validation table. Not rerun on this code: Linux containers, fresh install, performance.

## Money questions as a ledger (2026-12-24)

- Before, the model chose which figures to pass to a calculator and sometimes left a cost out. Now it only labels figures; code checks that each one is accounted for and does the sums (`analysis/ledger.py`, `assistant/money.py`, described in `ARCHITECTURE.md`). The old monthly-costs argument of the sales calculator was removed.
- Structured answers use temperature 0 and prose 0.2, to reduce differences between runs.
- Milestones, checklists and to-do lists always go to execution.
- Six regression scenarios and one chat scenario now accept the new tool, and also require the exact figure in the answer, which they did not before.
- Amounts per quarter, half-year or two months are now turned into monthly figures; before, a quarterly fee could be counted as monthly.
- A question that only counts things ("four people, 60 trees a day, 22 days") is no longer read as money; it had answered "₹22 in hand".
- If the model uses tools and then says nothing, it is asked once more, without tools, before the founder sees an error.
- Hero film: a film supplied only as WebM never fell back to its still when it failed, and a failure in one theme stopped the other. Both fixed.

## Any venture, not a list of industries (2026-12-24)

- Discovery is now the seven approved questions with an editable summary; see `ARCHITECTURE.md`. The previous page, its preview hook, its context and their two test files were replaced by the new page and its tests.
- Before this, ten unusual ideas (seaweed carbon credits, a travelling science bus, prosthetic sockets and others) were all "Other", with generic advice and an invented ₹12,000 monthly price. The report now follows a reading of the idea.
- Removed: placeholder prices and revenue stated in the report, shop questions for ventures customers do not walk into, the food-licence pointer in every launch plan (now the national approvals portal), and food wording in general advice.
- The room drafter keeps a usable answer when one optional number is out of range, and places the objects a person names, whatever the kind of space.
- The room drafter tells the model what each kind of space means, and "generic" is the answer when none fits. It had been told to pick the closest, so a shared workspace was drawn as a workshop.
- Suggested next steps leave out work whose record is already saved.
- Landing page, previews, gallery and README use seven different sample ventures. The bakery remains only as a test scenario.
- Growth advice for an idea that could not be placed was software advice (platform, developer API). It is now neutral, and makers get manufacturing advice; the test that expected software advice was changed to match. Keywords are matched as whole words: "physiotherapists" had counted as mentioning an API.
- Two tests changed with wording: the landing page's chapter names, and progress before the first question (now 0).
- New browser journey `frontend/e2e/discovery-flow.mjs`: five kinds of venture, undecided answers, budgets, locations and edited answers.

## Landing page as one journey (2026-12-24)

- The alternating screenshot sections became six stages and three studios on one golden path that leads to the emblem. The path is lit by scroll-driven CSS, so scrolling runs no script; browsers without it show the path fully lit.
- The sky, ring, planets and mountains are shaders in `frontend/src/components/landing/shaders.ts`. All but the ring are painted once and give their graphics context back. Compiling them froze a first visit for up to 3 s, so it now happens off the main thread and the ring's shader was cut to a fifth of its compile time.
- The hero film has its own place on the right instead of filling the page. The one pause button stops all movement that runs by itself (WCAG 2.2.2).
- Previews show the part of the screenshot that matters and open the whole screen when pressed.
- Added Playfair Display (SIL Open Font License, installed from npm and served locally) for landing headlines. No other dependency.
- Found while testing: the global pressed style replaced the centring of the play button, so it could not be clicked.
- Landing and hero media tests follow the new stage names and the drawn scene; `route.test.ts` checks that the path never climbs.

## Connection fix, money answers and the hero films (2026-12-24)

- On Windows, one client that dropped its connection while being accepted could stop the backend from listening until it was restarted. `app/core/windows_accept.py` accepts again instead; a restarted backend survived 3,392 dropped connections. Each drop still writes an error line to the log.
- Default prices are rupees. They had been treated as dollars and inflated about 29 times for ventures in India. Reports saved before this keep their old figures until they are run again.
- The assistant: "no need to ask, just save it" is read as a request (designs still wait for approval); a count such as "40 clinics" is not money; a rejected or replaced figure is dropped; "a resort pays" is income, not rent; a wish to see a room of a given size starts a design.
- The owner's two films replace the drawn ring in the hero; see `frontend/src/assets/media/README.md` for how they were made. The frame is now 16:9 so nothing is cropped, and the light of the film falls on the sky around it (a 16x9-pixel canvas behind it).
- The visible pause button is gone at the owner's request. Movement can still be stopped (WCAG 2.2.2): pressing the film, or the same button from the keyboard, pauses the page. Sighted visitors are not told so.
- The path of light starts at the middle of the film's lower edge at every width.
- React does not write the `muted` attribute, so the film sets it itself for browsers that check it before autoplay.
- Tests: jsdom stand-ins for playing media; the planning journey's "what-if is not saved" check now counts finance records only, because the reading of the idea is saved in the background by design.

## Public release and free hosting (2026-12-24)

- A hosted model can be chosen with `AI_PROVIDER=hosted`; Ollama stays the default. When the free allowance is used up the assistant says so and stops asking until 00:00 UTC. The page tells visitors that a hosted model reads their messages.
- Production hides the API documentation and adds security headers. The caller's address is read `AUTH_FORWARDED_HOPS` from the end of `X-Forwarded-For`.
- The Chennai street map (3 MB, ODbL) is now in the repository, so a fresh copy has it.
- The theme script moved from the page to `public/theme.js`, so the content policy needs no inline script.
- Licence: MIT for the original code. `docs/DEPLOYMENT.md` lists what the hosted version cannot do.
- Verified: 2,044 backend, ML and integration tests passed, 1 skipped; the API ran a full analysis within a 512 MB container (276 MB peak).
- Measuring in the 3D studio lost clicks made right after pressing Measure on a busy computer: the canvas had not yet heard of the change. Reproduced (0 of 8 clicks registered), fixed (8 of 8).
- Online, reading is tried again while the host is away, so a short outage no longer shows a signed-in person as signed out, and a notice explains a slow wake-up. Changes are never repeated automatically.
