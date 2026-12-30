---
title: What only the deleted email said - Plan
type: fix
date: 2026-12-30
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# What only the deleted email said - Plan

## Goal Capsule

- **Objective:** After an email is deleted, a submission that stays says what its other documents and emails say, and nothing that only the deleted email said. What a person typed stays. The person sees before the click what goes and what the submission is called then, and after the click which submission has changed.
- **Means:** Write the readings that are already stored once more, for the records the deleted documents touched (KTD1, KTD2). Turn a person's correction into a value of their own (KTD4). Work the score out again while the submission is open, and leave it as decided afterwards (KTD7, KTD8). Let the API say what the confirmation needs (KTD9).
- **Authority:** `AGENTS.md`, then this plan. The base is commit `2b549c8146d40757be3468e49d5272f21da063a4` on `main`. It holds the change "Nothing lost when documents and emails are read" (`docs/plans/2026-12-30-1440-fix-reading-documents-and-emails-plan.md`). The whole of this change was drafted and tested outside the checkout, on an earlier state of that one (see Sources).
- **Stop conditions:** Stop and report when a migration or a change to the activity log's trigger seems necessary, when a value a person typed on the insured or the submission would be lost, when an existing expectation other than the sentence in KTD12 has to change, when an agent's run would be treated differently from today, or when the app code passes 530 added lines without the moved ones. Repairs after the review do not count against the 530; the coordinator decides on those.
- **Execution profile:** One pull request by one coding session, in three commits: the moved lines, what comes back, what the person sees. Do not merge a part of it. Between the second and the third commit the confirmation says less than what happens.

---

## Product Contract

### Summary

An email can be tied to the wrong submission: a broker writes about two clients, or a person picks the wrong file. Deleting that email is the way to put it right. Today the deletion removes the values and puts nothing back, and some of what the email changed stays. This change gives the submission back what the rest of its papers say. No page, permission, table or model call is added.

### Problem Frame

Each point was seen on made-up files that took the same way as real ones: a first email opens the submission, a second email brings another client's papers and is then deleted.

- **The wrong name stays.** The submission keeps the other client's name in the header, the queue and the search. The name can no longer be corrected on the review page, because no value stands behind it. The requested lines stay as well.
- **Nothing comes back.** The effective date is empty although the first email gave it. A building's figure is empty although another document gives it.
- **What a person typed is lost.** A person corrects a tax ID that was read from the second email. The deletion takes the correction with it.
- **The match with a known client stays.** The other client's tax ID matched a client we know. After the deletion the tax ID is gone, but the submission still counts as that client's, with that client's earlier submissions beside it.
- **A flag without a source.** A red flag that was found in a deleted report keeps its points, when the report gave no value. There is no flag to look at any more.
- **Notes that never end.** "Legal name has changed since clearance: the decision may no longer hold" stays, also when the name is the old one again.
- **A removed name comes back.** A person takes a company off the named insureds. The next schedule that lists it adds it a second time, as if it were new.
- **The person is not told.** The confirmation does not say that confirmed values, drafts, the summary and the AI check go, although a new AI check costs money. After the click only the email is mentioned, not the submission that has changed.

**Is anything stored wrong today?** Perhaps. A submission from which an email was deleted before this change keeps what it has. The workbench does not go back to it, because a person may have put it right since. A person can: "Correct" on the review page, or a later document that says it.

### Key Decisions

