---
title: The other Python tests in three parts each - Plan
type: test
date: 2026-12-29
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The other Python tests in three parts each - Plan

## Goal Capsule

- **Objective:** Whoever opens a pull request sees the result of every Python test in about four and a half minutes instead of eight to eleven and a half, and no check is lost. It is the second of five changes toward 9 in 10 full CI runs in under 5 minutes (`docs/plans/2026-12-28-2248-test-faster-github-runs-plan.md`).
- **Means:** The ordinary run, the Saturday run and the December 31 run are divided into three parts each (KTD1). What is no test moves to a job of its own, "Small checks" (KTD6).
- **Authority:** `AGENTS.md`, then this plan, then the first plan. Facts were read from commit `0a3c68ae766ba9fef0f40acd606db93e090e1875`. The whole change was drafted and run outside the checkout; the figures below are from that draft unless they say GitHub.
- **Stop conditions:** Stop and report when a check would have to be left out or loosened, when a file outside "Files" needs a change, when the app needs a change, when a test fails in a part and passes in the undivided run, or when more than 200 lines outside the tests change (the draft has 115, 90 of them workflow).
- **Execution profile:** One pull request, one coding session, which uploads nothing. The coordinator supplies the draft as a patch.

---

## Product Contract

### Summary

Every third test goes to a part, on all three days. Each part also runs 50 short tests that together reach every place on the closer look's list, so each part can judge that list alone. Each part writes down the names of its tests, and the last job, "All checks", is red unless the parts together ran every test once. Before "All checks", a pull request has 18 jobs instead of 11.

### Problem Frame

After the first change a whole run took 11.7, 9.2 and 10.1 minutes, and 8.8 on `main`. The three undivided Python runs took 7.6 to 11.5 minutes each, so they decide the time together with the package check (about 8 minutes).

### Requirements

- R1. The ordinary run, the Saturday run and the December 31 run each run every test they run today. A new test file gets its part by itself.
- R2. A part that wrote nothing, wrote half or stands twice turns the run red, and so does a test that ran in no part or in two.
- R3. Every rule at the end of a run holds at least as strictly as today, on GitHub and at a desk (table "The rules at the end of a run").
- R4. The closer look keeps its tests, their order and its requests.
- R5. Neither a log nor an artifact says where a place on the closer look's list is, or where a new one is.
- R6. Every step of today's job "API and generator" still runs, each at least as often.
- R7. No retry, no longer wait, no new dependency, no change of the app. The app and the package check keep every setting they have.
- R8. The jobs of one pull request fit on 20 machines.

### Acceptance criteria

