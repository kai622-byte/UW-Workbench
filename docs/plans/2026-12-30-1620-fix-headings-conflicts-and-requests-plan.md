---
title: Headings, conflicts and requests that say what is so - Plan
type: fix
date: 2026-12-30
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Headings, conflicts and requests that say what is so - Plan

## Goal Capsule

- **Objective:** An underwriter who checks a submission can tell which policy period or vehicle group each value belongs to. The card "Conflicts" shows the conflicts and only those, and an ordinary client with two carriers has none. What the broker was asked for counts as received only when it came.
- **Means:** Give each period and each vehicle group a name and a place where the page's values are put in order (KTD1). Let the API send the conflicts themselves in place of their number (KTD3). Compare the application's carrier with the current loss runs only (KTD4). Ask what came since the question (KTD5).
- **Authority:** `AGENTS.md`, then this plan. The base is commit `57120d6e48c9455c2b225c50ab11925fa15e92a2` on `main`. It holds the two changes this one stands on: "Nothing lost when documents and emails are read" (`docs/plans/2026-12-30-1440-fix-reading-documents-and-emails-plan.md`) and "What only the deleted email said" (`docs/plans/2026-12-30-1540-fix-what-only-the-deleted-email-said-plan.md`). The whole change was drafted and tested outside the checkout, on earlier drafts of those two. What the base changes for the draft stands under Sources.
- **Stop conditions:** Stop and report when a migration or a change to what a model is asked seems necessary, when an underwriter agent's tool would answer differently from today, when the accuracy report changes, when an existing expectation other than the one in KTD6 has to change, or when the app code passes 180 added lines.
- **Execution profile:** One pull request by one coding session, with one review. The three parts do not depend on each other, but they are small and touch the same pages, so they go together.

---

## Product Contract

### Summary

Three places tell the underwriter something that is not so. The review page puts all policy periods under one heading and mixes their values. The card "Conflicts" lists notes that are no conflicts and leaves out real ones, and it calls a second carrier a conflict. The list of what the broker was asked for says "received" for things that never came. This change puts the three right. It adds no page, button, permission, table or model call.

### Problem Frame

Each point was seen on made-up files that took the same way as real ones, on a running copy or in a test.

- **Fifteen periods under one heading.** Under "loss period" stand first all lines, then all starts, then all ends, then all carriers. Nobody can tell which start belongs to which end, so "Confirm" is a guess. In the sample book this is so on each of the 59 files with loss runs. Vehicle groups read the same way, on 80 of the 173 files that have any.
- **The card lists the wrong notes.** Its number counts the conflicts, but its lines are the first three notes of any kind. With two unclear premiums, an unknown office and two names for the insured, it says "2 conflicts" and shows the premiums and the office. The two names are not among them.
- **A conflict that is none.** The application names one carrier. A client with general liability at one carrier and workers compensation at another gets "The current carrier differs". So does a client who changed carriers two years ago. Both are ordinary.
- **Received, but it never came.** A loss run for 2022 was asked for. Then the effective date moves by a year, and 2022 is no longer one of the five years. The list says "received … by email", because some loss run is on the file. The same happens to a statement of values when the property line is dropped.

**Is anything stored wrong today?** Two things. The note on the carrier stands on a submission until its documents are compared again. A request that was closed as received keeps that entry. Neither is changed by hand (see "Submissions that exist already").

### Key Decisions

- **A heading says what the record is, in the words of the values below it.** "Loss run" comes first, because it names the document to look in. The heading follows the value that counts now: when a person corrects a date, it changes too. Governs R1 to R3.
- **A missing document is not a conflict.** "Loss run needs to be by line of business" says that something has to be asked for. It stays on the review page and in the list of what to ask, and no longer counts on the card. Governs R5.
- **The carrier is in doubt only when none of the current loss runs is that carrier's.** The application has one field for the current carrier, not one for each line. So a second carrier says nothing about the first. When no current loss run comes from the carrier named, one of the papers is out of date or wrong, and a person should look. Governs R7 and R8.
- **"Not received" is said plainly, without a reason.** "No longer needed" would be untrue in one case: the period was on the file all along under another line, and a person corrected the line. Governs R11.
- **What an underwriter agent reads stays as it is.** From the same submission its tools give the same answers as today, in words and in order. A change there is a change to what a model is given and belongs in a change of its own. Only a note that is no longer made does not reach the agent either. Governs R12.