- **What a person typed stays, what a person only confirmed goes.** A correction is the person's own word. "Confirm" says that the document was read correctly, so it falls with the document. The confirmation counts both, where they go. Governs R3, R4 and R13.
- **Two papers that differ are a conflict, never a silent choice.** They are written again in the order in which they came. The first gives the value, and the other leaves its note beside it, as when they arrived. Governs R2.
- **If nothing gives a name, the insured is "Unknown insured".** That is today's word for a submission whose email named nobody. It can be corrected on the review page. Leaving the deleted name would be wrong, and an empty header would look like a fault. Governs R5.
- **A record goes with its only source, also when a person corrected something on it.** A building that only the deleted email listed is another client's building. The confirmation counts the correction. Governs R4 and R13.
- **An open submission is scored again, a decided one is not.** In triage and in review the score has to rest on what is there. After the hand-off, a decline or a withdrawal the stage and the score stay as they were decided. Values and notes follow the deletion there too, as today. Governs R8 and R9.
- **A decided score is still explained.** It keeps its flags, colours and points. The words from the deleted document are replaced by the statement that the document was deleted. The finished AI check stays beside it. Governs R10 and R11.
- **The confirmation promises no more than happens.** Some lines of the history about flags and insureds keep their words, and the confirmation says so. Governs R14.

### Requirements

**What the submission says afterwards**

- R1. Each value that came from a deleted document is again what a document that stays says. If none says it, it is what the email that opened the submission says; what a person typed when they sorted that email comes back as theirs. If that does not say it either, the value is missing. A note about an office or a retail broker that only the deleted document named goes with the value.
- R2. When two documents that stay differ, the earlier one gives the value and the later one leaves its note beside it.
- R3. A value that a person typed is never replaced and never lost, on the insured and on the submission itself. It also stays when it was typed as a correction of the deleted document, and when it is the same as what that document said. It names the person as its source and quotes nothing of the document.
- R4. A building, claim, vehicle or other record goes when only the deleted documents described it, with a person's corrections on it. It stays when another document or a person described it too. Of a record that stays, the figures only the deleted document gave are missing.
- R5. Without any name the insured is called "Unknown insured", and a person can correct it on the review page. Without any lines general liability is assumed again, with today's note, which stands there once.
- R6. A named insured or another row that a person removed stays removed, whichever document lists it. A document that lists a removed named insured again says so.

**What hangs on the values**

- R7. A match with a known client that the workbench made because of the tax ID is withdrawn when that tax ID is gone or is another. A person's decision that two clients are the same stays.
- R8. The score of a submission in triage or in review is worked out again without the deleted document, also when no value went with it.
- R9. A submission that was handed off, declined or withdrawn keeps its stage and its score.
- R10. No stored score quotes the deleted document. A flag that was found in it is shown as "Red flag from a document that was deleted", or green, with its points and with who confirmed it.
- R11. A finished AI check of a decided submission stays, and says which of its results went. A check that is still working goes on every submission, as today, and writes nothing afterwards.
- R12. A note that a decision may no longer hold ends when the value is again the one the decision rested on.

**What the person sees**

- R13. Before the click the confirmation says for each submission that stays: what goes, how many of the values a person confirmed or corrected go, which of summary, drafts, AI check and agent findings go, what the submission is called then if that changes, and what happens to the score. It names only what is there.
- R14. The confirmation says that some lines of the history about flags and insureds stay.
- R15. After the click Intake names each submission that has changed, as a link.
- R16. Activity says that the score is worked out again without the documents, or that stage and score stay as they were decided.

### Words on the screen

"Before" is what stands there today. The names are made up: the submission belongs to Brackenridge Lamp Works, Inc., and the second email brought the papers of Osterley Tile Company.

