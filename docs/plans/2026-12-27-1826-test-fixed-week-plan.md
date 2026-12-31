---
title: The tests stand in one fixed week - Plan
type: test
date: 2026-12-27
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The tests stand in one fixed week - Plan

## Goal Capsule

- **Objective:** The checks on GitHub do not begin to fail on New Year's Eve, or on any later day, while nobody changes anything. A pull request can be merged on any weekday.
- **Means:** The seed and all tests run as if in the week of December 14 to 20, 2026, on the real weekday and at the real time of day (KTD1, KTD2).
- **Authority:** `AGENTS.md`, then this plan. Facts were read from commit `ae52fa81ed6be39ad283af174ae1e569722ae927`. The whole change was drafted and run outside the checkout.
- **Stop conditions:** Stop and report when a file outside the list in KTD8 needs a change, when `uv lock` moves any other package, when a test other than the two of R3 fails on any date below, when one of those two passes on a Saturday or Sunday although nobody has repaired it, or when `origin/main` has changed `api/tests/conftest.py`, `api/tests/test_clearance.py`, `api/tests/test_clearance_refusals.py`, `pyproject.toml` or `uv.lock`.
- **Execution profile:** One pull request, two commits, one coding session. **It has to be merged before December 31, 19:00 New York, and on a weekday:** on a Saturday or Sunday the two cases of R3 fail the check on GitHub. The coordinator decides on review and merge.

---

## Product Contract

### Summary

The tests get one clock that always stands in the same week. The program is not touched. A second commit adds ten test cases for clearance that were agreed earlier.

### Problem Frame

The sample book is dated November 16, 2026, and the tests ask the real date. A clearance that nobody touches lapses after 60 days, as the contract says, and submission numbers start again each year. Both are right in the program. In the tests they mean:

| Real moment | What fails on this commit |
| --- | --- |
| December 31, 20:00 New York (already January 1 in UTC) | 2 tests |
| January 14, 12:00 | 60 tests, 11 of them because the seed can hand nothing off any more |

### Requirements

**The week**

- R1. The seed and every test in `api/tests` run in the week of December 14 to 20, 2026. A run of the whole set takes `synth/tests` and `evals/tests` with it.
- R2. The weekday and the time of day in New York are those of the real start, and the clock moves on.
- R3. What goes wrong only on a weekend still fails on a weekend. Today that is both cases of `test_reassignment_withholds_entire_follow_up` in `api/tests/test_followups.py`. They have a known cause, and a separate change deals with it. They stay as they are.
- R4. The main process, which seeds the book, and the workers count from one start.
- R5. `TESTS_STAND_ON=2027-03-14T20:30` (New York time) stands a run on another moment.

**The tool**

- R6. `time-machine` 3.6.0 (MIT) is a development tool only. No other package moves.

**Whoever comes later**

- R7. A failed run says which day it stood on. `AGENTS.md` says how to write a test's days.

**The ten cases**

- R8. In ten more situations, `api/tests/test_clearance_refusals.py` checks that nobody takes an account over without a letter: the answer is 422 with its reason, and nothing is stored.

### Acceptance criteria

"The whole set" is `uv run pytest -n 4 --dist loadfile`: 5,164 tests with both commits. How the clocks are moved is under Verification Contract.

- AC1. **Today:** the whole set passes on a weekday. On a Saturday or Sunday exactly the two cases of R3 fail. Covers R1, R3.
- AC2. **Later dates, new version:** nothing fails on December 31, 20:00, January 1, 12:00 and January 14, 12:00. On January 10, 12:00, a Sunday, exactly the two cases of R3 fail. Covers R1, R3.
- AC3. **Later dates, old version:** 2 tests fail on December 31, 20:00: `test_paging` and `test_the_recorded_example_says_less`. 60 fail on January 14, 12:00. Without this, AC2 proves nothing.
- AC4. `test_the_weekday_and_the_time_of_day_stay_the_real_ones` (new file `api/tests/test_fixed_week.py`), four moments: a Thursday, a Saturday, a Sunday at 23:30 when UTC is already on Monday, and a named moment. Covers R2, R3, R5.
- AC5. `test_this_run_counts_from_one_start_and_its_clock_moves` (same file): the run's start lies before the last entry the seed logged (`ActivityEvent.occurred_at`), that entry before now, and now moves on. Covers R1, R2, R4.
- AC6. Each slip in the table below makes the named test fail.
- AC7. The three exports under Verification Contract name `time-machine` once, never and never. `git diff uv.lock` has no removed line. Covers R6.
- AC8. All 37 cases of `api/tests/test_clearance_refusals.py` pass today and on the four later dates. With `letters.waits_for` answered by `None` in `api/app/workflow/clearance.py`, the ten new cases fail with 200, and six older ones with them. Covers R8.

