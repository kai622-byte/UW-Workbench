---
title: The whole test set on two other days before every merge - Plan
type: test
date: 2026-12-28
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The whole test set on two other days before every merge - Plan

## Goal Capsule

- **Objective:** A change that works on an ordinary weekday at noon, but goes wrong on a Saturday, in the evening or on the last day of a month, is stopped on GitHub before the merge.
- **Means:** All Python tests also run as of Saturday, December 19, 2026, 20:30 and Thursday, December 31, 2026, 20:30, New York time, with the program and the database on one clock (KTD1, KTD2).
- **Authority:** `AGENTS.md`, then this plan. Facts were read from commit `834f1b08e7174a41fb620b2d901e5035843bfdd2`. The whole change was drafted and run outside the checkout.
- **Stop conditions:** Stop and report when a file outside the list in KTD7 needs a change, when the app seems to need a repair, when a test other than the two of R5 fails on one of the two days, when the run on Saturday or December 31 turns out differently on two runs of the same version, or when lines outside the test folder exceed 200 (today 82).
- **Execution profile:** One pull request, one commit, one coding session, which uploads nothing. The coordinator supplies the draft as a patch and decides on review. The upload needs the owner's agreement. Then follows "Between the pull request and the merge", which is the coordinator's.

---

## Product Contract

### Summary

GitHub gets one more job for pull requests, in two copies: "Tests as of a Saturday evening" and "Tests as of the evening of December 31". Each runs the whole set, shows in its log where both clocks stood, and is red when it did not run everything on its day. The app is not touched. The browser tests get no other day, because trying it showed no gain.

### Problem Frame

Since December 27, 2026 the tests stand in one fixed week of December, on the real weekday and at the real time of day. So tests no longer break because time passes. But the ordinary run now meets some moments only by chance, and some never:

| Moment | Does the ordinary run meet it? |
| --- | --- |
| A Saturday or Sunday | Only when somebody uploads on a weekend |
| An evening, when New York and UTC have different calendar days | Only when somebody uploads after 19:00 New York |
| The last day of a month or a year | Never |

Workbench has to behave the same on weekends and weekdays. That is an older decision of the owner.

### What such a run finds, measured

Slips were planted in copies of the app. The number is how many tests failed because of the slip. The first row ran on three test files (49 tests), all others on the whole set. Where a cell gives a reason, the 0 follows from it and was not run.

| Planted slip | Wednesday noon | Saturday evening | December 31, evening |
| --- | --- | --- | --- |
| The calendar day in UTC instead of the office's, in two places: `clock.now(…).date()` where `clock.today(…)` belongs | 0 | 5 | 5 |
| The same in every place of the app that asks for today (33 were reached) | 0, the days are equal | 7 | 8 |
| "One month back" without looking whether that month has the day | 0 | 0 | 11 |
| "Today" moved on to Monday on a weekend, in every place | 0, not a weekend | 7 | 0, not a weekend |
| A letter refused because its day is a Saturday | 0 | 0 | 0 |
| The year in UTC instead of the office's, in one place | 0 | 0 | 0 |
| New York as five hours behind UTC all year | 0 | 0 | 0 |
| The day an item is asked for in UTC, in one place | 0 | 0 | 0 |
| A clearance that lapses one day early | 3 | 3 | 3 |

**In plain words:** the gain is real and small. Six slips (rows 3 and 5 to 9) were planted together in one copy, and Wednesday noon and Saturday evening gave the same result on all six. What the Saturday evening adds are slips about which day today is. December 31 finds what no other run can see. Four of the nine slips were noticed on no day.

### Requirements

