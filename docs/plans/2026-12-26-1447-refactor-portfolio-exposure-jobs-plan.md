---
title: Portfolio exposure in three jobs - Plan
type: refactor
date: 2026-12-26
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Portfolio exposure in three jobs - Plan

## Goal Capsule

- **Objective:** Someone who has to change how the portfolio counts exposure rows, vehicles or insured value can change one without reading the other two, and every number on the portfolio and Operations pages stays the same and opens the same submissions.
- **Means:** Split `held` in `api/app/portfolio/exposure.py` in place into its three jobs, and move the office rule and `BadCut` to one small module (KTD1, KTD3).
- **Authority:** `AGENTS.md`, then this plan. Facts were read from commit `e72da80f674d880d513acf44a37cc8caaffa1f31`. The whole change was drafted and compared outside the checkout; the draft and the scripts are in the trial folder (see Sources).
- **Stop conditions:** Stop and report on any difference from the base's answers, on a need to change a product file not named here, when the changed lines that are not tests pass 190, or when `origin/main` changes a named file.
- **Execution profile:** One pull request, one coding session, four units in order, one commit each for U1 to U3. The coordinator decides when it is reviewed and merged.

---

## Product Contract

### Summary

`held` works out what one submission holds in exposure rows, vehicles and insured value, in one function of 169 lines. This plan gives each job a function of its own. It also moves the rule for a submission's office, and the error for a cut that does not parse, to one small module that the queue and the portfolio both import. Nothing a person sees, stores or exports changes.

### Problem Frame

Someone changing one of the three jobs has to read all three. The queue imports the portfolio's filters, and those filters import the queue's office rule inside a function, because an ordinary import would close a loop. `BadCut` is in `cuts.py`, which needs the four modules that raise it, so each of them imports it inside a function too.

### Key Decisions

- **Behaviour stays exactly as it is, and a fault found on the way is reported, not fixed.** (session-settled: user-directed — chosen over fixing on the way: a deliberate change could not be told from a mistake.) Governs R4, R5, R6.
- **One step while the change is below 200 lines that are not tests.** (session-settled: user-directed — chosen over cutting it up in advance: the draft is 175 lines, and the coordinator decides if the count comes close to 200.) Governs R7.

### Requirements

**Clear parts**

- R1. Exposure rows, vehicles and insured value are each worked out in a function of their own. `held` keeps its name, arguments and result, and calls them in today's order.
- R2. The office rule and `BadCut` each exist once, in `api/app/portfolio/common.py`, which imports only the models. No module in `api/app/portfolio/` imports the queue.
- R3. Only the late imports this move frees become ordinary imports (listed under Late imports).

**Nothing else moves**

- R4. Every answer of `/api/portfolio/*`, `/api/operations` and `/api/submissions*` keeps its status, its text and its order, and runs the same database statements, for every reader compared.
- R5. Every count still opens exactly the submissions it counted, with the same limits on who sees what.
- R6. The published schema is identical, query names included, and no file under `web/` changes.
- R7. The change stays below 200 lines that are not tests. Clearance, permissions, seeds, stored data and dependencies are untouched.

**Proof**

- R8. One lasting test takes its expected figures from the stored rows, not from `held`, and is seen to fail for a broken copy in each of the three jobs before the first review.

### Acceptance criteria

- AC1. `held` holds no loop over rows, vehicles or buildings; each job is one function. Covers R1.
- AC2. `api/tests/test_module_boundaries.py` passes with `("portfolio", "queue")` taken off its `TWO_WAY` list, and a search finds one `class BadCut` and one `def office_of_submission` under `api/app/`. Covers R2.
- AC3. The late import pairs in `portfolio` and `operations` go from 16 to 12, exactly as listed. Covers R3.
- AC4. The comparison reports no difference between the base and the change, no difference between the base and itself, and at least one difference for a broken copy of each job. Covers R4, R5.
- AC5. `schema.py` writes the same file for the base and the change. Covers R6.
- AC6. `git diff --numstat origin/main` adds up to less than 200 without `api/tests/`. Covers R7.
- AC7. The new test passes on the base and on the change, and fails on the 16 broken copies marked for it in the table under Existing tests. Covers R8.
- AC8. `make check` passes. On a weekend the two cases of `api/tests/test_followups.py::test_reassignment_withholds_entire_follow_up` may fail, as on the base; the coordinator decides whether to leave out exactly those two.

### Scope Boundaries

