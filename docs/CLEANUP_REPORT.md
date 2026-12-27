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
- Removed with the old report page and not rebuilt: its pitch deck, roadmap view, "things to learn", layout arranging and pitch export. Its 85 tests went with it.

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

## Remaining limitations

- New requests are answered less reliably than known ones: 10/12 on the newest unseen set, and 25/30 on the one before (13/16 of its critical scenarios), both with the local model. It can still call something affordable without knowing its price.
- A drafted product can have unrealistic proportions: one dining chair came out 1.58 m tall.
- Replies in Indian languages can be vague. The one Tamil question re-asked was answered in Tamil without a concrete next step.
- Sentences written by the server, and calculated answers from the assistant, stay in English.
- Suggested kinds of place come from fixed keywords and the founder's answers. An idea that names no known kind gets no suggestion, and the person chooses the kinds.
- Voice typing online uses the visitor's own browser. It works only where the browser offers it, and the browser may send the audio to its provider; the page says so.
- Per-address limits cannot stop someone who really controls many addresses. The per-account limits still apply.
- One request in the hosted evaluation lost its connection once and passed when repeated. The cause was not found.
- No independent security review, native-speaker review, load test, or test on Safari, Firefox or a real phone.