### Scope Boundaries

- No change to Workbench itself, to a browser test, to the sample book's date or to a workflow on GitHub. No test is deleted, skipped, retried or loosened.
- **Later, built on this:** a job that runs the tests on other days.
- **No longer seen by the ordinary run, as the owner knows:** a fault that shows only at a change of year or of the clocks, or only when data grows old.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **One fixed week for the seed and all tests.** (session-settled: user-directed — chosen over repairing the 60 tests one by one or dating the sample book anew: the owner decided on December 27, 2026.) In `api/tests/conftest.py`, `WEEK = AS_OF + timedelta(weeks=4)`, which is Monday, December 14, 2026. `AS_OF` is a Monday too. The week lies inside the 60 days, and it moves with the book if somebody dates the book anew.
- KTD2. **The clock moves by whole weeks from the real start.** `_stands_on(started)` takes the real start in seconds, reads it in New York time and puts it into `WEEK` with weekday and time of day unchanged. The conversion to New York time belongs inside this function, so that the test of AC4 covers it.
- KTD3. **The clock starts in `pytest_configure`,** before the seed and before any test file is read, because some files read the date while they load. The main process leaves its start in the environment variable `TESTS_STARTED`, and the workers take it from there. A worker that starts after midnight on Sunday then stays in the same week as the seed.
- KTD4. **The tool gets the moment in UTC.** Given a moment with another time zone, `time-machine` moves the whole process to that zone. On GitHub, which stands on UTC, this would hide mistakes between the office's day and the UTC day.
- KTD5. **The database keeps the real date.** Its times lie after the program's, further every week. Two tests in `api/tests/test_limited_reader.py` compare the two. They make their submissions with `Book.submission` in `api/tests/test_clearance.py`, so one line there sets `created_at` from the program's clock. A program that a test starts keeps the real date too, for example the mailbox check in `test_follow_on.py`.
- KTD6. **A test guards the week.** Once the two cases of R3 are repaired, nothing else would notice a clock that always stands on a Wednesday.
- KTD7. **A failed run names its day** in one line above the list of failures, through `pytest_terminal_summary`: "These tests ran as if today were Sunday, December 20, 2026 (WEEK in …/conftest.py)." The usual header does not show, because the project runs pytest with `-q`.
- KTD8. **Files.** First commit: `pyproject.toml`, `uv.lock`, `api/tests/conftest.py`, `api/tests/test_clearance.py`, `api/tests/test_fixed_week.py` (new), `AGENTS.md` and this plan. Second commit: `api/tests/test_clearance_refusals.py`.

### Who else runs these tests or this set-up

| Who | In the fixed week? | Right? |
| --- | --- | --- |
| GitHub, job "API and generator", step "Test" | Yes, all three test folders | Yes |
| GitHub, "Application security review"; `make security-tests`; `make cso` | Yes | Yes |
| `make check`, `make test`, `scripts/gstack/run-tests.sh`, `scripts/gstack/health.sh test`, one file run alone | Yes, with anything from `api/tests` | Yes |
| `synth/tests` or `evals/tests` run alone | No, the real date | Yes. They name their own days: all 259 pass as of December 31, 2026 and July 14, 2029 |
| Recording the two summaries again (`infra/azure/record-accuracy.sh`) | Yes, it runs `test_summary.py` | Yes. It then records the book that the test replays. The paid call itself was not tried |
| Extraction accuracy (`make eval`, also on GitHub) | No | Yes. The set of documents has a fixed day of its own |
| The recorded summary in the browser (GitHub: `app.seed --as-of 2026-11-16`) | No, the real date | Yes. With the clock on January 15 its seed still wrote its summary. The browser test itself was not run on a later day |
| Browser tests, `make seed`, review links, Docker, Bombadil | No, a new book as of the real day | Yes. They show what a person sees that day |
| `scripts/test-databricks.py`, `test-install.py`, `test-gateway.py` and the build scripts | No, they never load `conftest.py` | Yes |

### What a later person sees

