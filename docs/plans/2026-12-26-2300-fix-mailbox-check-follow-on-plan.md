---
title: The mailbox check ends when its emails are triaged - Plan
type: fix
date: 2026-12-26
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The mailbox check ends when its emails are triaged - Plan

## Goal Capsule

- **Objective:** A submission that arrives through the mailbox check has its tier and its score when the check is over.
- **Means:** The check waits until all the work its emails caused is done (KTD1).
- **Authority:** `AGENTS.md`, then this plan. It replaces the plan of item 90. Facts were read from commit `a24331484e0276bafd468656ba9316577d44c2e3`. The whole change was drafted and run outside the checkout.
- **Stop conditions:** Stop and report when a product file other than the two named here has to change, when more than 50 lines that are not tests are added, when the model gets a request it did not get before, or when `origin/main` changes a named file.
- **Execution profile:** One pull request, one coding session, two units in order, one commit each. The coordinator decides when it is reviewed and merged.

---

## Product Contract

### Summary

`python -m app.intake.poll` ends only when its emails are cleared and triaged. It waits at most ten minutes, then names what is unfinished and ends with an error. If follow-on work fails, the submission carries the note that was always meant for it.

### Problem Frame

A new submission needs two jobs after its email is read: clearance, then triage. The check ends after the last email. Python then finishes the jobs already waiting and refuses new ones, so clearance runs and its request for triage is refused. The submission stays at "Cleared" with no tier, no score and no note. This repeats on this commit, for one email and for seven.

### Requirements

- R1. The check ends only when all work its emails caused is done, however many jobs ask for further jobs. This also holds when the check itself failed.
- R2. The wait takes at most 600 seconds in all. At the limit the log names each unfinished job with its submission, then the limit, with the first error if the check had failed. The program ends by force with 1.
- R3. With no work open, the check ends as it does today. A repeating check (`--every`) never waits.
- R4. Follow-on work that fails leaves its note on the submission, also when it fails just after its own save.
- R5. Nothing else moves. No email is read twice, each submission gets one score, and the model gets the same requests. How the server starts and stops does not change, nor do uploads, deliveries, deletions, the daily tick and the seed.
- R6. A lasting test runs the real check as a program of its own to its end. It fails on today's code for the reason above.

### Acceptance criteria

- AC1. The real check, run five times with one email and five times with three, triages every submission, each with one score and no note. Covers R1, R5.
- AC2. Triage is made to hang, and the limit is set to 6 seconds for the trial. The check ends with 1 and the log names the job and its submission. A second check started meanwhile ends with 0 and leaves its email in the mailbox. A third check triages that email. Covers R2.
- AC3. For 1 and for 7 emails, the number and kind of model requests equal those of the old code (13 and 64 with the stand-in). Covers R5.
- AC4. With triage made to fail, the submission carries the note `listener_failed`. Covers R4.
- AC5. The new tests pass. On the old code those marked "fails today" fail. On the final code every slip in the list fails at least one test, except the eight named under "The slips". Covers R1 to R4, R6.
- AC6. Two product files and one test file change, with no more than 50 added lines that are not tests. Covers R5.
- AC7. `make check` passes. On a weekend the two cases of `api/tests/test_followups.py::test_reassignment_withholds_entire_follow_up` may fail, as on the old code. The coordinator decides whether to leave out exactly those two.

### Scope Boundaries

Out: `api/app/main.py` and any change to how the server stops, a job queue, a repair script, `infra/`, and everything that was out in the first brief.

**Known and not fixed here:**

- A restart or a kill of the server in the seconds after an email was read still loses its clearance or triage.
- Ctrl-C on a local server can leave the terminal waiting for work that hangs (first review, point 1).
- With a database pool that keeps only one connection, a second check can start while the first still waits. The reviewer found no email read twice (first review, point 4).
- Two jobs that fail at the same moment on one submission can leave one note instead of two. The activity log keeps both (first review, point 5).
- With `--every`, the check does not always give its lock back, so a later turn can say "another check is still running" although none is.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **The wait is one loop in `api/app/intake/poll.py`.** It looks every tenth of a second whether work is open, against one deadline set at the start. Only the mailbox check waits now, so the separate wait function in `listeners.py`, its parameter and its rounds of waiting are gone. With them goes the need to stand in for the wait in a test.
- KTD2. **`api/app/listeners.py` keeps the open jobs under a public name, `unfinished`.** A job enters it when it is handed over and leaves it when it is done. A job's own save asks for the next job before the first one leaves, so an empty list means that nothing is still to come. The description at the top of the file tells the writer of the next program that ends by itself to wait for this.
- KTD3. **The limit is 600 seconds, and the end is forced.** An ordinary end would wait for a hung job without a limit. The longest wait measured for item 90 was 29 seconds, for 25 emails. The scheduled job is stopped after 1,800 seconds, so 1,200 remain for reading.
- KTD4. **The note is written after the failed session is closed, not rolled back.** After its save a session refuses a rollback, and that is why today's note is lost. Closing keeps the jobs that the failed work had asked for, so they are dropped by hand. These two lines are the ones the reviewer already passed.

