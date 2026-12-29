# Release review

What was wrong before this release candidate, what was done about it, and what has and has not been checked. Recorded on 29 December 2026 on the branch `product-refinement`. This work has not been released to the public site; see [what the public site runs now](#what-the-public-site-runs-now).

## Defect register

Each row was reproduced before it was corrected. "Test" is an automated regression test; "seen" means the corrected screen or file was opened and read.

### Found in the live audit

| # | Problem and effect | Cause | Correction | Checked by |
| --- | --- | --- | --- | --- |
| 1 | Safety testing was offered as a cost to put off. A founder could have skipped it | The savings list looked only at the size of a cost | Safety, privacy, licence and insurance costs are recognised and never offered as savings | Test `test_duties.py` |
| 2 | A clinic pilot was suggested before patient privacy was prepared | Tasks had no notion of a duty that must come first | Duties come before the live step in suggested plans, and a saved plan that breaks the order is pointed out | Test `test_duties.py`; seen |
| 3 | The Blueprint said the purchase list and the design differed after they had been matched | Two pages compared them in different ways, and an old suggestion was still shown | One comparison is shared; old suggestions carry their date, and advice about the app's own records is dropped | Tests `test_procurement.py`, `test_blueprint.py`; seen |
| 4 | A solar bench was told to lay out a room | Having a workshop counted as designing a space | Someone who makes a product is sent to the product studio; the room studio stays available for the workshop | Test `test_discovery.py` |
| 5 | Location search failed when the map service was full | One kind of request, with nothing to fall back on | A second place search takes over, and the page says which kinds of place it did not look for | Test `test_geo_client.py` |
| 6 | Phone charging research returned electric vehicle papers | Matching on single words | Results about another meaning of the words are set aside, with the reason shown | Test `test_research.py`; seen with live results |
| 7 | The pitch deck crashed without 3D graphics | The 3D picture had no fallback | A scaled drawing takes its place; one failed picture cannot take the page down | Test `audit.test.tsx`; seen in a browser with 3D turned off |
| 8 | A person could send themselves a collaboration request | Only the page prevented it, and not everywhere | Refused by the server and not offered by the page | Tests `test_network.py`, `audit.test.tsx` |
| 9 | The assistant gave the wrong reason for being unavailable | Every failure used one message | Switched off, unreachable, busy and out of allowance are told apart | Test `AssistantPage.test.tsx`; seen |
| 10 | The variant table and the bill of materials gave different costs | Variants left out bought parts such as the battery | Both use the same lines | Test `test_design_api.py` |
| 11 | Overview and Blueprint repeated each other | Both printed the full reasoning | Overview says what to do now. The Blueprint is the full document and opens with an executive summary | Test `test_blueprint.py`; seen |
| 12 | Studios were weak without 3D graphics | A blank area with working-looking controls | A labelled plan or drawing with dimensions, parts and costs; controls that cannot work are off | Test `audit.test.tsx`; seen |

### Found while correcting those

| Problem | Cause | Correction | Checked by |
| --- | --- | --- | --- |
| Matching the purchase list could propose removing the battery | Bought parts were not counted as part of the design (introduced and fixed during this work) | They are kept, and compared by quantity | Test `test_procurement.py` |
| The bench was missing from the printed Blueprint | Its picture was taken inside a hidden area | Taken from a visible one | Seen in all three PDFs |
| "Voltage regulator" was read as a regulation | A loose word match | A precise one | Test `test_duties.py` |
| A task could be due after its own milestone, or before the task it waits for | Dates were never compared | Both are pointed out in the launch plan | Test `test_execution.py` |
| Labels such as "Price per customer per month" stayed in English | The check could not see text chosen while running | Translated, and the check now reads both choices | Test `i18n.test.ts` |
| Publication search began with "Manufacturing / Hardware" | A broad trade was used as the topic | Left empty, with an example, unless the description was actually read | Test `test_discovery.py` |
| The Ventures page asked for a founder's page for every role and was refused | It did not look at the person's roles | It asks only for founders | Test `VenturesPage.test.tsx` |
| On a phone, the studio tools covered the top of the model | They float over the drawing | They stand above it on a phone | Seen at 390 px |
| The Tamil Overview could scroll sideways | Long words could not wrap | They wrap | Measured at 1280, 1024 and 390 px |
| An open Blueprint kept redrawing its 3D picture, about 40 times a second. Memory grew by some 3 MB a second and a page crashed in a long test | The picture's 3D scene was never closed, and both studios drew without pause | The scene is removed once the picture is taken; the studios draw only when something changes | Measured: no drawing while idle and steady memory |

### Concerns that are not confirmed defects

- Room layouts for unusual businesses come from general recipes, so they may look generic.
- A drafted product can have unlikely proportions. The page calls it a concept, not an engineering design.

## Feature verification

Statuses: **Passed**, **Failed**, **Partially verified**, **Not tested**, **Blocked by environment**. "Blocked" here means that the AI model was switched off. Browser checks used Chrome with software-drawn 3D. "Preview" means the online preview; "local" means this build on one laptop with a separate test database.

| Area | Status | Evidence | What is missing |
| --- | --- | --- | --- |
| Automated tests, lint, types and build | Passed | 2,103 backend, ML and integration tests and 346 frontend tests collected; GitHub Actions on Linux | |
| Accounts, sessions, recovery, deletion | Passed | Local browser journey, 22 of 22 | |
| Access control | Passed | Preview: five other roles could neither read nor change three private ventures; signed out and missing-token requests refused | Independent review |
| Six role homes, requests and sharing | Passed | Preview: 5 pages for each of 6 roles. Local: supplier quotation, mentor feedback, investor summary, collaborator tasks and researcher matching | |
| Every venture page, three ventures | Passed | Preview: 8 pages × 3 ventures at 1440, 820 and 390 px, both themes, no sideways scroll or page error | |
| Finance and procurement: save, versions, restore, link | Passed | Local browser journey; tests | |
| Launch plan: create, edit, save, reload | Passed | Local browser journey | |
| Location and research | Passed | Local browser journey with live services; earlier results stay readable when a service is down | Coverage depends on the sources |
| Idle use of the graphics card | Passed | Blueprint and room studio: no drawing while idle; memory steady over 27 seconds | Hours of use |
| Studios: edit, undo, redo, save, reload, views | Passed | Local, on copies of the three demonstration designs | |
| Studios without 3D graphics | Passed | Browser with 3D turned off; tests | |
| 3D appearance | Partially verified | Software rendering at three widths, viewed by eye | A real graphics card |
| Blueprint and pitch deck as PDF | Passed | Preview: exported for all three ventures (6 to 7 and 9 pages). Every page of the local exports was viewed | |
| CSV and text exports | Passed | Preview | |
| Discovery questions to Blueprint | Passed | Local browser journey: five kinds of founder, a resumed draft, changed answers. Its one other step asks the assistant (see below) | |
| Hindi, Tamil and Telugu | Partially verified | Preview: four pages in each language; a phone-width journey without layout problems | Native-speaker review; server sentences are partly English |
| Keyboard | Partially verified | 30 of 30 stops on Overview show focus and have a name | Other pages; a screen reader |
| AI drafting and assistant answers | Blocked by environment | The unavailable state was checked | A run on unseen questions with the model on |
| Many people at once, long-running memory | Not tested | | |
| Rollback of a release | Not tested | Steps are written below | |

## Demonstration ventures

All people, prices and plans are fictional. Mapped businesses and publications are real records.

| Venture | Kind | Design | Capital needed | Money available | Break-even | Launch tasks |
| --- | --- | --- | --- | --- | --- | --- |
| Canopy Garden Café | Physical business | Room of 9 × 11 m | ₹23,09,106 | ₹20,00,000 (₹3,09,106 short) | 1,141 sales a month | 8 |
| Suryaseat Solar Charging Bench | Physical product | 1800 × 900 × 2200 mm, 16 parts | ₹5,40,196 | ₹12,00,000 | 5 benches a month | 7 |
| CareQueue Clinic Scheduling | Software | 13 screens | ₹5,92,557 | ₹9,00,000 | 77 clinics | 7 |

## Limitations

- **Assistant quality on this build is unverified.** Inference was switched off for this work. Earlier results are in [PROJECT_STATE.md](PROJECT_STATE.md) and were below target.
- 3D was viewed with software rendering. Appearance and frame rate on a real graphics card were not checked again on this build.
- No independent security review, native-language review, screen-reader test, load test, real-user test, or test on Safari, Firefox or a physical phone.
- Some sentences written by the server, and everything a founder types, stay in the language they were written in.
- Product designs are concepts. Nothing here checks strength, electrical safety or manufacturability.
- The free hosting sleeps when idle; the first request can take about a minute.

## Preview and deployment

| | |
| --- | --- |
| Preview site | https://ventureforgeai-preview.vercel.app (Vercel, not indexed by search engines) |
| Preview API and database | Render free service and its own free PostgreSQL database, which expires on 28 January 2027. Assistant switched off |
| Branch | `preview/refinement`: the same application as `product-refinement`, plus the preview's address, seed data and `render.preview.yaml` |
| Data | Loaded from `scripts/preview_seed.json.gz` when the database is empty |
| Sign-in | Six fictional accounts, one for each role. The details are given privately, not in this repository |

### What the public site runs now

On 29 December at 11:11 (IST) pull request 3 merged that morning's preview branch into `main`. Render then deployed that build to the production API. The public website did not follow, because the preview's settings turn automatic deployment off, so it is still the version of 24 December. Between the two no API route was removed and no database migration was added.

`main` also holds the preview's own `vercel.json`, which sends `/api` to the preview. **Do not build the public website from `main` as it stands.** `product-refinement` already contains `main` and restores the public address.

To release after approval: merge `product-refinement` into `main`. Render applies any pending migration when it starts, and Vercel builds the site. Take a Neon backup branch first; to go back, redeploy the previous commit.
