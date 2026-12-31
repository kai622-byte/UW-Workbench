---
title: The docs match the code - Plan
type: docs
date: 2026-12-31
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The docs match the code - Plan

## Goal Capsule

- **Objective:** Nineteen statements in `README.md` and `docs/` that the code has overtaken are true again, and one old recipe that gives wrong results says so.
- **Means:** The exact replacements in the tables "Corrections" and "Rows of the decision log" (U1). They go in as they stand.
- **Authority:** `AGENTS.md`, then this plan. Every old text and every proof was read on the base, commit `047d250e5ca748e0c8c7e0fa9a6122a941488fcf` on `main`.
- **Stop conditions:** Stop and report when an old text is not in its file exactly once, when a file outside `README.md` and Markdown under `docs/` would have to change, or when a test would have to change.
- **Execution profile:** One pull request, documents only.

---

## Product Contract

### Summary

Each wrong statement is replaced by the shortest true one, in the voice of its document. The table of corrections names the place, the old text, the new text and the code that proves it.

### Problem Frame

The code moved on and these sentences stayed. The review pack tells IT that no model has a tool and that the Foundry route is not built. The read-me says most of the product is still to come. The plan steers triage by a table that no score reads.

### Requirements

- R1. Every changed statement is true on the base, with its proof in this plan.
- R2. Only `README.md` and Markdown under `docs/`, outside `docs/contracts/` and `docs/manual/`, changes. No file is removed or renamed.
- R3. Only the wrong words change: no heading, order, style or addition beyond them.
- R4. Dated plans, decisions and work orders stay as history, except for the one pointer (C34).
- R5. A row of the decision log changes only where the code shows that its decision is built.
- R6. No test changes.

### Scope Boundaries

Seen and left out, because the file or the text is outside R2 or R4:

- The diagram `docs/review-pack/data-flow.mmd` and its three pictures (`.svg`, `.png`, `.excalidraw`) still draw arrow 11 dotted as "not built yet" and Microsoft Foundry as "in progress". C16 makes the page say how to read that.
- `docs/review-pack/build-flow.mmd` and its pictures name two of the three things CI keeps (C33 names the third).
- `docs/review-pack/model-inventory.toml` and the page made from it.
- The list of open points and the rows M1, M4 and M7 in `docs/review-pack/threat-model.md`: `docs/lanes/port-pack.md` rewrites them.
- `docs/contracts/`, `AGENTS.md`, `CLAUDE.md`, `docs/manual/`, scripts, settings, tests and app code.

---

## Planning Contract

### Key Technical Decisions

- KTD1. In dated points of the plan (C7 to C10) a short note is added and the decision's own words stay. The points are history that `AGENTS.md` sends readers to.
- KTD2. The threat model keeps its heading "Approved and not yet built: what will change this model", because `docs/lanes/port-pack.md` names it. The sentence below the heading says what is so now (C2).
- KTD3. The decision log does not claim to be complete up to a day (C19). The key figures of depth contract section 19 are from 23 November 2026 too and have no row.

### Assumptions

- The figures in C32 come from the accuracy report that CI made on `06c1685bf8` from the same recordings, generator and readers: `git diff 06c1685 047d250 -- evals synth api/app/extraction api/app/llm.py` is empty.

### Corrections

F is the number of the finding. A text in the table is everything between its outer backticks. C15 and C34 hold characters a table cannot show and stand below it.

