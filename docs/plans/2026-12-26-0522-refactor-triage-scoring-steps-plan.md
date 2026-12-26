---
title: Triage scoring in separate steps - Plan
type: refactor
date: 2026-12-26
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Triage scoring in separate steps - Plan

## Goal Capsule

- **Objective:** Someone who has to change or explain how a submission is scored can find the rule that decides it, check that rule on its own in seconds, and know that no submission's tier, score or reasons moved.
- **Means:** Split the calculation in `api/app/triage/score.py` in place: one step that reads the database, then named steps that only calculate (KTD1, KTD2).
- **Authority:** `AGENTS.md`, then `docs/contracts/depth.md` section 20, then this plan. Facts here were read from commit `46d3b814221f04b9e55114319620bb0c1a617f39`.
- **Stop conditions:** Stop and report on any difference from the base's results, on a need to change a product file other than `score.py`, on a need to edit a saved expectation, or when `origin/main` moves.
- **Execution profile:** One pull request, one coding session, six units in order, one commit for each of U1 to U5. The coordinator decides when it is reviewed and merged.

---

## Product Contract

### Summary

Triage works out a submission's tier, score, likelihood to bind and reasons in one 399-line function that reads the database as it goes. This plan separates the reading from the calculation and gives each rule its own named step. Nothing a person sees, stores or exports changes.

### Problem Frame

`work_out_from` holds 82 local names and about 93 branches, with database reads between its rules. Three helpers (`_playbook_flags`, `_model_part`, `_records`) mix the two in the same way. To check one rule, a test has to build a whole submission in PostgreSQL: 142 of the 165 tests in the five score test files need a database. One rule has no test at all: the same playbook rule on two passages counts once.

### Key Decisions

- **Behaviour stays exactly as it is, and a fault found on the way is reported, not fixed.** (session-settled: user-directed — chosen over fixing on the way: a deliberate change could not be told from a mistake.) Governs R4, R5, R7, R8.
- **Sign-off needs a full local `make check` with no failure.** (session-settled: user-directed — chosen over accepting the known weekend failures: a failing run cannot show that nothing else broke.) Governs R9.

### Requirements

**Clear steps**

- R1. Each rule of the calculation is its own step, named for what it decides, and `work_out_from` reads as a short list of steps.
- R2. Every database read finishes before the calculation starts, and no step of the calculation can read the database.
- R3. Each step, and the whole calculation, can be tested from values written in the test.

**Same results**

- R4. The same inputs give the same state, tier, score, stored details, facts listed as read and version ids as the base, wording and order included.
- R5. The same database reads run in the same order, in normal scoring and in a replay.
- R6. The names, arguments and module path that other code and tests use stay as they are.
- R7. Clearance, dates, configuration, screens, stored records, seeds, the model and saved expectations do not change.
- R8. A fault found on the way is written in the report and left alone.

**Proof**

- R9. The final commit passes the saved checks, the comparison with the base and the full local check.

### Acceptance criteria

| AC | Must be true | Proved by |
|---|---|---|
| AC1 | The saved results hold on two fresh seeds: 56 results, 13 sample cases at 60/40 weights (4 of them with premium-weighted tiers) and the one green-flag case. The fixture is byte-identical to the base. | `api/tests/test_seeded_scores.py`, run twice; `git diff` on the fixture |
| AC2 | Whole results match the base on the same inputs, with zero differences. | The comparison with the base, below |
| AC3 | The same SQL runs in the same order, with one read of the facts per scoring. | The comparison's statement log; `api/tests/test_fact_reads.py` |
| AC4 | No SQL runs once the calculation has started. | A new test that fails on any statement |
| AC5 | Every step and the whole calculation run with no database, in under 10 seconds. | `api/tests/test_score_steps.py` with the database address pointing at a closed port |
| AC6 | The same playbook rule on two passages moves the score once, before and after the change. | A new test in `api/tests/test_score.py`, first run on unchanged code |
| AC7 | The targets under Measures are met. | Counts from the syntax tree, in the final report |
| AC8 | The only product file changed is `score.py`. No existing test and no fixture is edited. | `git diff --name-status` against the base |
| AC9 | `make check` ends with zero failures on the final commit. | A full local run on a weekday |

### Scope Boundaries

- The stored shape of a score (`factors`) stays a plain dictionary.
- `_reasons` already takes no session and stays as it is.
- `tiers.py`, `hit_ratio.py`, `bind_model.py`, `settings.py`, `run.py` and `replay.py` stay untouched.
- Speed is not a goal. The number of reads must not change either way.

### Deferred to Follow-Up Work

- The weekend and January test failures, described under Known failures that are not ours.

---

## Planning Contract

### Key Technical Decisions

