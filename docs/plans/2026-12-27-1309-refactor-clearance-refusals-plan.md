---
title: One place that says why a clearance flag cannot be answered - Plan
type: refactor
date: 2026-12-27
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# One place that says why a clearance flag cannot be answered - Plan

## Goal Capsule

- **Objective:** Someone who has to change when a clearance flag can be answered finds that rule in one place, and a test fails when they get it wrong. What people see, may do and are told stays exactly as it is.
- **Means:** Tests first for what no test notices today. Then one function that only reads is taken out of `resolve_clearance` (KTD1), and one detour between clearance and the workflow goes away (KTD5).
- **Authority:** `AGENTS.md`, then this plan. Facts were read from commit `f66716b34a152daf78f836cdb3eaf88c8f8ccc5c`. The whole change was drafted, tested and compared outside the checkout (see Sources).
- **Stop conditions:** Stop and report on any difference from the old code in a comparison, on a need to change another product file, when the changed lines that are not tests pass 120, or when `origin/main` changes one of the three files in U2 and U3.
- **Execution profile:** One pull request, one coding session, one commit each for U1, U2 and U3. The coordinator decides when it is reviewed and merged.

---

## Product Contract

### Summary

A person answers a clearance flag with a choice such as "this one proceeds". The function behind it does six jobs in 133 lines. This plan takes out the one job that later changes keep reaching for: saying why this answer is not possible as the other submission stands. It also ends a detour in which the hand-off asks clearance, and clearance asks the workflow back.

### Problem Frame

- **Six jobs in one function.** `resolve_clearance` (`api/app/workflow/clearance.py:204`) refuses what does not fit, reads and locks the other submission, refuses what that submission rules out, marks the flag and logs it, carries the answer out, and runs clearance again.
- **The same piece was cut out three times.** Pull request 165 and the two stopped branches that touch this code (items 31 and 52) each took the refusals about the other submission out first, because the page has to ask the same question as the decision. Each has its own version of that function.
- **A wrong order goes unnoticed.** Of 19 swaps of neighbouring steps on this path, today's tests notice two. Of 17 broken rules they notice ten.

**What becomes easier.** Four real changes were put on today's code and on the draft. The table counts the lines each one touches in the part that decides.

| Change | On today's code | On the draft |
| --- | --- | --- |
| Pull request 165, which lets the page ask the same question | 69 | 29 |
| Item 31 | 84 | 46 |
| Item 52 | 269 | 245 |
| The letter rule of 22 November (`77b8e1e`) | 31 | 30 |

A change that shares the question with the page gets much smaller. A change that only adds a rule touches as many lines as before, in a function of 37 lines instead of 133. The tests are the larger gain and would be worth merging alone.

### Key Decisions

- **Behaviour stays exactly as it is, and a fault found on the way is reported, not fixed.** (session-settled: user-directed — chosen over repairing it here: a deliberate change could not be told from a mistake.) The faults are in `found.md`. Governs R3 to R7.
- **The rule that the first broker has priority is not prepared.** (session-settled: user-directed — chosen over building towards it: the owner stopped it.) The function holds today's three refusals and nothing new. Governs R7.
- **Tests first, as a commit that passes on today's code.** They are worth more than the split. Governs R8.

### Requirements

**What becomes easier**

- R1. One function says why a flag cannot be answered this way as the other submission stands. It only reads, and the decision asks it.
- R2. The hand-off puts its own refusal together: first what clearance holds, then whose submission it is. Clearance no longer asks the workflow who a submission is assigned to.

**What stays**

- R3. Each kind of person sees and may do what they do today. A submission that a person may not open stays hidden, also in counts, names, notices and error texts.
- R4. An outdated or missing version is refused before anything is written. A refused answer leaves no log entry, move or changed flag behind.
- R5. Every move between stages is recorded as today. Every check, lock, write, save and follow-on job keeps its place.
- R6. A stop at any point, and two people acting at the same moment, end as they do today.
- R7. No screen, server answer, type, schema, rule, permission, message text, setting, dependency or database connection changes, and no speed-up is attempted. Seeds, the Databricks package, the customer installation and restricted research are not touched. The change stays below 200 lines that are not tests.