### Requirements

**Review page**

- R1. Each policy period of a loss run and each vehicle group stands under a heading of its own, with all its values below it.
- R2. The headings of two records differ. Two vehicle groups that read the same get "(1 of 2)" and "(2 of 2)".
- R3. The periods stand by line, and within a line from the oldest to the newest.
- R4. The heading of a vehicle group or a claim that a person typed in ends with "added by hand". One corrected value does not make a record typed in.

**Conflicts**

- R5. The card counts and lists the notes that say two papers disagree, and no others, in the order of the review page.
- R6. With more than three the card says how many more are on the review page.
- R7. A loss run of another carrier is no conflict when another current loss run is the named carrier's, when its periods ended before the last year, or when its line is not asked for.
- R8. When none of the current loss runs is the named carrier's, there is one note that names them all.

**What the broker was asked for**

- R9. A document that was asked for counts as received when one of its kind is on the file. Loss runs count only when they came onto the file after the question, for a missing year with a value for that year and line.
- R10. When the line was dropped, or is no longer asked for, nothing that was asked for with it counts as received.
- R11. What is no longer missing although nothing came is closed as "not received", in the list and in Activity, and has no green tick.

**Kept as it is**

- R12. The tools of an underwriter agent answer as today: the same headings, the same order, the same rule for what counts as a conflict.
- R13. The stage, the score, the tier, the rules and the summary read none of this and do not change.

### Words on the screen

"Before" is what stands there today. All names are made up.

| # | Where, and when it shows | Before | After |
| --- | --- | --- | --- |
| W1 | Review page, a policy period | "loss period", once for all | "Loss run, general liability, Feb 21, 2022 to Feb 21, 2023" |
| W2 | Review page, a vehicle group | "vehicle group", once for all | "6 vehicles: trucks, tractors and trailers (light, local, OR)". What is missing in the brackets is left out; with nothing in them there are none. One vehicle: "1 vehicle: …" |
| W3 | Two vehicle groups that read the same | the same heading for all | "… (1 of 2)", "… (2 of 2)" |
| W4 | A vehicle group or claim a person typed in | "vehicle group"; "Claim 4471-B" | "4 vehicles: special types (local, OR), added by hand"; "Claim 4471-B, added by hand" |
| W5 | Overview, "Conflicts", up to three | "2 conflicts to check across the documents", then the first three notes of any kind | the same line with the right number, then the conflicts |
| W6 | The same, more than three | nothing about the rest | small and grey below the three: "2 more are on the review page." One: "1 more is on the review page." |
| W7 | The same, none | "No conflicting values found." | the same, now also when the only note is that a loss run is not by line |
| W8 | The note on the carrier: another line is with another carrier | "Across documents: The current carrier differs: …" | nothing |
| W9 | The same: earlier years are with the carrier before | the same note | nothing |
| W10 | The same, when none of the current loss runs is the named carrier's | one note for each loss run | one note: "Across documents: The current carrier differs: dogwood application.pdf says Osprey Mutual; dogwood loss run.pdf says Greyfriars Indemnity" |
| W11 | "Drafts for the broker", "Resolved", when nothing came | "General liability: no loss run for 2022: received Dec 30, 2026 by email", or "…: no longer missing since Dec 30, 2026, with nothing to show it arrived", with a green tick | "General liability: no loss run for 2022: no longer missing since Dec 30, 2026, but not received", without the tick, at the same indent |
| W12 | Activity, the same case | "Received what was asked for: …", or "No longer missing, with nothing to show it arrived: …" | "No longer missing, but not received: General liability: no loss run for 2022" |

What did arrive reads as before: "received Dec 23, 2026 by email", with the tick. A note on the carrier that is no longer made is also gone from the page "Files", the review page and the count in the daily brief.

**Pairs to look at before and after,** all as an underwriter, light theme, the same clicks on both:

