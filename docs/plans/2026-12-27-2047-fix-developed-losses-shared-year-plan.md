---
title: Each claim developed from its own loss run - Plan
type: fix
date: 2026-12-27
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Each claim developed from its own loss run - Plan

## Goal Capsule

- **Objective:** A policy year that two loss runs share shows what its claims come to when each is read from its own loss run, with both loss evaluation dates.
- **Means:** Work out each loss run's claims apart and add them up (KTD1, KTD2).
- **Authority:** `AGENTS.md`, then this plan. It stands alone and takes the place of unit U3 in `docs/plans/2026-12-27-1704-fix-wrong-figures-plan.md`. Facts were read from commit `e20a952e19d17ba98ece2b24199a192f6f75a96c`.
- **Stop conditions:** Stop and report when a figure of a year with one loss run changes, when an existing test needs another expected value, when the change reaches 200 lines outside the tests, or when `origin/main` has changed a file named in U1 or U2.
- **Execution profile:** One pull request, two commits, one coding session. The coordinator decides when it is reviewed and merged.

---

## Product Contract

### Summary

The developed view gives a whole policy year to one loss run. This change gives each claim to its own loss run, adds up the results and shows every date.

### Problem Frame

`_period_for` in `api/app/risk/developed.py` picks the one loss run that covers most of the policy year, and `_cell` develops the whole year's losses with it.

The example: an insured changed carrier on April 1, 2024, and each carrier's loss run holds one claim of $100,000. Development factors are 3.15 at 12 months and 1.92 at 24, the loss trend is 6% a year, and the policy starts on January 1, 2027.

| | Old carrier | New carrier |
| --- | --- | --- |
| Covers | Jan 1 to Apr 1, 2024 | Apr 1, 2024 to Jan 1, 2025 |
| Loss evaluation date | Jan 1, 2025 | Dec 1, 2026 |
| Age, factor, trend | 12 months, 3.15, 1.1827 over 2.88 years | 32 months, 1.92, 1.1488 over 2.38 years |
| Its claim, developed and trended | $372,550.50 | $220,569.60 |

The page shows $441,139 and one date. Right is $593,120. The five-year total is wrong by the same amount.

**The sample book has no such year** (test seed, 661 submissions, read on this commit). It holds 556 loss runs, and each is exactly one policy year. None overlaps another, and each has a loss evaluation date. It holds 223 claims: 220 name a loss run of their line, and 3 are on a line without one. So the tests and the browser check make their own cases.

### Key Decisions

- **Each claim is developed from its own loss run, and the page shows both dates.** (session-settled: user-directed — chosen over one loss run for the whole year, and over "unknown" with a reason: the owner decided on December 27, 2026.) Governs R1 to R6.
- **The claim's own record goes first, then its date.** The policy period a claim names was printed by the carrier; the date only suggests a loss run. Governs R2.
- **A second loss run counts when it covers more than 31 days of the year or holds a claim of the year.** Otherwise the few days that a shifted effective date leaves would show a second date in every year. Governs R3.
- **A shared year shows no figure per unit of exposure.** The exposure on record is for one of the two periods, and the workbench does not prorate. Governs R5.

### Requirements

- R1. In a policy year with more than one loss run, each claim is developed and trended from its own loss run, and the year's figure is their sum. The five-year total follows.
- R2. A claim's loss run is the one whose period starts on the day that the claim's own policy period starts. Where the claim names none of the year's loss runs, it is the one its date of loss falls in; where several cover that date, the one that began last.
- R3. A second loss run counts when it covers more than 31 days of the policy year or holds a claim of that year.
- R4. The page shows every loss evaluation date of the year, newest first, in both views. The hover names each loss run with its own factors.
- R5. A year of several loss runs has no figure per unit of exposure. The exposure itself stays.
- R6. A year with one loss run keeps today's figures, dates and hover, also when the loss run starts some days off the policy year. Only a claim dated in those few days brings in the neighbouring loss run (R3).

### What the page shows in each case of a shared year