| # | F | Place | Exact old text | Exact new text | Proof |
|---|---|---|---|---|---|
| C1 | 1 | `docs/review-pack/threat-model.md:5` | `the owner decides the order (the list at the end).` | ``the owner decides the order (the list at the end). Built since that day: the underwriter agents, which work through tools and under a cap on the cost of each run; the hazard grades from public sources; and the model routes through Microsoft Foundry. `docs/review-pack/data-flow.md` describes them (the agents in rows 13 and 14, Foundry in row 11, the hazard services below the first table), and `docs/lanes/port-pack.md` rewrites this page.`` | `api/app/agent/tools/__init__.py:21`, `api/app/agent/settings.py:27`, `api/app/outside/public_hazards.py:65`, `api/app/llm.py:425`, `:511` |
| C2 | 1 | `docs/review-pack/threat-model.md:122` | `Three things are decided and not in the code. Each adds a boundary, and this page has to be extended before each is built, not after.` | ``Three things were decided and not in the code on 23 November 2026, and stand here as they were decided. Each adds a boundary. All three have been built since: `docs/review-pack/data-flow.md` describes them, and `docs/lanes/port-pack.md` rewrites this page.`` | as C1 |
| C3 | 2 | `docs/review-pack/README.md:11` | `No model has a tool today. Underwriter agents that work through tools are approved and not built (design decision 21); the threat model says what they will change.` | `A model has tools in one place: the underwriter agents (design decision 21), which a person starts. No tool confirms a value, moves or declines a submission, or writes to a broker; rows 13 and 14 of the data-flow page describe them.` | `api/app/agent/tools/__init__.py:21`, `api/app/routers/agent.py:55`, `api/tests/test_agent_bounds.py:164`, `:312` |
| C4 | 3 | `README.md:159` | `?ref=m1-intake-extraction"` | `?ref=main"` | `infra/azure/setup-review-links.sh` is on `main`; the branch `m1-intake-extraction` is no longer on GitHub (`git ls-remote`) |
| C5 | 4 | `README.md:7` | `**It has not yet been run against the live API**, so there is no accuracy baseline: see` | `Its accuracy is reported from recorded responses: see` | `evals/recordings/`, `.github/workflows/ci.yml:154-164` |
| C6 | 4 | `README.md:140` | `**No baseline has been measured yet, on purpose.** Measuring and tuning extraction is saved for a later milestone, once the provider for each slot is settled (it may be a third-party one). Until then the report shows the built-in provider as "not measured" (it never guesses) and the placeholder at 0%. When the time comes, GitHub Actions →` | ``**The recorded responses are in `evals/recordings/`, and CI reports accuracy from them.** The report shows a document with no recorded response as "not measured" (it never guesses) and the placeholder at 0%. To record again, GitHub Actions →`` | as C5, and `evals/uw_evals/report.py:225-226`, `:241-248`, `api/app/extraction/placeholder.py:14` |
| C7 | 5 | `docs/plan.md:329` | `The first live run of the sample inbox moves to the end of the foundation step.` | ``The first live run of the sample inbox moves to the end of the foundation step. Superseded: recorded responses are in `evals/recordings/` and CI reports accuracy from them.`` | as C5 |
| C8 | 6 | `docs/plan.md:764` | `Spotted flags, red and green, as design decision 19 and point 20 have them` | `Spotted flags, red and green, as design decision 19 and point 20 have them (since point 83 nothing: point 26)` | `api/app/agent/tools/playbook.py:13-36` starts no reading; `api/app/ai_check/check.py:403`, `:423` reads after the agents |
| C9 | 6 | `docs/plan.md:772` | `and starting the playbook reading.` | `and starting the playbook reading (since point 83 no longer: point 26).` | as C8 |
| C10 | 6 | `docs/plan.md:784` | `started through a tool and unchanged: a flag still moves` | `started through a tool and unchanged (since point 83 no tool starts it: the AI check reads the documents after the agents, depth contract 24): a flag still moves` | as C8 |
| C11 | 7 | `docs/enterprise-connectors.md:3` | `The existing **Run** action can use` | `The agents of the **AI check** can use` | `api/app/routers/agent.py:55` is the one route that starts an agent |
| C12 | 7 | `docs/enterprise-connectors.md:50` | `posts to the real Run endpoint as Priya. The line selector starts two independent reviews.` | `posts to the real AI check endpoint as Priya and asks for both agents. It starts two independent reviews.` | `api/tests/test_agent_foundry.py:282-306` |
| C13 | 8 | `docs/databricks.md:150` | `The existing human Run action covers one active Property or Casualty line.` | `An AI check that a person starts covers one active Property or Casualty line.` | `api/app/routers/agent.py:55`, `api/app/agent/work.py:177-182` |
| C14 | 7, 8 | `docs/plan.md:163` | `use the same tools, evidence checks and human Run action.` | `use the same tools and evidence checks, and a person starts them with the AI check.` | as C11 |
| C16 | 9 | `docs/review-pack/data-flow.md:3` | `An arrow drawn dotted is not built.` | `An arrow drawn dotted was not built when the diagram was drawn; its row says how it stands now.` | as C15; row 12 still says "Not built" |
| C17 | 10 | `docs/review-pack/decisions.md` | 38 status cells: see "Rows of the decision log" | | there |
| C18 | 10 | `docs/review-pack/decisions.md:101` | `decided (the underwriter agents; nothing in it is built)` | `decided (the underwriter agents)` | as C3 |
| C19 | 11 | `docs/review-pack/decisions.md:3` | `Where every decision about the workbench is written down, with its date, so a reader can find the source.` | `Where the decisions about the workbench are written down, with their dates, so a reader can find the source. The log was built on 23 November 2026; of what was decided later it holds point 74 alone, and a decision that is not here may still have been made.` | Point 74 is the log's only row dated after 23 November 2026; `docs/plan.md` section 14 runs to point 83 |
| C20 | 11 | `docs/review-pack/README.md:3` | `and where every decision is written down` | `and where the decisions are written down` | as C19 |
| C21 | 13 | `docs/screens.md:134` | `Office is hidden at first too, except for an underwriter, who sees it.` | `Office is hidden at first too, except for a person who can assign submissions, who sees it.` | `web/src/pages/WorkQueue.tsx:355-358`, `:604`, `:640` |
| C22 | 14 | `docs/screens.md:311` | `"1 item is still open. You can hand off anyway.", or nothing.` | `"1 item is still open. You can hand off anyway.", or nothing. A preliminary score is named there too ("The AI check", part E).` | `web/src/lib/next-step.ts:196-200` |
| C23 | 15 | `docs/screens.md:1393` | `  4  Flags against the playbook           (done)     2 flags spotted, not yet confirmed` | `  4  Flags against the playbook           (done)` | `api/app/agent/steps.py:73-78` counts step 2 only |
| C24 | 18 | `docs/plan.md:19` | `Triage reads the carrier's profitability table and the broker's record of quotes and binds` | `Triage reads the broker's record of quotes and binds` | `api/app/triage/profitability.py:1-4`, `api/app/triage/score.py:1-22` |
| C25 | 18 | `docs/plan.md:145` | `triage (rules + profitability table + hit ratio)` | `triage (rules + playbook flags + hit ratio)` | as C24 |
| C26 | 18 | `docs/plan.md:89` | `Runs the published appetite guide's rules, looks up the profitability tier, reads the broker's hit ratio` | `Runs the published appetite guide's rules, reads the broker's hit ratio` | as C24 |
| C27 | 18 | `docs/plan.md:635` | `Appetite guide and profitability carry the ranking when the hit ratio is left out` | `Appetite guide and the playbook's flags carry the ranking when the hit ratio is left out` | `api/app/queue/shapes.py:99-111` ranks by tier, then score; as C24 |
| C28 | 19 | `docs/screens.md:9` | `A tier is a chip with its word: Adverse the fail octagon, Caution the refer triangle, Attractive the pass check, Note a neutral chip.` | `A tier is no signal and takes none of these marks: the submission's is its word on the tier's own fill, a line's is text in the tier's own colour (section 12).` | `web/src/lib/status.ts:69-83`, `web/src/components/ui/marks.tsx:310`, `:336`, `:362` |
| C29 | 21 | `README.md:5` | `milestones 0 (foundations), 1 (intake and extraction) and 1b (design refresh) are built.` | `the path from intake to ready for rating is built, with recorded outcomes and portfolio management.` | `api/app/main.py:167-181` |
| C30 | 21 | `README.md:5` | `Next: the foundation step, the whole-path contract, then clearance, triage, risk, hand-off and portfolio built in parallel lanes (plan section 11).` | `Clearance, triage, risk and the hand-off follow. What comes next is in plan section 11.` | as C29 |
| C31 | 21 | `docs/plan.md:315` | `Built so far: milestones 0, 1 and 1b. From here the build is trunk and lanes` | `Built so far: milestones 0, 1 and 1b, Steps 1 to 4 and depth passes of Step 5. From milestone 1b on the build is trunk and lanes` | as C29; `docs/plan.md:480` for the demo |
| C32 | 22 | `README.md:136` | `The test set is 72 documents from 24 synthetic submissions (2,710 labelled values)` | `The test set is 68 documents from 24 synthetic submissions (4,947 labelled values)` | `evals/uw_evals/dataset.py:41-52`, `evals/uw_evals/cli.py:22`; the counts are the accuracy report's (Assumptions) |
| C33 | 23 | `docs/review-pack/data-flow.md:68` | ``The accuracy report, and from a push to `main` the bills of materials`` | ``The accuracy report, the test parts' records, and from a push to `main` the bills of materials`` | `.github/workflows/ci.yml:163`, `:220`, `:268`, `:327` |

