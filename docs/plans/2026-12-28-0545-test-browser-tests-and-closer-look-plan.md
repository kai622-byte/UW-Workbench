---
title: Browser tests and a closer look before every merge - Plan
type: test
date: 2026-12-28
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Browser tests and a closer look before every merge - Plan

## Goal Capsule

- **Objective:** Faults of a kind that this project has already had, and that were found by a person or after a merge, stop a pull request on GitHub before the merge.
- **Means:** Two new kinds of job beside the existing ones. The browser tests run on the pull request's own version in two halves (KTD1). Every request of the API's tests is looked at and sent again in other ways (KTD4). A browser test that takes a submission which was there before it is refused (KTD7).
- **Authority:** `AGENTS.md`, then this plan. Facts were read from commit `4ee48b39e84494bde833b29489f9044b64fe9e52`. The whole change was drafted and run outside the checkout.
- **Stop conditions:** Stop and report when a file outside the list in KTD11 needs a change, when a repair of the app seems necessary, when a browser test is unsteady, when the list of places comes out differently on two runs of the same version, or when lines outside the test folders exceed 200 (today 145).
- **Execution profile:** One coding session makes two commits and uploads nothing. The coordinator supplies the draft as two patches, one per commit, and decides on review. The upload needs the owner's agreement. Then follows the step "Between the pull request and the merge", which is the coordinator's.

---

## Product Contract

### Summary

GitHub gets three more jobs: "Closer look at the API's requests", "Browser tests (1/2)" and "Browser tests (2/2)". The ordinary API tests also look at every statement they send to the database. Two lists hold what is there today, and they only get shorter. The app is not touched.

### Problem Frame

- The browser tests in `web/e2e` run only after a merge, against a copy of the app on Azure, and only if the build before them succeeds. Changes have been merged that broke them.
- Queries that did not name the company, and decisions that a second click recorded anew, were found by people reading code. Each was repaired. Nothing stops the next one.
- A browser test that takes "the first submission in the list" works until the sample book changes or another test uses that submission up. Such tests have been repaired one at a time.

### Requirements

**Browser tests**

- R1. Before every merge, all browser tests run on the pull request's version of the app, on a database made for that run, in two halves side by side.
- R2. A test that leaves itself out, or passes only on its second try, makes the run red and is named.
- R3. One command does the same on a developer's computer, without touching that workspace's own database or ports.

**The closer look**

- R4. Every statement that the API's tests cause is checked: it names the company, it says what it does with rows that a person took away, it is not asked again for every row of the book, and no request asks thousands of questions.
- R5. The requests of the API's tests are sent again: each value of each route once with odd values in its place, and each route up to five times unchanged. No answer is a server error. The second of two equal requests moves no recorded time and writes no rows anew.
- R13. The job that sends the requests again is green only if it looked. A test file that cannot be read, a worker that is lost, a run that ends early or runs no test, and more failed tests than sending again explains are each red, and the log says that the run says nothing.

**A browser test makes its own submission**

- R6. A test that opens a submission which was there before the test began makes the run red. The message names the test and says what to do. Opening or counting the list of submissions is allowed.
- R7. If the check cannot see what the tests asked for, the run is red.

**The two lists**

- R8. What is there today does not make a run red. Something new does.
- R9. A list only gets shorter. GitHub refuses a longer one. After code has moved, the list can be written anew on any day of the week.
- R10. The list of places in the code does not spell them out, and neither does the public log. A developer sees the place, the line and the remedy on their own computer.

**Everything else**

- R11. The new jobs need no secret and no paid model. They work for a pull request from a fork and for the push after a merge.
- R12. A merge waits no longer than today: the new jobs end before the slowest of today's, and "API and generator" grows by less than half a minute.

### Acceptance criteria

"The whole set" is `uv run pytest -n 4 --dist loadfile`: 5,227 tests, 48 of them new.