| Case | The page shows |
| --- | --- |
| Two loss runs, a claim of $100,000 in each | $593,120 and both dates |
| The claim names neither loss run; one covers its date | That one develops it |
| Two loss runs cover its date and it names neither | The one that began last: $220,570 for a claim of $100,000 |
| The same, and it names the older one, which covers the full year | The older one: $364,392 |
| It names one loss run and is dated in the other | The one it names: $372,551 |
| It names a period outside this policy year | Its date decides. A year with one loss run stays as it is |
| A loss run prints its last day (Mar 31) and not the day after (Apr 1); the claim is dated on that last day | It belongs to that loss run |
| It is dated Apr 1, where one loss run ends and the next begins | The one that begins |
| It has no date of loss | "unknown", with "incurred unknown", as today |
| Days of the year that no loss run covers | "no loss run", as today |
| The same claim number in both loss runs | One claim, as today. The second document's other values stay flagged |
| A loss run over 31 days without claims | Its date, and $0 in the hover; the figure is that of the other |
| A loss run of 31 days or less without claims | Nothing: one date, as today |
| A claim dated in the few days that a shifted effective date leaves | It comes from the neighbouring loss run. That one year shows both dates |
| One loss run has no loss evaluation date | "unknown" with "no valuation date". The date cell shows the known date, then "unknown" |
| Both have the same date | The date once. The hover still names both |
| A claim is left out | It counts nowhere. If it was the only reason for a second date, that date goes |

### Words on screen

- **Date cell:** the dates one under the other, in the same ink and size as every other date. The column keeps its width; only that row grows. A screen reader hears "and" between them.
- **Hover on the figure of a shared year:** the lines below. The factor keeps the four decimals that the page prints today. No line gives its own result: rounded to dollars, the two can add up to $1 more than the figure on the page.

```text
incurred $200,000 as reported, from 2 loss runs
Dec 1, 2026 (covers Apr 1, 2024 to Jan 1, 2025): incurred $100,000 · factor 1.9200 at 24 months (32 months old) · trend ×1.1488 over 2.38 years
Jan 1, 2025 (covers Jan 1, 2024 to Apr 1, 2024): incurred $100,000 · factor 3.1500 at 12 months (12 months old) · trend ×1.1827 over 2.88 years
```

- **Note under the tables,** a line of its own after the paragraph "Developed and trended loss: ...", only when a year on the page is shared: "Where more than one loss run covers a year, each claim is developed and trended from its own loss run, and each loss evaluation date is shown."
- **The same note in the view as reported:** "Where more than one loss run covers a year, each loss evaluation date is shown."
- **Five-year row:** as reported, the dates of the newest year, both when that year is shared. Developed, "-", as today.

### Who else reads these figures

| Reader | Changes? | Wanted? |
| --- | --- | --- |
| Five-year total, developed | Yes, with the year | Yes |
| View "As reported" | Only the dates and the note. The amounts stay | Yes |
| Figure per 1M of sales, per vehicle and so on, in the hover | Gone in a shared year | Yes, a visible change (R5) |
| The underwriter agent's `get_losses` | Yes. It reads the same view, so it gives the page's figure | Yes. No new field and no new instructions version |
| Key figures, the summary's text, the claims export | No. They read losses as reported | - |
| Rules, scores, tiers | No. None reads the developed figure | - |

### Acceptance criteria

New tests carry the names given here.

- AC1. `test_a_shared_year_takes_each_claim_from_its_own_loss_run` (`api/tests/test_developed.py`): the example gives 593120.10 for 2024 and for the five years. On this commit it fails with 441139.20. Covers R1, R4, R5.
- AC2. `test_a_claim_goes_to_the_loss_run_it_names_and_then_to_its_date`, seven cases. Covers R2.
- AC3. `test_when_a_second_loss_run_counts`: 31 days and 32 days without a claim, 31 days with a claim, and that claim left out. Covers R3.
- AC4. `test_a_shared_year_that_cannot_be_worked_out`: a gap, a missing loss evaluation date and an undated claim. Covers R1.
- AC5. `test_a_loss_run_some_days_off_the_policy_year_changes_nothing`: five years, each three days off, with today's figures and one date each. Covers R6.
- AC6. `a year of two loss runs` (`web/src/pages/submission/risk/loss-history.test.tsx`): the date cell, the hover and the note in both views; the same date twice; a missing date; no note without a shared year. Covers R4.
- AC7. The developed view of every submission in the sample book is the same text before and after (see "The whole sample book"). Covers R6.
- AC8. The browser check shows the words above on the example. Covers R1, R4, R5.
- AC9. The whole of `make check` passes, and no existing expectation has changed.

### Scope Boundaries

