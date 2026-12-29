---
title: Every check on GitHub in under five minutes - Plan
type: test
date: 2026-12-28
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Every check on GitHub in under five minutes - Plan

## Goal Capsule

- **Objective:** 9 in 10 full CI runs end in under 5 minutes, from the moment the run is created to the end of its last job, waiting included. No check is lost.
- **Means:** The slow jobs are divided over the 20 machines GitHub gives this repository at once, the same work is no longer done twice, and one last job says whether every part ran and passed. Five pull requests; the first is planned in full here.
- **Authority:** `AGENTS.md`, then this plan. Facts were read from commit `513c401b9636923985154765180178b12b8e0f53`. Pull requests 1 and 3 were drafted and run outside the checkout.
- **Stop conditions:** Stop and report when a check would have to be left out, loosened or given more time; when a file outside the list in KTD8 needs a change; when the app needs a change; when the parts together do not have the tests, places or refusals of the whole; or when the lines of pull request 1 outside the tests exceed 200 (today 103, with the workflow 149).
- **Execution profile:** Pull request 1 is one coding session, which uploads nothing. The coordinator supplies the draft as a patch. Pull requests 2 to 5 each get their own short work order from the outline below.

---

## Product Contract

### What the goal holds for

**For one run at a time.** The figures come from a model fed with the machines, waits and job times of the last 95 runs. For today it says 13:00, and three measured runs took 11:49 in the middle, so it errs on the slow side.

| A pull request's run, after all five changes | Typical | 9 in 10 | Under 5:00 |
| --- | --- | --- | --- |
| Alone | 4:33 | 4:53 | 94% |
| Alone, everything 10 percent slower than assumed | 4:55 | 5:17 | 61% |
| Beside another run that holds 6 machines | 6:01 | 6:44 | 4% |
| Beside a run of `main` (14 machines) | 6:33 | 7:09 | 0% |
| Beside another full pull request | 6:48 | 7:21 | 0% |
| A run of `main` alone | 4:30 | 4:50 | 96% |

14 of the last 95 runs began while another was going. A merge while a pull request is still running costs that run about two minutes. This is accepted. For the owner's decision only: with 40 machines at once, which as far as we know a paid GitHub plan gives, the row "beside a run of `main`" becomes 4:32, 4:51 and 95 percent. The plan does not rest on it.

### Where the time goes today

| Job | Minutes | Why |
| --- | --- | --- |
| Restricted Apps package | 8:34 to 12:54 | About 85 starts of the app. Each compiles it anew and measures all installed files twice |
| Python tests, four times: ordinary, Saturday, December 31, closer look | 7:18 to 11 | 5,357 tests in one job each |
| Browser tests (2/2) | 7:33 | Has two thirds of the work |

### Requirements

- R1. The same tests, refusals and browser tests run as today, each at least as often. What is added is named.
- R2. One job, "All checks", ends every run. It is green only if every other job ran and passed. Failed, skipped, cancelled, never started and "ran nothing" are red, for a pull request and for `main`, where the two other days do not run.
- R3. A divided check proves on every run that its parts made one whole. A new test file gets its part by itself.
- R4. Every phase of the package check begins with at least what it meets today, and at a desk one command still runs all of it in one go.
- R5. No retry, no longer wait, no new dependency, no change of the app.
- R6. The jobs of one run fit on 20 machines.

### Acceptance criteria of pull request 1