1. A submission with several policy periods: "Review values against their source", the values scrolled to the first period, 1440 wide.
2. The same at 390.
3. A submission with three vehicle groups, the same way, 1440.
4. A submission with two unclear premiums, an unknown office and two names for the insured: Overview, the card "Conflicts", 1440.
5. A submission with general liability at the carrier the application names and workers compensation at another: the same card, 1440.
6. A submission whose loss run for one year was asked for and whose effective date then moved by a year: "Drafts for the broker", "Resolved", 1440.

### Submissions that exist already

| What | On an existing submission |
| --- | --- |
| Headings and their order (R1 to R4) | right at once, because they are worked out when the page opens |
| The card's number and list (R5, R6) | right at once, for the same reason |
| A note on the carrier that is no conflict (R7) | stays until the documents of that submission are compared again: with its next email, after "Read again" or a corrected kind of document, or when an email that brought documents is deleted |
| Requests that are still open (R9 to R11) | closed by the new rule from now on |
| Requests already closed as received, and their lines in Activity | stay. Activity is never rewritten |

### Acceptance criteria

New tests are in `api/tests/test_review_headings.py` (new), `test_checks.py`, `test_drafts.py` and `test_after_a_deletion.py`, and in the page tests. "Fails today" was seen on the drafts of the two changes before this one, and the code these tests fail on does the same on the base. The four tests in `test_after_a_deletion.py` (one in AC4, three in AC8) are not in the draft. They were run on the base with the draft and with the rule of KTD5, and pass there.

- AC1. `test_every_record_of_the_sample_book_has_a_heading_of_its_own` (R1, R2): on every open sample file with more than five periods and groups, no record is torn apart and no two read alike. Fails today.
- AC2. `test_policy_periods_stand_by_line_from_the_oldest_on` (R3, W1) and `test_a_corrected_date_is_in_the_heading_too` (R1). Both fail today.
- AC3. `test_vehicle_groups_say_what_the_document_says` (R2, W2, W3) and `test_a_record_that_a_person_typed_says_so` (R4, W4). Both fail today.
- AC4. `test_only_conflicts_are_listed_as_conflicts` (R5): three other notes, a loss run not by line and two names give one conflict, the names. Fails today. In `web/src/pages/submission/index.test.tsx` the card is drawn with one, three, four and five conflicts (R6, W5, W6). With none it keeps today's sentence (W7), which the existing test "keeps the way to the conflicts only while there is a conflict" holds. `test_a_note_that_quotes_a_deleted_document_goes_from_the_value_that_stays` in `test_after_a_deletion.py` holds the words "(file name) says …": with them a later document's note is written on a value, and by them it is found and taken out again when that document's email is deleted. It passes today already and has to stay green. Its text is in U2.
- AC5. `test_a_second_or_a_former_carrier_is_no_conflict` (R7, W8, W9), six cases, five of which fail today: another line with another carrier, a carrier that changed two years ago, only the former carrier's years, a line that is not asked for, a loss run printed by an administrator whose period names the carrier, and one without a carrier.
- AC6. `test_the_current_carrier_is_in_doubt_when_no_current_loss_run_is_that_carriers` (R8, W10), four cases, two of which fail today. The other two hold what is right already: a loss run without dates, and an application without an effective date.
- AC7. `test_a_year_that_is_no_longer_asked_about_was_not_received` (R9 to R11, W12), with a moved date and with a dropped line, `test_the_days_of_the_years_move_over_an_old_loss_run` and `test_a_value_of_another_record_is_not_the_one_asked_for` (R9). All fail today.
- AC8. `test_a_statement_of_values_is_received_only_when_there_is_one`, `test_a_loss_run_is_received_for_its_own_line` and `test_a_loss_run_by_line_is_received_when_one_came` (R9, R10): each with something that came and something that did not. The second case of each fails today, the first holds what is right. When a loss run counts as come (R9, R11) is held by four more. Their text, but for the second, is in U3.
  - A loss run by line comes after the question, with the same claim and the same policy periods as the one on the file, or with the claim alone: received. `test_the_same_claims_by_line_were_received`. Passes today.
  - A year that was missing comes after the question: received. `test_a_year_that_came_was_received`. Passes today.
  - An email that has lain unsorted since before the question is tied to the submission after it: received. `test_a_loss_run_tied_to_the_file_after_the_question_was_received`. Passes today.
  - An older email is deleted after the question, and the values of a paper that stays are written once more: not received. `test_what_a_deletion_writes_again_was_not_received`. Fails today, and on the draft as it stands.