| # | Where, and when it shows | Before | After |
| --- | --- | --- | --- |
| W1 | Email page, "Delete this email?", the line for a submission that stays | "from submission SUB-2026-00063 (Osterley Tile Company): the documents this email added and the values read from them;" | "from submission SUB-2026-00063 (Osterley Tile Company): the documents this email added and every value read from them;". If confirmed or corrected values go: "…every value read from them, also 5 that a person confirmed or corrected;" |
| W2 | A line of its own below it, if at least one of the four is there | nothing | "that submission's summary, all drafts, AI check and agent findings, because they may quote the documents. A new AI check costs money;" Only what is there: "that submission's summary, because it may quote the documents;". Without an AI check, and on a decided submission, neither "AI check" nor the sentence on money |
| W3 | The last line, if a submission stays | "what the activity history says about them. The history keeps who did what and when, and records this deletion with your reason." | "most of what the activity history says about them. What stays: who did what and when, some lines about flags and insureds, and this deletion with your reason." |
| W4 | Below the list, above the reason, if a submission stays | nothing | "SUB-2026-00063 is then called Brackenridge Lamp Works, Inc. What a person typed for the insured or the submission stays. The other documents and emails fill in the rest; what none of them says is unknown. The score is worked out again." |
| W4, first sentence | only if the name changes | | Without another name: "SUB-2026-00063 is then called "Unknown insured", because nothing else names it." |
| W4, last sentence | in triage or review as above; none if there is no score yet | | Decided: "The stage and the score stay as they were decided." Some of each: "The score is worked out again, except on a submission that is already decided." |
| W5 | Intake, the green sentence | "The email was deleted, with everything read from it." | "The email was deleted, with its documents and every value read from it." For an email without documents: "The email was deleted, with every value read from it." Then, for each submission that stays, if the email had documents: "SUB-2026-00063 has changed: its other documents and emails count now." The number is a link |
| W6 | Activity | "Deleted a received email and the documents it added" | the same, then "; the score is worked out again without them", or on a decided submission "; the stage and the score stay as they were decided" |
| W7 | Activity and the history on the Clearance topic | nothing | "Clearance match withdrawn: the tax ID is no longer the same" |
| W8 | Overview, Triage and the queue's hover text, on a decided submission | "Red flag: A restaurant names 27 drivers and lists 23 cars (playbook passage B4), confirmed by Priya Venkataraman" | "Red flag from a document that was deleted (playbook passage B4), confirmed by Priya Venkataraman". The same with "Green flag" |
| W9 | The page "AI check" of a decided submission, beside an agent or the summary | "The AI check was not run on this file." for the whole check | the check with its date, its person and its count of flags; beside a part whose result went, in place of "Written." or "1 finding. …": "Its result was removed when an email was deleted." |
| W10 | Under a document that lists a removed named insured | nothing | "Depth Subsidiary Co. is listed, but a person removed it from this submission: it stays removed unless somebody restores it under "Named insureds"" |

The designer has settled every sentence.

### Seen differently, without new words

| # | Where | Before | After |
| --- | --- | --- | --- |
| S1 | Header, queue and search | the other client's name | the submission's own name |
| S2 | the same, when nothing else gives a name | the deleted name | "Unknown insured". The note "Not a qualifying submission: no named insured…" stands on the page "Files" and on the review page |
| S3 | Review page | no name, date or lines to correct | the value that something else gives, with its source |
| S4 | Lines, effective date, coverage | the other client's lines; an empty date | what the first email or another document says |
| S5 | A building, claim or vehicle that two documents list | figures that only the deleted document gave | unknown, or what the other document says |
| S6 | A value a person corrected on the insured or the submission | gone | stays, as entered by that person |
| S7 | Two documents that stay and differ | nothing | today's note, "Application (acme.pdf) says …" |
| S8 | The page "Files" and the review page | "Legal name has changed since clearance: the decision may no longer hold", also when the name is back | the note goes |
| S9 | Score card | a flag from a deleted report keeps its points | the score is without it |
| S10 | Clearance | the other client's earlier submissions are linked | they are not |

**For the owner's before-and-after view.** Made-up file: Brackenridge Lamp Works, Inc., in review, with its own application, the AI check done, 35 points. A second email with the papers of Osterley Tile Company was tied to it by mistake, and one red flag comes from it. A person confirmed three values from it and corrected two. All as the underwriter Priya, who uploaded the email, light theme, the same clicks on both versions.

| # | What | Clicks | Width |
| --- | --- | --- | --- |
| 1 | The confirmation (W1 to W4) | Intake, the subject of the Osterley email, "Delete this email" | 1440 |
| 2 | The same | as 1 | 390 |
| 3 | Intake afterwards (W5) | a reason, "Delete for good" | 1440 |
| 4 | The submission afterwards: name and lines (S1, S4). Before: still Osterley Tile Company | then the submission, Overview | 1440 |
| 5 | The score without the flag (S9). Before: 35, with a flag that cannot be found | "Triage", "How the score was worked out" | 1440 |
| 6 | A submission that was handed off (W8): the name is back, stage and score are kept | a second file made the same way and handed off before the deletion, Overview | 1440 |

