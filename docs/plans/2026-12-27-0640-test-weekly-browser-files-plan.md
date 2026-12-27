---
title: Browser tests pass whatever day the sample data is made - Plan
type: test
date: 2026-12-27
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Browser tests pass whatever day the sample data is made - Plan

## Goal Capsule

- **Objective:** A red browser test means something is wrong with the app, not that the sample data was made on an unlucky day.
- **Means:** Tests make their own file, or pick one that really fits (KTD1, KTD2). Five small gaps in Python tests are closed in the same batch.
- **Authority:** `AGENTS.md`, the owner's limits for this batch (R4), then this plan. Facts were read at `bc99905bc96e86dcbd90ace5b36621dcb0d690c8`. The draft is `/Users/kai622/orca/private/tests-batch-48/trial/draft.patch`, SHA-256 `da5b38479c3b3c937a8fabe1da2a2b77c5121cfe6f0461eb7b707625d08960d5`. It holds both units and applies to that commit. The coder still does every check below.
- **Stop conditions:** Stop and report if a file outside the ten below must change, if a test fails on a date for a cause not named here, or if `origin/main` changes one of the ten. One pull request, one coding session, two units, one commit each; the coordinator decides on review and merge.

## Product Contract

### Summary

Ten browser tests stop depending on the date. Seven make their own file, three choose better. In the Python tests one test is new, one is stricter and one example date becomes possible.

### Problem Frame

Several browser tests take the first sample file that fits. On some days none fits, on others the hand-off test has used the only one. One failure also keeps eight later tests from running. The causes are in `/Users/kai622/orca/private/browser-tests-48.oKyX9wrV/report.md`, sections 3 and 5. The five Python points come from the reviews of items 58 (points 10 and 11) and 60 (points 1, 3 and 5).

### Requirements

- R1. The hand-off, key-figures, risk-depth and risk tests named in U1 no longer need a particular sample file, and the hand-off uses up no file another test needs.
- R2. The standing-switch, triage-depth and portfolio-depth tests named in U1 choose a file or state that fits what they check.
- R3. Each of points 10, 1 and 3 has a test that fails on its broken version. Points 11 and 5 are corrected.
- R4. Only the ten files below change. No test is deleted, skipped or loosened. No retry, longer wait, fixed clock, new file, deleted file or renamed file.
- R5. The browser tests still work on Azure: only calls to the app's own address, no local path, no database, no model request.

### Acceptance Criteria

- AC1. The full browser suite on data for December 22, 23, 26 and 28 and January 12 lists 130 tests, with 0 failed and 0 "did not run". Skipped by their own rule are only `depth-machinery.spec.ts:14`, `brief.spec.ts:100` and `clearance-depth.spec.ts:28`, plus `brief.spec.ts:148` on Saturday December 26. That is 127 passed and 3 skipped, or 126 and 4 on December 26. A test that passes only on its second try is reported with its cause. (R1, R2)
- AC2. In the December 22, 23 and 28 and January 12 reports, `standing-switch.spec.ts:49` carries no note that its Drafts checks were left out. (R2)
- AC3. With a movable date on December 28, the 21 tests of the command in the Verification Contract pass, none skipped. This is the closest local match to Azure. (R1, R5)
- AC4. The new Python tests pass on today's code and fail on each broken version in U2, for the reason given there. (R3)
- AC5. `make check` passes. On a weekend the two cases of `test_reassignment_withholds_entire_follow_up` may fail as before; the coordinator decides on leaving them out. (R4)
- AC6. The diff has the ten files, about 157 lines added and 145 removed, and removes no assertion other than those listed under "What stays word for word". (R4)

### Scope Boundaries

Left alone: `brief.spec.ts` and `depth-machinery.spec.ts` (pull request 173 changes them), `test_reassignment_withholds_entire_follow_up`, `api/tests/access/`, every `fixtures` folder, `web/playwright.config.ts`, `ingestion.spec.ts`, and points 2, 4 and 6 of the item 60 review. The passing tests in section 4 of the report also stay: no line changed here touches them, and none ran out of files on the 32 days counted.

## Planning Contract

### Key Technical Decisions