- AC9. `test_the_agents_tools_answer_as_before` (R12): headings, order and count. It passes with and without the change, as it must.
- AC10. In the page tests: two records that read alike stay apart (`Review.test.tsx`); what was not received has the words of W11 and no tick (`drafts.test.tsx`).
- AC11. R13 gets no new test. The existing tests of the stage, the score, the tier, the rules and the summary pass unchanged, and the accuracy report is the same.

### Scope Boundaries

- **Not built, because it cannot happen:** a heading for a period without a line, a start or an end, and for two periods that read the same. The database requires all three and holds one period for each line and start. Nor for a claim without a number: a document's claim without one is not stored but noted, and by hand it is refused.
- **Left for later:** a request closes when the submission next changes, when the next draft is written, or in the nightly run, not in the moment a line is dropped. Until then it stands among the open ones. "General liability sales, 2022-02-21" keeps its form of the date, because an underwriter agent reads that heading too.

### Known limits

- A carrier's name that is written in two ways ("Osprey Mutual" and "Osprey Mutual Insurance Company") still counts as two carriers, as today. Capitals, blanks and punctuation do not matter.
- The current loss runs are those whose period ends after the day one year before the effective date. When the current policy is with a new carrier and its loss run has not come, there is no conflict. The missing year is asked for instead.
- The comparison of the carriers reads what the documents say, not what a person corrected since, as today.
- A person who corrects a period's line after the question brings no new value onto the file. The year is then closed as "not received", although the right paper is there. That is the careful way round: it claims nothing that is not known. A document whose kind a person corrects after the question, or the model gives only then, counts as received by email. It did come by email, only before the question.
- A loss run that could not be read at first and is read with "Read again" after the question is closed as "not received": it was here before, and nothing came since.
- "Loss runs by line of business" stays open, as today, for as long as the paper that is not by line is on the file, also when the right one has come beside it. The line's loss run and its years are then closed as received. The open one a person closes with "Mark as received".
- Deleting an email has two rare effects. A claim that it brought stays when a person had excluded that claim. Its heading then ends with "added by hand", because only the person's entry is left. And a request for a single value that several records have, for example the year a building was built, can be closed as received although nothing came: when the building with the gap goes with the email, and another building's year is written once more from another paper.
- A window that was open while the new version was installed asks for the old number and cannot show the card rightly until the page is loaded again.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **The names are given where the records are put in order.** `_Labels` in `api/app/intake/review.py` already names buildings, vehicles and claims and gives each a place. It gets the periods and the vehicle groups. Without a place all of them share the first one, and the values are sorted by field; that is the mixing.
- KTD2. **The page groups by record, not by heading.** `Review.tsx` compares `subject_id` as well as the heading. Coverage and broker values have headings of their own although they belong to the submission's record, so the heading still counts too.
- KTD3. **`conflicts` takes the place of `conflict_count`.** One list from `decisions.conflicts` gives the number and the lines, so they cannot differ again. The kinds of note that are no conflict stay in one place, `KEPT_ATTENTION`, with the loss run that is not by line added for the card only.
- KTD4. **`_current_carriers` in `checks.py` says who insures the client now.** It takes the periods that end after the day one year before the effective date, on the lines asked for. A period's own carrier goes before the one at the head of the loss run, because an administrator may have printed it. A loss run without dates counts, since nothing says that it is old. Without an effective date the latest period's end stands in for it.
- KTD5. **A document is proof by being there, a loss run only by coming later.** An item is on the list because no document of its kind was there. If one is there now, it came since, also when its email had lain unsorted since before the question. Loss runs are different: some for other years were there all along. So a policy period or a claim counts only when its paper came onto the file after the question, whenever its email arrived. A loss run by line needs the time too, because the one that was not by line may stand beside an older one.
  - **Which time counts.** The question is the `created_at` of the request (`AskItem`). A loss run has the time of its document: `updated_at` of `Document`. Every write of the program to the document's row sets it, by the database's clock, and the table below names those writes. The fact has to be newer than the question too. A value from a delivery, and every value that is no loss run, counts by the time of its fact alone.
  - **Why no other time.** Three were tried, and each fails a test of AC8. The time of the fact: when an email is deleted, the base writes the values of the papers that stay once more, as new facts, so an old paper would count as new. The time of the record (`LossPeriod`, `Loss`): a paper by line that repeats a claim makes no new record, so the right paper would not count. `created_at` of the document: an unsorted email has it from before the question.
  - **A fact whose source is a person never counts for a loss run.** A claim typed by hand is no loss run in `_missing_documents` (`api/app/risk/findings.py`) either, and the correction of a value whose document was deleted becomes such a fact.
  - **Do not compare a request with `started_at` of a reading or `reviewed_at` of a fact.** Those come from the program's clock and the request's time from the database's. The tests hold the two on different days.