- **A test that names a day near today** no longer runs out. In March 2027, a test that takes March 20, 2027 for "in two weeks" fails at once at its author's desk, and the line of KTD7 says why.
- **A test that compares a time written by the database with the program's clock** finds the database ahead. The line in `Book.submission` (KTD5) shows the way out.
- **A named moment later than the real day** puts the program ahead of the database. Two tests in `test_agent_run.py` then fail for that reason alone: `test_a_second_run_of_a_working_agent_is_refused` and `test_where_one_agent_works_the_other_starts_and_the_answer_says_why`.
- **A branch from before the merge** needs nothing: `uv run` installs the tool. Only `uv run --no-sync` stops with "No module named 'time_machine'".

### Does the week itself run out?

No. With the computer and the database both on December 29, 2027, the whole set passed. Two things can end it, and both say so:

- **Somebody dates the sample book anew.** `WEEK` moves along. The test of AC4 fails, because its days are written out, and is updated with the book. It also fails if the new day is not a Monday.
- **A Python newer than 3.15.** `time-machine` 3.6.0 has ready builds for 3.13 to 3.15. For a newer one, `uv sync` builds it from its source or stops and names it. Then the tool is updated.

---

## Implementation Units

### U1. The tool

- **Goal:** `time-machine` is installed for development and nowhere else. First commit.
- **Requirements:** R6.
- **Files:** `pyproject.toml`, `uv.lock`.
- **Approach:** Add `"time-machine==3.6.0"` at the end of the `dev` group, pinned like `vulture`. Run `uv lock` once. It reads the package index or the local cache, keeps every locked version and prints only "Added time-machine v3.6.0". The lockfile grows by 50 lines, from 83 to 84 packages. The tool needs no other package.
- **Test expectation:** none, configuration only. AC7 checks it.

### U2. The week

- **Goal:** The seed and all tests stand in the fixed week. First commit.
- **Requirements:** R1 to R5, R7; KTD1 to KTD7.
- **Dependencies:** U1.
- **Files:** `api/tests/conftest.py`, `api/tests/test_clearance.py`, `api/tests/test_fixed_week.py` (new).
- **Approach:** About 37 lines in `conftest.py`: `OFFICE`, `WEEK`, `_stands_on`, `pytest_configure`, a fixture `stands_on` that hands the function to the test, and `pytest_terminal_summary`. A test must not import `conftest`: loading it a second time names the worker's database wrongly. The comment at `WEEK` says three things: the week lies inside the 60 days, weekday and time stay real so that a weekend fault still shows, and the database keeps the real date.
- **Test scenarios:** AC4 and AC5. The moments of AC4, in New York time:

| Real moment | `TESTS_STAND_ON` | Stands on |
| --- | --- | --- |
| Thursday, 2026-12-31 20:00 | empty | 2026-12-17 20:00 |
| Saturday, 2027-01-02 12:00 | empty | 2026-12-19 12:00 |
| Sunday, 2027-01-03 23:30 | empty | 2026-12-20 23:30 |
| Sunday, 2027-01-03 23:30 | 2027-03-14T20:30 | 2027-03-14 20:30 |

- **Also in the test of AC5:** the environment variable `TZ` is not `America/New_York` (KTD4). Read it into a name of its own first: a failed comparison on `os.environ` prints the whole environment, secrets included, into the log.
- **Verification:** AC1 to AC6.

### U3. The words for later

- **Goal:** Whoever writes the next test knows about the week. First commit.
- **Requirements:** R7.
- **Dependencies:** U2.
- **Files:** `AGENTS.md`, at the end of the paragraph under "Commands" that begins "Python tests need PostgreSQL with PostGIS".
- **Approach:** Add this text:

```text
Every run stands in the week of December 14 to 20, 2026, on the real weekday and at the real time of day (`WEEK` in `api/tests/conftest.py`); the database, and a program a test starts, keep the real date. Take a test's days from the sample book or from the program's own today, never from the day you write it. `TESTS_STAND_ON=2027-03-14T20:30` (New York time) stands a run on another moment.
```

- **Test expectation:** none, words only. `api/tests/test_review_pack.py` reads `AGENTS.md` and must pass.

### U4. The ten cases

