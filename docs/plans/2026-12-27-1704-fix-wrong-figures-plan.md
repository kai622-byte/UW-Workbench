---
title: Three figures that mislead - Plan
type: fix
date: 2026-12-27
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Three figures that mislead - Plan

## Goal Capsule

- **Objective:** A policy year that two loss runs share shows what its claims come to when each is read from its own loss run. An underwriter who leaves out a claim sees at once that the summary rests on an old figure. A portfolio group whose amounts are all missing says "unknown", not $0.
- **Means:** Develop each loss run's claims apart and add them up (KTD1, KTD2). Ask for the summary again with the other parts (KTD6). Let a portfolio total be empty (KTD7).
- **Authority:** `AGENTS.md`, then this plan. Facts were read from commit `3d1d9219d67c48af66bae9875864618a272d9d6a`. The whole change was drafted and tested outside the checkout (see Sources).
- **Stop conditions:** Stop and report when a figure of a year with one loss run changes, when a test outside those named here needs another expected value, when either pull request reaches 200 changed lines that are not tests, or when `origin/main` has changed a file named in a unit.
- **Execution profile:** Two pull requests, one after the other, by one coding session. One commit for each fault, so that each can be undone alone. The coordinator decides when each is reviewed and merged.

---

## Product Contract

### Summary

Three separate faults, each with its own commit. The first pull request holds the two small ones: the loss summary and the portfolio. The second holds the developed losses, which bring a new rule.

### Problem Frame

- **Developed losses.** `_period_for` in `api/app/risk/developed.py` picks the one loss run that covers most of the policy year, and `_cell` develops the whole year's losses with it. Example: 2024 has a loss run for January to March, valued Jan 1, 2025, and one for April to December, valued Dec 1, 2026, each with $100,000 of claims. The page shows $441,139 and one date. Each claim from its own loss run gives $593,120. The five-year total is wrong by the same amount.
- **Loss summary.** `refresh()` in `web/src/pages/submission/risk/loss-runs.tsx` asks again for the losses, the findings, the triage and the file, but not for the summary. The API has already marked the changed value. The page shows the warning only when something else makes it ask again.
- **Portfolio.** `exposures` in `api/app/portfolio/views.py` adds up the known amounts. When none is known the sum is 0, and the page shows "$0" in the headline, the table and the chart.

**How often the sample book has these cases** (test seed, read on this commit):

| Case | Count |
| --- | --- |
| Loss runs, on 59 submissions | 556 |
| Policy years shared by two loss runs, or loss runs that overlap | 0 |
| Loss runs without a loss evaluation date | 0 |
| Claims | 223 |
| Claims that name no policy period, or are dated outside the one they name | 0 |
| Claims on a line that has no loss run at all (the page says "no loss run") | 3 |
| Portfolio groups by state or industry type where every amount is missing | 0 |

So the sample book shows none of the three figures changing. The tests and the browser check below make their own cases.

### Key Decisions

- **Each claim is developed from its own loss run, and the page shows both dates.** (session-settled: user-directed — chosen over one loss run for the whole year: the owner decided on 27 December 2026.) Governs R1 to R6.
- **A second loss run counts when it covers more than 31 days of the year or holds a claim of the year.** Otherwise the few days that a shifted effective date leaves would show a second date in every year. Settled with the wording of the page. Governs R3.
- **The claim's own record goes first, then its date.** The policy period a claim names was printed by the carrier; the date only suggests a loss run. The coordinator settled this; the owner is told when the merge is asked for. Governs R2.
- **A shared year shows no figure per 1M of sales.** The exposure on record is for one of the two periods, and the workbench does not prorate. Governs R5.
- **The summary's sentences stay until somebody presses "Write it again".** Only the warning comes at once. Governs R8.

### Requirements

**Developed losses**

- R1. In a policy year with more than one loss run, each claim is developed and trended from its own loss run, and the year's figure is their sum. The five-year total follows.
- R2. A claim's loss run is the one whose period starts on the day that the claim's own policy period starts. Where the claim names none of the year's loss runs, it is the one its date of loss falls in; where several cover that date, the one that began last.
- R3. A second loss run counts when it covers more than 31 days of the policy year or holds a claim of that year.
- R4. The page shows every loss evaluation date of the year, newest first, in both views. The hover names each loss run with its own factors.
- R5. A year of several loss runs has no figure per unit of exposure. The exposure itself stays.
- R6. A year with one loss run keeps today's figures, dates and hover, also when the loss run starts some days off the policy year. Only a claim dated in those few days brings in the neighbouring loss run (R3).