- KTD1. Split in place in `score.py`. (session-settled: user-approved — chosen over a new calculation module: the coordinator prefers it where it separates reads cleanly, and moving the code would show about 2,000 changed lines and test no better.) Extracted steps keep today's order in the file, so their bodies stay as unchanged lines in the diff. Serves R1, R6.
- KTD2. One reading function fills one frozen, typed record, and the calculation takes only that record. It holds plain values and rows already loaded. It never holds the session, the `Reader` or the `Submission`, whose relationships can load on first use. Follow `SubmissionFacts` in `api/app/fact_reads.py` and `LineIn` in `api/app/triage/tiers.py`. Serves R2, R3.
- KTD3. The reading function runs today's reads in today's order. Two are easy to miss: `_unknown_only_on_dropped` reads through the `Reader` before the premiums are read, and `_records` looks up the producer's office when the submission names none of its own. Serves R5.
- KTD4. Refusing earlier-structure settings stays the first act of `work_out_from`, before any read. `caching()` and its keys do not change. Serves R4, R5.
- KTD5. Prove equality by running the base's own `score.py` beside the new one and comparing whole results. The script stays out of the repository. The saved fixture leaves out the likelihood details, flag words, notes and facts read, and widening it would revise a saved expectation. Serves R4, R5.
- KTD6. Remove the local list `appetite_rules`, which is filled and never read. It is the only code removed without a replacement. Serves R1.

### Technical design

This shows the intended shape. Names are the builder's to settle. The reasons read the results of every step above them.

```mermaid
flowchart TB
  A[run.py and replay.py] --> B[work_out_from]
  B --> C[Read: every query, in today's order]
  C --> D[Input record]
  D --> E[Rules that fired, by line]
  D --> G[Passage flags and flag score]
  D --> H[Broker's record and likelihood model]
  E --> F[Line tiers and average]
  G --> I[Components and weighted score]
  H --> I
  E --> S[Missing values and state]
  F --> S
  I --> S
  H --> L[Likelihood to bind]
  I --> L
  S --> M[Reasons, unchanged]
  L --> M
  M --> W[Worked, as today]
```

| Step | Decides | Lines today |
|---|---|---|
| Rules that fired | Which rules count on which line, and which could not be answered | 347–421 |
| Line tiers | Each line's tier and the submission's average | 423–473 |
| Passage flags | One colour per passage, with a repeated rule counted once | 1015–1161 |
| Flag score | 50 plus or minus points, held between 0 and 100 | 475–492 |
| Components and score | What each component counts as, and the weighted average | 522–553 |
| Missing values and state | What is missing, and the state | 555–581 |
| Likelihood to bind | The model's part, the three records and the words | 494–520, 583–618, 789–970 |
| Assembly | The stored details and the list of facts read | 633–702 |

The state is decided in this order: a decline rule that could not be answered gives needs information; a decline on the submission, or every line that counts being undesirable, gives decline suggested; no score gives needs information; anything else is scored.

### Easy to change by accident

- The facts listed as read come from every rule result, including endorsement rules and dropped lines that the tiers skip.
- `Worked.reads` decides which later changes ask for a new score, so a lost entry would show only later.
- A rule that fired only on a record with no requested line is listed with the submission's rules and gives no tier.
- There are three roundings: premiums half-even (`_amount`), scores half-up (`_q`, `whole`), and each component to two decimals before the weighted average.
- A score that is worked out but not shown stays in `worked_value`.
- Comments keep their contract references. Add no dated owner notes, lane labels or pull request history to source, because `scripts/ci/comment-policy.py` rejects them.

### Measures

| Measure | Today | Target |
|---|---|---|
| Lines in `work_out_from` | 399 | 60 or fewer |
| Local names in `work_out_from` | 82 | 20 or fewer |
| Largest function in `score.py` | 399 lines | 120 lines or fewer |
| Functions that mix reads with scoring rules | 4 | 0 |
| Whole calculation runs with no database | No | Yes |
| Tests of the repeated playbook rule | 0 | 2, one with a database and one without |

### Known failures that are not ours

- **Weekend:** `api/tests/test_followups.py::test_reassignment_withholds_entire_follow_up[False]` and `[True]` fail on Saturdays and Sundays, because no brief is written on a weekend. CI run 51906222179 shows both on the base commit on Saturday 26 December 2026: 2 failed, 5,005 passed.
- **January:** `api/tests/test_seed.py::test_the_open_book_stops_at_extracted` fails from 14 January 2027 with no code change, because clearance's 60-day window is checked against the real date.
- **What that allows:** A clean `make check` is possible on weekdays from Monday 28 December 2026 to Wednesday 13 January 2027. A weekend run is progress evidence only: just those two may fail, and both must also fail on the untouched base that day.
- Any other failure is treated as a regression until the untouched base shows it too. No test is skipped or deselected, and the clock is never changed.

