---
title: One place for what happens when a guide job breaks - Plan
type: refactor
date: 2026-12-27
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# One place for what happens when a guide job breaks - Plan

## Goal Capsule

- **Objective:** Someone who has to change what happens when the assistant's work on an uploaded guide breaks, or who adds a job of that kind, finds one place for it, and a test fails when they get it wrong. The program asks, stores, saves, locks and says exactly what it does today.
- **Means:** First tests of the three real jobs, then one shared function for them in `api/app/guide/upload.py` (KTD1).
- **Authority:** `AGENTS.md`, then this plan. Facts were read from commit `9fe20ec9de916f90ae918bdb21f3ac4153fc8c25`. The whole change was drafted and compared outside the checkout (see Sources).
- **Stop conditions:** Stop and report on any difference from the old code in a comparison or in the package, on a need to change another product file, when the changed lines that are not tests pass 120, or when `origin/main` changes `api/app/guide/upload.py`.
- **Execution profile:** One pull request, one coding session, three units in order, one commit each for U1 and U2. The coordinator decides when it is reviewed and merged.

---

## Product Contract

### Summary

Three jobs work on an uploaded appetite guide or playbook after the server has answered: drafting its rules, asking the assistant's questions, and replying to a message. Each ends with the same steps: save, or, if anything broke, undo the work and leave a note. This plan adds tests that run the real jobs, then writes the shared steps once. Nothing a person sees, stores or sends changes.

### Problem Frame

- **No test would notice a broken save.** The guide's Python tests put a stand-in in place of the jobs, which works on the test's own session and never saves (`api/tests/test_guide.py:43`, `api/tests/test_playbook.py:58`). Two browser tests run the real drafting, but only without a model. No test runs the real questions, a real reply, or a job that breaks.
- **The same steps stand there three times** (`api/app/guide/upload.py:339`, `:360`, `:387`). All three came in one commit on 17 November and have not changed since, so the copies have cost no upkeep yet.

**What becomes easier.** What happens when a job breaks is written once: one place for the log line, the undo, the failure note and the note's save. A fourth job needs its work, a function that words its note, and one call. The tests are the larger gain and would be worth merging alone. The shared function is small enough to come with them.

### Key Decisions

- **Behaviour stays exactly as it is, and a fault found on the way is reported, not fixed.** (session-settled: user-directed — chosen over fixing the lost question or reply here: a deliberate change could not be told from a mistake.) The faults are in `found.md`. Governs R2 to R5.
- **Tests first, then the shared function, both in this step.** (session-settled: user-approved — chosen over the tests alone: the function is small, and the tests hold it in place.) Governs R1, R7.
- **Only the three jobs in `api/app/guide/upload.py`.** (session-settled: user-directed — chosen over one function for every background job: the others differ on purpose.) Governs R1.

### Requirements

- R1. The three jobs share one function for saving their work and for everything that happens when it breaks. Each keeps its name, its arguments, its check at the start and its own failure note.
- R2. No save, undo, lock, stored file, model question, scheduled job, log entry or server answer is added, lost or moved.
- R3. Approvals keep their order. No approval starts a guide job, and none of their code changes.
- R4. The limits stay: at most two of these jobs at work in one program, one database connection each, also while a failure is noted.
- R5. A stop at any point, followed by a new start, ends as it does with the old code. The jobs run in the package that ships as they do today.
- R6. No screen, type, schema, prompt, setting or dependency changes. Clearance, permissions, seeds, the Databricks package, the customer installation and restricted research are not touched. The change stays below 200 lines that are not tests.
- R7. Lasting tests run the real jobs. Each is seen to fail on its broken copy before the first review.

### Acceptance criteria

- AC1. In `api/app/guide/upload.py`, `except Exception` and `db.rollback()` each appear once instead of three times, and `db.commit()` twice instead of six times. Covers R1.
- AC2. The before-and-after comparison reports `0 difference(s)` in 19 cases. Covers R2, R3.
- AC3. The stop comparison reports "old and new equal at every one" six times, for 71 places to stop. Covers R5.
- AC4. The tests T1 to T5, described in U1, pass on the old code and on the change. The broken copies fail as listed under Easy to get wrong. Covers R4, R7.
- AC5. In the restricted package built from the final commit, `cmp` finds the results equal to `base.json`: 30 jobs, at most two at work, one connection each. The CI job "Restricted Apps package" passes. Covers R4, R5.
- AC6. The size command under Commands adds up to less than 120 and names only `api/app/guide/upload.py`. Covers R6.
- AC7. `make check` passes. On a weekend the two cases of `api/tests/test_followups.py::test_reassignment_withholds_entire_follow_up` fail on the old code too; the coordinator decides whether to leave out exactly those two.