- AC1. **The parts are the whole.** `test_every_test_is_in_one_part_one_of_a_new_file_too` in `api/tests/test_all_parts.py` deals out all test files and one that does not exist yet into 1, 2, 3 and 4 parts: every test is in exactly one. Covers R3.
- AC2. **A part that did not do its work is red.** `test_a_part_that_is_missing_or_ran_less_is_red` compares names, never counts, in 10 cases: each part missing; two parts with one number; a file that no part ran; a test run twice; a test lost in a green part; a part that knew of fewer tests; a kind that left out a second file; a run that found no test at all. Covers R2, R3.
- AC3. **A skipped test has not run.** `test_each_part_writes_down_what_it_knew_of_and_what_truly_ran` starts pytest on a small set with a skipped test, with and without workers. Covers R2.
- AC4. **The last job cannot be forgotten.** `test_the_last_job_needs_every_other_one_and_always_runs` reads `ci.yml`: "All checks" names every other job in `needs`, has `always()`, and no job has `continue-on-error`. `test_a_job_that_did_not_succeed_is_red` (failure, cancelled, skipped, empty) and `test_the_two_other_days_run_before_a_merge_and_not_after_it`. Covers R2.
- AC5. **The closer look finds the same.** The whole run and the four parts report the same places, new and old ones, and try the same odd values at the same fields. Tried on today's tests: 191 places in both, the same ones. With U2 it is 190, and the one that goes is explained below. By hand, as under "The commands". Covers R1.
- AC6. **The package check is the same and stricter.** The rehearsal ends with exit code 0 and prints the same different lines as before. The installation itself starts as a customer has it, with nothing compiled. A changed installed file is refused, also when it keeps its size and time (table of slips); today the check signs it along. Covers R1.
- AC7. **One test changes, and nothing in it is lost.** See "The one existing test that changes". Covers R1.
- AC8. Every slip under "Slips to make on purpose" makes the named check fail.
- AC9. On GitHub, before the merge, all on the final commit: three whole runs, and one cancelled by hand that leaves "All checks" red with the names of the cancelled jobs. See "On GitHub". Covers R2.

### Scope boundaries

- Not in this work: tests that could go (item 112), settings on GitHub, a paid plan, larger machines.
- The slowest single tests stay as they are. Their time is the program's own work over 1,212 submissions.

---

## Planning Contract

### Order, and what a whole run takes after each pull request

| | Pull request | Jobs | Typical | 9 in 10 | Under 5:00 |
| --- | --- | --- | --- | --- | --- |
| | Today (measured: 11:49) | 8 | 13:00 | 15:03 | 0% |
| 1 | The package check starts compiled after the installation and measures once; the closer look in four parts; "All checks" | 11 | 11:12 | 12:46 | 0% |
| 2 | The other Python tests in three parts each; small checks in a job of their own | 18 | 8:45 | 11:16 | 0% |
| 3 | The package check in four parts on two machines | 19 | 6:59 | 9:05 | 1% |
| 4 | The browser tests in four parts; small checks beside "Web app"; set-up side by side | 20 | 5:17 | 6:20 | 34% |
| 5 | The security review starts after the audit. Can be left out | 20 | 4:33 | 4:53 | 94% |

Each one is felt. With 3 before 2, it would not be: 11:00 after it. The refactor step for customer installations begins after pull request 3. Typical figures count the two jobs of "Workbench security", which take machines at the same moment.

### Key technical decisions

- KTD1. **What is divided writes down what it did, and the last job compares.** Each part leaves a small file: which part it was, the names of all tests it knew of, and of those that ran. `scripts/ci/all_parts.py` is red unless the parts together ran every name once and the closer look had the tests of the ordinary run less the one file it leaves out today. Nothing is compared with a saved list, which would grow old unnoticed.
- KTD2. **`always()` and an own look at each result.** Without `always()`, GitHub skips a job whose `needs` failed, and shows a skipped job like a green one. The last job reads `toJSON(needs)`: every result has to be `success`; for `another-day` after a merge it has to be `skipped`.
- KTD3. **The closer look goes by whole files.** Which test of a file comes first decides what is sent again. Only the three files above 50 seconds are dealt out test by test, or the one worker that has such a file holds up its part. Each part starts with its heaviest file. The table of seconds in `api/tests/parts.py` serves the balance alone: a missing or old number costs time, never a test.
- KTD4. **The package check starts compiled only after the installation.** The refused installation, the refused job, the first look and the installation itself start as a customer has them, with nothing compiled. After that the app is compiled once, outside the installed files (`-X pycache_prefix`), because every start checks their digests. The compiled copies are checked by content (`CHECKED_HASH`). Python by itself looks only at size and time, and would run a changed file from its older copy when both are kept. A start takes 1.1 instead of 2.4 seconds on a MacBook.
- KTD5. **The package check measures the installed files once.** This is the check's own work and not the app's. To sign its synthetic approval, the check measured all installed files at every start, and so signed along whatever had changed in between. Now it measures them once, after unpacking, and every later start has to match. The app still measures itself at every start, unchanged.
- KTD6. **The lifetime of 20 seconds in the three expiry cases stays.** It was set so that a slow machine still reaches the boundary under test. With two rehearsals side by side, deliberately slowed down to GitHub's speed (1.6 to 1.8 times slower), 16.7 to 18.2 of the 20 seconds were left.
- KTD7. **Not divided further:** 20 jobs is the most. With 21, one waits for a machine and the typical run takes over 5:10.
- KTD8. **Files of pull request 1:** `.github/workflows/ci.yml`, `scripts/ci/all_parts.py` (new), `scripts/test-databricks.py`, `api/tests/parts.py` (new), `api/tests/test_all_parts.py` (new), `api/tests/conftest.py` (two lines), `api/tests/test_triage_scoring_depth.py`, `api/tests/closer_look/old_places.txt` (one line less), `AGENTS.md` (one line) and this plan.
- KTD9. **One in twenty now counts for each part.** Some tests do not bear that their requests are sent again, so the closer look allows ordinary failing tests up to one in twenty. That is not looser than today: if no part has more, the whole has not more either, and one part with more is now red where the whole would have been green. The same holds for "hardly a request was sent again". Seen in the four parts: at most 11 of 1,242.