- AC1. **The parts are the whole.** `test_every_test_is_in_one_part_one_of_a_new_file_too` deals out all test files and one that does not exist yet into 1 to 4 parts, for both kinds of division. Covers R1.
- AC2. **A part that did not do its work is red.** `test_a_part_that_is_missing_or_ran_less_is_red` (15 cases, among them each of the eight parts missing, two parts with one number, one day's record given to the other day) and `test_a_part_that_wrote_half_is_red` (empty, cut off, without content). Covers R2.
- AC3. **All kinds have the same tests.** `test_every_kind_has_the_tests_of_the_ordinary_run`. Covers R1, R2.
- AC4. **What every part runs counts once.** `test_what_every_part_runs_counts_once`: a second run of a common test cannot hide one that ran in no part. Covers R2.
- AC5. **A new query in a listed place is red in the part that meets it,** and the log does not name the place: `test_a_new_line_in_a_listed_place_is_red_in_the_part_that_reaches_it`. Covers R3, R5.
- AC6. **A part says of the list what the undivided run says:** `test_a_part_says_what_an_undivided_run_says_of_the_list` (all right, a place gone, a common test missing, a common test renamed, a run of a few tests that says nothing). `test_a_part_never_writes_the_list`. Covers R3.
- AC7. **A day counts in parts.** `test_a_part_of_a_day_counts_with_the_known_failures_it_has` (6 cases) and `test_the_workflow_runs_every_day_there_is` (each day in each part). Covers R3.
- AC8. **The closer look is unchanged.** `test_the_files_left_whole_keep_the_order_of_the_undivided_run`, `test_only_three_files_are_taken_apart_and_xdist_keeps_the_order`, and by hand the comparison under "The commands". Covers R4.
- AC9. **No job can be forgotten.** `test_the_last_job_needs_every_other_one_and_always_runs` (it reads the new job names by itself) and `test_each_job_with_a_part_leaves_its_word`. Covers R2, R6.
- AC10. Every slip under "Slips to make on purpose" makes the named check fail.
- AC11. On GitHub, before the merge: three whole runs on the final commit, read as under "On GitHub". Covers R6, R8.

The tests of AC1 to AC6, AC8 and AC9 are in `api/tests/test_all_parts.py`, those of AC7 in `api/tests/test_another_day.py`.

### Scope boundaries

- Not in this change: the package check, the browser tests, the security review (changes 3 to 5), settings on GitHub, tests that could go.
- The closer look's division. A remark from the review of the first change says that its order test could give a false alarm for a fourth divided file that has a single parametrized function. The new test of AC8 stops a fourth divided file first, so nothing more is needed now.
- A run on a real Saturday or Sunday stands on that day and is red today, because two tests are known to fail on a weekend. That stays as it is.

---

## Planning Contract

### Key technical decisions

- KTD1. **Every third test, not whole files.** `names[part-1::parts]` over the collected tests, in `api/tests/parts.py`. The four workers of a part ended 0 to 4 seconds apart. Whole files would need the table of seconds kept up to date: the closer look's parts, dealt out so, differed by up to 53 seconds on GitHub. The heaviest files start first, by the table that is already there.
- KTD2. **Three parts on all three days.** From GitHub's own logs:

| Seconds of a job on GitHub, typical (slowest) | Three parts | Two parts |
| --- | --- | --- |
| Ordinary | 234 (282) | 290 (360) |
| Saturday | 270 (281) | 340 (358) |
| December 31 | 244 (271) | 309 (342) |

  Two parts would do only while the package check takes eight minutes. After change 3 a day in two parts would be the longest job and the goal out of reach.
- KTD3. **Prepared data is built again in each part, and that is affordable.** The sample book is built once per job: on GitHub the first test starts 53 to 76 seconds after the script does (typically 70 on the Saturday, 64 on December 31), and that is the part of a job that does not get shorter. What test files prepare for themselves is small: 1.7 seconds at most in one file, about 1.5 seconds more for each worker of a part. No test changes for it.
- KTD4. **50 common tests run in every part** (`api/tests/closer_look/in_every_part.txt`). The closer look's list counts the queries of a place and does not say which one it means. A part that meets only a new second query of a listed place would count one, find one on the list and stay green; without the common tests that could happen in 35 of 180 places. They also let each part say that a listed place is gone.
  - 48 of them are a short set that reaches all 195 listed queries, 6.3 seconds of work together. They do so alone, on each weekday, on December 31 and in reversed order.
  - Two were added for the Saturday, when no brief is written and some of the 48 reach 13 queries less: `test_standing.py::test_the_teams_files_only_for_a_person_who_assigns_and_counts_match_the_rows` and `test_limited_reader.py::test_a_limited_person_receives_nothing_from_a_hidden_submission[lapsed]` (3.8 seconds together, the shortest pair that covers the 13).
  - All 50 cost a part 2 to 5 seconds, since its four workers share them.
  - What the setup of the sample book reaches does not count, since it reaches less on a weekend.
- KTD5. **Nothing about a place leaves the machine.** The first plan wanted a digest of each place in the artifact. None is needed, because each part judges the list by itself. The artifact holds four things: the kind of run, the number of the part, the names of all tests and the names of those that ran. It gives away nothing about a listed query and nothing about a new one.
  - The log says "1 new. This log does not say where.", as today.
  - The new file names 50 tests. It says that together they reach everything on the list, and not which test reaches what.
  - A red log can name tests to add to that file, but never when there is a new place.
- KTD6. **"Small checks" keeps everything of "API and generator" but the tests** (table "Steps before and after"). "Migrations match the models" first runs `alembic upgrade head`, because no test has migrated the database before it. Compared: the schema after the tests and the schema after a plain upgrade are the same, line by line. The check reads no rows, so nothing is lost.
- KTD7. **`fsync` is left out.** GitHub's own database logs show 0.1 to 2.3 seconds of waiting for the disk in a whole undivided run. There is nothing to gain.
- KTD8. **Python's garbage collection runs less often in the test processes.** Three lines in `pytest_configure` of `api/tests/conftest.py`: `gc.collect()`, `gc.freeze()`, `gc.set_threshold(100_000, 50, 1000)`. The app, the package check and the seed of the browser tests keep Python's own setting.
  - Measured on a Mac, each time two runs side by side of the same part on the same tests:

| Seconds | Whole test run | Work of all tests | Of it in the collector |
| --- | --- | --- | --- |
| Part 1, own setting and new one | 89.1 and 84.7 | 307.6 and 288.6 | 36.4 and 8.2 |
| Part 2 | 75.3 and 71.8 | 264.5 and 252.7 | 21.4 and 6.1 |
| Part 3 | 73.5 and 65.6 | 262.7 and 236.6 | 34.6 and 6.7 |
| Part 1 twice with the own setting | 82.0 and 82.1 | 286.6 and 285.4 | 34.6 and 33.8 |
| Part 3 twice with the own setting | 75.2 and 75.9 | 272.7 and 272.3 | 38.1 and 38.1 |

  - All three pairs are faster. The smallest gain, 3.5 seconds, is five times the largest difference between equal runs, 0.7 seconds.
  - What it costs: about 60 MB more memory for each of the four test processes (550 to 610 MB). A test could no longer notice something that shows only while the collector runs often. No test looks for that, and none names the collector.
- KTD9. **One existing test loses a false alarm.** `test_a_list_that_is_gone_or_cannot_be_compared_is_red` in `api/tests/closer_look/test_closer_look.py` deletes a file from git's store by hand. Recent git tidies up by itself after a commit and may pack that file before, when the number of the commit begins with 17: about 1 commit in 256. Then both cases fail, in every kind of run, whatever the change is. The helper `Branch.git` of that file now passes `maintenance.auto=false`. No assertion changes. No other helper in the repository deletes from git's store.

### The rules at the end of a run

| Rule | Red today when | Red afterwards when | At a desk |
| --- | --- | --- | --- |
| The known Saturday failures happened | One of them passes, fails in another way or is gone | The same: passing or failing otherwise in the part that has the test; gone, in every part. The last job counts a known failure as run, so it has to have happened in one part | Undivided as today |
| Nothing left out | On the two days: a test skipped, deselected or marked. In the ordinary run: a skipped test, by the last job | The same in each part, and for the days now by the last job too | As today |
| No worker lost | A worker ended early, a set-up broke, or no test ran | The same in each part; its tests are then missing in the last job as well | As today |
| Every process stood on its day | A clock did not stand where it should | The same in each part. The part writes its day down, and the last job wants all three parts of both days | As today |
| No line of `old_places.txt` gone | Ordinary run and December 31: a listed query was not reached | The same in each of their six parts, because each runs the common tests | As today, and also with `PART` |
| No new place | A query that is not on the list, in any run | The same in each part | As today |
| Each part wrote its word (ordinary run, closer look; the days are new) | The file is missing, unreadable or there twice | The same for all 13 files; 7 after a merge, when the two days do not run | No last job |
| All kinds had the same tests | The closer look did not have the tests of the ordinary run less one file | The same, and the two days have exactly those of the ordinary run | No last job |

**On the Saturday no place is called gone, today and afterwards.** A test that fails as it is known to may never get to its queries, so that run has never judged this rule. Two of the 195 listed queries are reached by nobody on a Saturday; the Saturday parts reach the same 193 as the undivided run. A new query beside one of those two would be taken for the listed one on that day, as it is today. The ordinary run and December 31 of the same pull request see all 195 and are red. Nothing gets looser.

### Steps before and after

| Step of "API and generator" today | Afterwards in |
| --- | --- |
| Fetch the code, uv, `uv sync` | Small checks, and each part |
| Lint; Type-check; Migrations have one head | Small checks |
| pnpm, Node, the web app's packages | Small checks (recorded summary), and each part (one test reads the web app's packages) |
| **Test, and the upload of its record** | **API and generator (1/3) to (3/3)** |
| Verify a recorded summary in Chromium | Small checks, until change 4 |
| Bill of materials, also after a failed step; kept for `main` | Small checks, same condition |
| Extraction accuracy, and its upload | Small checks |
| Migrations match the models | Small checks, after `alembic upgrade head` |

