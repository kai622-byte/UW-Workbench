---
title: Storing and deleting an email in named steps - Plan
type: refactor
date: 2026-12-26
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Storing and deleting an email in named steps - Plan

## Goal Capsule

- **Objective:** Someone who has to change how a value from an email is stored, or what a deletion takes with it, finds one named place for it. The program stores, saves, locks and removes exactly what it does today.
- **Means:** Split `apply` in `api/app/intake/apply.py` and `delete_email` in `api/app/intake/deletion.py` in place (KTD1).
- **Authority:** `AGENTS.md`, then this plan. Facts were read from commit `8cbba348cd569bb11f8bcf422d8a52d2a99dd52d`. The whole change was drafted and compared outside the checkout (see Sources).
- **Stop conditions:** Stop and report on any difference from the old code in either comparison, on a need to change a product file not named here, when the changed lines that are not tests pass 160, or when `origin/main` changes a named file.
- **Execution profile:** One pull request, one coding session, four units in order, one commit each for U1 to U3. The coordinator decides when it is reviewed and merged.

---

## Product Contract

### Summary

`apply` writes the values read from a document into the submission. `delete_email` removes an email with everything read from it. Each does several jobs in one long function. This plan gives each job a function of its own and leaves the order in one short list. Nothing a person sees, stores or sends changes.

### Problem Frame

- **`apply`, 198 lines.** It writes six kinds of record itself and calls six more functions. A new field or storing rule belongs to one kind, but three kinds depend on another being written first, and no line says so. It changed in 4 commits, the last on 22 November. One open branch changes it now (see Who else changes these files).
- **`delete_email`, 172 lines.** It locks, refuses, logs, clears written work, lists files, deletes rows and works out again what stays. It changed in 9 commits, 5 of them on 15 and 16 December, and most added a lock, a refusal or a thing to remove. For each, the right place had to be found by reading the whole function. A wrong place gives no error, and today's tests miss 8 of the 13 wrong versions tried here. Item 53 has to change it next.

### Key Decisions

- **Behaviour stays exactly as it is, and a fault found on the way is reported, not fixed.** (session-settled: user-directed — chosen over fixing on the way: a deliberate change could not be told from a mistake.) The five faults are in `found.md`. Governs R3 to R6.
- **This step is `apply` and `delete_email` only.** (session-settled: user-directed — chosen over all five long functions: the other three gain too little now, see Later steps.) Governs R1, R2, R7.

### Requirements

**Clear parts**

- R1. `apply` keeps its name, arguments and result. Each kind of record is written in one function of its own, called in today's order. Its description says which order counts and why.
- R2. `delete_email` keeps its name, arguments and result, and shows the order of a deletion. The locks and refusals, the log, the written work and the rows each have a function.

**Nothing else moves**

- R3. No save, savepoint, write to the database, lock, stored or removed file, scheduled job or follow-on job is added, lost or moved. The outside journal, the save and the removal of files keep their order.
- R4. The program asks the model the same questions, and every recorded answer is still found.
- R5. Work stopped at any step and started again ends as it does with the old code stopped at the same step: no second submission or document, and no more questions to the model.
- R6. No screen, server answer, type, schema, prompt, setting or dependency changes. Clearance, permissions, seeds, the Databricks package, the customer installation and restricted research are not touched.
- R7. The change stays below 200 lines that are not tests.

**Proof**

- R8. Lasting tests cover what today's tests miss and could lose data. Their expected values come from the email or the stored rows, and each is seen to fail on its broken copy before the first review.

### Acceptance criteria

- AC1. `apply` holds only its calls and the last write. `delete_email` is at most 40 lines long and builds no query of its own. Covers R1, R2.
- AC2. The before-and-after comparison reports 0 differences in 26 cases, with the follow-on jobs off and on. Covers R3, R6.
- AC3. The recorded-answer check gives the same 147 fingerprints in the same order, all found. Covers R4.
- AC4. The stop comparison reports "equal at every step" for all 7 cases, and 0 more questions to the model. Covers R5.
- AC5. The six tests in U1 pass on the old code and on the change, and fail on the broken copies marked for them. Covers R8.
- AC6. The size command under Commands adds up to less than 200 and names two files. Covers R6, R7.
- AC7. `make check` passes. On a weekend the two cases of `api/tests/test_followups.py::test_reassignment_withholds_entire_follow_up` may fail, as on the old code; the coordinator decides whether to leave out exactly those two.