### Review scope

| File | Estimated changed lines, added plus removed |
|---|---|
| `api/app/triage/score.py`, the only non-test file | 450–600 |
| `api/tests/test_score_steps.py`, new | 300–400 |
| `api/tests/test_score.py`, two tests added | about 50 |

The estimate comes from today's section sizes, not from written code. It is above the 200 changed non-test lines at which the review needs helpers, so the owner has to approve that review before it starts. Allow one full review and one round for fixes, within the limit of three. Reviewers can read it commit by commit with moved lines marked (`git diff --color-moved -w`). A smaller cut would leave reads and rules half separated, so the work stays whole.

### Risks

| Risk | Guard |
|---|---|
| A read moves, repeats or disappears | The statement log in the comparison; AC3 |
| A row loads something on first use inside a step | KTD2; AC4 |
| Two roundings are merged into one | The rounding cases in U2 and U3 |
| Old and new share a mistake, since both use the live `tiers.py`, `hit_ratio.py` and `bind_model.py` | Those files stay unchanged; AC8 |
| `main` moves before merge | Stop, then repeat the comparison from the new base |

### Rollback

Each unit is one commit that passes on its own. On any difference, revert that unit and report it. After merge, reverting the pull request restores the old code. No migration, setting, seed or stored score changes, so scores stored by either version stay readable by the other.

### Assumptions

- `bash scripts/conductor/setup.sh` can create this workspace's databases. Planning did not run it.
- The sample figures below are the saved ones in `api/tests/fixtures/seeded-scores.json`.

---

## Implementation Units

### U1. Put the proof in place first

- **Goal:** Record what the base does before any code moves.
- **Requirements:** R4, R5, R9; AC2, AC6.
- **Dependencies:** None.
- **Files:** `api/tests/test_score.py`; the comparison script, kept outside the repository.
- **Approach:** Write the comparison (KTD5). Build the repeated rule with `Book.flag_rule`, giving two passages the same line, conditions and outcome.
- **Execution note:** Characterization first. The new test must pass on unchanged code.
- **Test scenarios:**
  - The same red rule on two passages takes one flag's points, not two. The first passage names both, and the second says it is counted once with the first.
- **Verification:** Base against base shows zero differences. A one-cent change in a throwaway copy is caught.

### U2. Rules that fired and line tiers

- **Goal:** Make each line's tier and the average testable without a database.
- **Requirements:** R1, R3, R4; KTD1, KTD6.
- **Dependencies:** U1.
- **Files:** `api/app/triage/score.py`, `api/tests/test_score_steps.py` (new).
- **Approach:** Extract the first two steps in the table. `_unknown_only_on_dropped` keeps its arguments because a test calls it, and its answers are passed to the step.
- **Test scenarios:**
  - Submission 00005: general liability undesirable at 58,000 and property considered at 28,300 average 1.33, undesirable.
  - Submission 00014: auto considered at 148,800 and workers compensation preferred at 95,600, with general liability N/A, average 2.39, considered.
  - Submission 00017: equal premiums on an undesirable and a considered line average 1.50 and take the lower tier.
  - Submission 00042: with no premium for property, the lines count equally, average 2.00, and the average says property has no expiring premium.
  - A premium of 100.005 reads as 100.00, half-even.
  - A rule on a dropped line gives no tier. A rule that fired only on a named insured is listed and gives no tier.
- **Verification:** The comparison shows zero differences.

### U3. Flags, score and state

- **Goal:** Make every number in the score, and the state, testable without a database.
- **Requirements:** R1, R3, R4; KTD1.
- **Dependencies:** U2.
- **Files:** `api/app/triage/score.py`, `api/tests/test_score_steps.py`.
- **Approach:** Read the playbook's rules, passages, spotted flags, names and last reading first. Split the flags where the code already divides (line 1120): gather by passage, then count each repeated rule once.
- **Test scenarios:**
  - At 60/40, flags 35 with hit ratio 50.30 give 41.12, and flags 50 with 53.66 give 51.46.
  - At 60/40, a hit ratio that counts as 50 gives 32.00 with flags 20 and 56.00 with flags 60.
  - Four red passages at 15 points give 0.00. Six green at 10 give 100.00.
  - At equal weights, flags 35 with hit ratio 50.286 give 42.65: rounded first, then half-up.
  - With no weight ticked there is no score, and the state is needs information.
  - Each state is reached in the order given under Technical design, including an unanswered decline rule beside one that fired.
  - Two rules that lack the same value give one missing entry that counts both.
  - A repeated rule counts once. A passage with both colours is red.
