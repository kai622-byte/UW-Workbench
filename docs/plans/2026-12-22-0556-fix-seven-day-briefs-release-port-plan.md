---
title: Seven-Day Briefs Release Port - Plan
type: fix
date: 2026-12-22
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Seven-Day Briefs Release Port - Plan

## Goal Capsule

- **Objective:** A release candidate stands on current `main` in which every person's brief, file updates, follow-ups and stale-score refresh run on each calendar day of their organisation's local time, weekends included, and which is the already reviewed fix with nothing added or lost.
- **Means:** Replay the three reviewed commits unchanged onto `464584049d0832277746a2dc727aa400a0a42647` and prove the result by Git identity (KTD1, KTD2).
- **Authority:** TL's brief for CE item 24, then `AGENTS.md` and `docs/plan.md`, then this plan. The three reviewed commits are the specification of the change. This plan adds no design.
- **Execution profile:** Local preparation only, in this item's own worktree on `kai622-byte/seven-day-release-24`. One candidate. This item opens no pull request; a release, when the owner authorises one, is a single pull request.
- **Stop conditions:** Stop, keep the checkout and the evidence as they are, and report to TL when any of these holds.
  - `origin/main` or the candidate's base is no longer `464584049d0832277746a2dc727aa400a0a42647`. Nothing restarts automatically.
  - A replayed commit does not apply cleanly, or any identity in the Verification Contract differs.
  - The work would need a change outside the delta: product, test, dependency, setup, hook, configuration or database.
  - A required step needs a helper, a second session or another model.
  - A suite fails. Report the output and fix nothing here (KTD4).
  - The databases or ports this checkout would use cannot be shown to be private to it (R11).
  - A test shows restricted information reaching a person no longer entitled to it (R3).
  - A ten-minute checkpoint or an earlier owner stop applies.
- **Who finishes:** Eng replays and verifies through `/ce-work`. One independent reviewer runs `/ce-code-review` at automatic depth. `/ce-compound` records a lesson or says why none qualifies. TL binds the build, records verification on the committed candidate and keeps the evidence; Eng runs no `begin` or `record`. Only the owner authorises a release.

## Product Contract

### Summary

Port the seven-day fix from its old base to verified `main`, changing nothing. The fix is three commits: `73d463090614b65c716b8bd7427f97aa104d49f4`, `a4a412783989103f1e9fa0b7be43f7c053aa76c0` and `8a71f761a16b8ea11fab776921ec4820051e5753`. The candidate is then verified once, with the required local checks, the two browser specs the fix touches and the isolated local Databricks package test, on private disposable databases and ports. No remote service is contacted and nothing is released.

### Problem Frame

The fix was built and reviewed on `e537adf9c9b3d00a778e4f0ee98f830eaf584640`. `main` then moved one commit, to `464584049d0832277746a2dc727aa400a0a42647`, which adds two lines to `README.md` and the new `docs/pdf-difficulty.md`. The team's rules let neither a stale base nor its evidence unlock a release, so the reviewed work cannot go forward as it stands. Product tests last ran on `73d4630`; the later review of `8a71f76` covered the browser test only.

### Requirements

**Behaviour the port carries**

- R1. Briefs, standing file updates, follow-ups and the daily refresh of stale scores run every calendar day in the organisation's local time; Saturday and Sunday behave as a weekday does. The weekly appetite replay and calibration memo stay weekly.
- R2. Running a local day again writes nothing twice, and Monday's brief repeats nothing Sunday's already told.
- R3. After a file is reassigned, restricted information about it is withheld from a person no longer entitled to it, in briefs and in the standing picture, on weekend days as on weekdays. The team's files reach only a person who can assign.
- R4. "Nothing has moved" counts calendar days, five by default, weekends included. Stage age counts calendar days too.
- R5. The broker of record rescission window still counts business days, Monday to Friday.
- R6. There is no historical backfill. A local day that already holds its receipt is left alone and waits for the next local day.

**Browser tests**

- R7. `web/e2e/brief.spec.ts` reads the brief through its own authenticated request rather than racing the page's navigation, requires HTTP 200 for each read, and fails on a missing seed instead of skipping the team access check.

**The port**