### Scope Boundaries

- The faults in `found.md` stay as they are, for better or worse. The mailbox check that leaves a submission without triage, and the work lost at a restart, have an item of their own.
- Item 53 is not part of this step. Its sketch in the trial folder shows only that the new shape fits it.
- No speed-up and no new dependency.

### Later steps

One step is enough for the aim, and the advice is to stop after it. The owner was told of one step. Taking in the two next functions as well would need two more, in this order:

- **`_open_attached_emails`** (`api/app/intake/pipeline.py:334`, 140 lines) can wait. It changed in 5 commits, 3 of them on 15 and 16 December. Its last 61 lines, which record a file taken out of an attached email, could become a function, an estimated 130 changed lines. A rule for such a file could then change without reading how emails are opened. Do it when it has to change again.
- **`check_result`** (`api/app/intake/checks.py:163`, 154 lines) is not worth a step. It changed in 5 commits, the last on 22 November. It is one loop that runs the checks in order and writes nothing, so a new check has an obvious place. A split would move the loop's body to another indentation, an estimated 150 to 170 changed lines, and would make little easier.

The fifth, **`_create_submission`** (`api/app/intake/pipeline.py:779`, 123 lines), is not worth a step at all. It changed in 7 commits, the last on 27 November. It is a flat list of columns, and a new column would still need the same places changed.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Split in place.** The blocks already stand in the right order and at the right indentation. New headers go between them, so no line inside a block changes. Separate files would show every line as moved.
- KTD2. **The order lives in `apply` and `delete_email` alone.** No new function calls another new one, and none saves, opens a savepoint or schedules work.
- KTD3. **The new functions in `apply` take `(w, values)`,** as six functions there already do.
- KTD4. **`delete_email` lists the files to remove, after `_forget_work`,** because that function adds the stored records of the agents' runs to the list.
- KTD5. **`_locked_plan` returns only when every lock is held and every refusal has been checked.** Nothing is written before that.
- KTD6. **The locks are tested by the order of the statements of one deletion.** A test with a second connection would need saved rows and a clean-up of its own.

### Shape after the split

```python
def apply(db, submission, source, values):
    w = _Writer(db, submission, source)
    _submission_values(w, values)   # new
    _locations(w, values)           # new
    _exposures(w, values)
    _exposure_periods(w, values)
    _underlying(w, values)
    _named_insureds(w, values)
    _buildings(w, values)           # new
    _losses(w, values)              # new
    _loss_periods(w, values)        # new
    _vehicle_groups(w, values)      # new
    _vehicle_list(w, values)
    _broker(w, values)
    db.flush()
    return w.result
```

`delete_email` works out the sets of numbers and the files, and calls in this order: `_locked_plan` (new), `_log_deletion` (new), `_remove_documents` for each submission that stays, `_forget_work` (new), the list of files to remove, `_delete_rows` (new), `db.expire_all()`, `refresh_submission` for each submission that stays, and the proof for the outside journal.

### What a colleague gains

| Change to make | Today | After |
| --- | --- | --- |
| A new field or storing rule for one kind of record | Read 198 lines to see what depends on what | Change one function of 4 to 79 lines. The order and its reasons stand in `apply` |
| A new reason to refuse a deletion, or a new lock | Find the last lock among 172 lines | `_locked_plan` |
| A new kind of record that quotes an email | Find the place between the log, the files and the rows | `_forget_work` if it is written work, `_delete_rows` if it is a row of the email |
| What the log keeps after a deletion | Read around the locks | `_log_deletion` |
| Item 53: an email whose submission another one is flagged against | The flags must go after the locks and before the rows | One new function called before `_delete_rows`, and the lock in `_locked_plan`. A sketch on the split needs 27 changed lines and works (`found.md` 5) |