- **Verification:** The comparison shows zero differences.

### U4. Likelihood to bind

- **Goal:** Separate the counts read from the book from the likelihood worked out from them.
- **Requirements:** R1, R2, R3, R4, R5; KTD1, KTD3.
- **Dependencies:** U3.
- **Files:** `api/app/triage/score.py`, `api/tests/test_score_steps.py`.
- **Approach:** Split `_model_part` and `_records` into a read of counts and names and a step that takes them. `bind_model.score` and `hr.record_of` already calculate without a session.
- **Test scenarios:**
  - With no model, the words come from the broker's record.
  - A model that can be worked out sets the level and which way it helps.
  - A model that lacks an input says so and leaves the broker's adjusted ratio standing.
  - A factor of exactly 50 helps neither way. A submission with no office shows that record as unknown.
- **Verification:** The comparison shows zero differences, with and without the model.

### U5. One read, one record, one calculation

- **Goal:** Make `work_out_from` refuse, read, calculate and return.
- **Requirements:** R1, R2, R3, R4, R5, R6; KTD1, KTD2, KTD3, KTD4.
- **Dependencies:** U4.
- **Files:** `api/app/triage/score.py`, `api/tests/test_score_steps.py`, `api/tests/test_score.py`.
- **Approach:** Gather the reads that U2 to U4 left in `work_out_from` into the reading function, then pass its record to the steps. Listen for SQL as `api/tests/test_fact_reads.py` does.
- **Test scenarios:**
  - A record written by hand for submission 00005 gives its saved state, tier, score and reasons, in order, with no database.
  - Any SQL after the reading function returns fails the test.
  - Earlier-structure settings are refused before any SQL runs.
  - The facts read include an endorsement rule's and a dropped line's.
- **Verification:** The comparison shows zero differences, including the order of SQL. The targets under Measures are met.

### U6. Prove it and report

- **Goal:** Show that every acceptance criterion holds on the final commit.
- **Requirements:** R7, R8, R9; AC1 to AC9.
- **Dependencies:** U5.
- **Files:** None.
- **Approach:** Run the Verification Contract in full on the final commit, on a weekday inside the dates above.
- **Test expectation:** none -- this unit runs checks and changes nothing.
- **Verification:** Every row of the acceptance table has its evidence in the report.

---

## Verification Contract

### Commands

Check the machine's free memory and load first, then run from the repository root.

```sh
bash scripts/conductor/setup.sh                      # once: this workspace's databases
uv run pytest api/tests/test_seeded_scores.py        # twice: each run seeds afresh
uv run pytest api/tests/test_module_boundaries.py    # after each commit: it reads the last commit
TEST_DATABASE_URL=postgresql+psycopg://x@127.0.0.1:1/x uv run pytest api/tests/test_score_steps.py
uv run pytest -n 4 --dist loadfile api/tests/test_score.py api/tests/test_tier_score_readings.py \
  api/tests/test_triage.py api/tests/test_triage_depth.py api/tests/test_triage_scoring_depth.py \
  api/tests/test_fact_reads.py api/tests/test_joins.py api/tests/test_depth_machinery.py \
  api/tests/test_playbook.py api/tests/test_seed.py
make check                                           # sign-off: a weekday, zero failures
```

### Comparison with the base

1. Take the base's file with `git show 46d3b814221f04b9e55114319620bb0c1a617f39:api/app/triage/score.py` and load it under a second module name. For a replay, point `replay.scoring` at it.
2. Score the same seeded book with each side, using the same `as_of` date and a fresh session for each. A shared session would already hold rows and hide a changed read.
3. Compare the state, the score as text, the tier, the stored details as unsorted JSON, `reads`, both version ids, and the SQL statements in order.

| Inputs | Variations |
|---|---|
| 56 generated submissions | Approved settings and 60/40 weights; the approved playbook and none; no likelihood model and the supplied one, held in memory |
| The green-flag case | Approved settings and 60/40 weights |
| The open book and about 600 closed submissions, through the replay | No facts passed in, inside `hr.reading` and each module's own `caching()` |

Run the comparison after each of U2 to U5, and again on the final commit against a fresh seed.

### What this does not cover

- Every case is synthetic. No real submission is compared.
- Two people scoring the same file at once, and timing, are not measured. Only the reads are counted.
- Scores kept under the earlier structure are read by other code. Here they are only refused, as today.

---

## Definition of Done

- AC1 to AC9 hold on the final commit, each with its command and result in the report.
- The report gives the counts under Measures, the real number of changed non-test lines, and the number of results compared.
- Any weekend failure seen on the way is reported beside the untouched base's result from the same day.
- Faults found and left alone are listed.
- No comparison script, second copy of `score.py` or abandoned attempt is left in the repository.