- R8. The candidate equals the old result on the new base: the same patch and the same files. Against `8a71f76` it differs only in `main`'s `README.md` and `docs/pdf-difficulty.md`, kept as `main` has them, and in this plan, restored at `docs/plans/2026-12-22-0556-fix-seven-day-briefs-release-port-plan.md` (KTD5).
- R9. Everything stays local: the registered checkout and the installed local hooks. No push, pull request, merge, deployment, review link or publication, and no call to a remote service, a live Databricks workspace included.
- R10. Every source reference in the ported text names the place it means.
- R11. Tests and the stack use only databases and ports shown to be private to this checkout before any setup, seed or fixture runs. Nothing is assumed: without `TEST_DATABASE_URL` the Python tests fall back to the shared `workbench_test` database on localhost:5432.
- R12. A scenario counts as tested only when a named test covered it in U3. A scenario carried from earlier work without a covering test is reported as untested.

### Scope Boundaries

- Out: pull request 165 and every other change that is not in the three commits.
- Out: any edit to product code, tests, dependencies, setup, hooks, configuration or the database beyond the delta. The delta holds no migration, manifest or lockfile.
- Out: backfilling briefs for days before the fix.
- Out: fixing what verification or review finds. Findings go to TL (KTD4).
- Out: release in any form.

## Planning Contract

### Key Technical Decisions

- KTD1. **Replay the three commits one for one, in order, with their messages.** A squash would lose the per-commit identities that tie each commit to its earlier review. Advances R8.
- KTD2. **Prove equivalence by comparing trees, with patch identities as a second check.** A tree comparison is exact to the byte and the file mode. `git patch-id` ignores whitespace and line numbers, so matching identities alone would not prove R8. `main`'s one commit touches no path the delta touches, so both checks must hold. Advances R8.
- KTD3. **Carry no evidence over from the old base.** The required suites and the focused browser specs run once, fresh, on the final candidate. Results from `73d4630` and `8a71f76` are history, not a pass.
- KTD4. **Report findings and never fix them in place.** Any edit breaks R8, so a defect means stopping and TL deciding.
- KTD5. **The plan returns through the installed tool, inside the bound build, as its own commit.** Keeping it apart from the three replayed commits is what makes the per-commit checks meaningful. The installed tool's behaviour is confirmed before anything is committed, and no hook is changed or bypassed. Advances R8 and R9.

### Assumptions

These are unconfirmed. TL can correct them before `/ce-work` starts.

- The plan's commit may come before or after the three replayed commits. The installed tool decides, and the checks hold either way.
- The exact way to run `scripts/test-databricks.py` is read from `docs/databricks.md` when U3 starts. It was not checked during planning.

### Deferred / Open Questions

- For TL, before U3: which suites beyond `make check`, the two browser specs and the Databricks package test does the local release check require on the final commit? The delta changes no dependency, permission or prompt, so this plan names none of `make audit`, `make cso` or `make eval`.

### Rollback

- Before a release there is nothing remote to undo. A blocked or failed attempt is left exactly as it stands, with every worktree and all Git history intact, and TL decides what happens next. Nothing is reset, retired or restarted automatically.
- The private databases are removed only on TL's word. The delta has no migration and no backfill, so no data needs repair.
- After a later release, reverting the three commits restores the Monday to Friday schedule. Briefs and receipts already written stay as they are.

## Implementation Units

### U1. Replay the three reviewed commits

- **Goal:** Three commits on top of `464584049d0832277746a2dc727aa400a0a42647` that reproduce `73d4630`, `a4a4127` and `8a71f76` exactly.
- **Requirements:** R1 to R8.
- **Dependencies:** none.
- **Files:** the 31 paths of the delta and no others.
  - `api/app/clearance/brief.py`, `api/app/clearance/business_days.py`, `api/app/databricks/job.py`, `api/app/followups/numbers.py`, `api/app/handoff/no_outcome.py`, `api/app/models/unattended.py`, `api/app/risk/summary.py`, `api/app/tick/brief.py`, `api/app/tick/schemas.py`, `api/app/tick/shapes.py`, `api/app/tick/standing.py`, `api/app/triage/memo.py`
  - `api/tests/test_databricks.py`, `api/tests/test_depth_machinery.py`, `api/tests/test_followups.py`, `api/tests/test_outcomes_depth.py`, `api/tests/test_standing.py`, `api/tests/test_standing_switch.py`, `api/tests/test_triage_scoring_depth.py`
  - `docs/contracts/depth.md`, `docs/databricks.md`, `docs/lanes/m5-contract.md`, `docs/lanes/m5j-brief.md`, `docs/plan.md`, `docs/screens.md`
  - `scripts/test-databricks.py`
  - `web/e2e/brief.spec.ts`, `web/e2e/depth-machinery.spec.ts`, `web/src/lib/api/unattended.ts`, `web/src/pages/Brief.test.tsx`, `web/src/pages/Brief.tsx`