The secret scan is a step of "Web app" and also runs there when a test failed. It does not move and does not change.

### Machines at once

| | Jobs of CI | Others at the same moment | Together |
| --- | --- | --- | --- |
| Pull request | 18: small 1, ordinary 3, days 6, closer look 4, browser 2, package 1, web 1 | Workbench security: 2 | 20 |
| Merge | 12: without the days | Workbench security, called by Review link: 2 | 14 |

- "All checks" starts when the others are done and takes a free machine. "Review link" builds and publishes only after its security part.
- At 20 of 20 no job of a run that is alone waits for a machine. GitHub took 2 seconds to hand one out, 5 in nine of ten cases, 22 at most.
- Beside another run, jobs wait until its short ones end: about 2 minutes for the first machine and 4 to 5 for most. That is an estimate. 14 of 95 runs had another beside them.
- After change 3 a pull request has 21 jobs at once, after change 4 it has 22 and after change 5 again 21. One or two then wait for the shortest to end. The forecast below counts that wait.

### Minutes, corrected

Drawn 20,000 times from the job times of the eight real runs since the last tests were added.

| After change | First plan: typical, 9 in 10 | Now: typical, 9 in 10 | Under 5:00 |
| --- | --- | --- | --- |
| 1 | 11:12, 12:46 | 9:59, 12:14 (GitHub: 11.7, 9.2, 10.1; `main` 8.8) | 0% |
| **2, this one** | 8:45, 11:16 | **8:16, 8:53** | 0% |
| 3 | 6:59, 9:05 | 6:38, 7:45 | 0% |
| 4 | 5:17, 6:20 | 5:24, 6:01 | 18% |
| 5 | 4:33, 4:53 | 4:10, 4:23 | over 95% |

