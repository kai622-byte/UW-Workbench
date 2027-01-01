---
title: Clearance looks at the whole office - Plan
type: fix
date: 2027-01-01
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Clearance looks at the whole office - Plan

**Base:** `main` at `b8a2927d85bb48aaca66b1346a1efd3737c1949b`. The whole change was drafted and run shortly before the last repairs of the change before it came in. What is called "tried" below was run there. On this base its two test files were run again, in the ordinary week and as of the last evening of the year.

## Goal Capsule

- **Objective:** After somebody has answered a clearance flag, the file's flags, its links to earlier files and its renewal mark are the same whoever answered, also in an office where people see only their own files.
- **Means:** The run that follows an answer works in a second session that sees every file and shares the person's transaction (KTD1).
- **Authority:** `AGENTS.md`, then this plan. The owner has decided that the run is repaired, and that a missing flag then comes up with the words that exist.
- **Stop and ask** if it needs a migration, a permission, a route, a new word on a screen or more than 80 added lines of app code.
- **Profile:** one pull request, API only, about 40 added and 20 removed lines of app code in three files. The coder opens the pull request.

---

## Product Contract

### Problem Frame

In an installation people may see only their own files. Clearance itself belongs to the office: when a file arrives, it is compared with all of them, in the background. When a person answers a flag, clearance runs once more, and today that run works with the files this person may open.

Two things follow. "Same insured" can bring up a duplicate, a second wholesaler or a competing broker, and that flag comes up only if the other file is one of the person's own. And the links to the insured's earlier files, with the renewal mark that rests on them, are written afresh from the files the person may open.

### Requirements

**What clearance finds**

- R1. Every run of clearance compares with every file of the office, whoever's action began it.
- R2. What the run after an answer finds is there with the answer: the page shows it at once, and the file is neither cleared, triaged nor handed off in between.
- R3. The links to earlier files and the renewal mark stay after an answer as a run in the background would write them.
- R4. An open flag that no longer fits goes with the answer, whichever file it is about.

**What the person learns**

- R5. About a file they may not open they learn nothing but what the page says today: an underwriting manager decides a flag first. This holds for the answer, every page, the Activity, the list, the brief and the version number.

**What stays**

- R6. An answer and its run are kept together or not at all.
- R7. Each entry in the log is written once. What a person did stands in their name.
- R8. Where everybody sees every file, an answer gives the same result with the same number of database questions as before.

### Every way that leads to clearance

| What a person does | What is compared or read | Changes |
|---|---|---|
| Answers a flag ("Same insured", "Not the same insured", "Carry on", "This one proceeds" and the others) | Clearance runs in the person's session | Yes, U2 |
| Revokes an escalated clearance | Clearance runs for the files flagged against this one. Only those the person may open are found | Yes, U2 |
| Confirms, corrects or enters a value | Clearance runs in the background, with every file | No |
| Uploads an email, reads a document again, says what an email is | The intake runs in the background, with every file | No |
| Deletes an email | Clearance runs in the background if a value it read goes | No |
| Clears a file without the minimum | Only this file's own open flags | No |
| Decides a possible sanctions match, or escalates a clearance | Only this file | No |
| Records, rejects or rescinds a broker of record letter | The insured's letters, and the documents the person may open to choose from. Clearance does not run | No |
| Sets or clears the renewal mark | The person chooses among the earlier files they may open. Clearance leaves their choice alone | No |
| Assigns a file or takes it | Nothing is compared | No |
| Nobody: the daily jobs, deliveries, the sample book | Every file | No |

No action takes back an answer or opens an ended file again.

### Scope Boundaries

- Who may see or decide what stays as it is.
- No screen changes. The sentence, the link and the mark for a flag about a file the reader may not open are there already.
- A flag comes up on the later of two files, as today. An answer on one file does not run clearance on later files of the same insured.
- Files answered before this change are put right by their next run: the next changed value that clearance reads, or the next answer.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **One run, in a second session on the same transaction.** `cases.whole_office(db)` opens it, and clearance runs there once in place of the run in the person's session. Nothing can happen between the answer and the run (R2), and an error undoes both (R6).
- KTD2. **No run in the background.** It would leave a moment in which the file looks clear. Closing that moment takes a stored mark, words for a new kind of hold and a way to end it when the job fails or the program restarts.
- KTD3. **No first run in the person's session.** Everything it finds the other run finds too, and it would take links and flags away that have to come back.
- KTD4. **The person's session is never widened.** Every answer is built from it, after it has read again what the run wrote. So the pages keep filtering as they do today (R5).
- KTD5. **The run does not raise the version.** The answer has raised it already. Otherwise the number would grow with each flag about a file the person may not open (R5). Work that follows a changed value is treated the same way.
- KTD6. **What has to follow waits for the person's commit.** The run asks for triage in its own session, and the helper hands that over. It starts once, after everything is kept (R7).
- KTD7. **The rule for flags that the person's view does not find goes.** `_open_in_view` in `api/app/clearance/engine.py` kept such a flag because the run could not judge it. Now it can, so a flag that fits stays and one that does not goes (R4).