- No change to a screen, a number, a server answer, a query name, a stored value, a published type or a schema; no speed-up and no new dependency.
- A cut reads the whole book again for each part. That stays.
- `held_all` reads submissions in no stated order. That stays (see Orders that reach an answer).
- The other late imports stay, including those that could move without a loop.
- The "Quoted" count noted in `producers-count.md`, beside the trial folder, is a fault of the base and not part of this step.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Split in place, above `held`.** `_add_exposure_rows`, `_add_vehicles` and `_add_insured_value` each fill the same `Held`. The three bodies already stand at the right indentation, so their lines do not change and the reviewer sees only new headers and calls. Three files would show every line as moved and would pass 200.
- KTD2. **`whole` becomes `_whole(out, entry, key, total)`.** It sets a measure's total and its cuts by industry type and quarter. An ordinary function is easier to follow than one passed into three others.
- KTD3. **The small module is `api/app/portfolio/common.py`**, named like `api/app/routers/common.py`. The queue already imports the portfolio, so a module in the queue would keep the loop.
- KTD4. **`BadCut` stays one class.** `cuts.condition` catches it and answers 422. A second class of the same name would answer 500.
- KTD5. **Callers import the office rule from `common`, not through a filters module.** The type check refuses the old spelling through `app.queue.filters` (tried). The portfolio's wrapper goes, and its return type, `ColumnElement[uuid.UUID]`, moves to the rule.

### Shape of `held` after the split

```python
out = Held()
if submission.exposures:
    _add_exposure_rows(out, submission, entry, topic.view(db, submission, classes))
effective = submission.effective_date or clock.today(db, submission.organisation_id)
_add_vehicles(out, submission, entry, effective)
_add_insured_value(out, submission, entry, by_grade)
return out
```

The comment on why the topic's view is read only where there are exposure rows stays with that line. The test for the property line stays inside `_add_insured_value`.

### Orders that reach an answer

| Order | What it decides | How the split keeps it |
| --- | --- | --- |
| Submissions in `held_all` (the query has no `ORDER BY`) | The label a part shows (the first one read wins) and the order of equal bars | Not touched. The comparison reads one database that nothing writes to. |
| Rows, vehicle groups and buildings within a submission | The same, within one submission: two descriptions of one class code show the first | The loops and their `out.add` calls keep their order. |
| The three jobs | Nothing today: the options are sorted, and the jobs write different measures. An exposure row measured `power_units` or `insured_value` would collide, and the later job's total would win; the field schema refuses such a row. | Rows, then vehicles, then insured value, as today. |
| Database statements | `clock.today` is read after the rows and before the vehicles, even with no vehicle | It stays in `held`, between the two calls, and is not made conditional. |

### Easy to change by accident

- A vehicle schedule with no vehicle group must still count. An early return in `_add_vehicles` when there are no groups would lose it.
- A trailer adds nothing to power units, and a truck group that does not say which is unknown. Neither is zero.
- A building lacking a value keeps the part that was given as "at least".
- The counts of rows placed by the insured's address (`by_insured`) belong to the rows job.
- The 422 answers stay in `cuts.py`; only the class moves.

### Late imports

| Pair | After the move |
| --- | --- |
| `bands`, `premium` and `exposure` to `cuts` (only `BadCut`) | Gone: ordinary import of `common` |
| `portfolio.filters` to `queue.filters` (closed a loop) | Gone: ordinary import of `common` |
| `operations.times` to `cuts` | `BadCut` becomes ordinary; `joined` stays late |
| `cuts` to `portfolio.filters` | The office rule becomes ordinary; `outcome_condition` stays late |
| `cuts` to `exposure`, `bands`, `premium` and `operations.times` | Stay: each avoids a loop |
| `times` to `models`; `times`, `exposure` and `premium` to `views`; `portfolio.filters` to `models` and to `cuts` | Stay: this move does not free them |

In the queue, the late import of `Producer` goes with the rule, and `shapes` to `triage.shapes` stays because it avoids a loop. The draft adds no loop.

### Existing tests and the gap

A chart and the cut it opens both come from `held`. A split that loses something is therefore wrong in both alike, and "a number opens what it counted" still passes. The test of that rule, `test_every_exposure_count_opens_exactly_its_submissions`, also stops after the first three measures, which on the sample data are all general liability rows. Vehicles and insured value are never opened.

Seventeen broken copies of the drafted `exposure.py` were run against `test_portfolio_exposure.py`, the only test file that checks figures from `held`, and against the comparison:

| Broken copy | Tests today | New test | Answers that differ in the comparison |
| --- | --- | --- | --- |
| Rows: removed rows counted | not noticed | fails | 6 |
| Rows: a missing amount counted as zero | fail | fails | 22 |
| Rows: state cut lost | fail | fails | 84 |
| Rows: no "unknown" in the class cut | not noticed | fails | 23 |
| Vehicles: job not called | fail | fails | 169 |
| Vehicles: listed vehicles only with a group | fail | fails | 71 |
| Vehicles: trailers counted as power units | fail | fails | 26 |
| Vehicles: state cut lost | fail | fails | 29 |
| Vehicles: vehicle value without its state cut | not noticed | fails | 6 |
| Vehicles: removed groups counted | not noticed | fails | 21 |
| Vehicles: vehicle value lost | not noticed | fails | 114 |
| Insured value: job not called | fail | fails | 145 |
| Insured value: "at least" part lost | not noticed | fails | 11 |
| Insured value: state cut lost | not noticed | fails | 21 |
| Insured value: construction cut lost | not noticed | fails | 19 |
| Insured value: counted without the property line | not noticed | fails | 76 |
| **Insured value: grades lost** | not noticed | **not noticed** | 19 |

Today's tests miss 10 of the 17. The new test leaves one, the grades: no test notices when they are lost, but the comparison does. The new test also names only some of the cuts, so a loss in another one (postcode, occupancy, protection class, year built, class group, hazard group, type, radius, use, size, county) rests on the comparison. That is enough for this step, because the comparison opens them all.

### Who else changes these files

- **Pull request 165** (`kai622-byte/review-project-find-breakages`, open since 13 December, on an old base) conflicts. It changes `held` in four places: after `whole`, where it skips a dropped line; at `groups =`; at `listed =`; and at `if Line.PROPERTY.value in submission.lines:`. It also changes `held_all`, `portfolio/filters.py`, `portfolio/book.py` and `queue/filters.py`. Whoever lands second redoes those lines by hand. This step does not touch it.
- Three local branches without an open pull request change other lines of `queue/shapes.py`: `kai622-byte/clearance-first-broker-52` (which also changes `operations/times.py`), `kai622-byte/clearance-approvals-31` and `kai622-byte/option-c-preliminary-scores`. No conflict is expected.
- The other two open pull requests, 161 and 173, change none of these files.

### Size

The draft changes 175 lines that are not tests: 98 added and 77 removed, in 11 files. `exposure.py` is 88 of them and the small module with its callers 87. The two test files add 169 lines and remove 3. If the count comes close to 200, stop and tell the coordinator. The change divides cleanly between U2 and U3, which need nothing from each other.

### Rollback

Revert the pull request, or the commit of U2 or U3 alone. No stored data, setting, migration or published name is involved.

### Sources

- The trial folder, on the owner's computer only: `/Users/kai622/orca/private/uw54-portfolio-60/trial/`. It holds `draft.patch` (applies to the base commit), the scripts, and the raw answers in `outputs/`. This plan governs where they disagree.
- `docs/plans/2026-12-26-0522-refactor-triage-scoring-steps-plan.md` is the last step of the same kind.

---

## Implementation Units

### U1. Put the proof in place

- **Goal:** The lasting test exists and passes on the base, and the base's answers are captured. Covers R4, R8.
- **Files:** `api/tests/test_portfolio_exposure.py`.
- **Approach:** Take the test from `draft.patch`. It builds four files under a broker of their own and reads the expected figures from `exposure`, `vehicle_group`, `vehicle`, `location` and `building`. Then build the scratch database and capture the base twice.
- **Test scenarios:** Sales by state and class, with an amount and a class code missing; vehicles, power units and vehicle value by state, with a trailer and a missing value; a vehicle schedule with no group, by age; insured value by state and construction, with a building lacking its contents value; a building on a file that requests no property line; a removed record of each kind. Each part's known sum, unknown count and number of submissions match the rows, and its cut opens exactly those submissions.
- **Verification:** The new test passes on the base. The base compared with itself shows no difference.

### U2. The small module

- **Goal:** The office rule and `BadCut` have one home, and the portfolio no longer imports the queue. Covers R2, R3.
- **Files:** `api/app/portfolio/common.py` (new), `api/app/portfolio/__init__.py` (one line of its description), `api/app/portfolio/filters.py`, `cuts.py`, `book.py`, `bands.py`, `premium.py`, `exposure.py` (imports only), `api/app/operations/times.py`, `api/app/queue/filters.py`, `api/app/queue/shapes.py`, `api/tests/test_module_boundaries.py`.
- **Approach:** KTD3, KTD4 and KTD5. Take `("portfolio", "queue")` off `TWO_WAY`; the test fails while it is still listed. That test reads the last commit for its package checks, so run it again after the commit.
- **Test scenarios:** Covered by existing tests: every cut family's 422 (`test_portfolio_depth.py::test_a_bad_cut_is_refused_not_an_empty_queue`), the office filter and "no office" in the queue and the portfolio, and the module boundaries.
- **Verification:** The type check passes, the boundary test passes, and the comparison shows no difference.