- **This change:** the package check then decides the time. The Python parts end after about four and a half minutes. `main` takes the same 8:16.
- **The goal has not moved.** It now rests on changes 3 to 5, above all on change 4 shortening the set-up of each job by about 35 seconds. With 20 seconds the last row becomes 4:25 and 4:38. With none, 4:45 and 4:58, with 92% under 5:00.
- If everything is 10 percent slower, the last row becomes 4:34 and 4:48. If the garbage collection brings nothing on GitHub, it becomes 4:24 and 4:38; with no gain in the set-up either, 4:59 and 5:13, and only 59% are under 5:00.
- Eight runs are few, and one slow machine can add a minute to any single run.

### Assumptions

- GitHub gives this repository 20 machines at once, as it did in the runs read here.
- An `include` entry that names only a day adds its moment to each of that day's three parts. This is GitHub's documented rule; the first run shows it, and a wrong day is red in the last job.

### Files

`.github/workflows/ci.yml`, `scripts/ci/all_parts.py`, `scripts/ci/another-day.sh`, `AGENTS.md`, `api/tests/parts.py`, `api/tests/another_day.py`, `api/tests/closer_look/__init__.py`, `api/tests/closer_look/found.py`, `api/tests/closer_look/in_every_part.txt` (new), `api/tests/closer_look/test_closer_look.py`, `api/tests/test_all_parts.py`, `api/tests/test_another_day.py`, `api/tests/conftest.py` and this plan. `old_places.txt` does not change.

### What a later person meets