W6, W7, W10, S2, S3 and S5 to S8 change one line or one value and are only told.

### What a deletion does to each part of a submission

| Part | In triage or in review | Handed off, declined or withdrawn |
| --- | --- | --- |
| Values, records, notes | follow the deletion | the same, as today |
| Stage | stays | stays |
| Score | worked out again | stays; the words of the deleted document are taken out |
| AI check, finished | goes, as today, because the documents are others now | stays |
| AI check, working | goes, as today | goes, as today |
| Summary, drafts, agent runs with their findings and stored records | go, as today | go, as today |
| Clearance match by tax ID | withdrawn when clearance next runs, which the change of values starts | handed off: the same; declined or withdrawn: stays, because clearance no longer runs there |

### Who else reads this

| Reader | Changes? |
| --- | --- |
| Prompts, schemas, recordings, accuracy report | No. Nothing is read by a model again |
| Submission number, storage paths | No. Neither depends on the name |
| Follow-ups to the broker, sanctions screening | They run on the changed values, as after a correction by a person |
| Deleting an email that opened the submission | No. The submission goes with it, as today |
| Deliveries from an outside product | Only the row that a person removed: it stays removed for them too |
| Seed and sample documents | No |

### Acceptance criteria

The new tests are in `api/tests/test_after_a_deletion.py`. "Fails today" was seen on the state the draft was built on (see Sources). The counts are those of the draft. Two tests and one case that it lacks are marked "**Add**" and come on top.

- AC1. `test_what_only_the_deleted_email_said_goes_and_the_first_email_counts_again` (R1): name, tax ID, lines, date, limit and expiring premium are exactly what they were before the second email. **Add** `test_a_note_on_an_office_only_the_deleted_email_named_goes_with_it` (R1): the notes "The broker's office is given as Depthville, which matches none of its offices" and "The retail broker is given as Nobody, which matches no single known broker" are gone after the deletion. **Add** also `test_a_name_a_person_typed_when_sorting_the_email_comes_back_as_theirs` (R1), two cases: an email sorted as today, and one sorted before `2b549c8`, whose decision does not say which fields the person typed. In the second, name, lines and date count as the person's, as they were stored then.
- AC2. `test_two_documents_that_stay_and_differ_are_a_conflict_not_a_choice` (R2) and `test_a_doubt_of_the_second_reading_comes_back_with_the_value` (R1).
- AC3. **`test_every_value_a_person_corrected_on_the_insured_or_the_submission_stays`** (R3): five fields, one of them corrected and then put back to what the document says. `test_a_value_a_person_typed_or_confirmed_is_not_replaced_by_a_document_that_stays` (R3).
- AC4. `test_a_value_a_person_only_confirmed_goes_with_its_document`, `test_a_building_only_the_deleted_email_listed_goes_with_the_correction_on_it`, `test_a_premises_stays_with_a_building_another_document_lists`, `test_what_was_worked_out_from_a_value_goes_with_it`, `test_the_first_named_insured_is_the_one_a_document_that_stays_names` and `test_an_added_field_and_the_office_go_with_the_deleted_email` (R1, R4).
- AC5. `test_with_no_other_name_the_insured_is_unknown_and_a_person_can_name_it` and `test_lines_only_the_deleted_email_gave_are_assumed_again` (R5). **Add** to the second a case in which the deleted application gives an excess limit and no lines: general liability is assumed, and the note stands there once.
- AC6. `test_a_named_insured_a_person_removed_stays_removed_when_listed_again` and `test_a_removed_row_stays_removed_when_the_first_document_that_listed_it_goes` (R6).
- AC7. `test_a_match_that_rested_on_the_deleted_tax_id_is_undone`, `test_a_match_a_person_made_stays` and `test_a_corrected_tax_id_undoes_the_match_too` (R7).
- AC8. `test_a_flag_found_in_the_deleted_document_no_longer_counts` (R8, R16), `test_a_decided_submission_keeps_its_stage_and_score`, three cases (R9, R11, R16), `test_no_stored_score_quotes_the_deleted_document` (R10) and `test_a_check_still_at_work_goes_so_that_it_writes_nothing_afterwards`, two cases (R11).
- AC9. `test_a_decision_is_no_longer_in_doubt_once_its_value_is_back` (R12).
- AC10. `test_the_confirmation_says_what_the_submission_is_called_then`, three cases, `test_the_confirmation_names_no_name_where_it_stays` and `test_the_confirmation_counts_what_a_person_confirmed` (R13).
- AC11. In `web/src/pages/Email.test.tsx`: `says before the click what goes with the email and what the submission is called then`, `names only what is there`, `names of what was written only …` (four cases), `says that nothing else names the insured`, `says what happens to the score: …` (two cases), `does not promise that every line of the history about them goes where a submission stays`, `says nothing of what stays where the submission goes with its email` (R13, R14) and `takes the submissions that stay along to Intake, by number alone` (R15).
- AC12. In `web/src/pages/Intake.test.tsx`: `says after a deletion which submissions have changed, each with a link` and `names no submission where the deletion changed none` (R15). In `web/src/pages/submission/triage.test.tsx`: `shows a flag whose document was deleted by its words alone, with its points` (R10). In `web/src/lib/ai-check.test.ts`: `says so, instead of that the part was not done` (R11).
- AC13. The whole of `make check` passes, and only the expectation in KTD12 has changed.