- R1. Before every merge, the whole set runs as of Saturday, December 19, 2026, 20:30 and Thursday, December 31, 2026, 20:30, New York time.
- R2. The program and the database stand on the same moment, and so does every time that the database fills in by itself.
- R3. The log shows, for every process that has a database, where the program stood, where the database stood and when the last submission was written.
- R4. A run is red when the program did not stand on the day named, when New York and UTC had the same calendar day, when the database stood elsewhere, or when nobody looked.
- R5. Exactly two tests may fail, on the Saturday only: both cases of `test_reassignment_withholds_entire_follow_up` in `api/tests/test_followups.py`. The run is red when one of them passes, is gone, or fails in another way. No other test is left out or expected to fail.
- R6. A run is red when a test was left out or skipped, a file could not be read, a worker was lost, or it ended early or ran nothing.
- R7. The database's clock is moved only in a database that the script makes for this run. No other can be named. A stopped run leaves nothing that changes a later one.
- R8. One command does the same at a developer's desk.
- R9. The new job needs no secret and no paid model, works for a pull request from a fork, and does not make a merge wait longer.
- R10. The ordinary run and the closer look stay as they are.

### Acceptance criteria

"The whole set" is 5,321 tests, 41 of them new.

- AC1. `bash scripts/ci/another-day.sh 2026-12-19T20:30` ends with exit code 0, 5,319 passed and 2 failed as known. `bash scripts/ci/another-day.sh 2026-12-31T20:30` ends with exit code 0 and 5,321 passed. Each was run three times with the same result, and once more after the seven tests of AC6 were added. Covers R1, R5.
- AC2. In the new file `api/tests/test_another_day.py`, `test_both_clocks_stand_on_the_day_that_was_named` has ten cases: both days right; each named while the clocks stand on the other; each at an hour when New York and UTC have the same day; the program moved and the database not; both moved, but not what a column fills in by itself; the two clocks a minute apart. Covers R2, R4.
- AC3. In the same file, `test_a_clock_that_did_not_move_is_red_though_every_test_passed` starts pytest on a small set in which every test passes, once with the program, once with the database and once with the written time on another day, with and without workers. The exit code is 1 and the log names the clock. Covers R3, R4.
- AC4. In the same file, `test_a_run_counts_only_if_it_ran_everything_on_its_day` starts pytest 17 times on a small set. Covers R4, R5, R6.
  - Green: the Saturday with its two known failures, and December 31 without any.
  - Red for the known failures: the same two on December 31; one of them passes; they fail with another error; they have another name; a third test fails.
  - Red for what was not run: `-k`, a skipped file, a skipped test, two files named instead of the whole set, no test at all, a file that cannot be imported, a worker lost in a test, a worker lost after its last test.
  - Red for the day: nobody looked at the clocks; a moment that is not one of the two.
- AC5. `test_the_workflow_runs_every_day_there_is` compares the moments in `.github/workflows/ci.yml` with the days in the plugin. A day in one place only fails. Covers R1.
- AC6. The script takes no database but its own. Covers R7.
  - In the same file, `test_the_script_refuses_any_other_database_before_it_calls_anything` starts the script with `workbench`, `workbench_test`, `postgres`, `x_another_day?dbname=workbench`, an empty name and `x_another_day_old`. Each ends with exit code 2. Stand-ins for `psql` and `uv` at the front of `PATH` write down each call, and there is none.
  - `test_the_script_makes_and_drops_a_database_with_its_own_ending` shows with `mine_another_day` that the stand-ins do write down what is called.
  - After a run was killed halfway, the next one removes what it left and is green. This is tried by hand (table of slips).
- AC7. On an ordinary weekday, `uv run pytest -n 4 --dist loadfile` passes with 5,321 tests, the closer look says nothing, and `api/tests/closer_look/old_places.txt` is unchanged. The run with `SEND_AGAIN=1` ends with exit code 0, as before. Covers R10.
- AC8. Each slip under Verification Contract makes the named check fail. Covers R1 to R7.
- AC9. Two old versions with a known fault pass on the evening they were written and fail on the Saturday (table under Verification Contract). Covers R1.
- AC10. Between the pull request and the merge, not in the coding session: on GitHub both copies of the job run three times on the final commit, are green, and end before the slowest of the other jobs. Covers R9.

### Scope Boundaries