| What they see | What they do |
| --- | --- |
| A test fails in one part | `PART=2/3 uv run pytest -n 4 --dist loadfile`, or for a day `PART=2/3 bash scripts/ci/another-day.sh 2026-12-31T20:30`. Without `PART` everything runs, as today |
| "In in_every_part.txt, and no test any more", with the names | A common test was renamed or deleted. One command writes both files anew: `TESTS_STAND_ON=2026-12-16T12:00 CLOSER_LOOK=write uv run pytest -n 4 --dist loadfile` |
| "Add to in_every_part.txt, for places it misses", with the names | A listed place moved out of the common tests' reach. The same command, or add the named lines |
| Only a Saturday part still says so afterwards | Add the lines it names. `bash scripts/ci/another-day.sh 2026-12-19T20:30` names them in one go |
| "N on the list are gone", in every part | As today: the same command writes the list anew, and it only gets shorter |

The command keeps the common tests that still reach something and adds what is missing. It refuses to write in a part. Tried: with one name in the file damaged, all 5,418 tests passed and both files came out as they were before the damage.

### To name to the owner before the merge

- **Names of jobs:** "API and generator (1/3)" to "(3/3)" instead of one. "Tests as of a Saturday evening (1/3)" and so on, six instead of two. New: "Small checks".
- **Six existing tests in `test_all_parts.py` change.**
  - `test_parts_of_one_whole_are_green` and `test_a_part_that_is_missing_or_ran_less_is_red` learn the two days and the parts of the ordinary run. Two cases of the second one move to `test_every_kind_has_the_tests_of_the_ordinary_run`.
  - `test_every_test_is_in_one_part_one_of_a_new_file_too` runs for both kinds of division.
  - `test_the_files_left_whole_keep_the_order_of_the_undivided_run` says that it means the closer look.
  - `test_each_part_writes_down_what_it_knew_of_and_what_truly_ran` and `test_a_file_skipped_as_a_whole_is_red` run with the new division; the first also checks the kind.
- **One is replaced:** `test_only_a_part_may_leave_a_gone_place_unsaid`. It said that a part of the ordinary run may keep silent about a place that is gone. Now it may not. The two tests of AC6 take its place, and "a part never writes the list" stays.
- **In `test_another_day.py`** `test_the_workflow_runs_every_day_there_is` learns the parts, and the helper `_small` loads the division, as the real run does. In `test_closer_look.py` the helper `Small.run` ignores `PART`, and the helper `Branch.git` tells git not to tidy up by itself (KTD9). No assertion of that file changes.
- **25 more tests** (5,418 instead of 5,393), all about the division and the last job. Nine are new by name: `test_every_kind_has_the_tests_of_the_ordinary_run`, `test_a_part_that_wrote_half_is_red`, `test_only_three_files_are_taken_apart_and_xdist_keeps_the_order`, `test_each_job_with_a_part_leaves_its_word`, `test_a_new_line_in_a_listed_place_is_red_in_the_part_that_reaches_it`, `test_a_part_says_what_an_undivided_run_says_of_the_list`, `test_a_part_never_writes_the_list`, `test_what_every_part_runs_counts_once` and `test_a_part_of_a_day_counts_with_the_known_failures_it_has`.
- **50 tests run in all three parts** instead of once per run. Each still counts once.
- **`AGENTS.md`:** one new line for a part of the ordinary run. The line for the two other days now shows a part and says that without `PART` all tests run.
- **A result that comes earlier or looks different:** lint, types and migrations are in "Small checks" and no longer above the tests, so both are seen even when one fails. The number of tests is no longer in one log: each part shows its own, and "All checks" the sum.
- **Nothing comes later.**
- **The test processes collect garbage less often** (KTD8). The app does not.

---

## Implementation Units

One pull request, the units in this order.

### U1. The division and the common tests

- **Goal:** `PART` divides every run, and each part judges the list by itself.
- **Requirements:** R1, R3, R4, R5; KTD1, KTD4, KTD5.
- **Files:** `api/tests/parts.py`, `api/tests/another_day.py`, `api/tests/closer_look/` (the four files named under "Files"), `api/tests/test_all_parts.py`, `api/tests/test_another_day.py`.
- **Approach:** Apply the draft. The closer look keeps `deal()`; every other run takes `own()`. The record holds only the part's own third. A known Saturday failure is asked for only in the part that has the test.
- **Test scenarios:** AC1, AC4 to AC8.
- **Verification:** The four test files' own tests, then the nine parts and the four parts of the closer look as under "The commands".

### U2. The last job