**Loss summary**

- R7. After a claim is left out, put back or added, the page asks for the summary again. If a value that the summary cites has changed, "A value it cites has changed" appears without a reload.
- R8. The sentences do not change by themselves. No model is called.

**Portfolio**

- R9. A group in which every amount that applies is missing says "unknown" in the headline, the table and the chart.
- R10. A group to which the measure does not apply keeps $0. A group with some known amounts keeps its total and its note.

### What the page shows in each case of a shared year

Every figure below comes from a run of the draft, with development factors 3.15 at 12 months and 1.92 at 24, and a loss trend of 6% a year.

| Case | The page shows |
| --- | --- |
| Two loss runs, a claim of $100,000 in each | $593,120 and both dates |
| The claim names neither loss run; one covers its date | That one develops it |
| Two loss runs cover its date and it names neither | The one that began last: $220,570 for a claim of $100,000 |
| The same, and it names the older one, which covers the full year | The older one: $364,392 |
| It names one loss run and is dated in the other | The one it names: $372,551 |
| It names a period outside this policy year | Its date decides. A year with one loss run stays as it is |
| It has no date of loss | "unknown", with "incurred unknown", as today |
| A day of the year that no loss run covers | "no loss run", as today |
| The same claim number in both loss runs | One claim, as today. The second document's other values stay flagged |
| A loss run over 31 days without claims | Its date and $0 in the hover; the figure is that of the other |
| A loss run of 31 days or less without claims | Nothing: one date, as today |
| A claim dated in the few days that a shifted effective date leaves | It comes from the neighbouring loss run. That one year shows both dates |
| One loss run has no loss evaluation date | "unknown" with "no valuation date". The date cell shows the known date, then "unknown" |
| Both have the same date | The date once. The hover still names both |
| A claim is left out | It counts nowhere. If it was the only reason for a second date, that date goes. A loss run itself cannot be left out |

### Words on screen

- **Date cell:** the dates one under the other, in the same ink and size. A screen reader hears "and" between them.
- **Hover on the figure of a shared year:** the lines below. The factor keeps the four decimals that the page prints today.

```text
incurred $200,000 as reported, from 2 loss runs
Dec 1, 2026 (covers Apr 1, 2024 to Jan 1, 2025): incurred $100,000 · factor 1.9200 at 24 months (32 months old) · trend ×1.1488 over 2.38 years
Jan 1, 2025 (covers Jan 1, 2024 to Apr 1, 2024): incurred $100,000 · factor 3.1500 at 12 months (12 months old) · trend ×1.1827 over 2.88 years
```

- **Note under the tables, only when a year is shared:** "Where more than one loss run covers a year, each claim is developed and trended from its own loss run, and each loss evaluation date is shown." The view as reported says: "Where more than one loss run covers a year, each loss evaluation date is shown."
- **Five-year row, as reported:** the dates of the newest year, both when that year is shared.
- **Portfolio headline:** "Total insured value: unknown across 1 submission", then "1 of 1 submission it applies to lacks it, so the total is unknown."
- **Portfolio table and chart:** "unknown" in place of the amount. "Lacking it" keeps its number and link. The chart draws no bar, and the row still opens the work queue. Order: largest to smallest, then $0, then the unknown by name, then the row "Unknown" last.

### Who else reads these figures

| Reader | Changes? | Wanted? |
| --- | --- | --- |
| Five-year total, developed | Yes, with the year | Yes |
| View "As reported" | Only the dates and the note. The amounts stay | Yes |
| Figure per 1M of sales, per vehicle and so on | Empty in a shared year | Yes, a visible change (R5) |
| The underwriter agent's `get_losses` | Yes. It reads the same view, so it gives the page's figure | Yes. No new field and no new instructions version |
| Key figures, the summary's text, the claims export | No. They read losses as reported | - |
| Rules, scores, tiers | No. None reads the developed figure | - |
| Evaluation scoring, recordings, seed, sample documents | No. None holds the figure or the portfolio total | - |

### Acceptance criteria

New tests carry the names given here.