- **Approach:** KTD1. Take the commits from this checkout's own Git objects. Resolve nothing by hand: a conflict is a stop condition.
- **Patterns to follow:** For orientation, where the change lives.
  - `write_briefs` in `api/app/tick/brief.py` and `standing_job` in `api/app/tick/standing.py` lose their weekend return.
  - `file_entry` in `api/app/tick/standing.py` counts stage age and quiet days as calendar days.
  - `refresh_stale` in `api/app/triage/memo.py` loses its weekend return.
  - `run` in `api/app/databricks/job.py` expects receipts on every local day.
  - `brief_out` in `api/app/tick/shapes.py` keeps `working_day` for earlier clients, always true.
  - `api/app/clearance/business_days.py` stays for the rescission window alone.
- **Test scenarios:** The replay adds none of its own. These are expectations, not results: U2 names the test that covers each, and U3 runs it (R12).
  - A Saturday, a Sunday and a Monday in the organisation's local time each write a brief, a standing picture and a stale-score refresh, as a weekday does.
  - The same local day run twice writes no second brief, item or receipt.
  - Monday's brief holds nothing Sunday's already told.
  - A file reassigned between two briefs, on a weekend too, no longer shows restricted information to its previous assignee, and the team's files reach only a person who can assign.
  - A file quiet across a weekend says "nothing has moved" after five calendar days.
  - A rescission window that spans a weekend still counts Monday to Friday only.
  - A local day that already holds its receipt is not run again.
  - Stage age and quiet days stay right across a local midnight and a daylight saving change.
  - Moving the review clock forward runs each day passed once, and the weekly jobs stay weekly.
  - On a Saturday or Sunday before the tick has run, the Brief page shows the same pending message as any other day.
  - The browser test reads the brief by its own request with HTTP 200 and fails on a missing seed.
- **Verification:** Three commits stand above the base, each matching its source's identity in the Verification Contract.

### U2. Prove equivalence and check source references

- **Goal:** Evidence that the candidate is the old result on the new base, and that the ported text points where it says.
- **Requirements:** R3, R8, R10, R12.
- **Dependencies:** U1.
- **Files:** none changed. Read `docs/contracts/depth.md`, `docs/contracts/whole-path.md`, `docs/plan.md`, `docs/screens.md`, `docs/lanes/m5j-brief.md`, `docs/lanes/m5-contract.md` and `docs/databricks.md`.
- **Approach:**
  1. KTD2 for the identities, for each commit and for the whole candidate.
  2. For R10, read each reference the delta adds or rewords, in code comments and in documents (DP16 and A-P6 are two), against the section it names, and the Brief page's words against `docs/screens.md`.
  3. For R12, name the test that covers each scenario under U1.
  4. An imprecise reference or an uncovered scenario is reported to TL and not edited (KTD4).
- **Test scenarios:** Test expectation: none -- this unit changes nothing, and its checks are the identity rows of the Verification Contract.
- **Verification:** Every identity row passes. The reference check and the map from scenario to test are written down, with any imprecision or uncovered scenario named by path.

### U3. Verify the candidate once

- **Goal:** One fresh run of the required suites and the focused browser specs on the final candidate.
- **Requirements:** R1 to R7, R9, R11, R12.
- **Dependencies:** U1, U2.
- **Files:** none changed.
- **Approach:**
  1. KTD3. Before any setup, seed, fixture or test, show that `DATABASE_URL`, `TEST_DATABASE_URL` and the web and API ports belong to this checkout alone and are free (R11). If that cannot be shown, stop.
  2. Seed the private database fresh, so the browser specs exercise today's brief and not the earlier-brief branch an old seed takes.
  3. Run the checks of the Verification Contract on the committed candidate. Coordinate long runs with TL, because the local journal uses a shared lock. Check the machine's load before each heavy job, and stop the stack when the browser run ends.
  4. Keep connection strings and other `.env` values out of the evidence.
  5. If the candidate changes afterwards, even by a lesson edit, repeat the run on the final commit.
