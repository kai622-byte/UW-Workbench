---
title: The score counts the whole office - Plan
type: fix
date: 2027-01-01
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The score counts the whole office - Plan

**Base:** `main` at `ce78a43e65ec20529bd294672bbfd50ee1903192`, which has "Clearance looks at the whole office" (`docs/plans/2027-01-01-0900-fix-clearance-looks-at-the-whole-office-plan.md`). It brings `cases.whole_office`, which this change uses. What is called "tried" below was run on `efaafc3063df331c9a4d14238dd7dd2a746e8fa7` with that change on top.

## Goal Capsule

- **Objective:** After any click that works a score out again, the broker's record, the likelihood to bind and the score are the same whoever clicked, also in an office where people see only their own files.
- **Means:** Scoring asks for its counts in the whole office's session and for everything else in the person's own (KTD1).
- **Authority:** `AGENTS.md`, then this plan. The owner has decided that the likelihood to bind and the broker's record beside it are repaired.
- **Stop and ask** if it needs a migration, a permission, a route, a new word on a screen or more than 40 added lines of app code, or if a page outside the submission file would show other figures.
- **Profile:** one pull request, API only, 19 added and 13 removed lines of app code in two files, and the docstring paragraph of U1.

---

## Product Contract

### Problem Frame

Beside the score stands how often the broker had a quote bound, the same for its office and for the industry type, and the average of the book. These figures are meant for the whole office. The first scoring runs in the background and counts every file.

In an installation people may see only their own files. Ten kinds of click work the score out again at once, in the session of the person who clicks, and that session finds only their files. The counts are then those of a few files, and they are stored that way. On one file of the sample book the record went from 6 of 16 to 3 of 5 after an underwriter corrected one value, and the likelihood to bind went from "Below average" to "Not enough history". If the CUO has ticked the hit ratio as a part of the score (weights 60 and 40), the score went from 47.70 to 50.00.

### Requirements

**What a score counts**

- R1. Every hit ratio behind a score counts every file of the office, whoever's click began the scoring: the broker's, its office's, the industry type's, the average of the book, and those a likelihood model reads.
- R2. After a person's own click the stored score is the one the background would have stored, in every figure, reason and word.

**What the person learns**

- R3. They learn the totals that the background scoring already shows them on the same file. Nothing else of a file they may not open is read for their click.

**What stays**

- R4. Everything else a scoring reads is read as the person: the values, the flags, the rules' results, the premiums.
- R5. One scoring asks the database as many questions as before, in both kinds of office. Where everybody sees every file, the figures stay the same too.
- R6. A page that counts for the person who opens it stays as it is.
- R7. Scores already stored are not rewritten by this change.

### Every place that counts over the office

**Behind a score**

| What is counted | Read for | Changes |
|---|---|---|
| The broker's quotes and binds, and the book's average | The record, the level, and the hit ratio as a part of the score when ticked | Yes, U1 |
| The same for the broker's office and for the industry type | The two records shown below it | Yes, U1 |
| The same for the broker and for the office, over the window of an approved likelihood model | The model's inputs, and with them its level | Yes, U1 |
| The appetite tier, the playbook's flags, the rules' results | Only this file | No |

**What begins a scoring**

| What happens | Session | Changes |
|---|---|---|
| A value is confirmed, corrected or entered; a line is dropped or put back; a claim is left out or added; hazard grades are fetched from the built-in source; a playbook flag is confirmed or dismissed; an email is deleted | The person's | Yes, U1 |
| A re-score of one file or of all open files | That of an underwriting manager or the CUO, who see every file | No |
| A file is cleared, a document is read, an AI check reads the documents against the playbook, public hazard sources answer, the nightly run | The background's, every file | No |
| A replay of other versions, the weekly calibration memo | The background's. They store no score | No |

**Who reads the stored score**

The Overview, the Triage topic, the work queue, the hand-off's record, the summary and the underwriter agents read what was stored and count nothing. They become right with it.

**For the person who opens the page**