### High-Level Technical Design

How an answer goes in an office with a limited view. It shows the order, not the code.

```mermaid
sequenceDiagram
    participant P as Person's session
    participant O as Whole office's session
    participant D as Database, one transaction
    P->>D: lock the file, check, write the answer
    P->>O: open on the same connection
    O->>D: compare with every file, write flags, links, mark, stage
    O->>P: hand over what has to follow
    P->>D: read the file again, as far as the person may
    P->>P: build the answer
    P->>D: commit
    P->>P: start what has to follow
```

- There is no second connection, so the run never waits for the lock the person holds.
- Where the session is not limited, the helper gives back the same session and asks nothing.
- A second answer to the same file waits for the first. It is then told that the file has changed, as today.

### Assumptions

- A person reads their own file again after the run. Tried: this costs three to five more database questions for each answer of a limited person, and none for anybody else.

---

## Implementation Units

### U1. The whole office's session

**Goal:** One place where work of the whole office runs although one person's click began it.
**Requirements:** R5, R6, R8; KTD1, KTD4, KTD6
**Dependencies:** none
**Files:** `api/app/auth/cases.py`, `api/tests/test_clearance_sees_every_file.py` (new)
**Approach:** `whole_office(db)` stands beside `reader(db, user)`, which does the opposite for the nightly run. It saves what is pending, opens the session with `join_transaction_mode="rollback_only"`, saves what the work wrote, hands over the pending listeners and lets the person's session read afresh. With another mode the work is lost when the session closes.
**Patterns to follow:** `cases.reader`, `listeners.queue`
**Test scenarios:**
- What the person has not saved yet is seen in the other session, and both use one connection.
- A file the person may not open is found by the other session and by theirs at no time.
- What the other session writes is read in theirs afterwards.
- What has to follow starts after their commit, once, and never after a rollback.
- For who sees every file it is their own session, and no question is asked.

**Verification:** the two tests of the helper pass, and a question asked of the person's session first does not hide a missing save.

### U2. Clearance uses it

**Goal:** An answer and a revoked clearance look at every file.
**Requirements:** R1, R2, R3, R4, R5, R6, R7; KTD3, KTD5, KTD7
**Dependencies:** U1
**Files:** `api/app/clearance/engine.py`, `api/app/clearance/window.py`, `api/tests/test_clearance_sees_every_file.py`, `api/tests/test_an_open_flag_holds.py`, `api/tests/conftest.py`
**Approach:** `engine.run` and `window.release` each begin with the same few lines: in a limited session they call themselves in the whole office's. `engine.run` also sets `listeners.FOLLOW_UP` there. `window.release` does not, because the files it changes are other files whose version has to rise as it does for a manager. `_open_in_view` goes.
**Execution note:** write the tests first and see them fail for the reason named below.
**Test scenarios:**
- "Same insured" brings up a colleague's file as a duplicate, a second wholesaler and a competing broker. The answer itself says that a manager decides first, the hand-off refuses, and after the manager's "Carry on" it goes through.
- In "extracted", such a file stays there and triage is not asked for.
- With no clash the file is cleared, and each listener is asked for once. Both cases give the same entries and names for an underwriter and for a manager.
- Links and renewal mark stay after "Same insured" and after "Not the same insured".
- With none, one and two such files no address names them, the Activity gains the person's own two entries, and the version rises by two each time.
- An error halfway leaves flag, insured, entries and version as they were.
- Two answers to two flags of one file in the same moment, each on a connection of its own: one succeeds, the other is told that the file has changed and succeeds on the second try. Both flags end decided, and the colleague's file comes up once. Once with a manager as the second person, once with the same underwriter in two windows.
- The head of the profit centre revokes the clearance of a file of their own. The flag on a colleague's file that rested on it goes.
- A flag that no longer fits goes with the answer, whether or not the person may open the other file.

**Verification:** all of them pass, and no other test of clearance changes.

### U3. The documents