**Today** 27 of the draft's 31 cases in the new Python file fail. The four that pass hold what must stay as it is: `test_a_value_a_person_only_confirmed_goes_with_its_document`, `test_a_match_a_person_made_stays` and the two cases of `test_a_check_still_at_work_goes_so_that_it_writes_nothing_afterwards`.

### Scope Boundaries

- No migration, no change to the activity log's trigger, no permission, no new page, no new model call.
- **The next small piece:** the row "What changed" on the Overview after a deletion, about 45 lines of app code. Its words: "An email and its documents were deleted. The insured is now **Brackenridge Lamp Works, Inc.** Lines: **GL, Property**. Score: ~~35~~ **50**. The AI check was deleted too, so the score is preliminary." It names only what changed, and it does not cross out the old name and lines, because somebody wanted them gone. Without a name: "Nothing else names the insured. Correct the name under "Review values against their source"." On a decided submission: "An email and its documents were deleted. The stage and the score stay as they were decided."
- **Left for later:** "The insured has no name" in the card "Still open".
- **Open elsewhere, not touched here:** what stays of an agent's run after an email was deleted. `docs/contracts/depth.md`, section 17, row 17 and "Point 17: what the ruling does not settle", decides it in part and lists what is open. None of it is built. Today the runs of the submission go with their findings, their stored records and the platform's session, and this change leaves that as it is. When point 17 is built, "agent findings" leaves W2.

### Known limits