### The one existing test that changes

`test_the_assistants_draft_goes_through_the_usual_decision_and_approval` in `api/tests/test_triage_scoring_depth.py`.

- **Before:** The test let the assistant's reply run inside the request. In the closer look a request is sent several times more, and each time the reply ran again: 28 of its 33 seconds. It would hold up its part by half a minute on GitHub (by the model, about ten more runs in a hundred would then take over 5:00).
- **Now:** The reply comes after the answer, as in the app, and the test asks for it with one line. The test next door in `test_draft_changes.py` does it this way already. It takes 6 seconds.
- **Assertions, all unchanged:** a conversation can be started; start and message answer 201; the reply is the model's, its rule undecided, its settings as proposed; the replay covers the closed history and is done; the attached file is listed and was read by the model; no current score has changed; the version is a draft; submitting it is refused with "undecided"; decision, submission and approval by a second person answer 200; the manager may read and may not write.
- **The closer look still sends its odd values** to `POST /api/triage/assistant/messages`, in this test and in the next one. What was seen only there, a reply to an odd text, gets a test by name: `test_the_assistant_replies_to_a_text_of_any_shape`, five cases (60, 300, 3,000 and 20,000 letters, only spaces). Each is refused with 422, or kept word for word and answered. That is more than "no server error". The replay is given the versions and never the text; it is left out in the five cases and run in the test above.
- **One line of `old_places.txt` goes,** because the test no longer does inside the request what the app does after it. The list is written anew with its own command; with the old list the ordinary run would be red.

### To name to the owner before the merge

For pull request 1:

- **One existing test changes:** the one above. All its assertions stay.
- **32 new tests:** 27 for the division and the last job, 5 for odd texts to the assistant. The ordinary run then has 5,389.
- **One line less in `api/tests/closer_look/old_places.txt`,** 206 instead of 207.
- **One new line in `AGENTS.md`:** how to run one part of the closer look at a desk.
- **New names of jobs:** "Closer look at the API's requests (1/4)" to "(4/4)" in the place of one, and "All checks" as the last. A run has 11 jobs instead of 8.
- **A skipped test turns the run red from now on.** Whoever wants to leave out a test has to take it out, and that is seen in the review.
- **A new job in `ci.yml` has to be named in "All checks",** or a test fails.
- **A run that is cancelled, by hand or by a newer push, ends with a red "All checks".** Until now it only showed as cancelled.
- **The package check refuses a changed installed file.** Until now it signed it along.


### Pull requests 2 to 5, in outline

Each is shown like the first: planted failures on the Mac, three whole runs on the final commit.

**2. The other Python tests in three parts each.** About 45 lines outside the tests, 115 of workflow.
- Ordinary, Saturday and December 31: every third test, by `PART`. Tried: 1,786, 1,786 and 1,785 pass, and backwards in halves as well, so no test needs its neighbour. The longest worker of a part has 46 to 53 seconds of work where 45 would be even.
- The end-of-run rules move to the last job, on what all parts wrote down: both known Saturday failures happened; nothing was left out; no line of `old_places.txt` is gone, for which the ordinary parts write down a digest of each place. A missing part is red. The log still does not say where a place is.
- Lint, types, the head of the migrations, the accuracy report and the bill of materials become the job "Small checks". The recorded summary goes to a browser part in pull request 4 and stays with the small checks until then.
- Python's garbage collection runs less often in the test processes and in the seed of the browser tests: `gc.collect(); gc.freeze(); gc.set_threshold(100_000, 50, 1000)` in `api/tests/conftest.py` and the seed command of `scripts/ci/browser-tests.sh`. 9 percent less work. The app, and the app as the package check starts it, keep their setting. A test could no longer notice something that shows only while the collector runs often, such as an object kept alive by a cycle. No test looks for that today.
- The tests' own database no longer waits for the disk: `fsync` off on GitHub's throwaway database, one line per job, in this change from the start. The package check's database runs so already. On the MacBook a setting with the same effect brought nothing (56.9 and 56.7 seconds); what GitHub's disks give shows the test step of the four closer-look parts, whose division stays the same, in the three runs of pull request 1 and the three of this one. About 9 percent is the garbage collection, what goes beyond it is the disk. The figures in this plan do not count on it.
- `test_the_workflow_runs_every_day_there_is` learns the parts.