- AC1. `test_a_shared_year_takes_each_claim_from_its_own_loss_run` (`api/tests/test_developed.py`): the example gives 593120.10 for 2024 and for the five years, two loss runs with the newest first, and no figure per unit while the exposure stays. On this commit it fails with 441139.20. Covers R1, R4, R5.
- AC2. `test_a_claim_goes_to_the_loss_run_it_names_and_then_to_its_date`, one case for each of the five rows of the table on naming and dates. Covers R2.
- AC3. `test_when_a_second_loss_run_counts`: over 31 days without claims, 31 days or less without claims, 31 days or less with a claim, and that claim left out. Covers R3.
- AC4. `test_a_shared_year_that_cannot_be_worked_out`: a gap, a missing loss evaluation date and an undated claim. Covers R1.
- AC5. `test_a_loss_run_some_days_off_the_policy_year_changes_nothing`: five years, each 3 days off, one date each and today's figures. It passes on this commit too, apart from the check that `loss_runs` is empty. Every existing test in `test_developed.py` passes unchanged. Covers R6.
- AC6. `a year of two loss runs` (`loss-history.test.tsx`): the date cell, the hover and the note in both views; the same date twice; a missing date. Covers R4.
- AC7. `asks for the summary again after a claim is left out, put back or added` (`loss-runs.test.tsx`): three cases, each counting the requests for the summary. On this commit it counts 1 where 2 are expected. Covers R7, R8.
- AC8. `test_a_group_whose_every_amount_is_missing_is_unknown` (`api/tests/test_portfolio.py`): Vermont lacks its only insured value and gives none; Texas did not ask for property and gives 0; a group with one known and one missing amount gives the known total and counts one; the order is as above. On this commit Vermont gives 0. Covers R9, R10.
- AC9. `says unknown for a group with no known amount and keeps 0` (new file `web/src/pages/portfolio/exposures.test.tsx`): headline, sentence, table and chart. Covers R9, R10.
- AC10. The whole of `make check` passes, and only one existing expectation has changed (KTD8).

### Scope Boundaries

- No other fault that the report lists near these three, no redesign, no new dependency, no setting, no permission.
- No database migration: a claim's loss run is worked out from what the claim already records.
- Restricted research is not touched.
- **Considered and not built:** a stored link from a claim to its loss run. R2 decides every case above. Real submissions in which loss runs often overlap would change this.
- **Considered and not built:** factors for a part of a year. The loaded factors are for full years, and the owner knows that a part year uses them.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **The calculation for one loss run stays as it is and gets a name.** Today's body of `_cell` becomes `_of_run`, which takes the losses and the loss run. `_cell` calls it for the year, as today. Only for a shared year does it call it again for each loss run and add the parts. So a year with one loss run goes through unchanged code (R6). `_developed_total` already gives nothing when a part is unknown.
- KTD2. **Only loss runs that hold at least a day of the policy year can be chosen.** A claim that names a later policy period therefore cannot pull in a loss run from another year. Governs the row "names a period outside this policy year".
- KTD3. **Age and trend come from each loss run's own period.** Age runs from its start to its loss evaluation date (32 and 12 months in the example), the trend from its middle (2.38 and 2.88 years). For a part year this is right: its claims happened inside that part. The existing note, which speaks of the middle of the policy year, stays true for a year with one loss run; the added sentence covers the shared year.
- KTD4. **The loss run that covers most of the year stays in the existing fields.** `DevelopedCellOut` gains one list, `loss_runs`, filled only for a shared year. The exposure is matched to the main loss run, as today. The web type gains the same list in the same commit, because `test_web_contract.py` compares the two.
- KTD5. **`loss_grid` hands on the claims it has already placed in each year.** `Grid` gains `claims`, by line and year. The developed view then cannot place a claim in another year than the view as reported.
- KTD6. **One line for the summary.** `refresh()` serves all three actions. The API marks the summary before it answers, so asking straight after is enough. If the Overview was never opened, it reads the current state when it is.
- KTD7. **An empty total, not a flag.** `value` may be null in the two portfolio answers. One inner function gives the total and the number lacking for both a group and the headline, which today are written out twice. The chart already has `linkable` for a row without an amount; the view "By measure" uses it the same way.
- KTD8. **One existing expectation changes.** `test_each_measure_says_how_many_lack_it` expects `(1, 2, Decimal(0))` for the insured value: one submission with property, its value missing, two without property. That is the fault itself, held in place by a test. It becomes `(1, 2, None)`. Name this with its reason in the text of the first pull request. A second line, `assert o.value > 0`, gains `o.value is not None and` for the type checker and checks the same.

### Size

Changed lines, added and removed, counted from the draft:

| Part | Lines that are not tests |
| --- | --- |
| Loss summary | 1 |
| Portfolio | 55 |
| Developed losses | 160 |
| Documents (estimate) | 10 |

Together they pass 200, and shorter code would be harder to read. Hence two pull requests of about 60 and 165 lines.

### Other work on the same files