C15 (finding 9), `docs/review-pack/data-flow.md:43`, the whole row. Proof: `api/app/llm.py:425`, `:511`, `api/app/agent/work.py:115-129`, `api/app/agent/foundry.py:215`, `:424-428`. Old, then new:

```text
| 11 | The API to Microsoft Foundry | Not built. Would carry what 10 carries | In progress in lane `bg-foundry-route` | |
```

```text
| 11 | The API to Microsoft Foundry | What 10 carries, only when `MODEL_ROUTE` names a Foundry route. With `AGENT_RUNNER` set to `foundry-gpt`, also what a run of an underwriter agent carries (13) | HTTPS, with the Foundry resource's own key. A route never falls back to another | `api/app/llm.py` (`FoundryGptClient`), `api/app/agent/foundry.py` (`FoundryRunner`), `docs/lanes/bg-foundry-route.md` |
```

C34 (the pointer), `docs/plans/2026-12-27-1826-test-fixed-week-plan.md:197`. Proof: `scripts/ci/another-day.sh:34` replaces the database's own clock, `api/tests/another_day.py:134` gives the message. Old, then new:

```text
### The later dates

Nobody changes the computer's own clock.
```

```text
### The later dates

> **Since item 104:** do not follow the recipe below; its `public.now()` leaves the times the database fills in by itself on the real date. Use `bash scripts/ci/another-day.sh <moment>`. For a moment that is not in `DAYS` (`api/tests/another_day.py`) the tests run on both clocks, and the run ends red with "no day is known for".

Nobody changes the computer's own clock.
```