**3. The package check in four parts.** One pull request, two commits, the first only moves lines. Counted with the moved ones about 410 lines outside the tests, 27 of workflow; 131 of the 345 in `scripts/test-databricks.py` are new, 92 only moved. The owner is asked for the larger review.
- Parts: installation and intake; property review; commercial auto review; recovery and revocation. Two machines with two rehearsals each, every one with its own database, port and folders. `test-databricks.py <archive>` still runs all four in one go, from the same list of steps. The part with the installation starts as a customer has it, as in pull request 1; the other three compile first.
- A part first makes what it does not find: the accounts, a submission with a follow-up, both emails removed again. Before the recovery, one accepted review of each line and three of the refusals.
- **Each part writes down what stands at its beginning and end:** tables with rows, words of the fixed lists in them, roles, grants, journal entries, kinds of stored files. The last job is red when a part began with less than the one before it ended with, or when the digests of the installed files differ or are missing. Nobody is signed in at any of these moments, because sessions live in the stopped server. Tried: 52 kinds after the intake, 54 before the reviews; 187 and 179 after them, 190 before the recovery; one digest in all four. Compared once with the whole path, nothing that it has at these moments is missing. The first draft failed this rule and was corrected.
- Slips tried against the real records, each red: a new kind of record made only in the intake; one made only in a review; a role missing before the recovery; other files in one part; each part missing.
- All four parts at once and the whole path in one go: exit code 0, and the same different lines as before.

**4. The browser tests in four parts.** About 45 lines outside the tests, 90 of workflow.
- `--shard` with weights, so that the last part, which also has the four sets that move the day or the settings, gets fewer of the rest. No list of files. Each part writes down its tests; the last job compares them with Playwright's own list.
- The names stay "Browser tests (1/4)" and so on. The count of red and unsteady browser runs until January 4 counts runs and not jobs: a run with one red part is one. If this comes before January 4, the count gets a line with the commit, because there are four starts of the app instead of two.
- The small checks move into "Web app". Database, packages and browser are fetched side by side. The book is seeded while the test workers start: 24 to 17 seconds here, with the wider collection. A failed seed has to fail every test.

**5. The security review after the audit.** 5 lines in `.github/workflows/security.yml`: the job `cso` gets `needs: dependencies` and `if: ${{ !cancelled() }}`. **The owner is told by name: this result comes about 25 seconds later than today.**
- A red audit does not leave the review out. "Workbench security" stays red when either is red.
- The online copy is still published only when both passed: `publish` in `review-link.yml` needs the whole of it and has no status function. In all 23 past runs it was published only with both green. A test reads both files. In the runs on the final commit the review has to have run whichever way the audit ended. The reverse case rests on GitHub's rule for `needs` and on the test.

**For the owner's decision, by itself: the browser tests on Azure at night and not after every merge.** One job, `verify` in `review-link.yml`, runs on a schedule for the newest `main`. Nothing changes in the figures above, since that run is not CI's; after a merge it frees one machine for about half an hour. What only shows on Azure would be noticed the next morning and no longer about an hour after the merge. At present the job rests.

### What a later person meets

- **A test fails only in a part:** run `PART=2/4 SEND_AGAIN=1 uv run pytest …` as the job shows it. Without `PART` everything runs, as before.
- **"… tests ran in no part or twice":** two parts did not deal out the same list. Look for a test whose name changes from start to start.
- **A run stands still until its limit of 20 minutes:** a test ended its own process. pytest-xdist 3.8.0 then hands out finished files again and waits for ever, in one piece as in parts (table of slips). The same command with `--max-worker-restart=0` ends at once and names the test.
- **A new job in `ci.yml`:** AC4 fails until "All checks" names it.
- **One part is always the slowest:** put its heavy file into the table in `parts.py`.