Pull request 165 is open, was last changed on 13 December and touches all three places. It is a reference only.

| File | Conflict | What to do when it is taken up again |
| --- | --- | --- |
| `api/app/risk/developed.py`, `docs/contracts/depth.md` | Serious. It gives a shared year no figure at all ("multiple loss periods"), and its test says so | Drop its rule and its test. The owner's decision is newer |
| `api/app/portfolio/views.py`, `schemas.py`, `web/src/lib/api/portfolio.ts`, `exposures.tsx`, `test_portfolio.py` | Medium. Same lines, a similar aim. It also calls a group unknown to which the measure does not apply, and drops unknown rows from the chart | Keep this plan's version |
| `web/src/pages/submission/risk/loss-runs.tsx` | Trivial. It adds the same line | Keep one |
| `docs/plan.md`, `docs/screens.md` | Small. Paragraphs side by side | Keep both, without its rule for shared years |

### Two draft lint rules

Two rules drafted for later were tried on the code before and after. They are not added here.

- `missing_is_not_zero` reports `views.py:289` and `:308` before, and nothing after. It falls silent.
- `part-left-out` reports `refresh()` before and after. Its list of parts left out gets shorter by "summary". It does not fall silent.

---

## Implementation Units

### PR1. The loss summary and the portfolio

Waits on: nothing.

It goes first because it is small, brings no rule that the owner has yet to hear, and leaves the second pull request with one subject.

### U1. Ask for the summary again

- **Goal:** The warning appears as soon as a claim is left out, put back or added.
- **Requirements:** R7, R8; AC7.
- **Dependencies:** None.
- **Files:** `web/src/pages/submission/risk/loss-runs.tsx`, `web/src/pages/submission/risk/loss-runs.test.tsx`.
- **Approach:**
  1. Write the test and see it fail.
  2. Add the key `["summary", s.id]` to `refresh()`.
- **Test scenarios:** With a summary on screen, leaving a claim out, putting it back and adding one each lead to a second request. The submission in the test needs `lines`, or the form for adding a claim cannot open.
- **Verification:** AC7 passes in all three cases.

### U2. Unknown instead of $0

- **Goal:** A portfolio total without a known amount says "unknown".
- **Requirements:** R9, R10; AC8, AC9.
- **Dependencies:** None. Its own commit after U1.
- **Files:** `api/app/portfolio/views.py`, `api/app/portfolio/schemas.py`, `web/src/lib/api/portfolio.ts`, `web/src/pages/portfolio/exposures.tsx`, `api/tests/test_portfolio.py`, `web/src/pages/portfolio/exposures.test.tsx` (new), `docs/screens.md` (section "Portfolio").
- **Approach:**
  1. Write both tests and see them fail. Change the one expectation of KTD8.
  2. In `exposures`, take the total and the number lacking from one inner function. It gives none when the measure applies to somebody and every amount is missing.
  3. Sort by: the row "Unknown", then no amount, then size, then name.
  4. Let `value` be null in the two answers and the two web types.
  5. On the page, draw the shared `Unknown` in the headline and the table and the word "unknown" in the chart, set `linkable` for such a row, and end the sentence with "unknown" or "short of the whole".
  6. Add one sentence to `docs/screens.md`.
- **Test scenarios:** Those of AC8 and AC9. The other measures share the code; `test_each_measure_says_how_many_lack_it` covers revenue, vehicles and premises.
- **Verification:** AC8 and AC9 pass, and no existing expectation other than KTD8's has changed.

### PR2. The developed losses

Waits on: PR1, merge order only. It can be built before PR1 merges.

It stays apart because the coordinator set 200 lines as the limit for one review, and because it brings a rule of its own.

### U3. Each claim from its own loss run

- **Goal:** A shared year's developed loss, its dates and its hover come from every loss run of that year.
- **Requirements:** R1 to R6; AC1 to AC6.
- **Dependencies:** None in code.
- **Files:** `api/app/risk/developed.py`, `api/app/risk/grid.py`, `api/app/risk/schemas.py`, `web/src/lib/api/risk.ts`, `web/src/pages/submission/risk/loss-history.tsx`, `api/tests/test_developed.py`, `web/src/pages/submission/risk/loss-history.test.tsx`, `docs/screens.md` (section 12, "Loss runs: developed and trended"), `docs/exposure-research.md` (6.7), `docs/plan.md` (section 14, a new point 78).
- **Approach:**
  1. Write the API tests and see AC1 fail with 441139.20.
  2. Keep the claims of each line and year in `Grid` (KTD5).
  3. Replace `_period_for` with two functions: one gives a claim's loss run (R2), the other the year's loss runs with their claims, the main one first (R3).
  4. Name today's calculation `_of_run`, and let `_cell` add up the parts of a shared year (KTD1). Give no figure per unit. Add "no valuation date" when any loss run lacks one.
  5. Add `loss_runs` to the answer and to the web type (KTD4).
  6. On the page, draw the dates, the hover lines and the note. The five-year row as reported uses the same date cell.
  7. Update the head of `developed.py` and the three documents. Point 78 records the owner's decision of 27 December, the 31 days, the rule of R2 and the missing figure per unit.
