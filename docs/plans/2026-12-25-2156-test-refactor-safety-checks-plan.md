---
title: Workbench refactor safety checks - Plan
type: test
date: 2026-12-25
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Workbench refactor safety checks - Plan

## Goal Capsule

- **Objective:** Someone who later reorganises the workbench's code learns from the normal test run, before release, if a move stopped the app starting, silently switched off automatic work, left a customer package incomplete, or changed a submission's score.
- **Means:** Two new test files and one file of recorded results, with no product change (KTD1).
- **Authority:** `AGENTS.md`, then `docs/contracts/whole-path.md`, then this plan. Facts here were read from commit `15e191790318dd93f377311eb14fe604c91e9a69`.
- **Stop conditions:** Stop and report if a check can only pass by editing product code, a script, `api/tests/conftest.py`, a dependency or a setting. Stop if a recorded score looks wrong against the appetite rules: that is a finding, not a value to record.
- **Execution profile:** One pull request, five units in order, one coding session. The coordinator decides when it is reviewed, merged and followed by the refactor.

---

## Product Contract

### Summary

Add four checks to the normal Python test run. They describe how the code behaves today: which way imports go, which functions are named as text, what each customer package holds, and what the seeded submissions score. Each check is proved by one deliberate break in a throwaway copy.

### Problem Frame

A refactor moves files and imports. Four kinds of damage from a move can pass today's tests:

- A delayed import hides a new dependency, because nothing fails until that function runs.
- A stage, listener or job is named as text, such as `app.property.grades:on_facts`. `app.listeners.run` catches the failure of a wrong name and logs it, and the tests keep listeners off, so the automatic work just stops.
- The two customer packages leave out different modules. CI builds only the Databricks package, so a break in the customer install shows up at a customer.
- Existing score tests use small cases. None compares whole results, with tiers, components and reasons, across the seeded book.

### Key Decisions