- AC1. Both halves pass on this commit's app: 64 and 67 tests, 131 together, none skipped, none on a second try. `portfolio-links.spec.ts` fails if it could press 100 numbers or fewer (today 172 on six views), so an empty page is no success. Covers R1.
- AC2. The halves pass on other days too. This was tried and needs no repeat: Friday, January 1, 2027; Saturday, January 2; the evening of Friday, January 8, when UTC is already on Saturday; Wednesday, January 13. Covers R1.
- AC3. Between the pull request and the merge, not in the coding session: on GitHub, each half and the closer look run three times on the final commit, all green, and end before the slowest of the other jobs. A test that is red or "flaky" in one of them is repaired or named. No retry is added, no wait made longer, no test skipped. Covers R1, R2, R12.
- AC4. In `web/src/browser-tests.test.ts`, `a test that leaves itself out fails the run; one whose turn never came does not`. Covers R2.
- AC5. In `api/tests/closer_look/test_closer_look.py`, `test_a_planted_statement_is_found` and `test_a_right_statement_is_left_alone`. The cases differ in what matters: read, change and delete; one table and several; two tables compared only with each other, or only with the table of companies; the company missing in an inner query only; joined by a key, and joined by something that is no key. Covers R4.
- AC6. In the same file, `test_a_planted_route_is_found`: a route with a field that breaks on a long number, and one that moves a time on the second click, are both named by route and field. A second route, which keeps the first time, is not named. Covers R5.
- AC7. In the same file, `test_a_fingerprint_stays_when_code_moves_and_does_not_cover_one_more_query`: the same query on another line is old, one more query in the same function is exactly one new place, and so is the same function asking another table. Covers R8.
- AC8. `test_a_new_place_is_named_to_us_and_not_in_a_public_log`: on a developer's computer, file, line and remedy. In a public log, only the number and the command, without file, function, table, rule or fingerprint. Covers R10.
- AC9. Which run speaks for every place. Covers R8, R9.
  - `test_a_run_of_some_tests_neither_shortens_the_list_nor_asks_for_it` starts pytest on a small set of tests with a copy of the list, with `--deselect`, `-k`, `--ignore` and one file, each through `PYTEST_ADDOPTS`. The same set run whole asks for lines to be taken out; run in part, it does not, and it refuses to write.
  - `test_a_run_that_was_stopped_does_not_shorten_the_list`: the same for a run that was interrupted.
  - `test_a_run_of_some_tests_is_no_run_of_every_test`, `test_only_a_whole_run_says_that_a_place_is_gone` and `test_the_list_is_written_on_a_weekday_of_the_tests_own_week`.
- AC10. The whole set passes on a weekday. Standing on Saturday, December 19, 12:00, exactly the two cases of `test_reassignment_withholds_entire_follow_up` fail, and the closer look says nothing. Covers R4, R8.
- AC11. In `web/src/browser-tests.test.ts`, a test that opens a seeded submission, one that only reads it through the API, and one that makes its own **and** takes another are each named. A test that makes its own is left alone, and the next test that takes over that same submission is named. Covers R6.
- AC12. In the same file, an empty log, a log in another form, no submission in the database, and a log or database that fails once in the middle each make the run red. Covers R7.
- AC13. `scripts/ci/lists-only-shrink.sh` passes for an unchanged and a shorter list, and fails for one line more in either list, for a list that has vanished, and for a branch it cannot find. Covers R9.
- AC14. Each check fails on an old version with a known fault, and on that fault (table under Verification Contract). Covers R1, R4, R5, R6.
- AC15. The two new jobs in `.github/workflows/ci.yml` contain no `secrets.` and no model key. Covers R11.
- AC16. Each slip under Verification Contract makes the named check fail.
- AC17. `test_the_second_run_is_green_only_if_it_looked` starts pytest nine times on a small set of tests with `SEND_AGAIN=1` and reads the exit code and the log. Green: one failed test in 42. Red: five in 46, a file that cannot be imported (with and without workers), a lost worker, a stopped run, a set-up that fails for every test, an internal error, and no test at all. Covers R13.

### Scope Boundaries

- No change to the app, to the sample book, to an existing job's steps other than the one new step in "Web app", or to a dependency. If a check finds a fault in the app, name it to the coordinator with the steps that show it, and leave it on the list.
- **Not here:** the whole set on other days, which is a separate change. The two weekend tests, which another change repairs. Settings on GitHub: see Recommendations.

---

## Planning Contract

### Key Technical Decisions

**Browser tests**

- KTD1. **Only the two parts that try the whole app.** (session-settled: user-directed — chosen over the wider set of checks from the design of December 27, 2026: the owner decided "Only the two that try the whole app".) The rule for new browser tests joins them, because it lives in the same job.
- KTD2. **One script, `scripts/ci/browser-tests.sh`, on GitHub and at the desk.** It makes a database, seeds it, builds the web app, starts API and web app, and runs `1/2`, `2/2` or everything. It sets every setting itself, so no workspace's `.env` reaches it. The database is dropped first, so its name has to end in `_browser`. Tests that move the day or the score settings run after the last half, one group after the other, in the order that `web/playwright.config.ts` gives.
- KTD3. **The second try stays, and decides nothing.** `web/playwright.config.ts` already repeats a failed test once. With `--fail-on-flaky-tests`, a test that passes on the second try is still red, and the log calls it "flaky". That tells an unsteady test from a broken one.