### Where it saves

Neither function saves, opens a savepoint or schedules a job. Their callers save. A stop anywhere before a save loses all database work since the save before it, whichever statement it falls on.

| Save | What it keeps | After a stop just before it | After a stop just after it |
| --- | --- | --- | --- |
| Upload, `api/app/routers/intake.py:80` | The email and its attachments | No email is listed, and the person uploads it again. Files already stored stay without a row (`found.md` 3) | The email is listed as received. It is read after a restart that takes up waiting emails, at the next mailbox check, or when a person asks again |
| Mailbox message, `api/app/intake/poll.py:71` | The same | The message is still in the mailbox, and the next check takes it in | The next check meets the message again, recognises it and stores nothing twice |
| **Reading** (`apply`), `api/app/intake/jobs.py:52` | The submission, its values, findings and log, all at once | The email still says received, and nothing of the reading is kept. The next try asks the model again | The result shows. Clearance and triage may be missing (`found.md` 1 and 2) |
| Reading that failed, `api/app/intake/jobs.py:63` | The status and the reason | The email still says received | The email says that intake stopped, and a person can ask again |
| **One document read again** (`apply`), `api/app/intake/jobs.py:77` | Its values | The document is as it was, and the person asks again | The values show. Work that follows a changed value may be missing (`found.md` 2) |
| **Delivery** (`apply`), `api/app/routers/ingestion.py:70`, `:156` | The delivery and its submission. `apply` runs inside the savepoint at `api/app/ingestion/deliveries.py:220` | The sender gets no answer and sends it again. Files already stored stay without a row | The submission shows. Clearance and triage may be missing (`found.md` 2) |
| **Deletion** (`delete_email`), `api/app/routers/intake.py:217` | Every removed row, the log entry and the list of files to remove | Nothing has changed. The email is listed and can be deleted again | The email is gone. Its files wait on the list until the next removal |
| Files removed, `api/app/intake/erasure.py:74` | The list without them | The removal runs again and does no harm | Finished |

- **Jobs.** The callers save first and schedule afterwards: `api/app/routers/intake.py:81`, `:111`, `:177` and `api/app/routers/documents.py:118`, `:121`, `:141`.
- **Lock.** A reading, a delivery and a deletion each hold the organisation's intake lock until their save (`api/app/intake/jobs.py:28`, `api/app/ingestion/deliveries.py:208`, `api/app/intake/deletion.py:177`). The mailbox check holds one of its own beside it (`api/app/intake/poll.py:117`).
- **Outside journal.** In a customer installation the deletion is written there at `api/app/routers/intake.py:216`, before the save. After a stop between the two, the journal is ahead of the records, and the installation refuses to work until the operator repeats the removal. This was read, not run. The split does not touch that code.
- **The operator's program** (`api/app/databricks/operator.py:214`) calls `delete_email` too, inside a save of its own.

Inside the two functions:

| Today | How the split keeps it |
| --- | --- |
| `apply` writes to the database in 11 places inside its parts and once at the end (`api/app/intake/apply.py:427`). It takes no lock | Each write stays on its line in its block. The last one stays in `apply` |
| `delete_email` locks the email, the submissions in the order of their numbers, then the other emails in the order of theirs, and then looks for a recorded outcome (`api/app/intake/deletion.py:201` to `:237`) | All of it moves together to `_locked_plan` |
| The log entry is written to the database (`api/app/intake/deletion.py:273`) before older entries are blanked | Both stay together in `_log_deletion` |
| The follow-ups are locked, then the agents' runs, and the runs' stored records are added to the list of files | `_forget_work`, before the list is written |
| The rows go, the email's own row last | `_delete_rows` |
| Every changed value asks for follow-on jobs when it is written; they start after the save | The writes keep their order, so the same jobs are asked for in the same order |

### Easy to change by accident

- Exposures come before buildings. A premises first named by a building is not there yet, and the exposure stays without it. That is today's result.
- Named insureds come after the insured's name, the vehicle list after the vehicle groups, the broker last.
- In `_submission_values`, a value that `w.write` refuses must not add its own field or line of cover.
- The sets of numbers in `delete_email` are worked out before anything is removed, and `_log_deletion` counts the values before `_remove_documents` takes them.
- `db.expire_all()` comes before the submissions that stay are worked out again.