### U3. The split

- **Goal:** Each job is one function. Covers R1.
- **Dependencies:** U1. U2 only for the import line in the same file.
- **Files:** `api/app/portfolio/exposure.py`.
- **Approach:** KTD1 and KTD2. Move no line inside the three bodies; change only the calls of `whole`.
- **Test scenarios:** The lasting test and every broken copy in the table.
- **Verification:** The new test passes on the change and fails on the broken copies marked for it. The comparison shows no difference.

### U4. Prove it and report

- **Goal:** The owner's promise is shown. Covers R4 to R8.
- **Approach:** Run the full comparison, the schema check, the broken copies and `make check` on the final commit. Count the lines. Report the numbers and anything not run. Then drop the scratch databases.

---

## Verification Contract

### Commands

From the repository root, with PostgreSQL running:

```sh
uv run pytest api/tests/test_portfolio_exposure.py api/tests/test_portfolio.py api/tests/test_portfolio_depth.py api/tests/test_operations.py api/tests/test_submissions.py api/tests/test_limited_reader.py api/tests/test_module_boundaries.py
make check
git diff --numstat origin/main -- . ':!api/tests'
```

From the trial folder (`<tree>` is a folder holding `api`, `synth` and `evals` of the change):

```sh
./build.sh <repository>              # the base's code, its seed and the added cases, in uw54_plan_trial
./run.sh base base-1                 # makes the two request lists and answers them, about a minute
./run.sh base base-2 base-1          # the base again
./run.sh <tree> change base-1        # the change, on the same lists
python compare.py base-1 base-2      # must say: differences: none
python compare.py base-1 change      # must say: differences: none
./broken_copies.sh <tree>            # which tests notice which broken copy
```

`schema.py` writes the published schema and the query names of one tree; compare the two files with `cmp`.

### What the comparison calls

- **Addresses:** every reading address of `/api/portfolio/*`, `/api/operations`, and the queue's list, tabs and filter options. Each of the twelve views is called with 39 settings of the filter bar, one of them refused. The exposure view is called for each measure it offers, with suggested and with chosen bands; the premium view for each kind, cut and measure; Operations for each of its seven groupings.
- **Cuts and links:** every cut and every plain link that a view offers without a filter is opened once in the queue. A cut's members do not depend on the filter bar, so of the links under a filter, or that join a cut with another filter, every fortieth is opened. 25 bad cuts are asked of three addresses each, and each answers 422.
- **Readers:** the manager; an underwriter, who is refused the views and may open the queue; a second organisation's manager; and an underwriter and a pricing actuary signed in as in an installation, which limits both to their own files.
- **Held still:** one seeded database, opened read only by every run (two builds of it cannot be compared, because some record numbers are random); the clock fixed at 18 November 2026, 15:00 UTC; the same request lists in the same shares. What is compared is the raw text, unsorted, with the status and every database statement.
- **Not empty:** the report lists how many parts of each measure hold something and how many were opened. The sample data holds 279 vehicle groups (24 with a value), 171 listed vehicles in 13 submissions, 319 buildings, and all twelve grades for 9 premises. It has no trailer, no removed record, no vehicle schedule without a group, no building lacking its year, construction, occupancy or protection class, no row that names a premises, no submission without an effective date and no second organisation. `extra_cases.py` adds these to the scratch database.

The trial's result on the draft: 4,547 answers, no difference between base and base, none between base and draft, and at least 6 differing answers for each of the 17 broken copies. The report also names one link that already opens 2 where the base says 1; it is the count in `producers-count.md`.

### What it does not show

- A case that neither the sample data nor the added cases hold.
- A fault the base already has: the comparison shows sameness, not correctness. The lasting test covers that for the figures it names.
- The screens themselves, speed, or two people working at once.
- The installed packages. A new file under `api/app/` is packed by its folder; `make check` runs the package tests.

---

## Definition of Done

- AC1 to AC8 hold on the final commit, and the comparison was run on that commit.
- The diff touches only the files named in U1 to U3, with no leftover from an abandoned attempt.
- The new test was seen to fail for each job before the first review, and the report says on which copies.
- The scratch databases and copies are gone; the trial folder stays until the step is merged.
- The report names the line count, the conflict with pull request 165 and anything not run.