**The closer look**

- KTD4. **A pytest plugin in `api/tests/closer_look/`, not a list of routes or queries.** What a test reaches is covered, so a new route is covered by its first test. Statements are checked in the ordinary run. Sending again disturbs some tests that count calls, so it is a job of its own: there, only what the closer look finds decides (KTD12).
- KTD5. **`conftest.py` keeps one `pytest_configure`.** The plugin is registered in the last lines of the existing function, after the clock of the fixed week has started. A second function of that name would replace the first, and the tests would run on the real date.
- KTD6. **The list of places holds fingerprints.** (session-settled: user-directed — chosen over writing the places out: the coordinator asked for the cheapest form that does not spell them out.)
  - A fingerprint is 16 characters made from the rule, the file, the function, the table and a running number: first query, second query and so on. For a request it is the route and the field.
  - A function may move within its file and get new lines. One more query in a listed function is new. The message then shows all lines of that function, because it is not known which is new.
  - A function that is renamed or moves to another file counts as new. The list is then written anew and stays as long as it was.
  - **This is no secret.** The code is public, and whoever runs the check gets the places. The form only avoids a list that points at them.
- KTD7. **The API's own log says which submission a test asked for.** However a test comes by a submission (first row, name, search, helper), the browser asks the API for it by its id. `web/e2e/own-submission.ts` reads the ids after each test and compares them with the submissions that were in the database before it. A check that reads the test's source would have to know every way of writing it.
- KTD8. **The line runs between the list and one submission.** `/api/submissions?…` names no submission, so a test may open the list, search it and count it. `/api/submissions/<id>` names one.
- KTD9. **Which run may shorten a list.** The table is the whole rule:

| Run | Asks to take a line out? | May write the list? |
| --- | --- | --- |
| Whole set, every test passed | Yes: "… on the list are gone" | Yes, the lines of statements |
| Whole set on a Saturday or Sunday, as it is | No, because the two known cases fail and stop early | No |
| Whole set on any day, standing on a weekday of the tests' own week | Yes | Yes |
| Any test failed, a worker was lost, a file could not be read, the run was stopped | No | No |
| Some files, `-k`, `-m`, `--lf`, `--deselect`, `--ignore` | No | No |
| `SEND_AGAIN=1`, whole set, on any day | No, because disturbed tests stop early | Yes, the lines of requests |
| Browser tests | Yes: a listed test that passed without taking a submission, or no longer has that name | By hand, one line per test in `web/e2e/old-cases.txt` |

Every message that speaks of writing the list names the command that works on every day of the week: `TESTS_STAND_ON=2026-12-16T12:00 CLOSER_LOOK=write uv run pytest -n 4 --dist loadfile`, with `SEND_AGAIN=1` for the lines of requests. The day is a constant beside the messages, because the plugin cannot read `WEEK` from `conftest.py`. A test fails if it is no weekday of that week.

- KTD10. **GitHub compares lengths, not lines.** `scripts/ci/lists-only-shrink.sh` runs in "Web app", which already has the whole history. A test may get a better name, and a function may move.
- KTD11. **Files.** First commit: `api/tests/closer_look/` (new: `__init__.py`, `found.py`, `statements.py`, `sent_again.py`, `test_closer_look.py`, `old_places.txt`), `api/tests/conftest.py`, `scripts/ci/lists-only-shrink.sh` (new), `.github/workflows/ci.yml` (job "Closer look at the API's requests", one step in "Web app"). Second commit: `scripts/ci/browser-tests.sh` (new), `web/e2e/none-left-out.ts`, `web/e2e/own-submission.ts`, `web/e2e/old-cases.txt`, `web/e2e/portfolio-links.spec.ts` (all new), `web/e2e/start-page.spec.ts` (one line), `web/src/browser-tests.test.ts` (new), `.github/workflows/ci.yml` (job "Browser tests"), `AGENTS.md`, `README.md` and this plan.
- KTD12. **The job replaces one exit code only.** Pytest ends with a code of its own for failed tests, a stopped run, an internal error, a wrong command and no test at all. The closer look turns "some tests failed" into green when it found nothing, and leaves every other code alone. Two more cases hide behind "some tests failed", because a run with workers goes on: it leaves out a test file that it cannot import, and it loses what a dead worker had found. Both are counted where they happen, and make the run red.