**Tried and rejected:** running the follow-on jobs in line inside the check, which would need no wait. Every submission was triaged, but one got 54 scores, and a job that hangs would have no limit. The first plan rejected running a refused job on the spot for the same reason (up to 133 scores).

### What changed against the first try

| | First try, same two files | Now |
| --- | --- | --- |
| Lines added and removed, not tests | 50 and 4 | 41 and 3 |
| Lines of tests | 342 | 194 |

One log line is gone: the check no longer says at the start that it will wait. The limit stands in the last line when it is reached.

---

## Implementation Units

### U1. The mailbox check waits for its follow-on work

**Goal:** The check ends with every submission triaged, or says after 600 seconds what is unfinished.

**Requirements:** R1, R2, R3, R5, R6 (KTD1, KTD2, KTD3)

**Dependencies:** none

**Files:** `api/app/listeners.py`, `api/app/intake/poll.py`, `api/tests/test_follow_on.py` (new)

**Approach:**

1. In `listeners.py`, note each background job in `unfinished` when it is handed over, and only then register its removal for when it is done. The order matters: the other way round, a job that ends at once would stay listed.
2. In `poll.py`, wait when a single check is over, whether it succeeded or failed.
3. At the limit, name the jobs from a copy of the list, because other jobs may end meanwhile. Then log the limit with the first error, and end by force with 1.
4. Describe in `listeners.py` what a program that ends by itself has to do.

**Execution note:** Write the first test before the fix and see it fail with "cleared" instead of "triaged".

**Test scenarios:**

| Test | What it holds | Today |
| --- | --- | --- |
| The real check | A program of its own takes in the standard sample email and ends with 0. The email is processed, the submission is triaged with one score and no note | fails |
| Gives up (four cases) | One job hangs from the start, or a job ends after 300 seconds and asks for two that hang; each once with a check that answers and once with one that fails. The program ends with 1 at 600 seconds. Its error lines name exactly the open jobs and the limit, and the first error is there only if there was one | fails |
| No work left | A check that fails and caused no work ends at once with its own error and never waits | passes, guards R3 |
| Repeating | With a job that hangs, `--every` goes to sleep until its next check | passes, guards R3 |
| Job limit | 600 is below the time limit of the scheduled check in `infra/azure/deploy-review.sh` | fails |

**How "gives up", "no work left" and "repeating" run:** each is a program of its own with the real `main`, the real wait and the real exit. The check, its jobs and the clock are stand-ins, and no database is needed. The clock moves only when the program sleeps, and a little when it is read, so the 600 seconds pass in well under one, and a loop that never sleeps ends too. A program that does not end is killed after 30 seconds, and the test fails.

**Verification:** AC1, AC2, AC3.

### U2. A failed job leaves its note

**Goal:** Follow-on work that fails is noted on the submission wherever in the work it fails.

**Requirements:** R4 (KTD4)

**Dependencies:** none; it follows U1 because both change `api/app/listeners.py`

**Files:** `api/app/listeners.py`, `api/tests/test_follow_on.py`

**Approach:** In `run`, close the session where it is rolled back today, and drop the jobs the failed work had asked for. The note, its words and its log entry stay as they are.

**Test scenarios:** one test with two cases. In both, the submission has exactly one new note and its version goes up by one.

- The work fails before its save. Its change is gone, and the job it asked for is not started. Passes today and guards the change.
- The work fails just after its save, because the next job is refused. Its change stays. Fails today with "This session is in 'committed' state".

**Verification:** AC4.

### Expected size

| File | Lines added | Lines removed |
| --- | --- | --- |
| `api/app/intake/poll.py` | 24 | 0 |
| `api/app/listeners.py` | 17 | 3 |
| **Not tests** | **41** | **3** |
| `api/tests/test_follow_on.py` (new) | 194 | 0 |

---

## Verification Contract

### The slips