- On a submission that stays, some lines of the history about flags and insureds keep their words, and W3 says so before the click.
- The number in W1 can be too high, never too low: a correction on a building is counted when only the deleted document's value stood behind it, also when a document that stays lists the same building.
- A value that an outside product delivered and that the deleted document said as well does not come back from the delivery. A later delivery brings it.
- Something the broker was asked for and that arrived with the deleted email stays marked as received, as today.
- A note that ended because of the deleted email does not come back: the one on an expiring premium that the first email gave unclearly, and the one on a file in an earlier email that could not be opened.
- On a submission that an outside delivery opened without lines, the note on the assumed lines speaks of an email. That takes a deleted email that was the only one to name the lines.
- "Lines have changed since triage: the decision may no longer hold" stays after the score was worked out again by itself, until a person presses "Re-score". That is so for every way in which a value changes.
- Submissions from which an email was deleted before this change are not repaired.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Nothing is read again, what was read is written again.** Every document keeps its reading in `ExtractionRun.raw_output`. `apply_again` puts it through the checks and the writer that every reading goes through. So a conflict, a doubt of the second reading and a flag come out as when the document arrived, and nothing costs money. Only a document that was read before `2b549c8` can come out differently, because the checks have changed: a dash in a yes/no field is unknown now, not "No".
- KTD2. **Only the records that lost something are written again.** `described_by` says what each row of a reading is about by the values that tell its records apart. `apply_again` takes the rows that share one with a deleted document. A premises and its buildings share the premises' number, because either may give the address. Everything else on the submission is left alone, so a person's work there is not touched.
- KTD3. **`again` in the writer keeps what still rests on the same document.** Without it, writing a document a second time would take back a person's "Confirm" on it.
- KTD4. **A correction becomes a value of its own.** Today it hangs on the deleted document's fact. `_remove_documents` writes a new fact with the person as its source and copies only what the person gave, listed in `_TYPED`. Quote, place and original value go with the document.
- KTD5. **The first email speaks last.** `stated_facts` is what `_create_submission` writes when an email opens a submission, taken out as a function. After a deletion it fills only what no document says. So a value from a document still wins over the same value from the email.
- KTD6. **The match is undone by clearance, not by the deletion.** `_undo_match` runs at the start of `_match_insured`, so the same rule holds when a person corrects a tax ID. It looks only at matches that the workbench made by itself.
- KTD7. **The score is asked for once, explicitly.** A changed value already starts scoring. A deleted report that gave no value does not, so `delete_email` calls `run.rerun_kept`. That function leaves a submission alone that is not in triage or review.
- KTD8. **`DECIDED` is one list:** ready for rating and the ended stages. The log's sentence, the check that stays and the confirmation use it.
- KTD9. **The API says it, the page puts it into words.** `ChangedSubmission` holds the name afterwards, the count, the list of what was written, and what happens to the score. The page works none of it out. It is asked with the email's page, for a submission that stays, in four small queries.
- KTD10. **The words go, the numbers stay.** `without_words_of` in `score.py` knows the shape of a stored score, so the change to it stands beside the code that writes it. It works on a copy, because the database notices a changed value only when it is another object. The record kept at the quote holds a copy of the score and gets the same treatment.
- KTD11. **The check that stays holds no words of a document.** `ai_check` holds ids, times, codes, counts and, for a part that failed, the reason. The new state "deleted" is worked out when the check is shown: the run or the summary it names is no longer there.
- KTD12. **One existing sentence changes,** the first one of W5. Two browser tests hold it: `web/e2e/intake-brokers.spec.ts` and `web/e2e/review-link.spec.ts`.
- KTD13. **The activity log stays as it is.** Only `app.activity.redact`, called from the deletion, blanks lines, and the trigger is not touched.

### Size

Counted from the draft: 538 lines added and 141 removed that are not tests. Of the added ones 49 are the same lines in another place, so 489 count against the limit of 530. What the draft still needs (see Sources) adds about 8. Tests: 849 lines in one new file and 133 added in six existing ones. The split by unit is approximate, since some files serve several.

| Unit | Added, about |
| --- | --- |
| U1 Lines that only move | 95, of them 40 the same lines as before |
| U2 What comes back, and what hangs on it | 270 |
| U3 What the person sees | 175 |

The documents add about 15 lines.

### Other work on the same files

| Work | Files | What to do |
| --- | --- | --- |
| "Nothing lost when documents and emails are read" | `pipeline.py`, `extraction_runs.py`, `decisions.py`, `shapes.py`, `schemas.py`, `lib/api/intake.ts`, `Intake.tsx`, the tests of the two pages | On `main` since `2b549c8`. The draft applies to it without a conflict |
| The row "What changed" after a deletion | `Intake.tsx`, `Email.tsx`, `lib/what-changed.ts` | It comes after this one and uses the state that W5 hands to Intake |

---