### Size

| Outside the test folders | Lines added |
| --- | --- |
| `.github/workflows/ci.yml` | 79 |
| `scripts/ci/browser-tests.sh` | 43 |
| `scripts/ci/lists-only-shrink.sh` | 18 |
| `AGENTS.md`, `README.md` | 5 |
| **Together** | **145** of 200 |

One pull request is enough. If it has to be split, the second commit is the second pull request.

### What the new jobs need

| | Closer look | Browser tests, each half |
| --- | --- | --- |
| Secret, paid model | None | None. The model keys are set to nothing, and the live services for grades and sanctions are off |
| Network | GitHub's actions, the PostGIS image, Python packages: the same as "API and generator" | The same, and npm packages and Playwright's Chromium: the same as "API and generator" |
| Pull request from a fork | Works | Works |
| Push after the merge | Runs again on `main`. The lists are compared with `main` itself, so that step always passes | Runs again on `main` |

In the pull request that brings the lists in, `main` has none, and the comparison skips them.

### Time

Measured on a MacBook with other work beside it. GitHub's figures are estimates until AC3.

| | On the MacBook | On GitHub |
| --- | --- | --- |
| "API and generator", ordinary run | 162 s without the closer look, 168 s with it. The tests of AC9 and AC17 add about 10 s of work for one of the four workers | About 10 to 25 s more than today's 10 minutes |
| Closer look, sent again | 183 s, against 161 s for the ordinary run beside it. Up to 215 s with more beside it | 7 to 10 minutes |
| Browser tests 1/2 | 106 s, of which 85 s are tests | 4 to 7 minutes |
| Browser tests 2/2 | 175 to 189 s, of which 155 s are tests | 6 to 9 minutes |
| "Restricted Apps package", the slowest today | not run | 9.7 to 10.7 minutes |

The new jobs run beside the others. They should end before the slowest of today's jobs. AC3 checks this. If "API and generator" becomes the slowest by more than half a minute, tell the coordinator.

### How often a job is red without a fault

- **Browser tests:** nine full runs on the MacBook, five on December 28, 2026 and four on other days (AC2). None was red, none needed a second try. On Azure, 8 of the 24 runs whose logs were read had one or two tests that passed only on the second try: `a premises added by hand, removed with a reason and restored` (6 runs), `the names stay where they are; a chosen topic's boxes sit beside its name` (2) and `adjust the endorsements, hand off, record quoted then bound` (1). There the browser and the app were on different computers. Here they are on one. Watch these three in AC3.
- **`start-page.spec.ts`** failed now and then because two links carry the words "Work queue" for a moment. The one changed line names the link in the main menu.
- **On a weekend,** "API and generator" is red as it is today, because of the two known cases (AC10). The three new jobs are not.
- **Closer look:** the same 202 fingerprints on every weekday run. Sending again disturbs 11 to 15 tests, well under the 260 that would stop the run.

### What the checks do not see

State these in the pull request.