- No change to the app, to the sample book, to an existing test, to an existing job or to a dependency.
- The repair of the two known cases is pull request 173.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Two fixed days, both at 20:30 New York time.** (session-settled: user-approved — by the coordinator; chosen over one day, and over a day that moves with the real date: each day finds a slip that the other does not, and a fixed day turns red only through the change in front of it.) The Saturday is the owner's. A moving day could turn red without anybody's change and would then stop everybody. At 20:30 it is already the next day in UTC, and the run ends long before midnight in New York. On December 31 the next day in UTC is also in the next month, quarter and year.
- KTD2. **The database's own `now()` is replaced, inside one scratch database.** The script runs one statement, `create or replace function pg_catalog.now()`, before the tables are made. Column defaults such as `created_at` follow, and so does every copy that a worker gets. The earlier recipe needed a throwaway copy of `api/migrations/env.py`, because a function in the schema `public` does not reach the defaults. This one needs no change there.
  - It needs a superuser. `workbench` is one in `compose.yaml`, `scripts/local-postgres.sh` and the job on GitHub. Elsewhere the script stops with PostgreSQL's own message.
  - The app and its migrations ask the database for the time only through `now()`. There is no `CURRENT_DATE`, `CURRENT_TIMESTAMP`, `clock_timestamp()`, `transaction_timestamp()` or `LOCALTIMESTAMP`, and no trigger reads a clock. One test uses `clock_timestamp()` (`api/tests/test_standing_switch.py`), which stays on the real date, and it passes.
  - A program that a test starts keeps the computer's real date, as in the ordinary run.
- KTD3. **Both clocks count from one instant.** The script sets `TESTS_STARTED` once. `api/tests/conftest.py` already takes it as it is, and the database's function uses the same number. So the two never drift apart, however long the start takes. `conftest.py` stays as it is.
- KTD4. **The name of the database is the safeguard.** It has to end in `_another_day`, as the browser tests' ends in `_browser`. The script drops it and its copies before it starts and when it ends. After a run that was killed, they stay until the next run with that name, and nothing else uses them.
- KTD5. **A pytest plugin decides whether the run counts: `api/tests/another_day.py`.** The script loads it by name (`-p another_day`), so a missing plugin is an error and no silent green. Each process looks at both clocks as soon as it has its database and hands what it saw to the main process. The main process judges at the end. It only ever turns green into red.
- KTD6. **The two known cases are named in the plugin, in one place, for the Saturday only.** They are marked as expected failures that must fail (`strict`) and must fail as an assertion. Pytest itself then keeps the exit code, and nothing rewrites it.
- KTD7. **Files:** `api/tests/another_day.py` (new), `api/tests/test_another_day.py` (new), `scripts/ci/another-day.sh` (new), `.github/workflows/ci.yml` (one job), `AGENTS.md` (one command, half a sentence) and this plan.

### Decided against: browser tests on another day

(session-settled: user-approved — by the coordinator, who tells the owner before the merge; chosen over a second and third day in jobs of their own: it was tried, and it found nothing that is not found already.)

The browser tests run on the real date with a book made that day, so the days of the week come round by themselves. On December 28, 2026 the page, the browser tests, the API, the seed and the database were put on Saturday, December 19, 20:30:

| Tried | Result |
| --- | --- |
| This version | 131 of 131 pass. Trials on five days had passed earlier on December 28 |
| The calendar day in UTC, everywhere in the API | 3 tests fail, all through the control that moves today. The whole set on the same Saturday fails there too |
| The Brief page breaks on a weekend | Tests fail on the Saturday. They get stuck in a run as of a Monday as well, because the follow-up tests walk the day forward and reach a Saturday. The unit test `says no brief is written on a weekend` in "Web app" fails on any day |
| The portfolio counts its periods from the page's own day | No portfolio test notices |

The cost would be one job of 8 to 10 minutes or two of 5 to 7, and four more clocks to move.

### How it gets on with the closer look

Both are pytest plugins in the same process.