### Scope Boundaries

- The faults in `found.md` stay as they are. The main one is that a question round or a reply cut off by a restart holds the draft for good.
- No function is split. `build` in `api/app/guide/walkthrough.py:233` is long, but it only reads a version for the page and neither saves nor starts anything. The long functions that draft, ask and reply sit inside the jobs' work, which this step leaves alone.
- No shared class for the six `Scheduler` classes. They have a constructor of one line in common, and tests replace each one separately.
- No speed-up, no new dependency and no further database connection.

One step is enough for this area. `api/app/rules/` and `api/app/approval.py` start no background work, so nothing is left there for a second one.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **One private function, `_saved`, in the same file.** It takes the session, the version, the word for the job ("drafting", "asking", "replying"), the work, and the function that records the failure. It says whether the work was saved, because only a saved drafting goes on to the questions.
- KTD2. **The check at the start stays in each job.** The questions have one check more than the others, so sharing it would need a switch.
- KTD3. **The failure is noted on the same session, after the undo.** A second session would be a second connection, and the pool has none to spare.
- KTD4. **After the undo the version is read again by its number, and nothing is noted if it is gone.** Drafting does this today. The other two would raise an error instead (`get_one`). That difference cannot be reached: no code deletes a version.
- KTD5. **`draft`, `chat.ask` and `chat.reply` do not change.** They hold every lock, every stored row and every note of an ordinary failure, such as a missing model.

### High-Level Technical Design

The shape, not the code:

```text
job       open a session -> is the version still a draft?  (questions: are its rules drafted?)
          -> _saved(session, version, word, work, failed)

_saved    work -> save -> yes
          if the work or the save breaks:
          log line -> undo -> read the version again -> failed(reason) -> save -> no

drafting  yes -> the questions, on the same session
```

| Job | Word | Work | Failure note |
| --- | --- | --- | --- |
| Drafting | drafting | `draft` | `_failed`, as today |
| Questions | asking | `chat.ask` | `_ask_failed`, new, with today's wording |
| Reply | replying | `chat.reply` with the message | `_reply_failed`, new, with today's wording and the message's number |

### What is the same, and what is not

The area has one `Scheduler` and these jobs, all in `api/app/guide/upload.py`:

| | Drafting `:333` | Questions `:353`, on their own `:376` | Reply `:381` |
| --- | --- | --- | --- |
| Session | Its own | Drafting's, or its own | Its own |
| Organisation | From the version, which the request had checked | The same | The same |
| Order | Check, work, save, questions | Two checks, work, save | Check, work, save |
| When it breaks | Log line, undo, read again, note, save | The same steps, its own note | The same steps, its own note |
| Threads | "other" | "other" | "other" |
| After a restart | Nothing takes it up | The same | The same |

These stay apart. For the first two, the function would also have to be told the kind of record, the log line and the note, and would then hold only the order of four calls.

| Job | What differs |
| --- | --- |
| The score's design assistant, `api/app/triage/assistant.py:552` | It starts whatever state its version is in. Its log line names the message. Its reason is the error's type alone |
| A replay, `api/app/triage/replay.py:547` | It works on a replay, not on a version. A failure changes the replay's status and leaves no note |
| Hazard grades, `api/app/property/grades.py:254` | It holds no session while outside services answer, and tries a second time to store a failure |
| Reading an email or a document, `api/app/intake/jobs.py:41`, `:66` | They look up and lock inside the part that catches failures. One marks the email, the other leaves no note. They have threads of their own |
| Underwriter agents, `api/app/agent/work.py:367` | Several short sessions, and threads of their own |
| The weekly memo, `api/app/triage/memo.py:311`, and waiting emails at the start, `api/app/intake/startup.py:85` | A thread of their own, without a request before it |

### Where it saves, and what a person sees after a stop