## Implementation Units

One commit for each unit. The draft holds all three together, with `pipeline.py` as a patch of its own.

### U1. Lines that only move

- **Goal:** Give the functions that are needed a second time a name of their own. Nothing changes.
- **Files:** `api/app/intake/pipeline.py` (`UNKNOWN_INSURED`, `LINES_ASSUMED`, `stated_name`, `stated_facts`), `extraction_runs.py` (`read_from`, `opening_email`), `reading.py` (`doubt_again`), `apply.py` (`add_line`), `review.py` (`set_typed_value`), `web/src/lib/format.ts` (`together`, from `lib/ai-check.ts`).
- **Check:** The whole suite passes with this commit alone and without a changed test.

### U2. What comes back, and what hangs on it

- **Goal:** R1 to R9, R12, R16; AC1 to AC9 without the parts on W8 and W9.
- **Files:** `api/app/intake/deletion.py`, `extraction_runs.py`, `apply.py`, `api/app/clearance/engine.py`, `api/app/decisions.py`, `api/tests/test_after_a_deletion.py` (new), `docs/plan.md` (section 11, "Deleting a received email": what comes back and what stays), `docs/contracts/depth.md` (section 12, R2: a removed row stays removed when a document lists it again; section 24: the finished check of a decided submission stays).
- **Approach:** KTD1 to KTD8. Order in `_remove_documents`: note what the deleted documents were about, take their facts out, add the person's corrections as facts, take their file names out of notes, write again, drop records nobody describes, write again for what those stood in the way of, blank what nobody says, settle the lines, tell the decisions.
- **Watch for:**
  - The second writing is needed. The first named insured of the deleted document stands in the way of the right one until it is dropped.
  - Lines and the excess limit hang together. A limit for excess adds the line. Lines that a person typed are left as typed.
  - What tells a record apart from others (a claim's number, a vehicle's) is not blanked.
  - Queries name the organisation, and those on rows say whether they take removed ones. The closer look checks both.
  - The draft lacks three small things, which the Sources list with their place in the code.
  - Three tests of this unit also ask the confirmation, which comes with U3: `test_a_building_only_the_deleted_email_listed_goes_with_the_correction_on_it`, `test_a_flag_found_in_the_deleted_document_no_longer_counts` and `test_a_decided_submission_keeps_its_stage_and_score`. Their lines with `told` and with the AI check belong to the third commit.

### U3. What the person sees

- **Goal:** R10, R11, R13 to R15; AC8 (W8, W9), AC10 to AC12.
- **Files:** `api/app/intake/deletion.py` (`reviewed`, `name_after`, `_forget_words`, `_forget_work`), `shapes.py`, `api/app/schemas.py`, `api/app/triage/score.py`, `api/app/ai_check/check.py`, `web/src/pages/Email.tsx`, `web/src/pages/Intake.tsx`, `web/src/pages/submission/triage.tsx`, `web/src/lib/ai-check.ts`, `web/src/lib/api/intake.ts`, `web/src/lib/api/agent.ts`, their tests, the two browser tests of KTD12, `docs/screens.md` (section 11: the confirmation and the sentence on Intake; the AI check page: W9).
- **Approach:** KTD8 to KTD11, KTD13.
- **Watch for:** `name_after` has to give the name that the deletion then gives. One test asks before the click and compares after it.

---

## Verification Contract

| When | Command or action | Passes when |
| --- | --- | --- |
| After U1 | `uv run pytest api/tests/test_intake.py api/tests/test_sorted_emails.py api/tests/test_deletion.py api/tests/test_review.py api/tests/test_checks.py`; `cd web && pnpm vitest run src/lib` | Passes without a changed test |
| While building U2 and U3 | `uv run pytest api/tests/test_after_a_deletion.py api/tests/test_deletion.py api/tests/test_ai_check.py api/tests/test_agent_run.py api/tests/test_followups.py api/tests/test_clearance.py`; `cd web && pnpm vitest run src/pages/Email.test.tsx src/pages/Intake.test.tsx src/pages/submission/triage.test.tsx src/lib` | The new tests fail before, all pass after |
| Before the pull request | `make check`, and `uv run alembic check` in `api` | Passes, and there is no migration |
| Before the pull request | `SEND_AGAIN=1 uv run pytest -n 4 --dist loadfile api/tests/test_after_a_deletion.py api/tests/test_deletion.py` | Passes, and `old_places.txt` has no new line |
| Before the pull request | The browser tests against the workspace's own stack | Passes |
| Before the pull request | The six pairs above, by hand, light and dark, 1440 and 390 | Each page shows the words of the table |