- `conftest.py` keeps its one `pytest_configure`. The new plugin has none and is not mentioned there.
- The closer look counts unreadable files, lost workers and finished tests. The new plugin reads these counts and keeps none of its own, so nothing is counted twice. Left-out tests are kept by name, because a worker and the main process both report them.
- On the Saturday, the two known failures make the closer look treat the run as "some tests". It then never asks for a line to be taken out of `old_places.txt`. On December 31 it judges as on any weekday. New places are reported on both days.
- The closer look decides first, the new plugin last.

### Size

| Outside the test folder | Lines added |
| --- | --- |
| `.github/workflows/ci.yml` | 48 |
| `scripts/ci/another-day.sh` | 32 |
| `AGENTS.md` | 2 |
| **Together** | **82** of 200 |

### Time and jobs at once

- The job is "API and generator" without the lint, the type-check, the recorded summary and the bill of materials. Its test step took 380 to 524 seconds in the last four runs. With about a minute to set up, that is 7.5 to 10 minutes. The slowest job took 10.5 to 12.9 minutes in the same runs. AC10 checks this.
- On the MacBook a run took 184 to 219 seconds from start to end, both days side by side and other work beside them.
- "API and generator" gets 41 more tests, which take 8 to 30 seconds of one worker, depending on what else the computer does.
- GitHub runs 20 jobs of a public repository at once. A pull request has 8 today and 10 with this. A push to `main` has at most 8 at a time and stays there, because the new job runs for pull requests only. Together 18.
- **Pull requests only** means: after a merge, `main` has the files that were tested, unless `main` moved in between.

### How often it is red without a fault

Three runs of each day gave the same result every time. One test is known to be unsteady for another reason: `test_the_cuo_sets_a_target_and_sees_the_mix_against_it` in `api/tests/test_portfolio.py` failed once in an earlier trial, because a query gives no order. The repair of that test has its own item.

- With this change the set runs four times for each pull request: the ordinary run, the closer look and the two days. So an unsteady test shows up more often than before.
- If this test or another one turns up, name it to the coordinator with its output. The red job is not repeated until the cause is known.

### What the check does not see

State these in the pull request.

- **A slip that no test looks at.** Four of the nine slips above were noticed on no day.
- **The change of the clocks in March and November.** The sample book is made for its own week. With the book moved along to March 14, 2027, 27 tests fail for figures that belong to the book. A day there would mean repairing about 24 tests first.
- **The 60 and 90 days of a clearance.** The tests that give their own days cover them, on every run. A run after January 14, 2027 only finds that the book has grown old.
- **The first of January** and a month with fewer than 31 days as today.
- **The web pages.** They are not part of this set.
- **A test that names a day near the one it was written on.** The fixed week has taken this kind away already. The two old versions below show that the Saturday would have found it too.

### What a later person meets

- **A test fails only here:** run the same command at the desk. The summary names the day.
- **Pull request 173 is merged after this one:** its own run turns red on the Saturday with "known to fail here, and did not", because the two cases have new names there. In `api/tests/another_day.py`, delete the line `FOLLOW_UP = …` and the line `(f"{FOLLOW_UP}[False]", f"{FOLLOW_UP}[True]"),` in `DAYS`, and run `uv run ruff format`. Nothing else changes, and no test of the plugin depends on them.
- **Pull request 173 is merged before this one:** delete the same two lines in this change. AC1 then reads: no failure on either day.
- **The sample book is dated anew:** both moments have to lie within 60 days after the book's date. They stand in `DAYS` and in `ci.yml`, and AC5 fails if only one is changed.
- **A new query without its company shows up only on this day:** the closer look's message names the ordinary command. Use this script instead.
- **Two runs at once on one server** need a name each: `ANOTHER_DAY_DATABASE_URL=postgresql://workbench:workbench@localhost:5432/mine_another_day`.

### Recommendations for the owner, not part of the change

After a week without a false alarm, make "Tests as of a Saturday evening" and "Tests as of the evening of December 31" required checks on `main`, together with those of the earlier change and with "Require branches to be up to date before merging". Until then a red job does not stop a merge by itself.