### Rows of the decision log

C17 (finding 10), `docs/review-pack/decisions.md`. Only the status cell changes. H1 to H15 go from `decided (not built; lane m5k-hazards)` to `decided`, A1 to A21 from `decided (not built; waits for its contract step)` to `decided`. The two design decisions keep their pointer. Points 28 and 32 (`:107`, `:111`) stay "not to be built now": the code draws both as "Not available yet".

| Row | Line | Proof that it is built |
|---|---|---|
| Design decision 21 | 44 | `api/app/agent/tools/__init__.py:21`. New status: `decided (section 14, points 23 to 27)` |
| Design decision 22 | 45 | `api/app/agent/skills.py:328`, `:345`, `api/app/approval.py:34`, `:193`, `api/app/agent/definition.py:57`. New status: `decided (section 14, point 25)` |
| H1 | 294 | `api/app/outside/location_grades.py:169`, `:233` (two connectors) |
| H2 | 295 | `api/app/config.py:149`, `api/app/outside/location_grades.py:251` |
| H3 | 296 | `api/app/outside/public_hazards.py:214` |
| H4 | 297 | `api/app/outside/location_grades.py:294` |
| H5 | 298 | `api/app/outside/public_hazards.py:265` |
| H6 | 299 | `api/app/outside/public_hazards.py:81` |
| H7 | 300 | `api/app/outside/public_hazards.py:91` |
| H8 | 301 | `api/app/outside/public_hazards.py:95`, `:109` |
| H9 | 302 | `web/src/pages/submission/property/grades.tsx:420`; no crime grade in `api/app/outside/public_hazards.py:81` |
| H10 | 303 | `api/app/outside/public_hazards.py:76`, `api/app/outside/location_grades.py:294` |
| H11 | 304 | `api/app/outside/public_hazards.py:49`, `:173` |
| H12 | 305 | `api/app/property/grades.py:254` |
| H13 | 306 | `api/app/outside/public_hazards.py:65`, `:153` |
| H14 | 307 | `api/app/outside/public_hazards.py:48`, `Makefile:72` |
| H15 | 308 | `api/app/property/grades.py:338` |
| A1 | 309 | `api/app/agent/kinds.py:13` |
| A2 | 310 | `api/app/routers/agent.py:55`, `api/app/auth/permissions.py:65` |
| A3 | 311 | `api/app/agent/steps.py:17-18` |
| A4 | 312 | `api/app/agent/tools/__init__.py:21`, `api/tests/test_agent_bounds.py:164` |
| A5 | 313 | `api/app/agent/checks.py:287`, `api/app/agent/tools/reading.py:333`, `api/tests/test_agent_bounds.py:353` |
| A6 | 314 | `api/app/agent/definition.py:57` |
| A7 | 315 | `api/app/enums.py:311`, `api/app/approval.py:34`, `:111` |
| A8 | 316 | `api/app/agent/skills.py:149`, `:328` |
| A9 | 317 | `api/app/agent/tools/skills.py:13`, `:27` |
| A10 | 318 | `api/app/agent/definition.py:80`, `api/app/agent/work.py:567` |
| A11 | 319 | `api/app/agent/settings.py:27`, `api/app/agent/work.py:407` |
| A12 | 320 | `api/app/agent/checks.py:144`, `api/app/agent/findings.py:41` |
| A13 | 321 | `api/tests/test_agent_bounds.py:250`, `:480` |
| A14 | 322 | `api/app/agent/tools/recording.py:46` |
| A15 | 323 | `api/app/agent/tools/playbook.py:13`, `api/app/ai_check/check.py:423` |
| A16 | 324 | `api/app/agent/findings.py:119`, `:142` |
| A17 | 325 | `api/app/agent/findings.py:216`, `api/app/routers/feedback.py:59` |
| A18 | 326 | `api/app/agent/runner.py:122`, `api/app/agent/managed.py:206`, `api/app/agent/foundry.py:215` |
| A19 | 327 | `api/app/agent/work.py:1097`, `api/app/agent/forgetting.py:14`, `api/app/intake/deletion.py:455` |
| A20 | 328 | `api/app/models/submission.py:153`, `api/app/intake/pipeline.py:831` |
| A21 | 329 | `api/app/agent/managed.py:175` |