### What only a person can judge

- Is the confirmation still read? It is up to four lines longer than today for a submission that has everything.
- Does "What a person typed … stays" match what people mean by it when they delete the wrong client's papers? If they typed the wrong client's tax ID themselves, it stays, and they have to correct it.
- Does the underwriter notice "Unknown insured"? The note about it stands on the page "Files", not on the Overview.

### How to undo it

Revert the third commit, then the second. The first can stay. Nothing is stored in a new form. Submissions from which an email was deleted meanwhile keep what they were given back, and a person's corrections stay as the person's values. A stored score whose words were taken out does not get them back. An AI check that stayed on a decided submission is shown as before: "No longer covers the whole file." stands beside its parts.

---

## Definition of Done

- AC1 to AC13 hold, and each new test for a fault was seen to fail on the old code for the reason given.
- Three commits; the app code has at most 530 added lines without the moved ones. Repairs after the review do not count against that; the coordinator decides on those.
- The documents named in the units say what the workbench does.
- The text of the pull request names the changed sentence and says that point 17 of the depth contract is not touched. On the history it says one sentence and lists no lines: some lines about flags and insureds keep their words, and the confirmation says so before the click.
- No trial code or temporary test is left in the change.
- The report names the address, what to click, screenshots, test results and what was not done.

---

## Questions for the owner

None. The owner should be told three things. A value that a person only confirmed goes with its document, and a value that a person typed stays. On a submission that was handed off, declined or withdrawn the score stays as it was decided, and a flag from a deleted document then reads "Red flag from a document that was deleted". Some lines of the history about flags and insureds keep their words, and the confirmation says so before the click.

---

## Sources

- **The draft.** All three units were built on a copy of the base as it was before its last changes in review. The whole Python suite passed with them there (5,750 tests), and so did the web suite (1,974 tests in 75 files), the linters and the type checks of both parts.
- **The draft on the base commit.** One file had to be adapted, `api/app/intake/pipeline.py`: `stated_facts` takes who said a value from `previous` and `given`, as `_create_submission` does now. The draft applies to the base commit without a conflict. No test has been run on it there.
- **What the draft still needs.** Found by reading it against the base commit, not by running it.
  1. `_remove_documents` in `deletion.py` leaves the notes `office_not_matched` and `retailer_not_matched` on the submission (R1). Take out those whose field a deleted document gave, before the readings are written again; a document that stays writes its own note then.
  2. `_settle_lines` in `deletion.py` adds the note `lines_assumed` also where it still stands (R5). Add it only where it is missing.
  3. `stated_facts` in `pipeline.py` reads `given`, which an email sorted before `2b549c8` does not have, so what the person typed comes back as read from the email (R1). Where the decision is a person's and none of its entries has `given`, all of it is the person's. Look at all entries: today only the first has `given`, and the others are the reading's.
- **What fails today.** The new Python file was run without this change too, on the same earlier state: 27 of its 31 cases fail.
- **Not run:** the browser tests, a running stack, `alembic check` (no model was touched), and the rest of `make check` as one command.
- **Code to follow.** `_withdraw` in `clearance/engine.py` for a line that says what the workbench took back; `rerun_kept` in `triage/run.py` for a score that is worked out again by itself; `agent_forgetting.forget` for what a deletion takes besides the documents.
- **Not reviewed by a second reader.** The document review that normally follows a plan was not started, because this planning task allowed one session only.