**Proof**

- R8. Lasting tests cover each gap that an ordinary change could fall into. Each is seen to fail on a broken copy before the first review.

### Acceptance criteria

- AC1. `resolution_refusal` in `api/app/workflow/clearance.py` holds the three refusals about the other submission, and no write, save or lock. `resolve_clearance` asks it once and no longer holds them. Covers R1.
- AC2. `api/app/clearance/holds.py` has no function `refuse` and imports nothing from `app.workflow`. Covers R2.
- AC3. The comparison reports `0 difference(s)` in 49 cases. Covers R3 to R6.
- AC4. The stop comparison, with the follow-on jobs running, reports `0 difference(s)` in 278 runs on each side. Covers R6.
- AC5. The 14 new test cases pass on the commit of U1, where the product code is today's, and on the final commit. The broken copies end as listed under Easy to get wrong. Covers R4, R8.
- AC6. The size command under Commands adds up to less than 120 and names only the three files of U2 and U3. Covers R7.
- AC7. `make check` fails no test that passes on today's code, and the CI job "Restricted Apps package" passes. Covers R7.

### Scope Boundaries

- The faults in `found.md` stay as they are.
- Of the ten functions measured below, only `resolve_clearance` is worth changing now. A change to the others stays in one place, or can wait until somebody needs it.

### Deferred to Follow-Up Work

Two later parts are sound on their own. Neither is worth doing before someone needs that place.

| Part | Size | When |
| --- | --- | --- |
| One definition for each tab of the clearance queue. A new tab touches six places in `api/app/clearance/shapes.py` today | About 150 to 220 lines | When a tab is next added or changed |
| Clearance's decisions move from `api/app/workflow/` to `api/app/clearance/`, as the other stages have theirs | About 660 lines | Not before the stopped branches are decided. They would conflict badly |

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Cut where the code has finished reading the other submission.** `resolution_refusal` takes the session, the submission, the flag, the choice and the other submission, and gives back the words or nothing. Its text is today's, with `return` in place of `raise`.
- KTD2. **Carrying the answer out stays in `resolve_clearance`.** A function for it would need seven values, and since November one merged change and one stopped branch touched it.
- KTD3. **The first four refusals stay where they are.** They come before the other submission is read and locked, so moving them would move the lock.
- KTD4. **The function asks for the day itself, and last, as today.** Taking the day as a value, as pull request 165 does, would add a read to the answers that are refused before it.
- KTD5. **The hand-off's refusal is put together in `api/app/workflow/handoff.py`.** It asks `holds.reason` and then `assigned_to_you`, in today's order. `holds.refuse` goes: its one caller was the workflow, and it sent the question back there.
- KTD6. **Imports inside functions stay inside.** Loading any part of `api/app/workflow/` loads every stage file, so moving them up would close a circle.
- KTD7. **The new tests stand in a file of their own.** No other branch has it, so they add no conflict.

### What is mixed up, measured

244 functions were measured in `api/app/clearance/`, `api/app/workflow/`, `api/app/routers/clearance.py` and `api/app/routers/common.py`. These are the ten longest or most tangled.