| Save | What it keeps | After a stop just before it | After a stop just after it |
| --- | --- | --- | --- |
| Upload, `api/app/routers/guide.py:104` | The draft, its passages and "drafting started" | No draft is listed, and the person uploads again. The stored file stays without a record | The page says that the assistant is drafting, for good |
| Drafted, `api/app/guide/upload.py:341` | The rules | The page says that the assistant is drafting, for good | The rules show. The conversation says that the assistant is reading the draft for questions, for good |
| Asked, `:362` | The questions | The conversation says that the assistant is reading the draft, for good | Finished |
| Message, `api/app/routers/guide.py:231` | The message | The person sends it again | The conversation says that the assistant is replying, for good |
| Replied, `api/app/guide/upload.py:389` | The reply and what it proposes | The conversation says that the assistant is replying, for good | Finished |
| Ask again, `api/app/routers/guide.py:255` | The wish to be asked again | "Ask again" is still there | The conversation says that the assistant is reading the draft, for good |
| Failure note, `api/app/guide/upload.py:348`, `:373`, `:403` | The reason | As if the job were still at work | The page shows the reason and its button |

Each request saves first and starts the job afterwards (`api/app/routers/guide.py:105`, `:127`, `:232`, `:256`). "Draft again" (`:126`) saves only "drafting started", and a stop after it ends like one after the upload. Each job locks the version only after the model has answered, and holds it until its save (`api/app/guide/upload.py:275`, `api/app/guide/chat.py:218`). A stop after the lock ends like one just before the save. "For good" is today's fault, described in `found.md`.

**How the change keeps this in place:** the requests, the locks and the stored rows are in code that does not change. Only a job's save, its undo, and its note with the note's save move into `_saved`, in today's order.

### Approvals

- `api/app/approval.py`, `api/app/rules/` and `api/app/routers/config.py` start no background work. A search for every way to start it finds nothing there.
- The guide's jobs write no outside record: nothing in `api/app/guide/` uses `recovery.writer`, which approvals use for theirs.
- One approval step reads what the jobs leave: Submit waits while the assistant is at work (`api/app/approval.py:105`, `:109`). The comparison presses Submit in every case. Its answers and the order of its statements are the same on both sides, and it starts nothing.
- Approve and Return therefore have no case. Their order is in code that this step does not touch.

### Limits

- The three jobs use the two threads of the kind "other" (`api/app/config.py:52`). The design assistant, replays and hazard grades share them.
- Each job holds one connection at a time, also while the model answers. Drafting and its questions share one.
- One program may need 19 connections at once: 7 for requests, 2 for reading, 2 for these jobs, 4 for agents and 4 others. The pool has exactly 19.
- In the package, twelve draftings and then twelve replies were started together. At most two were at work, with two connections, one each. Old and new gave the same counts.
- `api/app/listeners.py` is not touched, and the guide's jobs do not go through it. A program that ends by itself still waits for the follow-on jobs it has open (item 91).
- The comparisons do not record which connection a statement uses. T1 to T3 do, and the package run counts them.

### Easy to get wrong

28 broken copies were made: 19 of the draft, listed here, and 9 of the old code. The new tests fail on 27. In the nine, one job each lacks the undo, the log line or the protection of its save, and that job's own test fails.

| Slip | What a person would get | Fails |
| --- | --- | --- |
| The undo is missing | Half of the rules, questions or proposals beside a failure note | T1, T2, T3 |
| The save stands outside the part that catches failures | A save that fails leaves no note, and the page says "at work" for good | T1, T2, T3, each at the save |
| The note is not saved, or is recorded before the undo | The same | T1, T2, T3 |
| Only the model's own failures are caught | The same | T1, T2, T3 |
| The note goes on a second session | A second connection for each failing job | T1, T2, T3 |
| `_saved` does not say that it worked | After a good drafting nobody asks questions | T1, T2, T3 |
| The log line is lost | The operator finds no cause | T1, T2, T3 |
| The reply's note lacks the message's number | "Replying" for good | T3 |
| The questions use the drafting's note | The failure shows in the wrong place | T2 |
| The reply uses the wrong word | A wrong reason on the page | T3 |
| Rules and questions in one save | A failed question round throws the rules away, and the version stays locked while the model answers | T1, T2, T4 |
| The check at the start is lost | A discarded version is drafted, asked about or answered | T4 |
| Questions before the rules are drafted | Questions on an empty draft | T1 |
| The wrong threads | Emails or agents wait for a guide | T5 |
| The questions start although drafting broke | Nothing: the next check refuses | none; the comparison notices it |