### Stop and run again

Each case was stopped at every stored or removed file, model answer, lock, removal, save and scheduled job, and at every tenth written row. That includes both sides of every save, the moment between storing a file and saving its row, and the middle of a deletion. Then it was started again. "Killed" ends the process at once. "Failed" raises an error at that step. Old and new code were equal at all 408 stops.

| Case | Stops: killed, failed | How the result differs from a run that never stopped, on both sides | Questions asked again, at most |
| --- | --- | --- | --- |
| Upload | 58, 54 | 6 killed and 6 failed before the upload's save: files without a row. 3 failed: one more failed reading in the history | 10 of 10 |
| Email inside an email | 15, 11 | 3 and 3: files without a row | 1 of 1 |
| Late document | 32, 28 | 3 and 3: files without a row. 1 failed: one more failed reading | 3 of 10 |
| Delivery | 26, 24 | 24 and 3: files without a row. 21 failed: two more log entries | none asked |
| One document read again | 29, 25 | 1 failed: one more failed reading | 3 of 11 |
| Delete the first email | 24, 21 | 5 failed: the list of files counts a second try | 0 |
| Delete a follow-up | 32, 29 | 5 failed: the same | 0 |

No stop gave a second submission or document. The new code never asked the model once more than the old. In both deletions one stop of each kind falls right after the outside journal is written.

### Existing tests and the gap

Today's tests already prove that the same email is stored once, that a late document adds only its own part, that a failed pass is taken up again, that a hold protects an email, and that an interrupted removal of files is finished later (`test_the_same_email_is_stored_once`, `test_a_late_document_attaches_and_reworks_only_what_it_affects`, `test_a_storage_read_that_fails_stops_the_pass_and_a_retry_opens_the_email`, `test_concurrent_hold_on_documentless_link_serializes_with_removal`, `test_held_mail_and_interrupted_erasure`). CI replays the recorded answers.

They share one gap. In nearly all of them the test's work is never saved and the follow-on jobs are switched off. A save, a lock or a write in the wrong place therefore changes nothing they look at. `test_the_email_deletion_calls_forget` compares the order of two lines of source text; it still passes, but after the split it no longer shows the order of the calls.

25 broken copies of the draft were made. The comparison notices 24. The last one, one more write before the broker, changes no result.

**Ten that only the comparison noticed at first**

| Broken copy | Harm if it got through | Noticed now by |
| --- | --- | --- |
| Files listed before the agents' records | The stored record of an agent's run stays after the email is deleted, with quotes from its documents | T6 |
| Proof without the agents' records | The outside journal does not name that file, so a recovery cannot show that it was removed | T6 |
| Email not locked | A hold placed at the same moment is overlooked, and the held email and its files go | T3 |
| Submissions not locked | An outcome recorded at the same moment is overlooked and goes with the submission | T3 |
| Log written after the documents went | The log says 0 values deleted, and what it says about a deleted value is not blanked | T5 |
| Submission that stays not worked out again | It still shows a warning that names the deleted file | T5 |
| Losses before buildings | A person sees the findings on a document in another order. Nothing is lost | Comparison only |
| Last write of `apply` left out | None found: the same rows are written one statement later | Comparison only |
| A savepoint around the losses | None found: two more statements for each document | Comparison only |
| Documents taken out after the written work | None found: the lock on the follow-ups is held a little longer | Comparison only |

The harm of the two missing locks was read from the code. Nothing was run with two people at the same moment.

**The other fifteen**