The CUO view's page of hit ratios, the portfolio, the API's record of one broker (`GET /brokers/{id}/hit-ratio`, which no page asks for) and the counts beside the assignment rules are worked out for the reader and stay as they are.

### Scope Boundaries

- Who may see or do what stays as it is, and so do the formula, the window, the minimum number of quotes and the cap.
- No screen changes.
- Stored scores are put right by their next scoring: a value, line, claim or flag changed by anybody, a document read in the background that changes a value, or "Re-score" on the file by an underwriting manager or the CUO. "Re-score all open submissions" in the CUO view puts all of them right at once. Both buttons score against the current versions, so a file triaged under an earlier appetite guide then gets the newer one. The nightly run does not do it, because it looks only for values that changed after the score.
- A file handed off keeps the score it was handed off with.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **The counts get the whole office's session; nothing else does.** `work_out_from` in `api/app/triage/score.py` is the one place every scoring passes, so one change there serves all ten kinds of click. It opens `cases.whole_office(db)` around `_read_inputs`, which hands it to the three readers that count.
- KTD2. **Not inside `hit_ratio.py`.** There the next caller could not forget it, but the pages that count for their reader use the same functions and would show other figures (R6).
- KTD3. **Not the whole scoring in the other session.** It would read values, documents and flags without the person's limits, and then R3 would rest on every later line of the scoring.
- KTD4. **No scoring in the background after the click.** The answer shows the new score today, and people act on it. A second scoring would change it a moment later.
- KTD5. **The helper learns `writes=False`.** After work that writes, the person's session reads everything again. A scoring only asks for totals, in the middle of work whose records are loaded. Reading them again would cost questions, and the calculation is meant to ask nothing (R5).
- KTD6. **The rule stands where the score is described,** in `docs/contracts/depth.md`, section 20.3. Section 15 of the same document has the general rule already.

### Assumptions

- The totals tell the person no more than today: the first scoring of the same file, in the background, has shown them the same four records.

---

## Implementation Units

### U1. The counts see every file

**Goal:** A scoring begun by anybody gives the same figures.
**Requirements:** R1, R2, R3, R4, R5, R6, R7; KTD1, KTD2, KTD3, KTD5
**Dependencies:** the merged change named under Base
**Files:** `api/app/auth/cases.py`, `api/app/triage/score.py`, `api/tests/test_score_counts_the_whole_office.py` (new)
**Approach:**
- `whole_office(db, *, writes=True)` lets the person's session read again only after work that writes. Clearance calls it as before.
- `work_out_from` opens it with `writes=False` and passes it to `_read_inputs` as `book`, beside `db`. `hr.hit_ratio` and `_read_model` take `book` in place of `db`. `_read_groups` takes both: `db` for the office's name, `book` for the counts.
- The calculation starts after the other session is closed.
- The docstring of `whole_office` gets a last paragraph for its next caller: load in this session whatever the work changes, because a change made to an object of `db` is not saved here and is dropped when `db` reads again; and let an error reach the request, or roll `db` back, because what was saved here is otherwise committed with the rest.

**Execution note:** write the tests first and see them fail for the reason named below.
**Patterns to follow:** `engine.run` in `api/app/clearance/engine.py`
**Test scenarios:**
- A file whose broker has more quotes than the underwriter's own files show, with the hit ratio ticked and a likelihood model approved, so that every count is at work. For each of the ten kinds of click: the underwriter clicks, signed in as an installation does; the score is a new one; then the background scores the file again. Value and factors are equal in full, and so is what the page shows. The record has more quotes than the underwriter's own files would give.
- During such a click, everything asked in the whole office's session is noted. Each question returns only a broker, an office or an industry type with its quotes, its binds and how many of them are synthetic.
- The same scoring in a limited session and in one that sees everything asks the database equally often.

**Verification:** all 12 cases pass, the tests of clearance and of scoring pass unchanged, and a page for its reader shows the same as before.

### U2. The contract