- KTD6. **One existing expectation changes.** `test_documents_that_disagree_are_caught` in `test_checks.py` alters the carrier at the head of a loss run whose periods name the right one. By KTD4 that is no conflict any more, so the test takes the periods' own carriers out.
- KTD7. **The agent's tools keep their answers by one switch.** `get_facts` calls `fact_list(…, name_groups=False)`, which leaves the vehicle groups without a heading and a place, as today. It never returns loss runs or claims, so their headings do not reach it. `get_conflicts` counts its own items, with the filter it has today.

### What sets the time of a document (KTD5)

A write to a document's row that nobody thought of would turn "not received" into "received". These are all there are on the base. "The list" is "Resolved" under "Drafts for the broker", once the request closes.

| Write | Where | What the list then says of a loss run |
| --- | --- | --- |
| A file arrives with an email, or is taken out of an email attached to it | `_store_attachment` in `api/app/intake/pipeline.py` | "received … by email", once its email is tied to the submission |
| The model says what kind it is, in the same step | `_classify`, there | the same |
| The model says so only later: none answered when the file came, and the email is worked again after the question, by a person or, when the work was interrupted, at the program's next start | `_classify`, there | "received … by email". It came before the question, but counted as no loss run until now |
| The email is tied to the submission | `_assign`, there | "received … by email" |
| A person corrects the kind | `set_document_type`, there | "received … by email" (Known limits) |
| An email attached to an email is opened | `_open_attached_emails`, there: page count, kind and what was found, on the row of the attached email itself | nothing. No loss run is read from that row, and it is written only before the email is tied |
| A delivery brings a file, and its values say what kind it is, in the same step | `api/app/ingestion/deliveries.py` | nothing. A delivery always opens a new submission, so no question is older than its files |
| The sample book is written | `api/app/seed/intake.py` | "received … by email" for a question that the sample book itself asked, because the whole book has one time. A question asked on it later is not affected |

These do not write to the row, so the list says "not received" when nothing else came: a reading and its end, "Read again", an email worked again with nothing new in it, and the deletion of another email. That was seen by recording what the database was sent. Nor do the AI check, the references the database itself empties when a delivery or a person goes, and a migration written in SQL. That was read in the code.

The docstring of the rule in `ask.py` says in one sentence that every write to a document's row sets this time. Whoever adds a write then sees what hangs on it.

### Size

Counted from the draft: 149 lines of app code added and 75 removed, without tests and empty lines. Nine of the added ones only moved. The limit is 180: the code is written from this plan and not copied from the draft, and KTD5 took five lines more when it was tried. Tests: 211 lines in one new file and 317 in five existing ones, and the four in `test_after_a_deletion.py` on top. Five lines of three documents change, four of them in the draft.

| Part | Added, about |
| --- | --- |
| Headings (U1) | 44 |
| Conflicts and the carrier (U2) | 55 |
| Requests (U3) | 50 |

### Other work on the same files

The two changes this one stands on are on `main` and in the base.

| Change | Files it shares with this one | What it means here |
| --- | --- | --- |
| "Nothing lost when documents and emails are read" | `intake/checks.py`, `decisions.py`, `agent/tools/reading.py`, `queue/shapes.py`, `api/app/schemas.py`, `docs/contracts/depth.md`, `docs/screens.md` | `lines_assumed` is in `KEPT_ATTENTION` now. The card's number and `get_conflicts` leave out what stands there and nothing else |
| "What only the deleted email said" | `intake/review.py`, `decisions.py`, `api/app/schemas.py`, `docs/contracts/depth.md`, `docs/screens.md` | Deleting an email that brought documents compares the rest again, which rewrites the note on the carrier, and writes values once more (KTD5). The new test file uses the helpers of `test_after_a_deletion.py` |