- KTD1. **One call makes a file: `fileInReview(page, ...more)` in `web/e2e/helpers.ts`.** It always asks for general liability; `more` adds `"excess"`, `"property"` or both. Through the API it creates a sender, delivers the values, waits until the file is triaged, and moves it to review as Constance Achterberg, who may assign. It returns the id. It took about 0.6 seconds locally. Nothing moves out of `ingestion.spec.ts`: that test checks the Ingestion page's own form and its one-time key.
- KTD2. **Make a file where the test needs certain lines or changes the file; choose where the seed always has one.** All 32 days counted had a To work file that a rule assigned (`triage-depth`), and in the 2026 and 2027 views of the December 22 data all 24 and 23 states listed have submissions (`portfolio-depth`). For `risk.spec.ts:38` the hand-off repair alone would have been enough on those 32 days, but on 21 of them only one file fits, and making one is shorter than the lookup.
- KTD3. **Nobody is assigned to a made file.** Follow-ups go to the assigned underwriter (`api/app/followups/job.py:114`), so an unassigned file cannot add one to the brief that `brief.spec.ts:100` reads. SIC code 7642 keeps it out of the assignment rule for construction. Only the hand-off test assigns its file, and it asks the broker for nothing.
- KTD4. **The wait is the one `ingestion.spec.ts` already relies on at each Azure release:** ask again until the file is "Triaged". That test allows 90 seconds of its 240. The helper allows 60, so that it ends inside the unchanged 90-second limit of the tests that call it. How long this takes on Azure was not measured.

### What stays word for word

| Test | Unchanged | Changed or gone |
|---|---|---|
| `handoff.spec.ts:63` | Every check from "Recommended under endorsement rules" to "Bound", and the heading check | Gone with the lookup: the Clearance buttons and lists and the queue show rows, and a file was found |
| `key-figures.spec.ts:29` | Every check in the test, and the heading check | Gone: a seeded file with three lines was found |
| `risk-depth.spec.ts:31, 130, 140, 195` | All four tests entirely, the heading check, and the check on the waiting-tab file | Gone: the liability queue shows a file |
| `risk.spec.ts:38` | Every check in the test, the heading and policy-year table checks, and the click on Loss runs | Gone: the queue shows a file, and one of them has a claim |
| `standing-switch.spec.ts:49` | Every check | Only which file is picked: also open now, by `/api/submissions?open=true` |
| `triage-depth.spec.ts:11` | The four checks on the rules, and "Assigned to … by assignment rule N" | Her row is checked by its link. New: fails if no rule-assigned file is found |
| `portfolio-depth.spec.ts:156` | "No matches", and the check that the filtered count is a link | `CA` becomes the first state the page itself links to |

### What a second try meets

- Hand-off, key-figures, risk-depth and risk: a new file. The first one stays, last in the queue, and may be handed off, bound, or have a row or claim still removed. Stopping three of these tests halfway on purpose (after the hand-off, after the removal, after the exclusion) and letting them retry passed each time.
- Triage-depth and portfolio-depth: the same data. The first saves the rule list unchanged, the second only reads.
- Standing-switch: as today. It switches the setting on at its start, which rewrites the picture.

### What the added files disturb

A full run adds seven files; six stay in review and one is bound. They come last in both orders the tests use, longest in stage first and reference ascending, so a test that takes the first row still gets a seeded file. Only the hand-off took the last row in review. The portfolio and operations tests compare a count with the list it opens at that moment. Run after the made files, these passed: `property`, `playbook`, `portfolio`, `submission-file`, `table-toolbars`, `tier-score` and `triage` on today's data, `property`, `submission-file`, `triage` and `review-link` on January 12, and `brief`, `standing-switch` and `clearance-depth` on December 28 with a movable date.

**Not tried:** the full suite on any date, any browser run on December 23 or 26, `zz-score-settings.spec.ts` with made files, and Azure. AC1 covers all but Azure.

## Implementation Units

### U1. Browser tests make or choose a file that fits