- **Tests only in this phase.** (session-settled: user-directed — chosen over starting the refactor with its checks: today's behaviour has to be recorded before anything moves.) Governs R13.
- **Today's exceptions are recorded, not fixed.** Existing loops and two-way dependencies stay; only new ones fail. Governs R1, R2, R3, R8.

### Requirements

**Import direction**

- R1. A new import loop at load time fails, and the failure names the modules in it.
- R2. A new import of the entry modules (`app.main`, `app.routers.*`) from other code fails, whether it is at the top of a file or delayed.
- R3. A new outward import from a foundation module, or a new two-way dependency between packages, fails.
- R4. A delayed import is never reported as a load-time loop, and a type-only import is never reported at all.

**Named targets**

- R5. Every stage file, stage listener, fact listener and job named as text loads and accepts the arguments its caller passes.
- R6. An `on_stage` or `on_facts` function, or a workflow file with `actions`, that no list names fails. The order of the jobs is fixed.

**Customer packages**

- R7. Each package's layout, assembled by that package's own script, holds every module its load-time imports and named targets need, at the paths the app expects.
- R8. The modules each package leaves out, and the delayed imports that point at them, are exactly the recorded ones.
- R9. Each assembled layout starts on its own, with the repository off the path.

**Scores**

- R10. Every generated submission gets its recorded state, tier and score on a freshly seeded book.
- R11. A named sample also gets its recorded line tiers, weights, components and reasons, in order.
- R12. The results are the same whatever the real date is.

**Safety**

- R13. No product code, script, dependency, lockfile, schema, setting, access rule, clearance rule or score changes.

### Acceptance criteria

| AC | Must be true | Proved by | The break that must fail it |
|---|---|---|---|
| AC1 | Today's code passes the import check with only the recorded exceptions | U1 | B1 |
| AC2 | Small made-up modules show each import kind sorted correctly, and a made-up load-time loop is caught | U1 controls | Built in |
| AC3 | All 36 named targets load and take three positional arguments | U2 | B2 |
| AC4 | Both layouts hold what they need and leave out only what is recorded | U3 | B3 |
| AC5 | Both layouts start in a separate process | U3 control | B3 (customer install only) |
| AC6 | All 56 generated submissions match their recorded state, tier and score | U4 | B4 |
| AC7 | The sample matches in full, and covers every case listed in U4 | U4 | B4 |
| AC8 | Results do not move with the real date | U4 and U5 | B5 |
| AC9 | The change is exactly three new files, and the full checks pass | U5 | `git diff --stat` against the base |

### Scope Boundaries

- No import, file or function is moved, including the 22 delayed imports that would make a loop at the top of a file. That is the refactor itself.
- Outside sources (`SOURCES`) and seed steps (`STEPS`) are not checked again: every seeded test run already loads them.
- The web app is not covered. The checks protect Python modules and packages.
- The packages are not built in full. No web build, no `uv` export and no archive: the CI `apps` job and the release steps own those.

#### Deferred to Follow-Up Work

- The seed's hand-off step reads the real date (see Risks). It needs its own small fix, and the effect could show from 2 January 2027.
- Building the customer install in CI.
- Mapping `scripts/**` to these tests in `.gstack/pregate.json`, which maps it to none today.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Two test files.** `api/tests/test_module_boundaries.py` holds the import, target and package checks, which read the same sorted imports and need no database. `api/tests/test_seeded_scores.py` needs the seeded database. An import-checking library was rejected: it is a new dependency and does not know the packages.
- KTD2. **Four import kinds, read from source without running it.** Plain and guarded imports (inside a top-level `if` or `try`) run at load. Delayed imports (inside a function) run on a call. Type-only imports never run. Loops count load-time imports only. Direction counts load-time and delayed imports. This is how an intended delay is told apart from a new dependency.
- KTD3. **Exceptions are exact sets in the test, each with a short reason.** A new entry fails, and so does one that no longer exists, so the lists cannot go stale.
- KTD4. **Layouts come from the real `stage()` in each script.** The test loads the script with `runpy` and replaces only `build_web` and the `uv` calls. Copying the file rules into the test was rejected, because the copy would drift. `stage()` reads a committed revision, so the check reads `HEAD` and does not see uncommitted edits.
- KTD5. **Score again; never compare stored scores.** The test calls `score_submission` in `api/app/triage/run.py`, which every real scoring path uses. One stored score is unsafe to compare, because a document flag made `rerun_kept` score that file again on the real date.
- KTD6. **Score as of 14 November 2026, two days before the book day.** The seed's hand-offs record outcomes dated 15 November on files it picks using the real date. Ending the history window on the 14th leaves them out, and the generated closed history is the only history read.
- KTD7. **No switch rewrites the recorded results.** On a mismatch the test writes what it found to a temporary file and names it. A person compares and copies, so a changed score is always a decision.

### Technical design

This shows the intended shape, not code to copy.

```mermaid
flowchart TB
  S[Source of api/app] --> P[Sort imports into four kinds]
  P --> D[Import direction]
  P --> K[Package fit]
  L[Real stage of both scripts at HEAD] --> K
  N[Lists of named targets] --> T[Targets load and take their arguments]
  N --> K
  K --> R[Each layout starts in its own process]
  G[Fresh seed, book day 16 November 2026] --> C[Score as of 14 November, real clock replaced]
  C --> F[Compare with recorded results]
```

### How the tests control every date

| Date that could reach a score | Where it comes from | Control |
|---|---|---|
| Receipt, effective, loss, policy and closed-history dates | `synth` works them out from the book day and a fixed seed, with no clock | `AS_OF` (16 November 2026) in `api/tests/conftest.py` |
| Days to the effective date, years in business, vehicle and roof age, five years of claims | The file's own dates | Same as above |
| The broker's 24-month history window | `as_of`, or the real date when none is given (`api/app/triage/score.py:323`, `api/app/triage/hit_ratio.py:404`) | The test always passes 14 November 2026 |
| Outcomes the seed's hand-offs record | Dated 15 November, but on files chosen by a lapse check against the real date (`api/app/seed/handoff.py:151`, `api/app/clearance/holds.py:36`) | Outside the window (KTD6). The test also asserts that every outcome in the window came from the closed history |
| The real date, by any route | `clock.today`, which calls `clock.real_today` | While scoring, `clock.real_today` is replaced with 1 January 2031. A leak would empty the window and change the results |
| The score stored for the file with a document flag | Scored again on the real date while seeding | Stored scores are never compared (KTD5) |
| Receipt date of the five delivered files | `datetime.now` in `api/app/ingestion/deliveries.py:494` | Only the 56 ids in `dataset.submissions` are scored |
| Day a document was read, and when a row was written | The real time | Left out of the comparison, with ids and notes |

### Exceptions recorded today

- **Load-time loops, two:** `app.decisions`, `app.fact_reads`, `app.models`; and `app.agent.loss_values`, `app.agent.tools`, `app.agent.tools.playbook`, `app.agent.tools.reading`.
- **Importers of entry modules, four:** `app.seed.brief` and `app.seed.handoff` (both use `app.routers.submissions.assign`), `app.installation.release` (`app.main`, delayed), and `app.main` itself for the routers.
- **Outward imports from foundation modules:** `app.models` to `app.decisions` at load; `app.db` to `app.databricks.database` and `app.databricks.workspace`, delayed. Foundation means `app.enums`, `app.config`, `app.db`, `app.clock`, `app.models`, `app.schemas`, `app.development`, `app.vin` and `app.money_words`.
- **Two-way package pairs, 30, type-only imports left out:** activity/listeners, agent/databricks, agent/installation, agent/intake, agent/outside, approval/rules, approval/triage, assurance/installation, clearance/outside, clearance/workflow, databricks/db, databricks/installation, databricks/outside, databricks/storage, decisions/models, extraction/intake, facts/rows, facts/workflow, followups/tick, guide/triage, handoff/risk, handoff/workflow, installation/intake, installation/llm, operations/portfolio, portfolio/queue, property/rules, queue/triage, routers/seed, triage/workflow.
- **Guarded imports, two that may be missing from a package:** `app.development` (`api/app/config.py:27`) and `app.routers.auth_demo` (`api/app/routers/auth.py:108`).

| Package | Ships | Leaves out | Delayed imports of what is left out |
|---|---|---|---|
| Customer install | 302 of 334 modules | `app.databricks.*` (11), `app.seed.*` (18), `app.development`, `app.outside.custody`, `app.routers.auth_demo` | From `app.agent.foundry`, `app.agent.work`, `app.db`, `app.installation.recovery` and `app.storage`, to `app.databricks.*` |
| Databricks | 306 of 334 modules | `app.seed.*` (18), `app.installation.` `__main__`, `cluster`, `profile`, `service`, `stores`, `windows`, `wizard`, `app.databricks.operator`, `app.development`, `app.routers.auth_demo` | From `app.routers.auth` to `app.installation.service` |

Both packages ship only `uw_synth/__init__.py` (empty) and `uw_synth/sanctions.py`. `app.outside.sanctions` needs the second at load. `app.intake.startup` delays `uw_synth.cli`, which neither ships.

### Assumptions

- The counts and lists above came from reading source, not from running it. The builder's first run is the authority; a difference is reported before it is recorded.
- Importing `app.main` in an assembled layout opens no database connection. U3 confirms this first. If it does, that control stops at importing every shipped module `app.main` needs.
- About a dozen submissions are enough to cover the cases in U4. The number may change; the cases may not.

### Risks

| Risk | Effect | Answer |
|---|---|---|
| **The seed has a date limit already.** Files received 2 to 15 November clear for 60 days, and the hand-off step checks that against the real date. From as early as 2 January 2027 it passes some over; after 15 January it may find none of the generated files | Existing tests that need handed-off files may start failing with no code change. The new checks are not affected | Report to the owner now as separate work. If the builder runs after 1 January, compare any failure with the untouched base first |
| Recorded results lock in a wrong score | A mistake looks approved | Work out at least two sample entries by hand from the appetite rules and playbook before recording |
| The lists are a chore during the refactor | People edit them without thought | Each entry has a reason, and the failure says which import to look at |
| The package check reads only committed code | An uncommitted break passes locally | The failure and the test's docstring say so; CI always runs on a commit |
| Two document flags on one file would be ordered by random id | Reasons could swap places | Only one such flag exists today. The test asserts at most one per sampled file |

### Sources

- Named targets: `api/app/workflow/__init__.py`, `api/app/decisions.py`, `api/app/tick/__init__.py`, `api/app/listeners.py`.
- Packages: `scripts/build-install.py:45`, `scripts/build-databricks.py:35`, and the `apps` job in `.github/workflows/ci.yml`.
- Scores: `api/app/triage/run.py:108`, `api/app/triage/score.py:304` and `:1202`, `api/app/triage/tiers.py`, `api/app/triage/hit_ratio.py`.
- `docs/solutions/` holds one note, on browser object URLs. It does not apply here.

---

## Implementation Units

### U1. Import direction

- **Goal:** A new loop or a dependency in the wrong direction fails, with intended delays allowed.
- **Requirements:** R1, R2, R3, R4
- **Dependencies:** None
- **Files:** `api/tests/test_module_boundaries.py` (new)
- **Approach:** Sort every import in `api/app` as KTD2 says. Count package `__init__` files as loaded when a module inside them is. Compare loops, entry importers, foundation imports and two-way pairs with the recorded sets (KTD3).
- **Patterns to follow:** Plain asserts with a message that names the offender, as in `api/tests/test_schema.py`. Keep comments within `scripts/ci/comment-policy.py`.
- **Test scenarios:**
  - Today's source matches all four recorded sets exactly.
  - Control: made-up modules with a plain, guarded, delayed and type-only import are each sorted correctly.
  - Control: a made-up two-module loop is reported when both imports are plain, and not when one is delayed or type-only.
  - Control: a made-up delayed import of a router is still reported as a direction problem.
- **Verification:** The file passes with PostgreSQL stopped, and B1 fails it.

### U2. Named targets

- **Goal:** A renamed or moved target cannot silently stop automatic work.
- **Requirements:** R5, R6
- **Dependencies:** U1
- **Files:** `api/tests/test_module_boundaries.py`
- **Approach:** Take the names from the real lists: `STAGE_FILES` (10), `STAGE_LISTENERS` (5), `FACT_LISTENERS` (7) and `JOBS` (14). Load each with the app's own loader (`listeners.resolve`, `tick._job`). Check the signature accepts three positional arguments. Then search the source for functions and files that should be listed.
- **Test scenarios:**
  - All 36 names load, and each function accepts its three arguments.
  - The 12 `on_stage` and `on_facts` functions in the source are exactly the 12 listed.
  - The workflow files with `actions` are exactly the 10 in `STAGE_FILES`.
  - The job order matches the recorded order, with `app.tick.standing:standing_job` last.
  - Control: a name whose module does not exist, and one whose function does not, are both reported.
- **Verification:** B2 fails it, and the message gives the wrong name.

### U3. Both customer packages

- **Goal:** A move that breaks only one package fails before release.
- **Requirements:** R7, R8, R9
- **Dependencies:** U1, U2
- **Files:** `api/tests/test_module_boundaries.py`
- **Approach:** Assemble both layouts in a temporary folder (KTD4). Check each against the sorted imports, the named targets and the table above. The customer install's `manifest.json` is written after `stage()`, so the test adds an empty one at the release root. For the start control, run a separate Python process that sees only the layout's `api` folder, activates an installed profile with placeholder values, and imports `app.main`.
- **Test scenarios:**
  - Each layout leaves out exactly its recorded modules.
  - Every load-time import resolves inside each layout, except the two guarded ones.
  - Delayed imports of left-out modules are exactly the recorded ones.
  - All 36 named targets are present in both layouts.
  - `app/config.py` sits two folders below the folder holding `manifest.json`, and `api/alembic.ini` ships in both.
  - Control: each layout starts, and the loaded `app` comes from the layout, not the repository.
- **Verification:** B3 fails the customer install and leaves Databricks passing.

### U4. Seeded scores

- **Goal:** A change to any tier, component, reason or score on the seeded book is seen.
- **Requirements:** R10, R11, R12
- **Dependencies:** None
- **Files:** `api/tests/test_seeded_scores.py` (new), `api/tests/fixtures/seeded-scores.json` (new)
- **Approach:** In a rolled-back test, replace the real clock and score each generated submission as of 14 November 2026 (KTD5, KTD6). Pass the versions `rescore` would use. Record state, tier and score for all 56 with the approved settings. Record the sample in full with the hit ratio ticked as well, weighted 60 and 40, because the approved settings count flags only. Compare numbers as text.
- **Test scenarios:**
  - All 56 results match.
  - Each sampled result matches in full: line tiers and weights, components, and reasons with their order, wording, direction and link kind.
  - The sample covers all three score states, every tier that occurs in the book, a red flag, a green flag, missing information, a weighted and a plain tier average, a broker with counted history, and one that "counts as 50".
  - Every outcome inside the window came from the closed history.
  - Scoring the same submission twice in one test gives the same result.
  - Control: changing one recorded word in memory makes the comparison fail and name the submission and field.
- **Verification:** Two separate runs, each with its own fresh seed, both pass. B4 and B5 fail it.

### U5. Prove each check, then clean up

- **Goal:** Evidence that every check catches a real mistake.
- **Requirements:** R1 to R13
- **Dependencies:** U1 to U4, committed on the branch
- **Files:** None in the repository
- **Approach:** Make a throwaway clone in a temporary folder outside the repository and remove its remote. Give it its own database name in `TEST_DATABASE_URL`. Apply one break at a time, commit it there, run the focused command, record the failure, then return to the clean commit. Delete the clone and its database at the end.
- **Test expectation:** none -- this unit runs the checks and adds no code.
- **Verification:** The table of breaks below is filled in with the command, the failing test and its message.

---

## Verification Contract

### Deliberate breaks, in the throwaway clone only

| Break | Change | Must fail | Must still pass |
|---|---|---|---|
| B1 | Add an import of `app.routers.submissions` inside a function in `api/app/triage/run.py` | Import direction | The app starts, which shows the delay did not hide it |
| B2 | In `api/app/decisions.py`, change `app.property.grades:on_facts` to a module that does not exist | Named targets | `api/tests/test_triage.py`, which shows today's gap |
| B3 | Move `from app.databricks.volume import Volume` to the top of `api/app/storage.py` | Customer install layout and start | Databricks layout and start |
| B4 | In `_reasons` in `api/app/triage/score.py`, change where the likelihood reason is placed | Seeded scores, sample | Import, target and package checks |
| B5 | Make `work_out_from` ignore the `as_of` it is given | Seeded scores | Import, target and package checks |

Date proof, in the same clone: move `clock.real_today` and the delivery time forward to 5 January 2027, seed fresh, and run the scores check. It must pass although the seed now hands off different files. Repeat at 20 January 2027. If the seed itself cannot finish there, record that as evidence of the existing date limit.

### Commands

Run `bash scripts/conductor/setup.sh` first: this checkout has no `.venv`, `.env` or `web/node_modules`.

| When | Command |
|---|---|
| Focused, no database | `uv run pytest api/tests/test_module_boundaries.py` |
| Focused, fresh seed each time (run twice) | `uv run pytest api/tests/test_seeded_scores.py` |
| Relevant existing tests | `uv run pytest -n 4 --dist loadfile api/tests/test_triage.py api/tests/test_score.py api/tests/test_tier_score_readings.py api/tests/test_triage_scoring_depth.py api/tests/test_triage_depth.py api/tests/test_joins.py api/tests/test_depth_machinery.py api/tests/test_seed.py api/tests/test_startup.py api/tests/test_databricks.py api/tests/test_installation.py api/tests/test_installation_controls.py api/tests/test_windows_installation.py` |
| Everything CI runs | `make check` |
| On the pull request | All CI jobs, including `apps` |

Before `make check`, look at the machine's load and free memory, and wait if it is busy.

### Evidence to return

- The commit, and the output of both focused commands, with the scores check run twice.
- The filled-in table of breaks and the two date proofs.
- The hand-worked sample entries.
- The `make check` result and the CI link.
- `git diff --stat` against the base, showing three new files.

---

## Definition of Done

- AC1 to AC9 are met with the evidence above.
- U1 to U3 pass without a database, and add no more than about a minute to the test run together.
- No recorded exception lacks a reason, and no comment breaks the comment policy.
- The throwaway clone, its database and any trial code are gone.
- The seed's date limit has been reported to the owner, whatever is decided about it.