- **Test scenarios:** Those of AC1 to AC6. The fixture `year()` in `loss-history.test.tsx` gains an empty `loss_runs`; without it ten existing tests there fail for a missing field.
- **Verification:** AC1 to AC6 pass. The developed view of every submission in the seeded test book is the same before and after: 585 rows, compared as text.

---

## Verification Contract

| When | Command or action | Passes when |
| --- | --- | --- |
| While building U1 | `cd web && pnpm vitest run src/pages/submission/risk/loss-runs.test.tsx` | Fails before, passes after |
| While building U2 | `uv run pytest api/tests/test_portfolio.py api/tests/test_web_contract.py`; `cd web && pnpm vitest run src/pages/portfolio` | The new tests fail before, all pass after |
| While building U3 | `uv run pytest api/tests/test_developed.py api/tests/test_web_contract.py api/tests/test_module_boundaries.py`; `cd web && pnpm vitest run src/pages/submission/risk src/design-rules.test.ts` | The new tests fail before, all pass after |
| U3, once | Write out the developed view of every submission of the seeded test book on both versions and compare | No difference |
| Before each pull request | `make check` | Passes |
| Before each pull request | `cd web && E2E_BASE_URL=http://localhost:<web port> pnpm test:e2e` against the workspace's own stack | Passes. `portfolio`, `risk` and `risk-depth` are the ones that open these pages |
| Before each pull request | The browser check below | Each page shows the words above |

**Browser check, in the workspace's own database.** The sample book has none of the three cases, so make them by hand and run `make reseed` afterwards.

- **PR1.** On a file with a written summary that cites the losses, leave out a claim in Loss runs, then open Overview without a reload: the warning is there and the sentences are the same. If no model key is set, use the stack seeded as of 2026-11-16 with the recorded summary. For the portfolio, empty the insured values of every property submission in one state, then look at Exposures by total insured value.
- **PR2.** Shorten one loss run of a submission to three months and add a second for the rest of the year with a later loss evaluation date. Look at both views, the hover, the note and the five-year row, in the light and the dark theme. Then look at a submission with one loss run for each year: it looks as before.

**How to undo it.** Revert the commit of the fault in question. None stores anything, so no data needs repair, and none needs another. After reverting U2 the old expectation of KTD8 comes back with it. Reverting U3 also takes out point 78 of the plan; the owner's decision then has to be recorded again.

---

## Definition of Done

- AC1 to AC10 hold, and each new test for a fault was seen to fail on the old code for the reason given.
- Each pull request has fewer than 200 changed lines that are not tests, and each fault has its own commit.
- The text of PR1 names the changed expectation and its reason. The text of PR2 names the rule of R2, the missing figure per 1M of sales, and that a claim dated in a shifted year's few days shows both dates.
- The documents named in U2 and U3 say what the page does.
- No trial code, temporary test or comparison script is left in the change.
- The report names the address, what to click, screenshots, test results and what was not done.

---

## Sources

- **The draft.** All three changes were built on a copy of the commit. Their tests fail on the unchanged copy and pass on the changed one: 441139.20 against 593120.10, 0 against none for Vermont, and 1 request against 2. The words under "Words on screen" were compared with what the draft prints.
- **What the draft did not break.** The API tests for developed losses, the portfolio and the web contract pass, apart from the expectation in KTD8. So do 357 web tests for these pages and the design rules, the type checks of the changed files and the linters. The full `make check` and the browser tests were not run.
- **The whole sample book.** The developed view was the same before and after on all 61 submissions that have loss runs or claims (585 rows, 556 with a figure).
- **Code to follow.** "By measure" in `web/src/pages/portfolio/exposure-book.tsx` for a chart row without an amount; `_developed_total` in `developed.py` for a sum that is unknown when a part is; `periods_cover` in `grid.py` for "no loss run".
- **Not reviewed by a second reader.** The document review that normally follows a plan was not started, because this planning task allowed one session only.