What the calls can return: `db.get` can give nothing (KTD4). The work's own result is ignored. The work can raise anything, and so can a save, for example when the database is away. If the note cannot be saved either, the error leaves the job, as today.

The comparison notices 17 of the 19 copies of the draft, and the stop comparison one more, the save outside. Only the tests notice the second session.

### Existing tests and the gap

- **Limits:** `api/tests/test_capacity.py` proves that at most two such jobs run at once, that the connections add up, and that a request's session is closed before its job starts. It covers the threads of the drafting, but not of the questions or the reply.
- **Content:** the 47 tests in `api/tests/test_guide.py` and `api/tests/test_playbook.py` prove what the work stores, that a version discarded meanwhile gets nothing, that a missing model is noted and can be tried again, and that Submit waits for a reply.
- **Approvals:** `api/tests/test_approval.py`, and `test_an_undecided_passage_blocks_submitting_and_the_submitter_cannot_approve` in `api/tests/test_playbook.py`.
- **The gap** is what the real jobs save, what is left when they break, whether they still check the version at the start, and how many sessions they hold. T1 to T5 close it, and nothing else is added.

### Who else changes these files

No open branch or pull request changes `api/app/guide/upload.py`, `api/app/background.py` or `api/tests/test_capacity.py`. Pull request 165 changes the neighbours `api/app/approval.py` and `api/app/routers/config.py`, 173 changes `api/app/triage/memo.py` and the package's test script, and 161 only adds a course. None conflicts, and this step changes none of them.

### Size

85 changed lines that are not tests, all in `api/app/guide/upload.py`: 42 added, 43 removed. The tests add 231 lines and remove 1.

### Rollback

Revert the pull request, or the commit of U2 alone: the tests of U1 pass on the old code. No stored data, setting, migration or name used elsewhere is involved.

### Assumptions

- The jobs behave the same with this computer's versions of Node, uv, Python and PostgreSQL as with the ones the package asks for. CI builds and starts the package with the exact ones, but uploads no guide.

### Sources

- The trial folder, on the owner's computer only: `/Users/kai622/orca/private/uw54-approvals-62/trial/`. Its `README.md` says how to repeat every check, and `draft.patch` is the whole change with its tests. This plan governs where they disagree.
- `/Users/kai622/orca/private/uw54-approvals-62/found.md`: the faults found on the way.

---

## Implementation Units

### U1. The tests first

- **Goal:** Tests run the three real jobs and pass on the old code. Covers R7.
- **Files:** `api/tests/test_guide_jobs.py` (new), `api/tests/test_capacity.py`.
- **Approach:** Take them from `draft.patch`. The jobs are started through the API, on the product's own threads. Only the source of their sessions is replaced: each job gets a real session of its own on the test's connection, so what it does not save is gone when it ends.
- **Execution note:** Run them on the old code and on the broken copies before U2 starts.
- **Test scenarios:** T1 to T3 each run twice: the job breaks with its work half stored, or at the save. Each checks the state, the exact reason, the log line, what stays, that trying again works, and that one session at a time was open.
  - T1. `test_drafting_that_breaks_leaves_a_note_and_no_rule`: no rule is kept, no question is asked, and "Draft again" gives the 90 rules and the questions.
  - T2. `test_asking_that_breaks_leaves_a_note_and_the_drafted_rules`: the 90 rules stay, no question is kept, and "Ask again" works.
  - T3. `test_a_reply_that_breaks_leaves_a_note_and_nothing_it_proposed`: the person's message stays, the proposed rule does not, and writing again gives a reply and the rule.
  - T4. `test_a_job_whose_version_is_no_longer_a_draft_does_nothing`: for a discarded version and for one that does not exist, none of the jobs asks the model or logs anything.
  - T5. `api/tests/test_capacity.py::test_each_scheduler_picks_its_threads` also covers the questions and the reply.
- **Verification:** All pass on the old code, and the nine broken copies of the old code fail.

### U2. The shared function