| Broken copy | Today's tests | Noticed now by |
| --- | --- | --- |
| Exposures after buildings | not noticed | T4 |
| Locations after exposures | not noticed | T4 |
| Named insureds before the insured's name | not noticed | T4 |
| Vehicle list before the groups | not noticed | T4 |
| Loss periods lost | not noticed | T4 |
| Findings of the losses lost | not noticed | T4 |
| Saved in the middle of `apply` | fail | T1 |
| Broker step lost | fail | today's tests |
| Saved after the log entry | not noticed | T2 |
| Files removed before the save | fail | T2 |
| Refusals after the log entry | fail | T3 |
| Written work cleared after the rows went | fail | T6 |
| Old values kept in memory | fail | T6 |
| Email's folder not on the list | fail | today's tests |
| One more write before the broker | not noticed | harmless |

After this step, lasting tests notice 20 of the 24. The four left to the comparison lose and repeat nothing.

### Who else changes these files

- The open pull requests 161, 165 and 173 change no intake file.
- **`kai622-byte/clearance-first-broker-52`** (no pull request yet) conflicts in `apply`: the first line, the submission's own values and the added excess line. After the split these belong in `apply` and `_submission_values`. It also adds a save and a lock elsewhere in intake.
- **`kai622-byte/option-c-preliminary-scores`** (no pull request) conflicts in `delete_email`. Its two lines after `retained = affected - opened` belong in `_forget_work`, which then needs the submissions that stay.
- `kai622-byte/clearance-approvals-31` does not conflict, but it also adds a save and a lock in intake. Whoever lands second of it, 52 and this step repeats both comparisons.
- `kai622-byte/pdf-library-50` does not conflict. This step touches none of these branches.

### Size

129 changed lines that are not tests, in two files: `api/app/intake/apply.py` 45 (35 added, 10 removed) and `api/app/intake/deletion.py` 84 (68 added, 16 removed). The tests add 161 lines and remove 3.

### Rollback

Revert the pull request, or the commit of U2 or U3 alone. No stored data, setting, migration or published name is involved.

### Sources

- The trial folder, on the owner's computer only: `/Users/kai622/orca/private/uw54-intake-61/trial/`. Its `README.md` says how to repeat every check, and `draft.patch` is the whole change with its tests. This plan governs where they disagree.
- `/Users/kai622/orca/private/uw54-intake-61/found.md`: the five faults found on the way.

---

## Implementation Units

### U1. The tests first

- **Goal:** The tests exist and pass on the old code. Covers R8.
- **Files:** `api/tests/test_intake.py`, `api/tests/test_deletion.py`, `api/tests/test_depth_records.py`, `api/tests/test_agent_run.py`.
- **Approach:** Take them from `draft.patch`. Four are new, and two existing tests get a few more checks.
- **Test scenarios:**
  - T1. `test_intake.py::test_work_that_stops_before_it_is_saved_leaves_the_email_as_it_came`: the pass is undone before its save. The email still says received and no row was added. Taken up again, it holds the documents and losses of the rendered email.
  - T2. `test_deletion.py::test_a_deletion_that_is_not_saved_removes_nothing`: the deletion is undone before its save. Rows, log and files are as before. Deleted again, all are gone.
  - T3. `test_deletion.py::test_a_deletion_locks_what_it_rests_on_before_it_changes_anything`: the email, its submission and the other emails are locked, in that order, before the first write.
  - T4. `test_depth_records.py::test_records_of_one_document_that_name_each_other`: one document names a vehicle and its group, a premises and its exposure, a named insured and the insured, a loss period, and a claim without a number. Each link is as the document says, and a premises first named by a building stays unlinked.
  - T5. `test_deletion.py::test_deleting_a_follow_up_takes_out_only_what_it_brought` also checks that the log counts the values the follow-up brought, and that the submission no longer names the deleted file.
  - T6. `test_agent_run.py::test_deleting_the_email_takes_the_runs_and_asks_the_platform` also checks that the run's stored record is gone, and that the proof names it with the digest of its content.
- **Verification:** All six pass on the old code.

### U2. Split `apply`

- **Goal:** Each kind of record is written in one function. Covers R1.
- **Dependencies:** U1.
- **Files:** `api/app/intake/apply.py`.
- **Approach:** KTD1 to KTD3, in the order shown under Shape after the split. Keep the comments with their lines.
- **Test scenarios:** T1, T4 and today's intake tests.
- **Verification:** The tests pass, and the comparison with the follow-on jobs off shows no difference.