- **Goal:** "All checks" wants every part of every kind.
- **Requirements:** R2, R3; KTD5.
- **Dependencies:** U1.
- **Files:** `scripts/ci/all_parts.py`, `api/tests/test_all_parts.py`.
- **Approach:** Parts are grouped by the kind they wrote down themselves, never by the name of the file. The two days are asked for unless the event is `push`.
- **Test scenarios:** AC2, AC3.
- **Verification:** The last job on the 13 real records, then the slips on them.

### U3. The workflow

- **Goal:** 18 jobs, and every step of today's job in one of them.
- **Requirements:** R6, R8; KTD2, KTD6.
- **Dependencies:** U1, U2.
- **Files:** `.github/workflows/ci.yml`, `scripts/ci/another-day.sh`, `AGENTS.md`.
- **Approach:** Two matrix lines for the days, `day` and `part`, and `include` adds the moment to each day. The database name of `another-day.sh` takes `PART` in, so parts can run side by side at a desk.
- **Test scenarios:** AC7, AC9.
- **Verification:** The steps compared with the table above; the rest on GitHub.

### U4. Garbage collection in the test processes

- **Goal:** Less work in every Python test job.
- **Requirements:** R7; KTD8.
- **Files:** `api/tests/conftest.py`.
- **Approach:** The three lines stand by themselves, so they can be taken out alone.
- **Test expectation:** none, since only the time changes. `git grep -n set_threshold` finds it in `api/tests/conftest.py` and nowhere else.
- **Verification:** All runs under "The commands" stay green with it.

### U5. The false alarm in the test of the two lists

- **Goal:** A run is never red because of the number git gave to a commit.
- **Requirements:** R3; KTD9.
- **Files:** `api/tests/closer_look/test_closer_look.py`.
- **Approach:** One setting more in `Branch.git`, with its cause in one line beside it.
- **Verification:** With the planted moment below, both cases fail without the setting and pass with it.

```sh
GIT_AUTHOR_DATE="@1798500073 +0000" GIT_COMMITTER_DATE="@1798500073 +0000" uv run pytest api/tests/closer_look/test_closer_look.py -k cannot_be_compared
```

The moment fits this commit's `scripts/ci/lists-only-shrink.sh`, which the test copies. If that file changes, another moment has to be looked for.

---

## Verification Contract

### The commands

At a desk, at most three parts at once, load below 15.

| Command | Expected |
| --- | --- |
| `uv run pytest api/tests/test_all_parts.py api/tests/test_another_day.py api/tests/closer_look` | All pass; the first file has 50 tests |
| `PART=1/3 PART_RECORD=<file> uv run pytest -n 4 --dist loadfile`, and 2/3, 3/3 | Exit code 0; each record holds 1,806 tests; 70 to 95 seconds with three at once |
| `PART=1/3 PART_RECORD=<file> bash scripts/ci/another-day.sh 2026-12-19T20:30`, and 2/3, 3/3 | Exit code 0; the known failures 1, 2 and 1 times, since one of the two is a common test; 1,806 each |
| The same with `2026-12-31T20:30` | Exit code 0; no known failure; 1,806 each |
| `PART=1/4 SEND_AGAIN=1 PART_RECORD=<file> uv run pytest -n 4 --dist loadfile --ignore=api/tests/test_web_contract.py`, to 4/4 | Exit code 0; 1,248, 1,366, 1,345 and 1,439 tests; about 20 disturbed ones among them, as before (21 in the draft, 22 on GitHub today) |
| `RESULTS='{"api":{"result":"success"},"another-day":{"result":"success"}}' GITHUB_EVENT_NAME=pull_request python3 -I scripts/ci/all_parts.py <folder of the 13 records>` | "Every job ran and ended well."; 5,418 tests in 3 parts for each of the three days, 5,398 in 4 parts for the closer look |
| The closer look's four parts with `--collect-only`, before and after the change, compared line by line without `test_all_parts.py` and `test_another_day.py` | The same tests in the same order: 1,173, 1,366, 1,295 and 1,439. The two files stay in their parts (3/4 and 1/4) and send no request |
| `uv run pytest -n 4 --dist loadfile` | 5,418 pass, exit code 0 |
| In a copy, with one line of `in_every_part.txt` changed to a name that does not exist: `TESTS_STAND_ON=2026-12-16T12:00 CLOSER_LOOK=write uv run pytest -n 4 --dist loadfile` | 5,418 pass, and `git diff` shows no change any more |
| `make check`, `uv run python scripts/ci/comment-policy.py` | No complaint |