- **Goal:** What happens when a job breaks is written once. Covers R1 to R5.
- **Dependencies:** U1.
- **Files:** `api/app/guide/upload.py`.
- **Approach:** KTD1 to KTD5, in the shape shown under High-Level Technical Design. `draft.patch` has the wording.
- **Test scenarios:** T1 to T5 and today's guide, playbook, capacity and approval tests.
- **Verification:** The tests pass, AC1 holds, and the comparison shows no difference.

### U3. Prove it and report

- **Goal:** The owner's promise is shown on the final commit. Covers R2 to R7.
- **Dependencies:** U2.
- **Approach:** Run every command below on the final commit. Report the numbers and anything not run. Drop the scratch databases.
- **Test scenarios:** None of its own; it repeats those of U1.
- **Verification:** AC1 to AC7.

---

## Verification Contract

### Commands

From the repository root, with PostgreSQL running:

```sh
uv run pytest api/tests/test_guide_jobs.py api/tests/test_capacity.py api/tests/test_guide.py api/tests/test_playbook.py api/tests/test_approval.py api/tests/test_draft_changes.py api/tests/test_module_boundaries.py
make check
git diff --numstat origin/main -- . ':!api/tests' ':!docs'
```

From the trial folder, as its `README.md` says under "Repeat the proof on the final commit":

| Check | Must end with | Time |
| --- | --- | --- |
| `plain.sh` | `0 difference(s)`, with different fingerprints for old and new | 8 seconds |
| `stops.sh ... every` | `old and new equal at every one`, six times | 32 seconds |
| `new_tests.sh`, then `broken.py table` | both versions pass; 27 of the 28 broken copies fail | about 1 minute |
| The package: build, `run_guide.py`, `cmp` | no difference to `base.json` | about 1 minute |

### What the comparison runs

- **Cases:** a guide drafted, asked about and answered twice; a playbook, whose Submit is accepted; no model; two answers that cannot be used; asked again; written again; discarded or submitted before a job starts; discarded while drafting, asking or replying; drafted twice at once; each job breaking with its work half stored; each job breaking and its note failing too; a reply to a message that does not exist.
- **Stops:** the upload, a message and "Ask again" were each stopped at every write to the database, stored file, lock, model answer, save and start of a job, 71 places in all. At each the program was killed, and at 52 of them it also failed with an error. Then it was started again, and the person carried on.
- **What is compared:** every database statement with its values, save, undo, lock, file, model question, start of a job and log line, all in order; then the rows, the files and the server's answers. Each run has its own copy of one seeded database.
- **Result on the draft:** 4,815 events, 0 differences. The old code run twice also shows none. Old and new were equal at all 123 stops.

### The packaged app

- **Which build:** the restricted Databricks package, built by `scripts/build-databricks.py` from the base commit and from the draft.
- **Which run:** a copy of the repository's own package test. It unpacks, verifies, installs and serves the package on a database of its own. Then it uploads guides and writes messages in place of the browser part.
- **What it showed:** AI is off in the package, so the jobs ended with "AI is off for this installation" and their notes were saved. A stand-in put into the running program then drafted, asked and replied, and broke each job once. 30 jobs ran in each package, with equal answers and counts.
- **What rests on a workaround:** the builder accepts only Node 24.22.3 and uv 0.13.7 (`scripts/build-install.py:97`, `:101`). This computer has 24.24.0 and 0.14.0. Two small scripts beside the throwaway clone answered its version question. Only this local package run rests on them, and they never go into the repository.
- **Also different here:** Python 3.13.18 ran the scripts (CI: 3.15.2), and the database was PostgreSQL 19 (CI: 16).

### What it does not show

- That the old code is right: it shows sameness only.
- A real model, real Databricks services, or the pages in a browser. The two browser tests that start the real drafting were not run.
- The log line inside the package, because logging is switched off there. T1 to T3 check it.
- An ordinary stop that waits for open work, up to 90 seconds in both customer packages. The change does not touch that code.
- The customer installation, which runs the same file of the program. It was not built.

---

## Definition of Done

- AC1 to AC7 hold on the final commit, and both comparisons and the package run were made on that commit.
- The diff touches only the files named in U1 and U2, with no leftover from an abandoned attempt.
- Each new test was seen to fail before the first review, and the report says on which copies.
- The scratch databases and the temporary package folders are gone.
- The report names the line count and anything not run.