- No other fault near this one, no redesign, no new dependency, no setting, no permission, no database migration.
- **Considered and not built:** a stored link from a claim to its loss run. R2 decides every case above. Real submissions in which loss runs often overlap would change this.
- **Considered and not built:** factors for a part of a year. The loaded factors are for full years, and the owner knows that a part year uses them.
- Pull request 165 is a reference only. It gives a shared year no figure at all; the owner's decision is newer.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **The calculation for one loss run stays as it is and gets a name.** The middle part of `_cell`, from the age to the developed figure, becomes `_of_run`. It takes the losses as reported and one loss run. `_cell` calls it for the year with the main loss run, as today. Only for a shared year does it call it again for each loss run and add the parts. So a year with one loss run goes through unchanged lines (R6).
- KTD2. **The sum uses what is there.** `cell` in `grid.py` turns a list of claims into losses as reported. `_developed_total` adds up developed figures and gives nothing when one is unknown. When the year as reported is unknown (an undated claim), the year stays unknown, whatever the parts give.
- KTD3. **Only loss runs that hold at least a day of the policy year can be chosen.** A claim that names another policy period therefore cannot pull in a loss run from another year. If no loss run of the year can be found for a claim, the main one takes it, as today.
- KTD4. **By date means the last to begin of those that cover the day.** If none covers it, it is the last that began on or before the day. The grid counts a year as covered when a loss run ends on March 31 and the next starts on April 1; this gives a claim on March 31 to the first.
- KTD5. **Age and trend come from each loss run's own period.** Age runs from its start to its loss evaluation date, the trend from its middle. The loss evaluation date is the loss run's, not the one on the claim's own record. The existing note, which speaks of the middle of the policy year, stays true for a year with one loss run; the added note covers the shared year.
- KTD6. **One new list, of the type that is already there.** `DevelopedCellOut` gains `loss_runs`, a list of `DevelopedCellOut`, empty for a year with one loss run. The existing fields keep the loss run that covers most of the year, and the exposure is matched to that one, as today. The web type gains the same list in the same commit, because `test_web_contract.py` compares the two.
- KTD7. **`loss_grid` hands on the claims it has already placed in each year.** `Grid` gains `claims`, by line and year. The developed view then cannot place a claim in another year than the view as reported, or count one that is left out.

### The slips next to each rule

Each case must fail when its slip is made. All were tried on a draft: 30 in the calculation, 16 on the page. "Case 3" is the third row of AC2's table under U1.