- **Goal:** Ten more situations are covered. Second commit, only this file.
- **Requirements:** R8.
- **Dependencies:** none in code. It comes second so that each commit can be undone alone.
- **Files:** `api/tests/test_clearance_refusals.py`.
- **Approach:** Apply the patch that the coordinator supplies, unchanged: 177 lines added, 2 replaced. It fits this commit, and the program code it checks has not changed since it was written.
- **Test scenarios:** `test_two_retailers_of_one_wholesaler_are_two_brokers`, and `test_nobody_takes_the_account_over_without_a_letter` with nine situations.
- **Verification:** AC8.

---

## Verification Contract

### The commands

| When | Command | Expected |
| --- | --- | --- |
| After U1 | `git diff uv.lock` | Only added lines, one new package |
| After U1 | `uv export --frozen --all-packages --no-hashes` | Names `time-machine` |
| After U1 | The same with `--no-dev` (what `api/Dockerfile` installs) | Does not name it. 62 packages |
| After U1 | `uv export --frozen --package uw-api --no-dev --no-emit-workspace` (what `scripts/build-install.py` writes) | Does not name it. 62 packages |
| After U2 | `uv run pytest api/tests/test_fixed_week.py api/tests/test_limited_reader.py` | All pass, 5 of them in the new file |
| After U4 | `uv run pytest api/tests/test_clearance_refusals.py` | 37 pass |
| Before the pull request | `make check` | AC1 |
| Before the merge | The whole set on the later dates, below | AC2, AC3 |

The package for Databricks has a lockfile of its own, `infra/databricks/uv.lock`, which does not change.

**On GitHub:** the step "Bill of materials" fails if a development tool gets into the API image. The job "Dependency audit" (`make audit`) checks `uv.lock` with the development tools, so it looks at `time-machine` too. If it reports something there, stop.

### The later dates

> **Since item 104:** do not follow the recipe below; its `public.now()` leaves the times the database fills in by itself on the real date. Use `bash scripts/ci/another-day.sh <moment>`. For a moment that is not in `DAYS` (`api/tests/another_day.py`) the tests run on both clocks, and the run ends red with "no day is known for".

Nobody changes the computer's own clock. Two clocks are moved for one run only, and both stand on UTC, as on GitHub:

- **The computer:** every Python process of the run, also one that a test starts, loads a `sitecustomize.py` from `PYTHONPATH`. It calls `time_machine.travel(<moment in UTC>, tick=True).start()`, and all processes count from the same start.
- **The database:** each run has its own scratch databases. Before the seed, each gets a function `public.now()`, which gives PostgreSQL's own `now()` plus the distance to the moment. `PGOPTIONS='-c search_path=public,pg_catalog'` makes the database find it first.

The coordinator supplies both as a script (`run.sh` and `sitecustomize.py`). One run takes about a minute and a half and drops its databases. Run one date at a time.

| Moment, New York time | Old version | New version |
| --- | --- | --- |
| Thursday, December 31, 2026, 20:00 | 2 fail | None fails |
| Friday, January 1, 2027, 12:00 | not needed | None fails |
| Sunday, January 10, 2027, 12:00 | not needed | The two cases of R3 fail |
| Thursday, January 14, 2027, 12:00 | 60 fail | None fails |

### Slips to make on purpose

Make each in a copy, run `api/tests/test_fixed_week.py` unless the table names another file, and undo it. Each was tried, and each fails as described.

| Slip | What fails |
| --- | --- |
| A fixed weekday: `_stands_on` always gives the Wednesday | AC4, the three real moments |
| A clock that stands still: `tick=False` | AC5 |
| Each worker counts from its own start (run with `-n 2`) | AC5: the seed's last entry lies before the worker's start |
| UTC in place of New York in `_stands_on` | AC4, the Sunday at 23:30 |
| The moment given to the tool in New York time | AC5, the time zone |
| The clock is not moved at all | AC5 |
| The line in `Book.submission` left out (run `api/tests/test_limited_reader.py`) | `test_entries_about_submissions_they_can_open_stay`, `test_an_entry_naming_a_policy_taken_in_after_it_is_not_sent` |

---

## Definition of Done

- AC1 to AC8 hold, and the report names the result of each run with its date and its clocks.
- The two commits hold only the files of KTD8. No trial code, scratch database or log is left.
- All checks on the pull request are green on a weekday, "Dependency audit" among them.
- The pull request says what the ordinary run no longer sees (Scope Boundaries).

**To undo it:** revert the first commit. The tool, the lockfile lines and the week go together, and from December 31, 19:00 New York, the tests of the Problem Frame fail again. The second commit can be reverted alone.