### Recommendation for the owner, not part of the change

After a week without a false alarm, and after the first real red run has shown "All checks" red, make "All checks", "Dependency audit" and "Application security review" required on `main`, with "Require branches to be up to date before merging". One name is enough for CI from then on.

---

## Implementation Units (pull request 1)

### U1. The package check starts compiled and measures once
- **Files:** `scripts/test-databricks.py`. **Covers:** R1, R5; KTD4 to KTD6.
- **Approach:** Apply the draft. The compile step comes after the first finished installation. `installed()` keeps source, packages and platform of the first measurement; everything else of the approval is made at every start, as before.
- **Verification:** AC6, and the three slips in the package check.

### U2. The long test asks for its reply
- **Files:** `api/tests/test_triage_scoring_depth.py`, `api/tests/closer_look/old_places.txt`. **Covers:** R1; AC7.
- **Verification:** `uv run pytest api/tests/test_triage_scoring_depth.py`, and the same with `SEND_AGAIN=1` for the whole set in U3.

### U3. The closer look in four parts
- **Files:** `api/tests/parts.py`, `api/tests/conftest.py`, `.github/workflows/ci.yml`. **Covers:** R3; KTD1, KTD3.
- **Approach:** `conftest.py` registers the plugin. `PART` says which part, `PART_RECORD` where to write. `overwrite: true` at the upload, so that a repeated job replaces its file.
- **Verification:** AC1, AC3, AC5.

### U4. "All checks"
- **Files:** `scripts/ci/all_parts.py`, `api/tests/test_all_parts.py`, `.github/workflows/ci.yml`, `AGENTS.md`. **Depends on:** U3. **Covers:** R2; KTD2.
- **Verification:** AC2, AC4.

---

## Verification Contract

### The commands

| When | Command | Expected |
| --- | --- | --- |
| After U1 | `python3 -I -u scripts/test-databricks.py "$ARCHIVE"` before and after the change | Exit code 0; 89 different lines, none new, none missing, once times and digests are taken out |
| After U4 | `uv run pytest api/tests/test_all_parts.py` | 27 pass |
| After U2 | `TESTS_STAND_ON=2026-12-16T12:00 CLOSER_LOOK=write uv run pytest -n 4 --dist loadfile` | `old_places.txt` has 206 lines instead of 207 |
| After U4 | The closer look, whole and as `PART=1/4` to `4/4` with `PART_RECORD`, two at a time | 1,242 + 1,366 + 1,322 + 1,439 = 5,369 tests, 61 to 68 seconds each; exit code 0 each; no new place |
| After U4 | The ordinary run with `PART_RECORD`, then `scripts/ci/all_parts.py` on the five files | 5,389 tests: the 5,357 of today, 27 for the division and 5 for the odd texts. The closer look has the same less the 20 of the file it leaves out. "Every job ran and ended well." |
| Before the pull request | `make check`, `uv run python scripts/ci/comment-policy.py` | No complaint |

### Slips to make on purpose

Each in a copy on the Mac, undone afterwards. No version with a planted failure is uploaded.

| Slip in the package check | What happens |
| --- | --- |
| One byte more in `api/app/clock.py` of the installed app, between two commands | The next command is refused: "Missing, expired or mismatched independent approvals". The rehearsal ends with exit code 1. Today it is taken |
| The same file changed, its size and time kept | Refused in the same way, whichever kind of compiled copy there is: the app's own measurement reads the file and not the copy |
| The file that holds this measurement, `api/app/assurance.py`, changed, its size and time kept | Refused as well. With Python's own kind of copy the old text of the file still ran until then. Checked by content, the changed text runs, as without any copy. This is why the copies are checked by content |

The command of each part, as the workflow has it, with a planted failure:

| Where | Planted | The command | `all_parts.py` with the real files of the other parts |
| --- | --- | --- | --- |
| Closer look 1/4 | A route that breaks on a number of 11 digits | Exit code 1, names the route and the value | Red: "closer-look: failure", "of its parts only … left word" |
| Closer look 2/4 | A route that breaks on a text of 20,000 letters | The same | The same |
| Closer look 3/4 | A route that breaks on the first day there is | The same | The same |
| Closer look 4/4 | The set-up of 48 tests breaks | Exit code 1, "This run says nothing" | The same |
| Ordinary run | A test fails | Exit code 1, 5,388 of 5,389 pass | Red: "api: failure" |
| Closer look 4/4 | One ordinary test fails | Exit code 0, as today: within one in twenty | Green |