- **Closer look:** a row fetched by its id with `Session.get` (`api/tests/access/` checks that another company's record answers 404), SQL written as text, and a route without a test. A query exchanged for another in the same function on the same table. A place among the sent-again requests that was repaired stays on the list until somebody writes the list anew.
- **Browser tests make their own submission:** a test that leans on the sample book only through the list, a count, a broker or another record. A test that ends before the API has answered: the API does not log a request whose page is closed.
- **Browser tests in general:** they run with today's date and no other. The days in AC2 needed no remedy.
- **Lengths:** a list that loses one line and gains another is as long as before. The reviewer sees both lines in the diff.

### What a later person meets

- **A new query without its company:** the run names the line and the condition to add.
- **A listed function renamed or moved to another file:** the run is red on any day, names the function's lines, and prints the command that writes the list anew. That works at a weekend too. The list stays as long as it was.
- **A place put right:** the whole set says that a line is gone, with the same command.
- **A new test that reaches old code for the first time:** the place is as old as the code, but new to the list, and the list may not grow. The place is put right in the same change. A change that may touch only tests does not do that: it names the place to the coordinator, in private, and waits for the answer.
- **A listed browser test renamed or put right:** the run names it. Change or remove its line in `web/e2e/old-cases.txt`.
- **A branch from before the merge:** after its next rebase, a new query or browser test of its own may turn red. It is put right there, not listed.

### Recommendations for the owner, not part of the change

After a week without a false alarm, make "Closer look at the API's requests", "Browser tests (1/2)" and "Browser tests (2/2)" required checks on `main`, with "Require branches to be up to date before merging". Until then a red job does not stop a merge by itself.

### Assumptions

- `main` still stands on the commit above. If it has moved, write the list of places anew (U1) and compare its length with 202: more lines mean that the newer change brought a new place, which is put right or named to the coordinator.

---

## Implementation Units

### U1. The closer look

- **Goal:** Statements are checked in the ordinary run, requests in a job of their own. First commit.
- **Requirements:** R4, R5, R8 to R13; KTD4 to KTD6, KTD9, KTD10, KTD12.
- **Files:** the first commit in KTD11.
- **Approach:** Apply the first patch. In `api/tests/conftest.py` it adds `import sys` and three lines at the end of the existing `pytest_configure` (KTD5). Then write the list with the two commands below, one after the other, on any day of the week. Do not edit it by hand.

```sh
TESTS_STAND_ON=2026-12-16T12:00 CLOSER_LOOK=write uv run pytest -n 4 --dist loadfile
TESTS_STAND_ON=2026-12-16T12:00 CLOSER_LOOK=write SEND_AGAIN=1 uv run pytest -n 4 --dist loadfile
```

- **Test scenarios:** AC5 to AC10, AC13, AC17.
- **Verification:** The file has 191 lines that begin with `look` and 11 that begin with `again`, and equals the one in the draft. Both commands without `CLOSER_LOOK=write` end with exit code 0.

### U2. The browser tests before the merge

- **Goal:** Two jobs run the browser tests, and a test that takes somebody else's submission is refused. Second commit.
- **Requirements:** R1 to R3, R6 to R12; KTD2, KTD3, KTD7, KTD8.
- **Dependencies:** U1, for the comparison of the lists.
- **Files:** the second commit in KTD11.
- **Approach:** Apply the second patch. The three reporters are given on the command line in the script. `web/playwright.config.ts` stays as it is, so the runs on Azure do not change. `web/e2e/old-cases.txt` names the 43 of 131 tests that take a submission today, one line each: file, "›", title. `portfolio-links.spec.ts` presses the numbers on six views of the portfolio and compares each with the list that opens.
- **Patterns to follow:** `fileInReview` in `web/e2e/helpers.ts` and the delivery in `web/e2e/ingestion.spec.ts` show how a test makes its own submission.
- **Test scenarios:** AC1, AC4, AC11, AC12.
- **Verification:** Both halves at the desk with exit code 0.

---

## Verification Contract

### The commands

| When | Command | Expected |
| --- | --- | --- |
| After U1 | `uv run pytest api/tests/closer_look` | 48 pass |
| After U1 | `uv run pytest -n 4 --dist loadfile` | 5,227 pass on a weekday, exit code 0 |
| After U1 | The same with `TESTS_STAND_ON=2026-12-19T12:00` | AC10 |
| After U1 | `SEND_AGAIN=1 uv run pytest -n 4 --dist loadfile --tb=no -rN` | 11 to 15 tests fail, exit code 0, no section "closer look" |
| After U2 | `pnpm --dir web test` | All pass, 11 of them in `browser-tests.test.ts` |
| After U2 | `bash scripts/ci/browser-tests.sh 1/2`, then `2/2` | AC1 |
| Before the pull request | `make check`, `uv run shellcheck scripts/ci/*.sh`, `uv run python scripts/ci/comment-policy.py` | No complaint |

Two halves at the same time on one computer need two checkouts, and a port pair and database for each: `BROWSER_API_PORT`, `BROWSER_WEB_PORT`, `BROWSER_DATABASE_URL`.

### Between the pull request and the merge

This is the coordinator's step, after the owner has agreed to the upload. The coding session is over by then.

1. The pull request's first run is run 1. "Re-run jobs" on "Closer look at the API's requests", "Browser tests (1/2)" and "Browser tests (2/2)" gives runs 2 and 3.
2. Write down the minutes of each job in each run, and those of "API and generator" and "Restricted Apps package", and compare them with the table under Time.
3. Read the log of a red run. "flaky" names an unsteady test. If there is one, it goes back to a coding session, or the coordinator decides.
4. Merge only when AC3 holds. A later commit starts the three runs again.

### Old versions with a known fault

Each fault below is repaired. `~1` is the version before the repair. In a copy of the repository, check out the version, add the new files and an empty list, and run the tests named. Each was seen to fail as described.

| Version | Tests | What is named there | After the repair |
| --- | --- | --- | --- |
| `34a55450~1` | `test_portfolio*`, `test_triage*`, `test_assign*`, `test_risk*` | People read without their company, for example in `api/app/portfolio/views.py`, two places | Those are gone at `34a55450` |
| `bdab7f4c~1` | `test_portfolio*` | Rows that a person took away, counted in `api/app/portfolio/book.py`, three queries | Gone at `bdab7f4c` |
| `ca3dc9ea~1` | `test_portfolio*` | One question asked 238 times for one page, for example in `api/app/property/grades.py` | No place of this rule is left today |
| `39c0a165~1`, sent again | `test_followups*`, `test_risk*`, `test_drafts*` | A second click moves `draft.copied_at` | Gone at `39c0a165` |
| `6597e989~1`, sent again | `test_rules*`, `test_config*` | A long number of points on a rule is a server error | Not on today's list |
| `caf095ff~1`, on November 22, 2026, 22:00 UTC | Four browser specs: `risk-depth`, `triage-depth`, `playbook`, `review-link` | 9 of 15 tests fail. The new rule names tests in `risk-depth.spec.ts` that took a submission of the book | The four files pass today |
| `9190c64d~1`, on November 25, 2026, 15:00 UTC | `key-figures`, `handoff` | `in the summary's sentences every number the check matched stands out` left itself out | It runs today |

The old versions are run once, by the coder, for at least one row per check. A day in the past needs a shifted clock for that stack only. The coordinator supplies the scripts. Nobody changes the computer's own clock.

### Slips to make on purpose

Make each in a copy and undo it. Each was tried, and each fails as described.

| Slip | What happens |
| --- | --- |
| One more query without the company in a function that is on the list | Red. The message shows the function's lines and the remedy |
| The same with `GITHUB_ACTIONS=true` | Red: "1 new. This log does not say where." and the command |
| A listed function gets new lines above and inside | Green |
| `pytest_configure` written a second time in `conftest.py` | `test_this_run_counts_from_one_start_and_its_clock_moves` in `api/tests/test_fixed_week.py` fails |
| The plugin is not registered | Two tests in `test_closer_look.py` fail |
| `CLOSER_LOOK=write` with some files, `-k` or `--deselect`, or on a Saturday as it is | "Not written", the reason and the command that works on every day; exit code 1; the list is unchanged |
| The same command standing on a weekday, on a Saturday | The list is written and is the same as on a Monday |
| A listed function is renamed, on a Saturday | Red, with its line and the command. The command changes one line of the list, and the list stays at 202 lines. Then only the two known cases fail |
| `SEND_AGAIN=1` with a test file that imports something that does not exist | Red: "This run says nothing: a test file could not be read" |
| `SEND_AGAIN=1` with a test that ends its worker | Red: "a worker was lost" |
| `SEND_AGAIN=1` with `-k` and a name that no test has | Red with pytest's own code 5: "it ended early or ran no test" |
| `pytest_sessionfinish` sets the code to 0 whenever nothing was found | Five cases in `test_closer_look.py` fail |
| The plugin no longer counts an unreadable file, a lost worker or left-out tests | The cases of that name in `test_closer_look.py` fail |
| A line in the list that no run finds | The whole set is red: "1 on the list are gone" |
| One more line in either list | `lists-only-shrink.sh` is red and names the list |
| A new browser test that opens the first row of the queue | Red, named, with the remedy |
| A new browser test that opens the list and counts rows | Green |
| A browser test that fails first and passes then | Red, called "flaky" |
| A browser test that skips itself | Red, named |
| `API_LOG` names an empty file, or none; the database is not there | Red: "this check saw nothing" |
| A line in `old-cases.txt` for a test that takes no submission | Red: "Take its line out" |
| A database whose name does not end in `_browser` | The script stops before it drops anything |
| The API's port is taken by another program | The script stops after about a minute, prints both logs and says that a port may be taken |

---

## Definition of Done

**The coding session:**

- AC1, AC2 and AC4 to AC17 hold. The report names each run with its result.
- The two commits hold only the files of KTD11. No trial code, scratch database, server or log is left.
- The text for the pull request is ready. It says what the checks do not see, and names no place from the list.

**Before the merge:** AC3 holds, and all checks on the pull request are green on a weekday.

**To undo it:** revert the second commit, the first or both. They touch no code of the app and no data. If only the second goes, take `web/e2e/old-cases.txt` out of `scripts/ci/lists-only-shrink.sh` in the same change, because a list that has vanished is red. If a job was made a required check, the owner takes it off that list first.