| Function | Lines, branches | Its jobs | Called by | Merged changes since November | A change today |
| --- | --- | --- | --- | --- | --- |
| `queue`, `api/app/clearance/shapes.py:189` | 148, 24 | Counts every tab, picks and sorts one, builds its rows | One route | 4 | A new tab touches six places in this file |
| `record_letter`, `api/app/clearance/letters.py:176` | 137, 38 | Checks a letter, stores it, words the log entry | The workflow and the seed | 1 | One place |
| `resolve_clearance`, `api/app/workflow/clearance.py:204` | 133, 31 | The six named above | One route | 3 | Three branches had to cut it first |
| `_match_insured`, `api/app/clearance/engine.py:247` | 117, 29 | Compares insureds, joins an exact match, raises flags | Clearance's run | 1 | One place |
| `item`, `api/app/clearance/shapes.py:105` | 75, 17 | Words a flag, hides what a person may not see, lists the choices | The queue and the submission's page | 3 | One place |
| `screen`, `api/app/clearance/sanctions.py:191` | 74, 28 | Compares names, stores the result, renews matches | Clearance's run and the connector for sanctions lists | 2 | One place |
| `clearance`, `api/app/clearance/shapes.py:342` | 72, 15 | Gathers a submission's clearance page | One route | 5 | One entry for each new part |
| `_clash`, `api/app/clearance/engine.py:467` | 66, 25 | Says whether two submissions clash, and why | `_raise_flags` | 2 | One place |
| `_log`, `api/app/clearance/sanctions.py:286` | 59, 13 | Words the log entry of a screening | `screen` | 1 | One place |
| `waits_for`, `api/app/clearance/letters.py:442` | 57, 23 | Says whether a letter is missing | The page and the decision | 1 | One place |

**Where the two areas reach into each other.** `api/app/workflow/clearance.py` imports clearance inside its functions ten times, because clearance is the only stage whose decisions are carried out in `api/app/workflow/`. Clearance imports the workflow to move a submission, for lists of stages and for the actions the page may show. The one place where a question goes there and straight back is `holds.refuse`. The two areas still need each other after this change, so `TWO_WAY` in `api/tests/test_module_boundaries.py` stays as it is.

### Who may see and do what

Taken from the running code: 71 requests for each of eight kinds of person, on the local app and with the installed app's sign-in. Both versions gave the same 1,136 answers, 304 of them refusals.

| Kind of person | Reads flags and counts | Answers a flag | Hands off |
| --- | --- | --- | --- |
| Underwriter | Yes | Yes | Their own. Another's is refused with "Assigned to someone else" (409) |
| Assistant | Yes | Yes | No (403) |
| Underwriting manager | Yes | Yes | Yes |
| Actuary, administrator, configuration owner, configuration approver | Yes | No (403) | No (403) |
| Technical lead | No (403) | No (403) | No (403) |

On the local app nobody's view is limited. With the installed app's sign-in it is, except for the manager and the configuration owner:

| What a limited person asks for | What they get |
| --- | --- |
| A submission that is not theirs | "Submission not found" (404), for the page, an answer and the hand-off. Where their role does not allow the action, they get the 403 of the first table |
| Their own submission, flagged against a hidden one | "A possible conflict with another file", with no reference and no choice |
| An answer to that flag, sent anyway by someone whose role may answer | Refused (422), and the other submission is not named |
| Counts and lists | Only their own: 2 waiting where the manager sees 8 |

### High-Level Technical Design: the order of the steps

Only the code of step 8 moves. It is asked at the same place, and every other step stays as it is.

| Step | Where today |
| --- | --- |
| 1. Role (403), submission (404), flag (404) | `api/app/routers/clearance.py:160`, `:166`, `:174` |
| 2. Both submissions locked, in the order of their numbers | `:178` |
| 3. Submission read again, flag locked and read again | `:179`, `:180` |
| 4. Version compared under the lock, then whether the action is allowed (409) | `:181` |
| 5. Reason, still open, not too early, answer fits (422) | `api/app/workflow/clearance.py:216` to `:231` |
| 6. Other submission read as this person may see it, hidden refused (422) | `:232` |
| 7. Other submission locked and read again | `:237`, `:238` |
| **8. Has ended, gone or ready for rating, letter missing (422)** | `:241` to `:268`. **After the change in `resolution_refusal`, in the same order** |
| 9. Flag marked, answer logged | `:271`, `:272` |
| 10. Insureds joined, or a submission moved to blocked and logged, with its follow-on jobs noted | `:287` to `:331` |
| 11. Clearance runs again unless the submission has ended | `:334` |
| 12. Answer built, then everything saved at once | `api/app/routers/clearance.py:190`, `api/app/db.py` |
| 13. Follow-on jobs, each with a session of its own | `api/app/listeners.py` |

The hand-off checks the version, then what clearance holds, then whose submission it is. That order stays (KTD5). Nothing on these paths writes a record outside the database.