**No test needs a neighbour.** In the draft all 5,418 tests ran in parts on each of the three days, beside other tests than in the undivided run and in another order, and none failed.

### Slips to make on purpose

Each in a copy, undone afterwards. No version with a planted failure is uploaded.

| Slip | What catches it |
| --- | --- |
| A second query planted in the app beside a listed one, on a path that one test takes | Alone that test is green. With the common tests: exit code 1, "1 new. This log does not say where." |
| `PART` taken out of the ordinary job; `PART_RECORD` taken out of the day job | `test_each_job_with_a_part_leaves_its_word` |
| "Small checks" left out of `needs` | `test_the_last_job_needs_every_other_one_and_always_runs` |
| Both days get the same moment; a day runs in two of three parts | `test_the_workflow_runs_every_day_there_is` |
| The last job does not ask for the days | `test_a_part_that_is_missing_or_ran_less_is_red`, `test_parts_of_one_whole_are_green` |
| Every fourth test instead of every third | `test_every_test_is_in_one_part_one_of_a_new_file_too` |
| The common tests do not run in every part; nobody checks that they are enough | `test_a_new_line_in_a_listed_place_is_red_in_the_part_that_reaches_it`, `test_a_part_says_what_an_undivided_run_says_of_the_list` |
| A common test counts in every part | `test_what_every_part_runs_counts_once` |
| A name in the file that no test has goes unsaid | `test_a_part_says_what_an_undivided_run_says_of_the_list` |
| A part may write the list; what the seed reaches is asked of a test | `test_a_part_never_writes_the_list` |
| A part asks for the known failures of other parts; a known failure does not count as run; a place is called gone on the Saturday | `test_a_part_of_a_day_counts_with_the_known_failures_it_has` |
| A fourth file of the closer look goes test by test | `test_only_three_files_are_taken_apart_and_xdist_keeps_the_order` |

And in the 13 real records, given to `scripts/ci/all_parts.py`, each red:

| Slip in the records | What it says |
| --- | --- |
| One day part missing; all six missing; a day in two of three parts | "of its parts only … left word" |
| One record twice in the place of another; one day's part given to the other day; a closer look that sent nothing again | The same |
| A record cut off in the middle | Ends with an error and exit code 1 |
| A test lost; a common test counted twice; a known failure that did not happen | "1 tests ran in no part or twice, as …" |
| A part that knew of one test less | "the parts did not know of the same tests" |
| "Small checks" failed; the days ran after a merge | "small-checks: failure"; "another-day: success" |

### On GitHub

Only the final, tested and reviewed commit is uploaded, and only after the owner's yes.

- **Three whole runs before the merge.** What only they can show: that the two matrix lines make six jobs with the right day each, that 13 records reach the last job, how long each part takes, and whether a job waited.
- **Compared with today:** the number of tests of each kind, the steps of "Small checks" against the table above, "Known to fail, and failed" on the Saturday, and the four parts of the closer look with their number of disturbed tests (22 today).
- **After the merge:** `main` runs 12 jobs, the two days are skipped, and "All checks" is green with 7 records.
- A red run is reported with its test and not repeated until the cause is known.
- **What GitHub cannot show:** the gain from the garbage collection by itself. Equal runs of one part differ there by 12 to 39 seconds, and the gain is about 10. The test step of the four closer-look parts, whose division stays the same, gives a hint and is reported as one.

---

## Definition of Done

- AC1 to AC10 hold, and the report names each run with its result. Before the merge AC11 holds.
- The commit holds only the files under "Files", and no line of an attempt that was given up.
- The lines outside the tests stay below 200.
- The owner has been told every point under "To name to the owner before the merge".

**To undo it:** revert the one commit. Nothing touches the app, data or settings on GitHub, and the jobs get their old names back.
