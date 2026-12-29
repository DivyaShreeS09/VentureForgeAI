# Engineering record

Decisions, defects and measurements that the code does not show. Current status is in [PROJECT_STATE.md](PROJECT_STATE.md); structure is in [ARCHITECTURE.md](ARCHITECTURE.md).

## Decisions

| Area | Decision | Reason |
| --- | --- | --- |
| Inference | Ollama is the default. `AI_PROVIDER=hosted` exists only for the public site | Local use stays private and free |
| Analysis | Ordered deterministic functions with optional, validated model calls | They are not autonomous agents and are not described as such |
| Money | The model only labels figures; code accounts for each one and does the sums (`analysis/ledger.py`) | The model sometimes left a cost out |
| Memory | One write policy decides what is saved. Questions, what-ifs and "do not save" are refused in code | A hypothetical price had been saved as a fact |
| Approval | Changes to saved plans and designs are proposals, and the reply is written from the validated result | A reply had claimed a change that had not happened |
| Discovery | Seven questions and a reading of the idea replace a fixed list of industries | Ten unusual ideas had all become "Other" with generic advice |
| Geography | OpenStreetMap and Overture are searched together. Empty results are reported as data gaps | OpenStreetMap maps few small shops in Chennai |
| Spatial index | Core PostgreSQL GiST on `point(lon, lat)`, without PostGIS | Avoided changing the image under existing data |
| Machine learning | Committed artifacts are fixed baselines. No retraining | No licensed, outcome-labelled Indian data was found (`ml/ML_AUDIT.md`) |
| Stored names | `student3_outputs`, `gemini_*`, `judge_summary` and the migration IDs keep their names | Renaming them would break existing records. Tests and comments use current names |
| One document | The Venture Blueprint is the only consolidated document. The separate report page and its headline scores were removed | Two documents disagreed, and the scores implied a precision the rules do not have |
| Evidence words | Seven labels everywhere: verified calculation, source-backed, user-provided, unverified claim, assumption, AI suggestion, unknown | An idea the founder typed could read as verified |
| Hosting | Vercel, Render, Neon and Cloudflare free plans, with limits that stop before each plan's own | No unexpected charges ([DEPLOYMENT.md](DEPLOYMENT.md)) |

Removed on purpose: MongoDB, the earlier cloud model provider, the public translation call, the earlier geographic scoring endpoint, fixed budget tables, placeholder prices, and four images whose source could not be established.

## Defects found and fixed

**Product refinement (2026-12-26 and 27)**
- A budget range chosen in discovery was treated as money in hand. It is now a stated limit; only a confirmed amount counts as funds.
- A cost entered in both Finance and Procurement was counted twice without a warning. It is now pointed out, as are other saved records that disagree.
- History was kept in the browser and vanished on another device. It now lists saved versions from the server (`GET /history`).
- The assistant answered from general advice when the saved plan held the answer. It now receives the current gaps, contradictions, location comparison and customer comments, worked out by code.
- The assistant could describe a finance change but not make it. It now shows the effect and saves only on approval (`update_finance`).
- A membership fee could be read as the price of one sale, and a follow-up question lost the figures of the one before.
- Tamil, Telugu and Hindi messages could be answered in English. The reply now follows the script of the message.
- Tight headings overlapped in Tamil, Telugu and Hindi, and the page language was not announced to screen readers.
- An investor whose request was accepted was told they had not contacted a founder.
- Break-even read "0 sales a month" before any monthly cost was entered. It now asks for the costs.
- A budget told to the assistant could differ from Finance without a word. The difference is now pointed out.
- The printed Blueprint included the application's own navigation.

**Data and calculations**
- Default prices were read as dollars and inflated about 29 times for ventures in India. Reports saved earlier keep their old figures until run again.
- Quarterly and half-yearly amounts could be counted as monthly.
- The launch plan returned an error when finance was saved but incomplete.
- "500 square feet" was drafted as 500 square metres when the model dropped the unit.

**Assistant**
- Calculators ran on numbers the model had invented. They now refuse figures the person never supplied.
- An empty model answer was silent. It is now retried once and then reported.
- A request to change a saved room redrew the whole room. It now goes to that studio's own operations.

**Design studios**
- Handles did not follow the cursor in angled views, and clicks made right after pressing Measure were lost.
- A bounds check dropped wall shelving from shop layouts.

**Running the service**
- On Windows, one dropped connection could stop the server from listening. `app/core/windows_accept.py` accepts again; 3,392 dropped connections were survived.
- Fresh installs failed because of conflicting pytest versions and an undeclared database driver.