**Goal:** The rules say what the program does.
**Requirements:** R1, R4, R5
**Dependencies:** U2
**Files:** `docs/contracts/depth.md`, `docs/plan.md`
**Approach:**
- `docs/contracts/depth.md`, section 15, "An open clearance flag holds the hand-off": the sentence about a run for a person who sees only some of the files becomes "Clearance always compares with every file of the office, also in the run that follows the answer of a person who sees only some of the files: what it finds comes up together with that answer, and a flag that no longer fits goes, whichever file it is about. The file's version does not tell them how many flags that run raised."
- The same section, a new item right after it: "**Work whose result is the office's,** begun by one person's click, runs in `cases.whole_office(db)` (`app/auth/cases.py`), as clearance does after an answer. It shares the person's transaction; the person's session is never widened, and no answer to them is built from the other one."
- `docs/plan.md`, section 14, point 86: one sentence, that after a person's answer clearance compares with every file of the office.

**Test expectation:** none, only text.
**Verification:** no document says any more that a run keeps a flag because it cannot see the other file.

---

## Verification Contract

```sh
uv run pytest -n 3 --dist loadfile api/tests/test_clearance_sees_every_file.py api/tests/test_an_open_flag_holds.py   # while working
TESTS_STAND_ON=2026-12-19T12:00 uv run pytest api/tests/test_clearance_sees_every_file.py   # a Saturday
TESTS_STAND_ON=2026-12-31T20:30 uv run pytest api/tests/test_clearance_sees_every_file.py   # the last evening
SEND_AGAIN=1 uv run pytest --dist loadfile -n 2 api/tests/test_clearance_sees_every_file.py api/tests/test_an_open_flag_holds.py
make check
```

### Tests that fail today

The new file has 18 cases. On the base 12 of them fail, and with the draft all pass:

- eight because the flag does not come up, or the links and the mark go;
- one because the flag on the colleague's file stays after the revocation;
- one because of two answers in the same moment nothing is raised. With a manager as the second person it depends on who comes first;
- two because the helper does not exist.

The other six hold what has to stay: who sees everything, an answer that brings nothing up, and the error that undoes the answer.

### Existing tests that change

| Test in `test_an_open_flag_holds.py` | Becomes |
|---|---|
| "what their own view cannot find stays until clearance sees every file" | One test with the next: a flag that no longer fits goes with the answer, whether or not they may open the other file. That a flag which still fits stays is held by "of two flags each is decided by who may" |
| "a flag about a file they may open goes when it no longer fits" | See above |

`committed_client` in `api/tests/conftest.py` first takes out a session that an earlier test may have left in the app. Without it the test of the same moment fails after a test that signs in as an installation does.

### Browser tests

No new one. The page gets its answer from the API and draws a flag about a file the reader may not open as it does today; `web/src/pages/submission/hold.test.tsx` holds that. The browser tests run where everybody sees every file, and there nothing changes.

### Slips to try

Each was put in alone, and the named test failed.

| Slip | Caught by |
|---|---|
| The run works in the person's session again | 11 cases, among them "same insured brings up a colleague's file" |
| No flag is raised about a file the person may not open | 7 cases, among them the same |
| A revoked clearance looks only at the person's own files | "what a revoked clearance held is looked at …" |
| The run raises the version | "an answer tells nothing …" with one and with two files |
| The person's session does not read again | "the whole office is seen …", "a flag that no longer fits goes …" |
| What has to follow is not handed over | "it is cleared only once every file was looked at" |
| What has to follow starts before the commit | "the whole office is seen …" |
| What is pending is not saved first | "the whole office is seen …" |
| The work runs on a second connection | 21 cases, among them "the whole office is seen …" |
| The session is joined so that closing it loses the work | 12 cases, among them the same |
| An error in the run is passed over | "an error in clearance undoes the answer" |
| The run is logged as the system's | "it is cleared only once every file was looked at" |
| Who sees everything gets a second session too | "who sees everything works in their own session" |

### Where everybody sees every file

Tried without and with the change, with the same 12 answers: two people, two stages, "Same insured" and "Not the same insured", local sign-in and the sign-in of an installation. Each time the answer, the flags, the links, the entries, the stage and the version were equal, and so was the number of database questions (89 to 130).

---

## Definition of Done

- R1 to R8 hold, each by its test.
- The app code stays within the limit in the Goal Capsule.
- `make check` is green, and so are the new tests on a Saturday, on the last evening of the year and with every request sent again.
- `_open_in_view` is gone, and nothing tried and dropped is left in the change.
- The two documents of U3 say what the program does.

**To undo:** revert the pull request. Nothing stored has another form, so nothing has to be changed back. Flags that came up stay until somebody decides them.