**Goal:** The next writer of a count finds the rule where the score is described.
**Requirements:** R1, R3, R6; KTD6
**Dependencies:** U1
**Files:** `docs/contracts/depth.md`
**Approach:** Section 20.3, at the end of the item `likelihood_to_bind`: "Every hit ratio behind a score (the broker's, its office's, the industry type's, the book's average and those a likelihood model reads) counts every file of the office, whoever's click began the scoring. Where people see only their own files, the scoring asks for these totals through `cases.whole_office` (`app/auth/cases.py`) and reads nothing else there; a count added to a score is asked there too. A page that counts for the person who opens it, such as the hit ratios in the CUO's view and the portfolio, stays with the files that person sees."
**Test expectation:** none, only text.
**Verification:** the comment in `score.py` names the section, and the section names the helper.

---

## Verification Contract

```sh
uv run pytest -n 3 api/tests/test_score_counts_the_whole_office.py   # while working
uv run pytest -n 3 --dist loadfile api/tests/test_clearance_sees_every_file.py api/tests/test_score.py api/tests/test_triage_scoring_depth.py
TESTS_STAND_ON=2026-12-19T12:00 uv run pytest -n 3 api/tests/test_score_counts_the_whole_office.py   # a Saturday
TESTS_STAND_ON=2026-12-31T20:30 uv run pytest -n 3 api/tests/test_score_counts_the_whole_office.py   # the last evening
SEND_AGAIN=1 uv run pytest -n 2 --dist loadfile api/tests/test_score_counts_the_whole_office.py
make check
```

### Tests that fail today

Of the 12 cases 11 fail on the base, and with the draft all pass:

- ten, one for each kind of click, because the record is that of the person's own files. With both lines scored, the value reads 50.00 in place of 47.70;
- one because the scoring asks nothing in the whole office's session.

The twelfth holds the number of questions.

### What one scoring costs

Tried with the same file, in questions to the database:

| | Before | After |
|---|---|---|
| One scoring, everybody sees every file | 64 | 64 |
| One scoring, a person who sees only their own files | 64 | 64 |
| The same two with an approved likelihood model | 68 and 68 | 68 and 68 |
| A corrected value from click to answer, everybody sees every file | 98 | 98 |
| The same in an installation, an underwriting manager | 116 | 116 |
| The same in an installation, a person who sees only their own files | 114 | 114 |

The time for one scoring stayed the same within a millisecond or two (about 30 ms).

### Browser tests

No new one. The page draws what the API has stored, and the browser tests run where everybody sees every file. There nothing changes.

### Slips to try

Each was put in alone, and the named test failed.

| Slip | Caught by |
|---|---|
| The broker's record is counted in the person's session | 10 of the 10 clicks |
| The likelihood model's counts are | 10 of the 10 clicks |
| The office's and the industry type's are | 10 of the 10 clicks |
| The whole scoring reads in the whole office's session | "only totals are asked of the whole office" |
| What is loaded is read again after counting | "counting the whole office asks no more of the database" |
| `writes` does nothing and nothing is ever read again | "the whole office is seen in the person's own transaction" (clearance) |
| `writes` is off unless asked for | the same |
| Who sees everything gets a second session too | "who sees everything works in their own session" (clearance) |

### What was run on the draft

The whole server suite once: 6,359 tests passed. Afterwards one check in the new test file was changed so that it also holds when every request is sent again, and the file was run again on an ordinary day, on a Saturday, on the last evening and with every request sent again. The pages for their reader were compared between base and draft for five roles in both kinds of office: no figure differs.

---

## Definition of Done

- R1 to R7 hold; R1 to R5 each by a test.
- The app code stays within the limit in the Goal Capsule.
- `make check` is green, and so are the new tests on a Saturday, on the last evening of the year and with every request sent again.
- Section 20.3 of the contract says what the program does.
- The pull request says that scores stored before are put right by their next scoring, and by which button for all at once.

**To undo:** revert the pull request. Nothing stored has another form. Scores stored meanwhile keep the right figures until a limited person's next click.