---

## Implementation Units

One commit for each unit, in any order. The test of AC9 goes in with the first of U1 and U2, before the code of the tools is touched. R13 and AC11 hold for every unit. The draft holds all three as one patch.

### U1. A heading for each period and each vehicle group

- **Goal:** R1 to R4, R12; AC1 to AC3, AC9 and the first half of AC10.
- **Files:** `api/app/intake/review.py`, `api/app/agent/tools/reading.py` (`get_facts`), `web/src/pages/Review.tsx`, `api/tests/test_review_headings.py` (new), `web/src/pages/Review.test.tsx`, `docs/screens.md` (section 11).
- **Approach:** KTD1, KTD2, KTD7. The words for type, size and radius come from `rules/values.py` (`words`). Three types have another name on the page, so they stand in a small table beside it.
- **Watch for:** "Added by hand" asks whether every value of the record came from a person. A correction keeps the value's source, so it does not make a record typed in, and the test covers both.

### U2. Conflicts that are conflicts

- **Goal:** R5 to R8, R12; AC4 to AC6, AC9.
- **Files:** `api/app/decisions.py` (`conflicts`), `api/app/queue/shapes.py`, `api/app/schemas.py`, `api/app/agent/tools/reading.py` (`get_conflicts`), `api/app/intake/checks.py`, `web/src/lib/api/submission.ts`, `web/src/pages/submission/file.tsx`, `api/tests/test_checks.py`, `api/tests/test_review_headings.py` (the tests of AC4 and AC9), `api/tests/test_after_a_deletion.py`, `web/src/pages/submission/index.test.tsx`, `docs/contracts/whole-path.md` (the submission's shape), `docs/contracts/depth.md` (section 17, the line on `get_conflicts`), `docs/screens.md` (the word "Conflicts").
- **Approach:** KTD3, KTD4, KTD6.
- **Watch for:** `conflict_count` goes from the API and the page in the same commit. Besides the agent's tool nothing else reads it. The contract's line on `get_conflicts` says that the tool returns what the card holds. It still returns the note on a loss run that is not by line, and the card no longer does, so the line has to say that. What the agent is told about the tool, and what the tool answers, stay as they are.
- **A test to add as it is,** at the end of `api/tests/test_after_a_deletion.py` (AC4):

```python
def test_a_note_that_quotes_a_deleted_document_goes_from_the_value_that_stays(
    office: Office,
) -> None:
    submission = office.opens(office.values({"building_value": 500_000}))
    added = office.adds(submission, office.values({"building_value": 700_000}))
    (note,) = office.fact(submission, "building_value").flags
    assert note.endswith("says 700000")
    office.deletes(added)
    fact = office.fact(submission, "building_value")
    assert (fact.value, fact.flags) == ("500000", [])
```

### U3. Received only when it came

- **Goal:** R9 to R11; AC7, AC8 and the second half of AC10.
- **Files:** `api/app/risk/ask.py` (`_received_by`, `_loss_runs_for`, `tick_off`), `web/src/pages/submission/drafts.tsx`, `api/tests/test_drafts.py`, `api/tests/test_after_a_deletion.py`, `web/src/pages/submission/drafts.test.tsx`, `docs/contracts/depth.md` (section 4, `ask_item`).
- **Approach:** KTD5. For a year, `loss_grid` gives the five years with their days, and a period counts when it reaches into the year asked for and its document came onto the file after the question.
- **Watch for:** "Mark as received", pressed by a person, stays as it is and still says "by a person". All rows that one test writes have the same time, so a test sets them back itself, or it passes by chance. `_held` in the draft's tests sets `created_at` alone. It has to set `updated_at` to the same time, because a document counts by that. Listeners are off in the tests, so a test calls `ask.tick_off` itself.
- **Tests to add as they are,** at the end of `api/tests/test_after_a_deletion.py` (AC8). They need `AskItem`, `Document`, `LossPeriod`, `ReceivedBy`, `ask`, `loss_runs`, `spreadsheet` (both from `app.extraction.builtin`) and `update` imported there.

```python
# -- what was asked for, and the time a loss run came onto the file ---------------------------

GL = "general_liability"


@pytest.fixture
def every_cell(monkeypatch: pytest.MonkeyPatch) -> None:
    """A loss run in a workbook gives claims alone. Read cell by cell it gives its periods too."""
    monkeypatch.setattr(loss_runs, "extract_spreadsheet", spreadsheet.extract_cells)


def _loss_run(office: Office, line: str | None, *, periods: bool = True) -> File:
    """The same claim, and the same five policy periods, with their line or without it."""
    named = {"line": line} if line else {}
    records: dict[str, dict[str, Any]] = {"claims[0]": {"claim_number": "A-1", "paid": 10} | named}
    for n, year in enumerate(range(2022, 2027) if periods else ()):
        days = {"period_start": f"{year}-02-01", "period_end": f"{year + 1}-02-01"}
        records[f"loss_periods[{n}]"] = days | named
    said = {f"{path}.{name}": v for path, record in records.items() for name, v in record.items()}
    cells = [{"field": p, "sheet": "Sheet", "cell": f"B{row}"} for row, p in enumerate(said, 1)]
    return office._file("loss_run", list(said.items()), {"cells": cells})


def _asks(office: Office, submission: Submission) -> None:
    """The broker is asked for what is missing. All rows of one test have the same time, so the
    question is set back an hour, and what was there before it two."""
    office.db.expire_all()
    ask.ask(office.db, submission, ask.missing(office.db, submission))
    for model in (AskItem, Document, Fact, Loss, LossPeriod):
        back = timedelta(hours=1 if model is AskItem else 2)
        times = {name: getattr(model, name) - back for name in ("created_at", "updated_at")}
        office.db.execute(update(model).values(times).execution_options(synchronize_session=False))


def _closed(office: Office, submission: Submission) -> dict[str, ReceivedBy | None]:
    office.db.expire_all()
    return {item.label: item.received_by for item in ask.tick_off(office.db, submission)}


@pytest.mark.parametrize("periods", [True, False])
def test_the_same_claims_by_line_were_received(
    office: Office, every_cell: None, periods: bool
) -> None:
    submission = office.opens(_loss_run(office, None), lines=(GL,))
    _asks(office, submission)
    office.adds(submission, _loss_run(office, GL, periods=periods))
    closed = _closed(office, submission)
    assert len(closed) == (6 if periods else 1)  # the loss run, and each of the five years
    assert set(closed.values()) == {ReceivedBy.EMAIL}


def test_a_loss_run_tied_to_the_file_after_the_question_was_received(
    office: Office, every_cell: None
) -> None:
    submission = office.opens(_loss_run(office, None), lines=(GL,))
    unsorted = office._arrives(
        "follow_up", [], [_loss_run(office, GL, periods=False)], uncertain=True
    )
    _asks(office, submission)
    office.sort(unsorted, kind="follow_up", submission_id=str(submission.id))
    assert list(_closed(office, submission).values()) == [ReceivedBy.EMAIL]


def test_what_a_deletion_writes_again_was_not_received(office: Office, every_cell: None) -> None:
    submission = office.opens(lines=(GL,))
    added = office.adds(submission, _loss_run(office, None))
    office.adds(submission, _loss_run(office, GL))
    _asks(office, submission)
    office.deletes(added)
    assert list(_closed(office, submission).values()) == [None]
```

---

## Verification Contract

| When | Command or action | Passes when |
| --- | --- | --- |
| While building | `uv run pytest api/tests/test_review_headings.py api/tests/test_checks.py api/tests/test_drafts.py api/tests/test_after_a_deletion.py api/tests/test_agent_bounds.py api/tests/test_agent_run.py`; `cd web && pnpm vitest run src/pages/Review.test.tsx src/pages/submission` | Before the change those fail that the acceptance criteria name, after it all pass |
| Before the pull request | `make check`, and `uv run alembic check` in `api` | Passes, and there is no migration |
| Before the pull request | `make eval` before and after | The two reports are the same |
| Before the pull request | `SEND_AGAIN=1 uv run pytest -n 4 --dist loadfile api/tests/test_review_headings.py api/tests/test_drafts.py api/tests/test_after_a_deletion.py` | Passes, and `old_places.txt` has no new line |
| Before the pull request | The browser tests against the workspace's own stack | Passes |
| Before the pull request | The six pairs above, by hand, light and dark, 1440 and 390 | Each page shows the words of the table |

### What only a person can judge

- Does the heading help while one reads down a loss run beside it, or does the line in every heading get in the way on a file with one line only?
- Is one note on the card enough when none of the current loss runs is the named carrier's, or would an underwriter want it for each line? The application does not say the carrier for each line today.

### How to undo it

Revert the pull request. Nothing is stored in a new form. Notes on the carrier that were left out meanwhile come back when the documents are compared again, and requests closed as "not received" stay closed so.

---

## Definition of Done

- AC1 to AC11 hold, and each new test for a fault was seen to fail on the old code for the reason given.
- The app code has at most 180 added lines, there is no migration, and the accuracy report is unchanged.
- The three documents named in the units say what the workbench does.
- The text of the pull request says what stays on existing submissions until their documents are compared again.
- No trial code or temporary test is left in the change.
- The report names the address, what to click, screenshots, test results and what was not done.

---

## Questions for the owner

None.

---

## Sources

- **The draft.** All three units were built on an earlier commit with the drafts of the two changes before this one. The whole Python suite passed with them (5,778 tests), and so did the web suite (1,980 tests in 75 files), the linters and the type checks of both parts, and `alembic check`. The base has other numbers: without this change 5,880 Python tests and 1,979 web tests in 75 files pass on it.
- **What the base changes for the draft.** Checked with `git apply --check`: 18 of the 20 files of the draft fit the base. By hand:
  - `api/app/decisions.py`: `settle_assumed_lines` now stands where the draft puts `conflicts`. Both stay, `conflicts` after it.
  - `docs/screens.md`, section 11: a part on deleting an email now follows the first paragraph. Into that paragraph, after "vehicles and loss periods.", go these sentences: Each loss run period and each vehicle group has a heading of its own that says what it is: “Loss run, general liability, Feb 21, 2022 to Feb 21, 2023”. The periods stand by line, the oldest first; a record that a person typed in ends with “added by hand”. The line "Conflicts" in the list of words at the top fits.
  - `api/app/risk/ask.py` fits, but the draft counts a loss run by the time of its facts. KTD5 asks for the time of its document.
  - Not in the draft at all: the four tests in `api/tests/test_after_a_deletion.py`, and the line on `get_conflicts` in `docs/contracts/depth.md`.
- **The rule of KTD5 was tried** on a throwaway copy of the base with the draft and a database of its own. The four tests in `test_after_a_deletion.py` pass, and so do the 16 cases on requests in `test_drafts.py`, old and new, once `_held` sets both times. Formatting, linter and type check pass for the copy's Python. With `ask.py` as it is on the base, and with the draft's, only the deletion test fails of the three in U3. Whole suites were not run there.
- **What fails today.** The new and changed Python tests of the draft were run without this change too: 20 cases fail, for the reasons given.
- **Two running copies,** one without and one with the change, with nine made-up emails that took the ordinary way through intake. The six pairs were looked at on both, at 1440 and 390. No console errors, and nothing had to be scrolled sideways.
- **An email that lay unsorted.** It arrived before the question and was tied to the submission after it. Its loss run counts as received, as it should.
- **Accuracy report:** the same with and without the change, from the recorded answers.
- **The limits about a corrected line and a corrected kind** (see Known limits) were tried and behave as described, and so were the one about a kind the model gives late, the one about "Read again" and the one about the request that stays open. Those about a deleted email were read in the code.
- **Not run:** the browser tests, and the rest of `make check` as one command.
- **Code to follow.** `_Labels` for buildings and vehicles; `KEPT_ATTENTION` in `decisions.py` for what is no conflict; `loss_grid` for the five years; `_missing_documents` in `api/app/risk/findings.py` for a claim that a person typed in.
- **Not reviewed by a second reader.** The document review that normally follows a plan was not started, because this planning task allowed one session only.