| Rule | The slip | Noticed by |
| --- | --- | --- |
| R1 | The whole year from the main loss run (today's fault) | AC1 |
| R1 | Age from the start of the policy year | AC1, only through the age: 32, not 35 months. The factor is the same |
| R1 | Trend from the middle of the policy year | AC1: 2.38 and 2.88 years, not 2.50 |
| R1 | The date on the claim's record in place of the loss run's | AC1, because its claims carry another date (June 30, 2026) |
| R1 | The five-year total from the old figure | AC1 |
| R1 | A claim of another line counted | AC1, because it holds a commercial auto claim of the same year |
| R1 | A part without a date skipped, and the rest added up | AC4 |
| R1 | An undated claim ignored, and the parts added up | AC4 |
| R2 | The date before the name, or the name ignored | AC2, cases 3 and 4 |
| R2 | The first to begin in place of the last | AC2, case 2 |
| R2 | A loss run of another year taken by name | AC2, case 5 |
| R2 | The day of change given to the older loss run | AC2, case 6 |
| R2 | A claim on the printed last day given to the main loss run | AC2, case 7 |
| R3 | 31 days counts, or 32 does not | AC3 |
| R3 | Only days, or only claims, bring in the second loss run | AC3 |
| R3 | A claim that is left out still holds the second date | AC3 |
| R3 | The main loss run dropped because it holds no claim | AC2, which looks at both loss runs in each case |
| R3 | The whole length of a loss run measured, not its days in the year | AC5 |
| R3 | Every loss run that touches the year counts | AC5 |
| R4 | One date only, in a year or in the five-year row | AC6 |
| R4 | Oldest date first | AC1 |
| R4 | The same date twice, or a missing date dropped | AC6 |
| R4 | Each hover line with the year's amount or the main loss run's factors | AC6 |
| R4 | The note always, never, in one view only, for the first line only, or with the other view's words | AC6 |
| R5 | A figure per unit in a shared year, or the exposure gone | AC1 |
| R6 | A year with one loss run treated as shared | AC5, AC7 and an existing test |

### Size

Expected, added and removed lines together:

| Part | Lines outside the tests |
| --- | --- |
| `developed.py` | 100 |
| `grid.py`, `schemas.py`, `risk.ts` | 17 |
| `loss-history.tsx` | 50 |
| Documents | 6 |
| Together | about 175 |

The limit is 200. If it grows, leave out in this order: the sentence in `docs/exposure-research.md` (the other two documents say it), then comments that repeat a name, then the paragraph at the head of `developed.py`. Do not leave out a rule, a word on screen or a case, and do not write denser code to save lines. If it still reaches 200, stop and report.

---

## Implementation Units

### U1. Each claim from its own loss run

- **Goal:** The developed view works out a shared year from every loss run of that year.
- **Requirements:** R1, R2, R3, R5, R6; AC1 to AC5, AC7.
- **Dependencies:** None.
- **Files:** `api/app/risk/developed.py`, `api/app/risk/grid.py`, `api/app/risk/schemas.py`, `web/src/lib/api/risk.ts`, `api/tests/test_developed.py`, `web/src/pages/submission/risk/loss-history.test.tsx` (its fixture only).
- **Approach:**
  1. Write out the sample book on the unchanged code and keep the text ("The whole sample book", step 1).
  2. Write AC1 to AC5. See AC1 fail with 441139.20. AC5's figures and dates must already hold; only its look at `loss_runs` fails.
  3. Keep the claims of each line and year in `Grid` (KTD7).
  4. Replace `_period_for` with two functions. One gives a claim's loss run (KTD3, KTD4). The other gives the year's loss runs with their claims, the main one first (R3, with `AGREE_DAYS`).
  5. Take `_of_run` out of `_cell`, and let `_cell` add up the parts of a shared year (KTD1, KTD2). Sort them by loss evaluation date, newest first, a missing date last; where dates are equal, the later period first.
  6. In a shared year give no figure per unit, and add nothing to `missing` for that. Add "no valuation date" once when any loss run lacks one.
  7. Add `loss_runs` to the answer and to the web type (KTD6). In `loss-history.test.tsx`, let the fixture `year()` give an empty `loss_runs`; without it ten existing tests there fail once U2 is in.
  8. Update the head of `developed.py`.
- **Execution note:** Tests first.
- **Test scenarios:** The policy starts on January 1, 2027 (`EFFECTIVE`). Factors for general liability: 3.15 at 12 months, 1.92 at 24, loss trend 0.06, exposure trend for sales 0.03. Every claim is $100,000. The years 2022, 2023, 2025 and 2026 each have a full loss run valued on Dec 1, 2026.
  - **AC1:** the example, with claims dated Feb 10 and Aug 20, 2024.
    - Each claim's own record carries June 30, 2026 as its valuation date. The submission also holds a commercial auto claim of August 2024.
    - The sales exposure covers Apr 1, 2024 to Jan 1, 2025. With a full year the page says "periods differ", and the case could not notice a figure per unit.
    - Look at the year, the five-year total, and for both loss runs in order the date, incurred, age, trend years and figure. Then look at the exposure (there), the figure per unit (none) and `missing` (empty).
  - **AC2:** one claim in each case. Look at the figure and at both loss runs: the one that holds the claim, and the other with 0. "Winter" is Jan 1 to Apr 1, 2024 and "full" is Jan 1, 2024 to Jan 1, 2025, both valued on Jan 1, 2025. "Autumn" is Apr 1, 2024 to Jan 1, 2025, valued on Dec 1, 2026.

| Case | Loss runs | Dated | Names the period from | Figure |
| --- | --- | --- | --- | --- |
| 1 | winter, autumn | Feb 10, 2024 | none | 372550.50 |
| 2 | full, autumn | Aug 20, 2024 | none | 220569.60 |
| 3 | full, autumn | Aug 20, 2024 | Jan 1, 2024 | 364392.00 |
| 4 | winter, autumn | Aug 20, 2024 | Jan 1, 2024 | 372550.50 |
| 5 | winter, autumn | Feb 10, 2024 | Jan 1, 2023 | 372550.50 |
| 6 | winter, autumn | Apr 1, 2024 | none | 220569.60 |
| 7 | winter ending Mar 31, autumn | Mar 31, 2024 | none | 372550.50 |

  - **AC3:** the main loss run covers Feb 1, 2024 to Jan 1, 2025, valued on Dec 1, 2026, with a claim dated Aug 20. The first covers Jan 1 to Feb 1 (31 days), valued on Jan 1, 2025.
    - 31 days: no list, one date, 221587.20.
    - First loss run to Feb 2 (32 days): both dates, 0 for the first, the same figure.
    - Back to Feb 1 with a claim dated Jan 20: both dates, 595870.20.
    - That claim left out: the answer is equal to the first one.
  - **AC4:** Jan 1 to Apr 1 without a loss evaluation date, and Apr 10 to Jan 1 valued on Dec 1, 2026, with a claim dated Aug 20.
    - `missing` is only "no loss run".
    - Move the second start to Apr 1: dates Dec 1, 2026, then none; "no valuation date" once; no figure for the year or the five years.
    - Give the first its date and add a claim without a date of loss: both dates, no figure, "incurred unknown".
  - **AC5:** six loss runs from Jan 4 to Jan 4, starting in 2021 to 2026 and valued on Dec 1 to Dec 6, 2026, each with a claim dated June 1 that names its period.
    - The figures for 2022 to 2026 are 249408.00, 235296.00, 221971.20, 343570.50 and 324135.00. The dates are Dec 2 to Dec 6. No year has a list.
- **Days and order:** The view reads no clock. Every day above is written out, and every loss evaluation date lies before the test week of December 14 to 20, 2026. So the cases hold on each weekday and need neither `WEEK` nor `clock`. Keep the loss run or claim that a case changes in a variable; do not pick it from a list by its place. The order of `loss_runs` is part of the requirement, so compare it as given.
- **Verification:** AC1 to AC5 and AC7 pass, and every existing test in `test_developed.py` passes unchanged.

### U2. Both dates, the hover and the note

- **Goal:** The page says which loss runs a shared year comes from.
- **Requirements:** R4; AC6, AC8.
- **Dependencies:** U1. Its own commit.
- **Files:** `web/src/pages/submission/risk/loss-history.tsx`, `web/src/pages/submission/risk/loss-history.test.tsx`, `docs/screens.md`, `docs/exposure-research.md`, `docs/plan.md`.
- **Approach:**
  1. Write AC6 and see it fail.
  2. Draw the date cell in one component, used by the year row in both views and by the five-year row as reported. It shows each different date once.
  3. Build the factor and trend words in one place, for today's hover and for each line of the new one. Join the lines with a line break.
  4. Add the note, with its shorter words in the view as reported.
  5. Change the documents:
     - `docs/screens.md`, section 12, "Loss runs: developed and trended", after the sentence that ends "the losses per unit of the line's exposure": "In a year that several loss runs share (the owner, 27 December 2026; point 78), each claim is developed and trended from its own loss run. The cell shows each loss evaluation date, newest first, the hover names each loss run with its own factors, and no figure per unit is given."
     - `docs/exposure-research.md`, 6.7, at the end of the first point: "A year that several loss runs share has no rate."
     - `docs/plan.md`, section 14, new point 78: the owner's decision of 27 December 2026, R2, R3, R5, that a part of a year uses the yearly factors, and the two things considered and not built. No record, permission, route or migration.
- **Test scenarios:** The shared year is the newest one, 2026, in the second line's table, so that the five-year row has two dates and a note that reads only the first line is noticed. Its loss runs are valued on Dec 1 and Nov 1, 2026. Each case looks at what a person sees:
  - **Developed:** the cell reads "Dec 1, 2026", then "and Nov 1, 2026", the "and" for a screen reader only. The hover's three lines are compared whole. The note is compared whole. The five-year row says "-". The year above keeps one date.
  - **As reported:** the same two dates in the year and in the five-year row, and the shorter note, compared whole.
  - **The same date twice:** the date once, and three lines in the hover.
  - **A missing date:** the known date, then "and unknown". The figure's cell says "unknown" and "no valuation date".
  - **No shared year:** no note, and one date in each row.
- **Verification:** AC6 passes, and every existing expectation in `loss-history.test.tsx` holds.

---

## Verification Contract

| When | Command or action | Passes when |
| --- | --- | --- |
| While building U1 | `uv run pytest api/tests/test_developed.py api/tests/test_web_contract.py api/tests/test_module_boundaries.py` | The new tests fail before, all pass after |
| While building U2 | `cd web && pnpm vitest run src/pages/submission/risk src/design-rules.test.ts` | AC6 fails before, all pass after |
| After U1, once | The whole sample book, below | No difference; with the slip, many |
| After U2, once | The slips of the table above, one broken copy each, outside the checkout | Each is noticed by the case named |
| Before the pull request | `make check` | Passes |
| Before the pull request | `cd web && E2E_BASE_URL=http://localhost:<web port> pnpm test:e2e` against the workspace's own stack | Passes. `risk` and `risk-depth` open this page |
| Before the pull request | The browser check, below | The page shows the words above |

### The whole sample book

1. **Before.** Use the test database as a run of `pytest` leaves it: its book is made as of November 16, 2026 and is the same each time. Do not run tests while you read it.
2. **The script,** kept outside the checkout. It goes through every submission in the order of its reference and calls `developed.view`. It writes one line of sorted JSON for each line's totals and one for each year. It leaves `loss_runs` out of the text and counts the years that have it. It prints the number of text lines, years, years with a figure and shared years.
3. **After.** Run it again on the finished code and compare the two files. Expected: no difference, 7,398 lines, 6,165 years, 556 with a figure, 0 shared.
4. **Proof that it can fail.** In a copy, treat a year with one loss run as shared ("more than one" becomes "at least one"). Expected: 328 lines differ, because the figures per unit go, and 556 years count as shared. Delete the copy.

**What this notices, and what only a test notices.** Of the slips in the table, the comparison notices one: a year with one loss run treated as shared. Every loss run in the book is exactly one policy year. All the others are left to the tests. These three were tried on the whole book and left its text unchanged:

| Slip | The whole book | Noticed only by |
| --- | --- | --- |
| Trend from the middle of the policy year | No difference | AC1, AC2, AC3, AC5 |
| Every loss run that touches the year counted | No difference | AC3, AC5 |
| The second loss run left out in spite of its claim | No difference | AC3 |

An equal text is therefore no proof for shifted or shared years.

### Browser check

In the workspace's own database, on the example the owner knows. Take the pictures of the old page before the change, or from a copy of the old commit on the same data.

1. Give one general liability submission, effective January 1, 2027, these records. The delivery route (`docs/contracts/delivery.md`) can make it. The invented insured was Quarrystone Millwork LLC.
   - Loss runs for 2022 and 2023, a full year each, valued on Jan 1, 2025.
   - For 2024, the two loss runs of the example.
   - Loss runs for 2025 and 2026, a full year each, valued on Dec 1, 2026.
   - Two claims in 2024, one in each loss run, each $100,000 incurred; together $140,000 paid and $60,000 reserved, one open.
   - Sales for each full year, 2022 to 2026.
2. Before: 2024 and the five years show $441,139, and 2024 shows Dec 1, 2026.
3. After: both show $593,120. 2024 shows Dec 1, 2026 with Jan 1, 2025 under it. The hover has the three lines above. The note is there. The exposure still says "periods differ".
4. As reported: $200,000 as before, both dates in 2024, the shorter note, and Dec 1, 2026 in the five-year row.
5. Take each view before and after in the light and the dark theme, at 1440 and at 390 pixels wide. When narrow, scroll the table inside its card to the dates; the page itself does not scroll sideways.
6. Leave out the claim of the old carrier: both dates stay, because its loss run covers 91 days, and the figure is $220,570. Put it back.
7. Open a submission with one loss run for each year: it looks as before.

Run `make reseed` afterwards, unless the example is wanted for the owner's review.

### How to undo it

Revert the two commits, U2 first. Nothing is stored, so no data needs repair. The revert also takes out point 78 of `docs/plan.md`; the owner's decision then has to be recorded again.

---

## Definition of Done

- AC1 to AC9 hold, and AC1 and AC6 were seen to fail on the old code for the reason given.
- The change has fewer than 200 lines outside the tests.
- The text of the pull request names the rule of R2, the missing figure per unit in a shared year, and that a claim dated in a shifted year's few days shows both dates.
- The three documents say what the page does.
- No trial code, broken copy or comparison script is left in the change.
- The report names the address, what to click, the screenshots, the test results and what was not done.

---

## Sources

- **The draft.** The calculation, the page and AC1 to AC6 were built on a scratch copy of the commit and pass there. The change came to 159 lines of code, 120 added and 39 removed, before the documents. The linters, the type checks and the design rules pass. `make check`, the browser tests and the browser check were not run.
- **Unchanged since the earlier plan.** None of the code files named in U1 and U2 has changed since that plan was written, and every function and test it names is there. `docs/screens.md` changed only in its section "Portfolio".
- **Code to follow.** `_developed_total` in `developed.py` for a sum that is unknown when a part is; `cell` and `periods_cover` in `grid.py` for losses as reported and for "no loss run".
- **Not reviewed by a second reader.** The document review that normally follows a plan was not started, because this planning task allowed one session only.