**Found on the public site (2026-12-24 and 25)**
- The hosted model could fill a structured answer with blank lines until its limit. The answer is now cut after 60 blank characters and asked for once more.
- Drafting a restaurant layout took 24 s (now 11 s) and held up other requests. The search for a free spot now starts nearby and runs outside the main loop, with the same layouts.
- 263,861 stored listings outside southern India were never searched. They are now included.
- Every visitor was recorded with the host's internal address, which made the per-address limits shared. Counting the proxies fixed that but let direct API callers invent an address. The extra proxy is now counted only for requests carrying the website's secret key.
- Requests sent at the same moment could pass a rate limit or the sign-in lock: 20 wrong passwords together were all tried. Attempts are now counted one by one, and strangers can no longer lock an owner out of a browser they have used.
- Fifteen sign-ins at once used up the free server's 512 MB and restarted it (each password check needs 64 MB). At most two now run at a time and the rest wait.
- The Cloudflare account ID appeared in request logs. That log level was raised.
- On the Location page the description could start as "a physical business", which suggested no kinds of place. It now starts with the idea, and the suggestions also use the discovery answers.
- The public assistant page told visitors to run a local script for voice typing. It now uses the browser's own recognition, or says that voice typing is not available.

## Second pass, 2026-12-27

- The Blueprint now shows what would hurt most (10% sensitivity), cheaper ways to start and what to cut if money is short, all from saved figures.
- Equipment the 3D library does not have was silently dropped. It now appears as a labelled stand-in, or is named as left out.
- A refused calculation no longer asks for a figure already answered, and the assistant no longer names a button that does not exist.
- On phones, Blueprint sections fold and the object list starts closed. The printed page no longer shows "Skip to content".
- The old report page's pitch deck, roadmap, improvement ideas, things to learn and growth ideas are back inside the Blueprint and Launch plan. Its scores and browser-stored history stay removed. It never had a layout arranging tool (an earlier note said it did); "Arrange the room" is new.

## Measurements

| Measure | Result |
| --- | --- |
| OpenStreetMap import (southern India) | 561.7 MB download; 1,318 MiB peak memory |
| Imported records | 490,165 OpenStreetMap places and 718,774 Overture listings |
| Median local place search, 500 m / 1.5 km / 5 km | 3.5 / 4.1 / 8.4 ms, before the Overture listings were added |
| Hosted database | About 605 MB of a 1,074 MB plan; the application stops new storage at 950 MB |
| API memory | 276 MB peak during a full analysis in a 512 MB container; about 246 MB online |
| Hosted assistant | About 100 neurons for a typical message; the site stops at 9,000 of 10,000 a day |

3D frame rates and page timings are in [PROJECT_STATE.md](PROJECT_STATE.md).

## Changes to tests

Expectations changed only with intended behaviour: Indian digit grouping, reworded messages, advice that is no longer software-specific, and new navigation. No assertion was weakened to make a check pass. In the browser journeys, the founder home is expected to offer two actions instead of three, because two were removed from it.

## Refinement, 2026-12-27

- New endpoints: `POST /startups/{id}/blueprint/ideas` and `POST /startups/{id}/design/arrange` (both need edit access). New fields: Blueprint `roadmap` and `deck`; location role `substitutes`.
- Money questions, rent-or-buy, vague openers and requests to state unproven claims are answered by code.
- Tests removed with the old report page covered scores and browser history (removed on purpose) and content now in the Blueprint, which has tests for the deck, roadmap, ideas and missing-information list.

## Final correction, 2026-12-29

Root causes, and what replaced them. Everything is on the local branch `product-refinement`; the starting point is the branch `baseline-before-final-correction`.