What a person sees after a stop, today and after the change:

- **A stop before the save** leaves nothing of the answer. The person gets an error and presses again.
- **A stop just after the save** leaves the whole answer. The person gets an error, and pressing again says that the submission has changed (409). Follow-on jobs that had not finished are lost, as today: a submission that was just cleared stays cleared and is not triaged.

### Two people at the same moment

The first request was held at a lock or just before its save until the database reported that the second was waiting. No waiting time decided anything. Both versions gave the same results.

| First | Second | Decided by |
| --- | --- | --- |
| Answers a flag: stored | Answers the same flag: 409, the submission has changed | The lock, then the version |
| Answers the flag of one submission: stored | Answers the flag of the other one, raised against the first: 409 | The same |
| Hands the other submission off: done | "This one proceeds": 422, already ready for rating | The lock, then step 8 on what is read again |
| "This one proceeds": the other is blocked | Hands that one off: 409 | The lock, then the version |

### Easy to get wrong

Broken copies of the draft were made, each with one slip. "New" is the table test of U1, "hidden" the test beside it.

| Slip | What a person would get | Fails |
| --- | --- | --- |
| The refusal is worked out and not raised | An answer that should be refused is stored | 3 existing, new |
| The refusal is asked for before a hidden submission is refused | Other words about a submission they may not see | hidden |
| Only a withdrawn submission counts as ended | An answer in favour of a submission that is over | new |
| An ended submission is not refused at all | The same | 1 existing, new |
| Every answer is refused once the other has ended | A flag that nobody can answer | new |
| Any incumbent excuses an ended submission | An answer in favour of a submission that is over | new |
| The incumbent's own policy counts as ended | The incumbent cannot keep the account | 1 existing |
| Ready for rating is not refused | A submission that was handed off is blocked | 1 existing, new |
| In review is refused too | A flag that cannot be answered | new |
| The letter is asked for before ready for rating | A reason that no letter would change | new |
| No letter is asked for, or without the other submission | A broker displaced without a letter | 1 existing |
| The words are cut | A refusal without the way out | new |
| The flag is marked before the refusals | A refused answer that is half there | 2 existing, new |
| The version is not compared | An answer given on an old page is stored | 3 existing on other actions, new |
| Version and access are checked after the decision | A refusal, or a change half made, where the page is only old | 20 existing, new |
| The hand-off asks whose it is first, or leaves one question out | Another reason, or a hand-off that should wait | 1 existing each |
| "The other submission no longer exists" is lost | Nothing: no code empties that field | none; the comparison notices it |

**What the calls before can return.** `queries.counterpart` gives a submission, or nothing with "hidden", or nothing without it. Hidden is refused first, so the function meets nothing only when a flag names no other submission. `holds.reason` and `letters.waits_for` give words or nothing.

**Swaps that no test notices, also with the new ones.** All 33 cases that are not about roles ran on each copy and were compared with an unchanged copy.

| Swap | What it changes |
| --- | --- |
| This submission is read again before the lock. The flag is read again before the submission | Nothing. The version is compared later, under the lock |
| The other submission is locked before hidden is refused, or read again before its lock, or refused before both | Nothing. Step 2 already holds the lock, step 6 reads it after that, and a hidden one is not there to be locked |
| Ready for rating before ended | Nothing. Each belongs to another answer |
| Log entry before the mark. Move before the log entry. Pending rows written later or earlier | Nothing. All are in one save, and entries of one save carry the same time |
| Version and access checked before the flag is read again, or before the lock | Needs split-second timing. With the second, two people answering each other's flags block each other, and one gets a server error |
| The first four refusals in another order, or the hidden one before the fourth | Only a request made by hand meets it. The words change for a person who may see the submission, or say less |

### Existing tests and the gap