### U3. Split `delete_email`

- **Goal:** `delete_email` shows the order of a deletion. Covers R2.
- **Dependencies:** U1. It needs nothing from U2.
- **Files:** `api/app/intake/deletion.py`.
- **Approach:** KTD1, KTD2, KTD4 and KTD5.
- **Test scenarios:** T2, T3, T5, T6 and today's deletion tests.
- **Verification:** The tests pass, and the comparison with the follow-on jobs off shows no difference.

### U4. Prove it and report

- **Goal:** The owner's promise is shown on the final commit. Covers R3 to R8.
- **Dependencies:** U2, U3.
- **Approach:** Run every command below on the final commit. Report the numbers and anything not run. Drop the scratch databases.
- **Test scenarios:** None of its own; it repeats those of U1.
- **Verification:** AC1 to AC7.

---

## Verification Contract

### Commands

From the repository root, with PostgreSQL running:

```sh
uv run pytest api/tests/test_intake.py api/tests/test_deletion.py api/tests/test_depth_records.py api/tests/test_agent_run.py api/tests/test_attached_email.py api/tests/test_attached_msg.py api/tests/test_checks.py api/tests/test_delivered_values.py api/tests/test_ingestion.py api/tests/test_value_limits.py api/tests/test_followups.py api/tests/test_limited_reader.py
make check
git diff --numstat origin/main -- . ':!api/tests' ':!docs'
```

From the trial folder, as its `README.md` says under "Repeat the proof on the final commit":

| Check | Must end with | Time |
| --- | --- | --- |
| `plain.sh`, follow-on jobs off, then on | `0 difference(s)` | 15 and 95 seconds |
| `stops.sh ... key` | `equal at every step`, 14 times | 2 minutes |
| `fingerprints.py` on both trees | no difference between the two folders | 6 seconds |
| `new_tests.sh` | the old code and the change pass; the broken copies fail as in the tables | 1 minute |

### What the comparison runs

- **Emails:** an ordinary submission; two submissions in one email; two applications that disagree; an unknown sender; attachments that cannot be opened; an email inside an email inside an email; an Outlook message; a document that repeats, in one email and in forwards of it; an unrelated email; values that cannot be held; a document nobody can place; a reading that fails and is asked for again; no model; a mailbox check; a late document.
- **Deliveries:** one for each line of business, one sent twice, one from an unknown broker, and one with a value of every kind followed by one that disagrees with it.
- **Deletions:** a follow-up, a first email, two submissions at once, an unrelated email, four refusals, a file store that is away, a submission with agents' runs and drafts, a second application, and the flagged submission of item 53, which fails the same way on both sides.
- **What is compared:** every database statement with its values, save, savepoint, write, lock, file, model question with its fingerprint, scheduled and follow-on job and journal entry, all in order; then the rows, the files and the server's answers. Each run has its own copy of one seeded database, and record numbers come from a counter.
- **Result on the draft:** 42,626 events with the follow-on jobs off and 83,444 with them on, 0 differences. The old code run twice also shows none. The list of values on the review screen has no fixed order for equal entries (`api/app/intake/review.py:180`): in one case two of them can swap, with the old code too. `compare.py` names such a swap and does not count it. All new functions are run; two lines are not, both refusals in `_locked_plan` that were moved unchanged.

### What it does not show

- That the old code is right: it shows sameness only.
- Two people working at the same moment. T3 shows only the order of the locks.
- A stop at every single step. `stops.sh ... every` does that in about ten minutes and was not run.
- The real outside journal, Azure's file store and the agents' platform. Stand-ins record what they are asked.
- A real model. Its place is taken by the test suite's stand-in.

---

## Definition of Done

- AC1 to AC7 hold on the final commit, and both comparisons were run on that commit.
- The diff touches only the files named in U1 to U3, with no leftover from an abandoned attempt.
- Each of the six tests was seen to fail before the first review, and the report says on which copies.
- The scratch databases are gone. The trial folder stays: items 53 and 90 use its sketch and the scripts behind `found.md`.
- The report names the line count, the two branches that conflict and anything not run.