- **Execution note:** Run each suite once for a candidate revision. A second run on the same revision needs a reason TL has accepted.
- **Test scenarios:** Test expectation: none -- this unit runs the scenarios listed under U1.
- **Verification:** Every check row passes on the committed candidate, no browser test is skipped, and the results name the commit and say which scenarios a test covered.

## Verification Contract

| Check | Expected |
|---|---|
| Base | `origin/main` and the candidate's base are both `464584049d0832277746a2dc727aa400a0a42647` |
| Replayed commits | Exactly three above the base, apart from the plan's own commit, in source order and with the source messages unchanged |
| Tree of each replayed commit | Against its source commit it differs only in `README.md`, `docs/pdf-difficulty.md` and, once restored, this plan |
| Stable patch identity, `73d4630` | `ace5b86162b43f548048f437380c59f32adf4169` |
| Stable patch identity, `a4a4127` | `8375370d8e2abe03522af67059c501e9205fa85f` |
| Stable patch identity, `8a71f76` | `b9ae8a4c75fefe9f09a3264f24c4b4db6f47a3f4` |
| Stable patch identity, whole delta | Base to candidate without `docs/plans/` gives `c8f4a3ad3690f61c0dfd1161bf5c7707fdd11fd6`, as `e537adf` to `8a71f76` does |
| Size of the delta | 31 files, 358 insertions, 153 deletions |
| Files against the old result | Comparing `8a71f76` (tree `313f13a0c106070c12e3323950857fedf4539dcf`) with the candidate lists only `README.md`, `docs/pdf-difficulty.md` and this plan, with no mode change. This is the exact proof |
| The plan | `docs/plans/2026-12-22-0556-fix-seven-day-briefs-release-port-plan.md` matches the digest TL holds for the reviewed plan |
| `main`'s documents | `README.md` and `docs/pdf-difficulty.md` are identical to those at the base |
| Isolation | Before any setup, seed or test, `DATABASE_URL` and `TEST_DATABASE_URL` name databases private to this checkout, and its web and API ports are its own and free |
| Required gate | `make check` passes: comment policy, ruff, web lint, mypy, web type-check, `pytest -n 4 --dist loadfile` and the web unit tests |
| Focused browser coverage | `pnpm test:e2e` for `web/e2e/brief.spec.ts` and `web/e2e/depth-machinery.spec.ts` passes against this checkout's stack on a freshly seeded private database, started with `bash scripts/conductor/up.sh` and stopped with `bash scripts/conductor/down.sh`. The result says whether today's brief or the earlier-brief branch ran |
| Databricks package | `scripts/test-databricks.py` passes as `docs/databricks.md` describes, on a locally built kit with its disposable socket-only cluster and doubles, with no workspace, credential or shared database |
| Machine load | Before each heavy job, `uptime` and `memory_pressure` show a one-minute load of at most 15 and at least 20% free memory |
| Checkout | Clean after the run, with nothing pushed or published |
| Recording | TL records verification on the committed candidate through the installed flow |

## Definition of Done

- U1 to U3 are complete, and every row of the Verification Contract passes on the final commit.
- The candidate holds the three replayed commits and the plan, with nothing left over from a failed attempt.
- One independent `/ce-code-review` at automatic depth has run on the final candidate, with the plan and the test results in hand.
- `/ce-compound` has run: a lesson is recorded, or the reason none qualifies.
- Every scenario under U1 is marked covered by a named test, or reported as untested.
- After any change to the candidate, the suites and the review are repeated on the final commit.
- Nothing has been pushed, opened, merged, deployed or published. TL holds the evidence for the owner's decision.

## Appendix

### Sources

- Git objects in this checkout: `e537adf9c9b3d00a778e4f0ee98f830eaf584640`, the three commits of the fix and `464584049d0832277746a2dc727aa400a0a42647`.
- `docs/solutions/` holds one learning, `docs/solutions/ui-bugs/blob-url-revoked-under-strict-mode.md`, which does not bear on this work. The browser-test race fixed in `8a71f76` has no learning yet, which the lesson check should weigh.