---

## Implementation Units

### U1. Put the corrections in

- **Goal:** The 34 corrections are in their files, word for word.
- **Requirements:** R1 to R6.
- **Dependencies:** none.
- **Files:** `README.md`, `docs/plan.md`, `docs/screens.md`, `docs/databricks.md`, `docs/enterprise-connectors.md`, `docs/review-pack/README.md`, `docs/review-pack/threat-model.md`, `docs/review-pack/data-flow.md`, `docs/review-pack/decisions.md`, `docs/plans/2026-12-27-1826-test-fixed-week-plan.md`.
- **Approach:** Replace each old text once by its new text. In C17 change the status cell of the 38 named rows, and no other row. Then read the difference once against the tables.
- **Test expectation:** none -- documents only. `api/tests/test_review_pack.py` already reads the pages that change.
- **Verification:** The difference holds the 34 corrections and nothing else.

---

## Verification Contract

| Check | What it covers |
|---|---|
| `git diff --stat` | the ten files of U1 and this plan, no other |
| `uv run pytest api/tests/test_review_pack.py` | `test_every_cited_file_and_symbol_exists` and `test_citations_start_at_the_repository_root` (C1, C2, C3, C15, C16, C19, C20, C33), `test_every_decision_row_resolves_to_its_source` (C17, C18; it also looks up the log's headings in `docs/plan.md`, so C7 to C10, C14, C24 to C27 and C31), `test_the_pack_holds_no_azure_host` and `test_the_pack_holds_no_identifier` (all of the pack), `test_the_committed_inventory_is_a_fresh_one` (the inventory, untouched) |
| `make check` | the one full local check, once, when the change is finished |

No test reads `README.md`, `docs/screens.md`, `docs/databricks.md`, `docs/enterprise-connectors.md` or `docs/plans/` for their wording, and the repository has no link check or word list for documents.

---

## Definition of Done

- The 34 corrections are in, word for word, and nothing else changed (R1 to R5).
- `api/tests/test_review_pack.py` and `make check` pass with no test changed (R6).