- **Answers and stages:** 17 tests in `api/tests/test_clearance.py` reach these lines, `test_each_resolution_and_the_stage_it_leads_to` among them. They prove each answer, the letter rule and the incumbent.
- **Access:** `api/tests/access/` proves the role of each route. `api/tests/test_limited_reader.py` proves what a limited person is sent.
- **Version:** `api/tests/test_depth_machinery.py` and `api/tests/test_submissions.py` prove the check itself, on other actions.
- **Hand-off:** `test_the_hand_off_is_the_assignees` and `test_a_possible_sanctions_match_holds_the_hand_off_until_a_person_decides` prove both halves of its refusal and their order.
- **Two people at once:** no test, before or after. It needs split-second timing, and the comparison runs it with locks.
- **The gap:** what may be answered in each state of the other submission, that an old page or a refused answer leaves nothing behind, and that an answer about a hidden submission is refused the same way in every state. U1 closes it, and nothing else is added.

### The packaged apps

- No package list, lock file, build script or evaluation names one of the three files, and the change adds no product file. `evals/` and `synth/` import neither area.
- `api/tests/test_module_boundaries.py` checks which way modules depend on each other and what each customer package holds. All 39 tests pass on the draft.
- The CI job "Restricted Apps package" builds, installs and starts the package and clears a submission in it. It answers no flag. The comparison covers that with the installed app's sign-in, but from the source tree and not from the package.

### Who else changes these files

Merged in a scratch copy, today and with the whole change:

| Branch | Conflicts today | With the change | Of these in `api/app/workflow/clearance.py` |
| --- | --- | --- | --- |
| Item 52, stopped | 54 | 57 | 3 |
| Item 31, stopped | 51 | 53 | 2 |
| Pull request 165, open | 31 | 35 | 4: the same cut under another name, so one side is taken |
| Pull request 173, open | 0 | 0 | 0 |

The conflicts grow only slightly. Pull request 161 touches none of these files. The branch of item 73 is already part of `main`. None of these branches changes `api/app/clearance/holds.py` or `api/app/workflow/handoff.py`.

### Size, rollback, assumption

- **Size:** 85 changed lines that are not tests, 45 added and 40 removed: 72 in `api/app/workflow/clearance.py`, 9 in `api/app/clearance/holds.py` and 4 in `api/app/workflow/handoff.py`. The tests add 140 lines.
- **Rollback:** Revert the pull request, or the commits of U2 and U3, each alone if wanted. The tests of U1 pass on the old code. No stored data, setting, migration or name used elsewhere is involved.
- **Assumption:** The code behaves the same with this computer's Python and PostgreSQL as with the versions CI uses.

### Sources

- The trial folder, on the owner's computer only: `/Users/kai622/orca/private/uw54-workflow-63/trial/`. Its `README.md` says how to repeat every check, and `draft.patch` is the whole change with its tests. This plan governs where they disagree.
- `/Users/kai622/orca/private/uw54-workflow-63/found.md`: the faults found on the way.

---

## Implementation Units

### U1. The tests first

- **Goal:** The rules about the other submission, the version and hidden submissions are tested, on today's code. Covers R4, R8.
- **Files:** `api/tests/test_clearance_refusals.py` (new).
- **Approach:** Take it from `draft.patch`. It borrows the book of `api/tests/test_clearance.py` and the limited person of `api/tests/test_limited_reader.py`.
- **Execution note:** Run it on today's code and on the broken copies before U2 starts.
- **Test scenarios:**
  - `test_where_the_other_submission_stands_decides_what_can_be_answered`, a table of 11 cases. Each first sends an outdated version and gets 409 with nothing stored. Then:
    - The other has ended, in each of its five ways, and "the other proceeds": 422 with the exact words, nothing stored.
    - The other is declined, and "carry on" or "this one proceeds": accepted, and the other stays declined.
    - The other is in review, and "this one proceeds": accepted, and the other is blocked.
    - The other is ready for rating, and "this one proceeds": 422 with the exact words, nothing stored. Once without an incumbent, and once with an incumbent and a missing letter, where the words are still those about ready for rating.
    - This submission is the incumbent's, the other is withdrawn, and "the other proceeds": 422, nothing stored.
    - Each accepted case logs the answer once and each move once, and nothing else.
  - `test_an_answer_about_a_hidden_submission_never_says_where_it_stands`: the hidden submission is cleared, ready for rating or declined. Each of three answers gets the same 422, and nothing is stored.