### Assumptions

- `main` still stands on the commit above. If it has moved, run AC1 again and report the new numbers.
- PostgreSQL 16 on GitHub lets a superuser replace `pg_catalog.now()`, as PostgreSQL 19 did here. If not, the script stops at that statement and the job is red. Then stop and report.

---

## Implementation Units

### U1. The clock of the database and the script

- **Goal:** One command runs the whole set as of a moment, on a database of its own.
- **Requirements:** R1, R2, R7, R8; KTD2, KTD3, KTD4.
- **Files:** `scripts/ci/another-day.sh` (new).
- **Approach:** Apply the draft. In this order: check the name, drop what is left, make the database, set `TESTS_STARTED`, replace `now()`, run pytest with the plugin, drop everything at the end.
- **Patterns to follow:** `scripts/ci/browser-tests.sh` for the check of the name and for `unset "${!PG@}"`.
- **Test scenarios:** AC1, AC6.
- **Verification:** `uv run shellcheck scripts/ci/another-day.sh` says nothing. No database with `_another_day` in its name is left.

### U2. What makes a run count

- **Goal:** A run on the wrong day, on two clocks or of some tests only is red and says why.
- **Requirements:** R3 to R6, R10; KTD5, KTD6.
- **Dependencies:** U1 for the run on the whole set; the small runs need none.
- **Files:** `api/tests/another_day.py` (new), `api/tests/test_another_day.py` (new).
- **Approach:** Apply the draft. `DAYS` holds for each moment what the day is for, how to recognise it from the clock itself, and which tests are known to fail. The small runs bring their own two known failures, so that they stay when the real ones go.
- **Patterns to follow:** `Small` in `api/tests/closer_look/test_closer_look.py`.
- **Test scenarios:** AC2 to AC6.
- **Verification:** `uv run pytest api/tests/test_another_day.py`: 41 pass.

### U3. The job and the words

- **Goal:** Both days run for every pull request, and whoever works here knows the command.
- **Requirements:** R1, R9; KTD1, KTD7.
- **Dependencies:** U1, U2.
- **Files:** `.github/workflows/ci.yml`, `AGENTS.md`, this plan.
- **Approach:** Apply the draft. One job definition with two entries, so the days cannot drift apart. `fail-fast: false`, so one red day does not hide the other. The web app's packages are installed because `api/tests/test_web_contract.py` reads them. Leaving that file out would break R6.
- **Test scenarios:** AC5.
- **Verification:** `api/tests/test_review_pack.py` reads `AGENTS.md` and passes. The job contains no `secrets.`.

---

## Verification Contract

### The commands

| When | Command | Expected |
| --- | --- | --- |
| After U2 | `uv run pytest api/tests/test_another_day.py` | 41 pass |
| After U3 | `bash scripts/ci/another-day.sh 2026-12-19T20:30` | AC1 |
| After U3 | `bash scripts/ci/another-day.sh 2026-12-31T20:30` | AC1 |
| After U3 | `SEND_AGAIN=1 uv run pytest -n 4 --dist loadfile --tb=no -rN --ignore=api/tests/test_web_contract.py`, as in `ci.yml` | Exit code 0. Failed tests in its count are normal, because each request is sent twice (14 here) |
| Before the pull request | `make check`, `uv run shellcheck scripts/ci/*.sh`, `uv run python scripts/ci/comment-policy.py` | No complaint; the ordinary run as in AC7 |

At the desk give the script a database name of your own (`ANOTHER_DAY_DATABASE_URL`). Nobody changes the computer's own clock.

### Slips to make on purpose

Make each in a copy and undo it. Each was tried, with the result in the table. Try the three slips on the name only with the tests of AC6, whose stand-ins reach no server.