- **Requirements:** R1, R2, R4, R5.
- **Files (added/removed):** in `web/e2e/`: `helpers.ts` (56/0), `handoff.spec.ts` (9/57), `key-figures.spec.ts` (4/24), `risk-depth.spec.ts` (12/13), `risk.spec.ts` (7/28), `standing-switch.spec.ts` (3/1), `triage-depth.spec.ts` (18/4), `portfolio-depth.spec.ts` (6/2).
- **Approach:** Add `fileInReview`. The file carries a revenue, an effective date 40 days ahead, both liability limits, one sales exposure row and one closed claim, plus an excess limit or a building when asked for. The hand-off and risk-depth tests call it bare, risk with `"excess"`, key-figures with `"excess", "property"`. Remove the lookups they replace. In `triage-depth`, open the first of her rows whose `GET /api/submissions/{id}/triage` has `assigned_by`. In `portfolio-depth`, open the page unfiltered and read the state from the first "company submissions" link.
- **Test scenarios and verification:** the changed tests on the five dates, and the later tests after the made files (AC1, AC2, AC3, AC6). In the trial, all 26 tests in the six changed files other than `standing-switch` passed on today's data and on January 12, where seven had failed. The heading and table checks and the Loss runs click were put back after that; the 14 tests of `handoff`, `key-figures`, `risk-depth` and `risk` then passed on December 22.

### U2. Five points in the Python tests

- **Requirements:** R3, R4.
- **Files (added/removed):** `api/tests/test_score_steps.py` (7/1), `api/tests/test_portfolio_exposure.py` (35/15).
- **Approach and broken versions:** 58 and 60 are the items whose reviews raised the point. Points 11 and 5 need no broken version.

| Point | Change | Broken version, and how the test must fail |
|---|---|---|
| 58, 10 | New test: 11 of 40 quotes bound in a book of 74 of 269 gives 49.99 and `helps` is `False` | `score.py`: `round(shown_factor, 1) == 50`. Fails with `None is False` |
| 60, 1 | Compare exact, known and unknown amounts as they are, `None` when nothing was given, for each part and for the measure's total | `exposure.py`, `combined`: `known` starts at `Decimal(0)`. Fails: known 0, expected `None`. Second one: `value=known if rows else None`. Fails at the total |
| 60, 3 | Read each part's own `cut` with `cuts.condition` and compare the submissions it selects | `exposure.py`, `part_cut`: join without `encode`. Fails with 422, "x needs line, measure, unit, cut and part" |
| 58, 11 | A dropped line's `at` becomes `2026-11-14T16:00:00+00:00`, an hour after receipt | |
| 60, 5 | The flood lookup filters by organisation and by the fixture's locations; `stored` names the organisation | |

- **Test scenarios:** each broken version in a throwaway copy, with `app.__file__` checked, as `/Users/kai622/orca/private/weekly-upkeep/docs-batch-1/lesson-tests-must-fail-first.md` asks.
- **Verification:** AC4, AC5. In the trial the new test failed on each of the four broken versions and the old one passed on all four.

## Verification Contract

- `make check`, once on the final commit, and the broken versions of U2, each with only the test file it concerns.
- The five dates, on the committed change, with the scripts in `/Users/kai622/orca/private/tests-batch-48/trial/`: `bash prepare.sh <checkout>` once, then per date `SLOT=a bash stack.sh up <date> <run>`, `SLOT=a bash browser.sh <run> full`, `python3 -I results.py full <run>/full/report.json`, `SLOT=a bash stack.sh down <run>`. Start stacks one after another, because they share the seed's output folder; then up to three runs (`SLOT` a, b, c) can go side by side. `browser.sh` waits for a load of 15 or less and 20% free memory. A full run took 3 to 7 minutes in the earlier investigation.
- Keep the scripts' ports below 49152. The earlier ports (61371 to 61373) lie where macOS picks ports for outgoing connections. In one trial run the web server was given the API's own port number, read back its own request and failed a sign-in. The January 12 log of the investigation shows the same error.
- The movable date: `ALLOW_SET_DATE=true SLOT=c bash stack.sh up 2026-12-28 <run>`, then `SLOT=c bash browser.sh <run> setdate --no-deps --project=chromium --project=follow-ups --project="the switch" --project="after the rest"` with the `handoff`, `key-figures`, `risk-depth`, `risk`, `brief`, `standing-switch` and `clearance-depth` spec files.

## Definition of Done

- AC1 to AC6 hold on the final commit, with the reports kept outside the checkout. No trial code, forced failure or broken version is left in the diff, and the scratch stacks are gone.
- **Undo:** revert the one merge commit. Only test files change, so there is no data, setting or release step to undo.