| Defect | Root cause | Resolution |
| --- | --- | --- |
| "Nothing needs attention", and finished tasks read as proof | Each page judged the venture for itself, by counting records | One calculation (`analysis/position.py`) reads the saved records. Home, Overview, Blueprint, pitch deck and assistant all show it |
| The same test suggested again after a mixed result | The next step looked only at whether payment was proven | A mixed result asks why people hesitated, and quotes the result |
| A real problem read as people wanting the product | Any supportive test counted as interest | Tests about the problem, interest and payment are kept apart |
| Blueprint said "no initial budget" beside ₹2,00,000 | The first answer was never compared with Finance | Finance is shown, with the first answer beside it |
| Template growth advice for unproven ventures | Stored analysis text was always printed | Shown only once people have paid |
| An unexplained 2% inside the margin | The fee was folded into the cost | A named line wherever the margin is shown |
| Costs counted twice, or a price for each sale read as monthly | Amounts saved from a message were added to the same message | Sources skip facts quoted from the message; costs of one sale have their own key |
| Assistant refused, or listed what it had not been told | Advice, comparisons and what-ifs shared one route | Money is calculated by code (`assistant/money.py`, `analysis/ledger.py`); advice is asked for a decision, a reason and a test |
| Purchase list kept parts and sizes of an earlier design | Synchronising only added items and quantities | Removed parts are offered for removal and changed sizes are updated. Prices and words a person typed are kept |
| The solar bench: solid block, roof through its posts, no battery | The model's boxes were drawn as given | Frames stand on legs, one roof lies across its posts with headroom, and what makes it work is listed apart from the model |
| Every app had the same screens | One template for each kind of app | Screens are drafted for each role with their own content, empty and error states |
| Bicycle stands drawn as cabinets | No model in the library, and a default size | A stand holding a bicycle |
| Drafting a launch plan could drop a saved test result | A draft replaced the whole record | Results saved before there is a plan are kept |

New serialized fields: position, `needs` and purchase-list prices on a product design; `bears_on`, `stance` and `kept_on` on kept sources; `goods`, `delivery` and `deposit` on purchase options; change type `remove`; `areas` on a layout; ledger `options` and `flat_or_each`. No endpoint or database revision was removed.

Test expectations changed with intended behaviour: the software draft limit is 4,096 tokens (ten-screen drafts were cut off at 2,048), and purchase totals now include what makes a product work.

## Release candidate, 2026-12-29

- Defects from the live audit, with causes and checks, are in the [release review](RELEASE_REVIEW.md).
- New serialized fields: guide `topic`, software design `needs`, a `reason` on the assistant status, `records_changed_at` on conversations, and `mentions` and `set_aside` on research results. No endpoint, revision or migration changed.
- Browser checks changed with the screens: an empty launch plan offers a first task instead of "0/0", break-even is read from the visible figures, and clean-up compares counts instead of expecting an empty database.
- The translation check now also reads text chosen inside `t(…)`; it found 13 missing entries.

## Final acceptance pass, 2026-12-29

| Defect | Root cause | Resolution |
| --- | --- | --- |
| A save without a version silently replaced newer work | A missing `X-Base-Version` header meant "do not check" | Missing now means "nothing saved yet", so it is refused with 409 once a record exists. The 409 body carries `version`; "save mine anyway" is sent on top of that version. Saved searches, Blueprint versions, supplier quotes and assistant updates follow the same rule |
| The Blueprint answered with a server error | A product whose parts were all removed has no size | Its size is zero and it is not listed as a design |
| Advice about an earlier design read as current, and was pitched | Only the last suggestion was dated, and assessment text never was | Every suggestion older than the latest change is dated, and left out of the pitch deck |
| "No problems." on a design | One sentence for three kinds of check | Each studio names what was checked: layout conflicts, geometric conflicts, or broken links and unreachable screens |
| A 600 × 400 mm tray became a 400 mm disc | Every tray was drawn round | A tray with two different sides is rectangular |
| A ₹200 part offered against a gap of a lakh | The three largest costs were listed whatever their size | Costs under 5% of the gap are left out |

API compatibility: a client that saves finance, procurement, launch plans, designs, sources, readiness, saved searches or Blueprint versions must send `X-Base-Version` after the first save. Restoring a version and making a variant the main design need no header: they are asked for by name and keep the history. Fourteen tests saved the same record twice without naming a version; they now name it, and their assertions are unchanged.

## Remaining limitations

- Hosted model, 24 unseen questions: 24/24 on the automatic checks, 21/24 read by hand. The three failures (rent-or-buy wording, an unproven health claim, leaked model tags) were fixed and pass when re-asked, so that set is no longer unseen. It was written after the answering code and was not run on the local model.
- Replies in Indian languages were relevant in the hosted run; no native speaker has reviewed them.
- Unusual rooms use general recipes. Items the library cannot draw appear as labelled stand-ins or are listed as left out.
- A drafted product can still have unrealistic proportions, and each redraft differs.
- Sentences written by the server stay mostly in English.
- Indirect competitors and other kinds of place come from fixed keywords. Mapped counts are not demand.
- Voice typing online uses the visitor's own browser, which may send the audio to its provider; the page says so.
- Per-address limits cannot stop someone who controls many addresses. Per-account limits still apply.
- No independent security review, native-speaker review, load test, real-user test, or test on Safari, Firefox or a real phone.