`all_parts.py` is also red when the file of a part is missing although its job was green, and it is green with all five files and every job well.

| Slip in the division or the last job | What happens |
| --- | --- |
| The file of one part deleted; of all four; of the ordinary run | "of its parts only … left word" |
| A test file taken out of a part; a test in two parts | "… tests ran in no part or twice, as …" |
| The ordinary run finds no test | "it did not have the tests of the ordinary run". The first draft was green here |
| A test marked as skipped | It is in no part. The first draft counted it as run |
| Results as of a run cancelled by hand; of a skipped "Web app"; of another day that ran after a merge | Red with the name of each job: "browser: cancelled", "web: skipped", "another-day: success" |
| `always()` taken out, a job taken out of `needs`, `continue-on-error` added | AC4 |
| The assistant fails on a text above 1,000 letters | The case of 3,000 letters |

**A test that ends its own process** can make the run stand still, and this was so before. Tried with the undivided closer look of `513c401b`, with part 3, and with twelve tiny files and pytest-xdist 3.8.0 alone: each stood still. On GitHub the limit of 20 minutes then ends the job, and "All checks" is red, because the job did not succeed and its file is missing. Nothing is lost by it but time, and this change leaves it as it is.

### On GitHub

Nothing is uploaded without the owner's yes, and only the final, tested and reviewed commit is.

| Pull request | On the final commit | What it shows |
| --- | --- | --- |
| 1 | Three whole runs | The times of each part, the waits, the handing over of the files, the number of tests side by side with the last run of `main` |
| 1 | One run cancelled by hand while some jobs are done and others are not | "All checks" is red and names the cancelled ones |
| 1, after the merge | The run of `main` | The two other days are skipped, as they have to be, and "All checks" is green |
| 2 to 4 | Three whole runs each | The same as in the first row; in 2 what the disk setting brings, in 3 the seconds left in the expiry cases, which the log then prints |
| 5 | Three runs | The review runs after the audit, whichever way the audit ended |

**One thing then remains unproven on GitHub:** that a job that *failed* reaches "All checks" as a failure. Cancelled and skipped ones go the same way and are shown. If it did not work, a run would have a red job beside a green "All checks". GitHub marks such a run as failed all the same, so nothing is hidden meanwhile. With every red run the two are compared, and "All checks" becomes a required check only after a real red run has shown it red.

A red run is reported with its test and not repeated until the cause is known.

### The 20 runs of the finished version

- **Start:** On one commit, `gh run rerun` for the CI run and the security run together, the next pair only when both have ended. Ten in the afternoon and ten in the evening. About two hours. No merge meanwhile.
- **Read:** For each attempt, `gh api repos/{owner}/{repo}/actions/runs/<id>/attempts/<n>` gives `run_started_at`; its jobs give the last `completed_at`. The difference counts, waiting and "All checks" included.
- **Report:** typical, 9 in 10, slowest; how many under 5:00, at least 18; the number of tests of each kind beside today's; every red run by name.
- After that, the next 20 ordinary runs are read in the same way, with those named that had another run beside them.

### The reserve

There is none in the figures: if the 20 runs come out 10 percent slower, 61 percent are under 5:00. What may still help is already in pull request 2: with 10 seconds less for each Python job, from the database that does not wait for the disk, the model says 79 percent in that case. If the 20 runs miss the goal, then in this order:

1. **The parts are dealt out anew with GitHub's own seconds** in the table of `parts.py`. A gain is not promised.
2. **The honest number is reported.** What would then reach the goal is the owner's decision: with 40 machines at once and everything cut finer, 94 percent, even 10 percent slower.

---

## Definition of Done

- **Pull request 1:** AC1 to AC8 hold, and the report names each run with its result. The commit holds only the files of KTD8. Before the merge AC9 holds.
- **The whole:** the 20 runs are reported. No existing check is gone, and the added tests are named.

**To undo it:** each pull request can be reverted by itself, the latest first. None touches the app or data. If "All checks" was made a required check, the owner takes it off that list first.