| Slip | What happens |
| --- | --- |
| `clock.now(db, submission.organisation_id).date()` in place of `clock.today(db, submission.organisation_id)`, in `api/app/key_figures.py` (the line `today = as_of if …`) and `api/app/handoff/outcomes.py` (the check "cannot be in the future") | Saturday: four tests in `test_key_figures.py` and `test_what_cannot_be_recorded` in `test_outcomes.py`. Standing on Wednesday, December 16, 12:00: none |
| In `targets_view` in `api/app/portfolio/views.py`, after `as_of` is set: `as_of.replace(year=as_of.year - (as_of.month == 1), month=(as_of.month - 2) % 12 + 1)` | December 31: 11 tests, 6 in `test_portfolio.py` and 5 in `access/test_who_may_do_what.py`. Saturday and Wednesday: none |
| The statement that replaces `now()` left out of the script | December 31: red with "the database's clock said 2026-12-28 …". Two tests in `test_agent_run.py` fail as well |
| The line in the script that checks the name taken out | AC6: all seven cases fail |
| The ending `_another_day` no longer asked for in that line | AC6: `workbench`, `workbench_test`, `postgres` and `x_another_day_old` fail |
| The `$` at the end of its pattern taken out | AC6: `x_another_day?dbname=workbench` and `x_another_day_old` fail |
| `TESTS_STAND_ON` names a moment that is not in `DAYS` | "no day is known for …" |
| One of the two known cases repaired, renamed or broken in another way | AC4, the cases of that name |
| `strict` or `raises` taken out of the mark in the plugin | AC4: the case "one of them passes"; the case "another error". Without `strict` the run would still be red, because the plugin also looks whether each known case has failed |
| The plugin no longer says what was left out, no longer reads `MISSED` of the closer look, or no longer takes over what the workers saw | AC4: `-k` and both skips; the unreadable file and both lost workers; AC3 with workers and both green cases |
| A third moment added to `ci.yml` only | AC5 |
| A run killed after 30 seconds (`kill -9`), then started again | The next run removes the two databases that were left and is green, with the numbers of AC1. Nothing is left after it |

### Old versions with a known fault

Each is repaired today. `~1` is the version before the repair. The old version has no fixed week, so its `conftest.py` gets a `pytest_configure` that starts the clock at `TESTS_STAND_ON`, and the database gets the statement of KTD2. The coordinator supplies the lines.

| Version | Tests | On the evening it was written | Saturday, December 19, 20:30 |
| --- | --- | --- | --- |
| `990e5d3a~1` | `test_followups.py`, `test_standing.py`, `test_standing_switch.py` | November 23: 65 pass | 1 fails: `test_nothing_moved_is_not_said_for_a_wait_on_the_broker_a_date_or_ready_for_rating` |
| `3d9570c2~1` | `test_risk.py` | November 22: 17 pass | 1 fails: `test_waiting_on_says_who_for_what_and_by_when_and_a_follow_up_clears_it` |

The two versions need the Saturday. For December 31 no past fault was found that it would have stopped: the whole set of `ae52fa81`, the version just before the fixed week, was run once as of that evening, and no test fails because of the day. So December 31 rests on the planted slip of the month.

### Between the pull request and the merge

This is the coordinator's step, after the owner has agreed to the upload.

1. The first run of the pull request is run 1. "Re-run jobs" on the two new jobs gives runs 2 and 3, each only after a green one.
2. In each log, read the section "another day": four lines, one for each worker, all on the day in the job's name, with the same time for the program and the database.
3. Write down the minutes of each job and compare them with the slowest.
4. Tell the owner two things: what the check finds and does not find, and that the browser tests get no other day.
5. Merge only when AC10 holds. A later commit starts the three runs again.

---

## Definition of Done

- AC1 to AC9 hold, and the report names each run with its day and its result.
- The commit holds only the files of KTD7. No trial code, scratch database or log is left.
- The text for the pull request is ready and says what the check does not see.
- **Before the merge:** AC10 holds, and all checks on the pull request are green on a weekday.

**To undo it:** revert the commit. It touches no code of the app and no data. If one of the two jobs was made a required check, the owner takes it off that list first.