Each added line was broken in every ordinary way: left out, always or never true, narrowed, with another value, in another order, only with work open, only without, and repeated. That gave 83 slips. Each ran against all the new tests, and the broken line was seen to run. The full table is `out/slips-table.md` in the trial folder.

| Lines | Slips | Caught by |
| --- | --- | --- |
| The list of open jobs (`listeners.py`) | 13 | 12, by "gives up" with two jobs or by the real check |
| Close and drop after a failure (`listeners.py`) | 13 | 10, by the test of U2 |
| The loop, its deadline and its pause (`poll.py`) | 23 | 21, by "gives up"; waiting with nothing open by "no work left" |
| What is said at the limit, and the forced end (`poll.py`) | 22 | 22, by "gives up" |
| When the wait is called (`poll.py`) | 12 | 10, by "gives up", "repeating" or "no work left" |

**Two that matter and have no test,** because each needs two threads to meet between two steps. U1 names both, and the coder keeps them as drafted:

- The removal is registered before the job is noted (L09). Forced by hand, the job stayed listed for good.
- The open jobs are read without a copy (W14). Forced by hand, Python stopped with "dictionary changed size during iteration".

**Six that make no difference.** Each was checked on its own:

| Slip | How it was checked |
| --- | --- |
| `>` in place of `>=` at the limit (W18) | Read: one more look, a tenth of a second, if the clock shows exactly the limit |
| Jobs dropped only when a job is open (R09) | Run: a failing job finds itself among the open ones. Only the in-line mode differs, and a search found only tests that set it |
| Jobs dropped before the close (R10) | Run: closing left the session's marks as they were, for unsaved work and after a save whose next job was refused |
| All marks of the session dropped (R13) | Search: such a session holds two, the one dropped and the one the next line sets |
| The wait called only when work is open (C08) | Run: with nothing open the wait did not sleep once |
| The wait called twice (C11) | Read: when the first call returns nothing is open, so the second returns at once |

### Checks before the first review, on the final commit

The commands for steps 2 to 4 are in the `README.md` of the trial folder. They use scratch databases of their own and ask no paid model.

1. **New tests:** `uv run pytest api/tests/test_follow_on.py`. They take about 8 seconds.
2. **The old code and every slip:** `slip_run.py`, about 5 minutes. On the old code seven of the ten cases fail and the three guards pass. When a changed line of the final code reads differently from the draft, correct its text in `slips.py` first; the script stops and names it otherwise. A line that the draft does not have gets slips of its own.
3. **The table of slips:** `table.py`. It stops when a slip passes that should fail.
4. **The real programs:** `real.sh` (AC1 to AC4), about 80 seconds.
5. **Tests nearby:** `test_joins.py`, `test_capacity.py`, `test_module_boundaries.py`, `test_llm_and_mailbox.py`, `test_depth_machinery.py`, `test_ofac.py`, `test_deletion.py` and `test_databricks.py` in `api/tests/`.
6. **Size:** `git diff --numstat origin/main -- api infra web` names three files.
7. **Everything:** `make check`, once.

No screen changes, so no browser check is needed.

---

## Definition of Done

- AC1 to AC7 hold on the final commit, with the outputs saved outside the checkout.
- No trial code and no scratch database is left behind.
- An independent review has passed, and the lesson step is done or says why there is no lesson.

**How to undo it:** revert the pull request. It stores nothing new, so no data has to change back. Submissions triaged in the meantime stay triaged, and notes already written stay on their submissions.

---

## Sources

- The first plan, `/Users/kai622/orca/private/mailbox-triage-90/plan.md`: its measurements, "How the first test runs", "The two places compared", "Submissions already stuck" and "Who else changes these files" still hold.
- The trial folder `/Users/kai622/orca/private/mailbox-check-91/trial/`: `draft.patch` (the whole change with its tests; it applies to this commit), `README.md`, the scripts, and the raw outputs in `out/`. The folder is on this computer only. If it is missing, this plan is enough to write the change, and the slips have to be listed again.
- The three reviews of the first try in `/Users/kai622/orca/private/mailbox-triage-90/review/`.
- "A new or rewritten test is not proof until it has failed with its rule broken", the lesson of 26 December.

**Checked on the draft:** AC1 to AC4 with `real.sh`; the new tests alone, with four workers and on slowed cores; the tests nearby; the type check of the whole project; the style check of the changed files; the comment policy.

**Not checked:** `make check` as a whole, the check on GitHub and on Azure, and the reading time of the real model. No second reader has reviewed this plan, by instruction.