- **Verification:** All 14 cases pass on today's code.

### U2. The function that says why not

- **Goal:** Why a flag cannot be answered as the other submission stands is written in one function. Covers R1, R3 to R6.
- **Dependencies:** U1.
- **Files:** `api/app/workflow/clearance.py`.
- **Approach:** KTD1 to KTD4, KTD6. `draft.patch` has the wording. The function stands right before `resolve_clearance`.
- **Test scenarios:** The 14 of U1, and the existing tests under Commands.
- **Verification:** The tests pass, AC1 holds, and the comparison shows no difference.

### U3. The detour

- **Goal:** The hand-off no longer asks clearance for an answer that the workflow gives. Covers R2.
- **Dependencies:** None. It comes after U2 so that each commit can be compared alone.
- **Files:** `api/app/clearance/holds.py`, `api/app/workflow/handoff.py`.
- **Approach:** KTD5.
- **Test scenarios:** Both existing tests of the hand-off named above. They fail on the three broken copies of this line.
- **Verification:** The tests pass, AC2 holds, and the comparison shows no difference.

---

## Verification Contract

### Commands

From the repository root, with PostgreSQL running:

```sh
uv run pytest api/tests/test_clearance_refusals.py api/tests/test_clearance.py api/tests/test_limited_reader.py api/tests/test_handoff.py api/tests/test_ownership.py api/tests/test_triage.py api/tests/test_outcomes.py api/tests/test_outcomes_depth.py api/tests/test_submissions.py api/tests/test_depth_machinery.py api/tests/access api/tests/test_module_boundaries.py
make check
git diff --numstat origin/main -- . ':!api/tests' ':!docs'
```

On the draft the first command passes 2,800 tests. `make check` was not run there.

From the trial folder, as its `README.md` says under "Repeat the proof on the final commit":

| Check | Must end with | Time |
| --- | --- | --- |
| `plain.sh` | `0 difference(s)`, with different fingerprints for old and new | About 40 seconds |
| `LISTENERS=inline stops.sh ... every` | `278 runs on each side, 0 difference(s)` | About 2 minutes |
| `broken_run.sh`, then `broken.py table` | The copies end as listed under Easy to get wrong | About 4 minutes |

### What the comparison runs

- **Cases:** every answer to every kind of flag; two flags on one submission; two submissions flagged against each other; the same insured, confirmed or not; a letter that is missing, pending or in force; a flag found after clearance; too early; the other submission ended, handed off or gone; an answer that does not fit; a flag already answered; an outdated and a missing version; a hidden submission and a hidden policy; a withdrawal; a clearance that lapses; one that is taken back; the hand-off, held for each reason, by others and by its own underwriter; two people at once; and each kind of person.
- **Stops:** four accepted answers, a refused one and a hand-off were each stopped at every lock, write and save, 155 places in all. At each the program was killed, and at 117 of them it also failed with an error. Then it was started again and the person carried on.
- **What is compared:** every database statement with its values, lock, save, undo, follow-on job and log line, all in order; then the rows, the files and the server's answers. Each run has its own copy of one seeded database.
- **Result on the draft:** 1,850 answers, 417 of them refusals, and 50,064 steps in order, with 0 differences. The old code run twice also shows none.

### What it does not show

- That the old code is right: it shows sameness only.
- Requests in an order that is not among the cases, or more than two people at once.
- The pages in a browser. The browser tests were not run for this plan.
- A real model. In these cases the program says that none is available.
- Follow-on jobs in their background threads. They ran straight after each save, and not at all in the four cases with two people at once.
- An answer to a flag inside the built package (see The packaged apps).

---

## Definition of Done

- AC1 to AC7 hold on the final commit, and every command above was run on that commit.
- The diff touches only the files named in U1 to U3.
- Each new test case was seen to fail before the first review, and the report says on which copies.
- The report gives the numbers, the line count and anything not run. The scratch databases are gone.
