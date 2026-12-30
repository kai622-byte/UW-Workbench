---
title: Nothing lost when documents and emails are read - Plan
type: fix
date: 2026-12-30
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Nothing lost when documents and emails are read - Plan

## Goal Capsule

- **Objective:** Every file that a broker attaches reaches the submission, whatever mail program sent it. What an email says is still there after a person has sorted it. A dash is "unknown", not "No". One odd cell, one line of business we do not write or one unit printed against a number no longer spoils the rest.
- **Means:** Walk through the whole email instead of its top level (KTD1). Keep the reading beside the person's decision (KTD3). Give notes about unopened files a beginning and an end (KTD5, KTD6). One rule for marks that say nothing (KTD7). Read a document's values one by one (KTD9, KTD10).
- **Authority:** `AGENTS.md`, then this plan. The base is commit `ac75bfabde34adda1c393cd0a31b31b5eca98cc8`. The whole change was drafted and tested outside the checkout (see Sources).
- **Stop conditions:** Stop and report when the accuracy report changes by a single value, when the text of a prompt or the schema of a model's answer would have to change, when a migration seems necessary, when an existing expectation other than the two in KTD12 has to change, or when the app code passes 500 added lines.
- **Execution profile:** One pull request by one coding session, with one commit per unit in the order below. The order puts first what is lost without a word. If the change has to be cut, the cut is after U5.

---

## Product Contract

### Summary

Eight faults in one path: email in, files taken, values read, values checked. Each was seen to happen by sending a made-up file through the same route as a real one, with a stand-in for the model. No page, permission, table or model call is added. One button is no longer shown where it cannot help.

### Problem Frame

- **Files that vanish.** `parse_eml` in `api/app/intake/emails.py` looks for attachments at the top level of a message. Apple Mail with formatted text, a mail gateway that adds a footer, signed mail and some Exchange mail nest the attachment deeper. A scanner may send a message that is nothing but the file. The email then counts as processed and nobody is told.
- **What the email said is lost when a person sorts it.** `resolve_email` in `pipeline.py` replaces the reading with the person's decision. The expiring premium the email gave is gone, the lines and the date count as the person's own word although the form never showed them, and a second insured gets no submission. This meets every new contact at a broker.
- **Letters.** Text without a stated character set, which is common for attachments, is decoded and encoded again. "Café Montréal" is damaged on the page and in the stored file, which should be the original.
- **Notes that vanish.** An Outlook message may only point to a file. The workbench says so. "Try again" makes the note disappear although nothing has changed.
- **A dash read as No.** In a yes/no field "-", "?" and an empty box are stored as "No", marked as verified. A tick is stored as "No" too. Rules on sprinklers read that value.
- **One cell stops the whole workbook.** When the reading points at a merged cell or a column, the document fails with a Python error, and no value of it is kept.
- **One line takes the others along.** "GL & WC", "GL / Auto" or one line of business that we do not write makes the whole answer invalid. General liability is then assumed.
- **Units.** "12,000sf" beside the value 12,000 brings a doubt, and a wrong 1,200 passes. "$1.2B" counts as 1.2.

**Is anything stored wrong today?** The sample book, the sample inbox and the recorded answers hold none of these shapes (14 emails, 33 documents, 1,881 number readings). There is nothing to repair. The stored original of every email is complete, so a file could be taken from it later without a new upload.

### Key Decisions

- **A file is taken wherever it is nested; what nobody sent as a file is not.** A footer's words go into the email's text. A digital signature is left out. Governs R1 and R2.
- **A picture shown in the text is a document from 20 KB on.** The program cannot tell a logo from a roof. A logo that comes through costs one needless line in a list. A lost photo, or a lost screenshot of a table, costs a fact about the risk, so the limit is set low: such screenshots are often between 20 and 50 KB, and most logos are smaller. It is an estimate, one named number, and not measured. Governs R3.
- **A person's word counts for what they typed.** Everything else keeps its source, the email's reading. Governs R4 and R5.
- **Every insured the email names gets its submission,** as when nobody has to sort the email. The form says so before the click. A name that turns out wrong (a landlord, say) costs a submission that has to be dropped by hand. A client who is lost without a word costs more. Governs R6 and R7.
- **A note about a file that nobody could open ends when the office has brought a document to the same submission.** A broker's next email from the mailbox does not end it. Governs R10 to R13.
- **One rule for marks:** what holds no letter, no digit and no tick says nothing in a yes/no field, a number, a date, a choice and the requested lines. The value is missing, never "No" and never zero. Free text is kept as printed, as today. Governs R14 to R16.
- **Files read before this change are left alone.** None is affected as far as is known, and reading again costs money.

### Requirements

**Files of an email (U1)**

- R1. Every file a person attached is a document under its own name with its exact contents, at any depth of nesting, and also when the message is itself the file. This holds in an attached email too.
- R2. A digital signature, a delivery report and the text's second form are not documents. A footer or banner added on the way stands in the email's text.
- R3. A picture that the text shows is a document from 20,000 bytes on and is left out below that. A picture that is attached, or stands between lines without being called by the text, is a document at any size, as today.

**An email a person sorts (U2)**

- R4. The expiring premium, the lines and the effective date that the email gave are still on the submission after "Save decision".
- R5. Only what the person typed is stored as the person's. The rest is stored as read from the email, with the reading's confidence.
- R6. Each insured the email names gets its own submission with its own documents. The name the person types replaces the first.
- R7. Before the click the form names every submission it will open.

**Letters (U3)**

- R8. A text file is stored exactly as sent. Its page shows its letters when it is written in UTF-8 or in the Windows character set, whatever it declares.
- R9. The same holds for the email's own text.

**Files nobody could open (U4)**

- R10. A note about a file that could not be opened stays after "Try again" and after a pass that stopped with an error.
- R11. An Outlook `winmail.dat` that holds files and an encrypted email are said, with the way round them. A `winmail.dat` that holds only formatting brings no note.
- R12. The note ends when a later email that somebody of the office uploaded, wrote or forwarded brings a document to the same submission and holds no unopened file itself. A person's "Not a submission" ends it too, as today.
- R13. "Try again" is not offered on an email that is on a submission and has only such notes left. Beside any other note it stays.

**Marks (U5)**

- R14. "-", "?", an empty box and the like leave a yes/no field unknown, and the document says so. "Yes", "x", "1", "No", "N" and "0" read as before.
- R15. A tick (✓ ✔ ☑ ☒) is yes.
- R16. An answer that rests on a quoted dash alone is doubted. The same mark in the same column of several rows is one line.

**One odd cell (U6)**

- R17. A merged cell, or a range with one filled cell, is read from that cell.
- R18. Any other place that is not one cell is named on the document. Every other value of the file is kept.

**Lines of business (U7)**

- R19. Lines are read however they are joined: "&", "/", "+", brackets, line breaks. "Workers' Comp & Employers' Liability" is one line.
- R20. A line we do not write is named, and the others are kept. A person who types one is refused, as today.
- R21. The note on the assumed general liability stays until a document says which lines are wanted.

**Numbers with a unit (U8)**

- R22. A number is compared whole, whatever is printed against it. "B", "bn", "billion", "mil" and "mill" count as units.
- R23. The check catches as many wrong values as before. The table below is the condition.

| 1,881 recorded number readings, 13,529 wrong values made from them | Right values accepted | Wrong values caught |
| --- | --- | --- |
| As recorded, today | 1,881 | 13,529 |
| As recorded, after | 1,881 | 13,529 |
| With "sf" printed against the number, today | 551 | 11,453 |
| With "sf" printed against the number, after | 1,881 | 13,529 |

The wrong values are ten times, a thousand times and a million times too large or too small, the last digit lost, and the first two digits swapped. Each kind is counted on its own, so a number that ends in 0 counts twice where a tenth of it is also the number without its last digit; without these repeats there are 11,907. "lbs" and "USD" give the same as "sf".

### Words on the screen

Every message stands where the workbench already says such things. "Before" is what stands there today. The designer has settled every sentence.

| # | Where | Before | After |
| --- | --- | --- | --- |
| W1 | Email page and Intake, the notes | nothing | "winmail.dat may hold files that cannot be opened here: open the email in your mail program, attach the files to a new email and upload that email in Intake" |
| W1, encrypted | the same | nothing | "This email is encrypted and cannot be read here: open it in your mail program, copy it into a new email and upload that email in Intake" |
| W2 | Email page and Review, under the document | "… has not been read: AttributeError: 'tuple' object has no attribute 'column'" | "submission.effective_date: not read, because the place the reader gave, 'Application!C4:E4', is not one cell: look it up in the file" |
| W3 | Under the document and beside the value | "submission.lines: 'GL, Inland Marine' is not a valid requested lines (…)" | "submission.lines: the workbench has no line for 'Inland Marine'; the other lines were read" |
| W4 | Under the document | nothing; the value is "No" | One row: "buildings[0].sprinklered: '-' is not a valid sprinklered (not yes or no: '-')", the existing sentence. Several rows: "buildings.sprinklered: '-' says neither yes nor no, so it is unknown for 12 buildings". Another type of field: "buildings.year_built: '-' is not a valid year built, so it is unknown for 2 buildings" |
| W5 | Beside the value | nothing | "The quoted text '-' does not show this answer" ("this choice", "this line") |
| W6 | Submission, "Review items" | the note on the assumed line goes once the documents are read | it stays (R21) |
| W7 | the same note | "… general liability is assumed until the application is read" | "The email does not say which lines are wanted: general liability is assumed until a document says which" |
| W8 | The form that sorts an email, above the fields, below "The reading suggested: …", in the same small grey | nothing | "This opens 2 submissions, one for each insured the email names: Alder Fabrication LLC; Birch Haulage Inc. A name you type replaces the first." An insured without a name reads "Unknown insured" |
| W9 | Email page and Intake, the older note on a file that is only a link | "site plans.pdf in broker-email.msg is not held in the file, so it was not taken" | the same, then ": ask the sender to attach it" |

W7 does not say "or a person says", because no screen lets a person enter lines that no document gave. "Correct" opens only on a value that was read, and Triage offers only fields that a rule is missing.

### Seen differently, without new words

| # | Where | Before | After |
| --- | --- | --- | --- |
| S1 | Email page, documents | a file is missing, or an empty "attachment-1" stands there | the file under its own name |
| S2 | the same | a footer as "attachment-2", a logo as "image001.png", a signature as "smime.p7s"; a photo in formatted text is often missing | none of the three; the photo is there |
| S3 | the same | an invitation written into the message is lost | "invite.ics", as an attached one today |
| S4 | Email text, page of a text file | "Caf�� Montr��al" | "Café Montréal" |
| S5 | A yes/no field | a tick is "No" | "Yes" |
| S6 | Beside a number | "12,000sf" brings a doubt | no doubt |
| S7 | Requested lines | "GL & WC" is refused | both lines |
| S8 | A submission from a sorted email | no expiring premium; lines and date as the person's entry | the premium is there; lines and date as read from the email |
| S9 | An email with two insureds, sorted by a person | one submission with the documents of both | two, each with its own |
| S10 | Email page and Intake after "Try again" | the note goes and the email counts as processed | the note stays, the status stays "Review needed", and the button is not offered where it cannot help |

**For the owner's before-and-after view.** All as the underwriter Priya, light theme, the same made-up emails uploaded in the same order to both versions, with a stand-in for the model.

| # | What | Clicks | Width |
| --- | --- | --- | --- |
| 1 | The lost attachment (S1): an Apple Mail email with "loss run.pdf" | Intake, the subject. Before: "This email has no attachments." | 1440 |
| 2 | The same | as 1 | 390 |
| 3 | Two insureds before the click (W8), sender unknown | Intake, the subject, choose the broker | 1440 |
| 4 | The same | as 3 | 390 |
| 5 | Two insureds after the click (S9) | "Save decision", wait. Before: one submission | 1440 |
| 6 | A dash and a tick (S5, W4): six buildings, two with "-", two with "✓" under Sprinklered | the submission, "More topics", "Property exposures", "Premises". Before: "No" for all four | 1440 |
| 7 | One odd cell (W2): a workbook application with a merged date cell | Intake, the subject. Before: the failure and no value | 1440 |
| 8 | Notes that stay (W1, S10): one email with `winmail.dat`, one whose attachment is only a link | Intake. Before: press "Try again" on the second, then both read "Processed". After: both read "Review needed", and neither offers "Try again" (R13) | 1440 |

S3, S4, S6, S7, S8, W3, W5, W6, W7 and W9 change one word or one value and are only told.

### How a note about an unopened file ends

| Way | Who | Today | After |
| --- | --- | --- | --- |
| A later email brings a document to the same submission | whoever may upload, or a colleague writing or forwarding to the mailbox | does not end it | ends it (R12) |
| "Not a submission" | whoever may upload, while the email is on no submission | ends it | the same |
| The email is deleted | whoever uploaded it, or a manager | ends it | the same |
| "Try again" | whoever may upload | ends it by mistake | does not end it (R10) |
| Somebody looks and finds that nothing is missing | nobody can say so | - | **still no way.** It needs a new button, which is left for later |

The person puts the files into a new email and uploads that in Intake, because Intake takes emails and no single files. The new email goes onto the same submission by its reading, or by "Resolve", "A follow-up to a submission".

An email the office uploads ends the note whoever wrote it. So when somebody uploads the broker's next email by hand, the note ends even if the missing file is not in it. The stricter rule (only emails from the office's own address) would keep the note after the broker has sent the file again and somebody has uploaded that email. Decided for the first.

### Who else reads this

| Reader | Changes? |
| --- | --- |
| Prompts, schemas, recordings, accuracy report | No. No wording sent to a model changes. Only the text of an email itself may be fuller or cleaner (R2, R9), and no sample email is affected: every recorded answer is still found, and the report is the same in all 34,356 values |
| Rules on yes/no fields | Yes, wanted: "could not be evaluated" where a dash used to be "No" |
| Deliveries from an outside product | They pass the same checks, so a delivered dash or "GL & WC" is treated the same way |
| The number of emails waiting, beside "Intake" | Yes: an email with an open note keeps counting until the note ends |
| The summary's own check of figures | No. It reads numbers with code of its own |
| Seed and sample documents | No |

### Acceptance criteria

New tests are in `api/tests/test_email_files.py`, `api/tests/test_sorted_emails.py` and `api/tests/test_printed_values.py`. "Fails today" was seen on the base commit. The counts are those of the draft. Three cases that it lacks are marked "**Add**" and come on top.

- AC1. `test_every_file_is_taken_and_nothing_else` (R1, R2): 26 kinds of email by name, among them Apple Mail with formatted text, a footer or banner added on the way, signed mail, a scan and nothing else, a broker's email attached, an invitation and a logo in a signature. 17 of the 26 fail today. The other nine are read correctly today and have to stay so. **Add** a delivery report (a text and a `message/delivery-status` part): the text is the email's text and there is no document. Today it brings an "attachment-1".
- AC2. `test_a_photo_is_taken_however_it_is_sent_and_a_logo_in_the_text_is_not` (R3): eight ways to send a picture, each with 6,000, 19,999, 20,000 and 400,000 bytes. Six of the eight fail today. The two that pass are the attached photo and the one between two lines.
- AC3. `test_a_premium_the_email_states_is_still_there_after_a_person_sorted_it` (R4), `test_only_what_the_person_typed_is_stored_as_theirs` (R5) and `test_every_insured_the_email_names_gets_its_submission_when_a_person_sorts_it` (R6). All three fail today.
- AC4. `names every insured the email names, since each gets its own submission` and `says nothing of several insureds when the email names one` (`web/src/components/ResolveEmailForm.test.tsx`; R7). The first also holds the line's place above the fields.
- AC5. `test_the_text_is_read_whatever_it_says_it_is_written_in`, `test_a_text_file_is_stored_as_it_was_sent_and_shown_with_its_letters` and `test_a_picture_that_calls_itself_text_shows_no_page` (R8, R9). 10 of 15 cases fail today. The last test passes today and guards against reading a picture as text.
- AC6. `test_a_note_on_what_was_not_seen_stays_after_trying_again` and `test_a_note_on_what_was_not_seen_outlasts_a_pass_that_stops_with_an_error` (R10). Both fail today.
- AC7. `test_outlooks_own_file_shows_whether_it_holds_files` and `test_a_file_only_a_mail_program_opens_is_kept_and_the_way_round_it_is_said` (R11). The function is new. Both notes are missing today; the case without a note passes. So 7 of 8 cases fail today.
- AC8. `test_a_note_on_what_was_not_seen_ends_when_the_office_brings_the_files` (R12): six cases by who sent the later email, how it came and what it holds. In each, the first email is worked once more and says the same. **Add** a seventh: a broker's email that a colleague forwarded to the mailbox ends the note. "Not a submission" is held by the existing `test_an_unrelated_reading_of_an_email_not_seen_whole_waits_for_a_person` in `api/tests/test_attached_email.py`. `test_trying_again_is_offered_beside_a_note_it_can_change` and, in `web/src/pages/Intake.test.tsx`, `offers to try again only where the API says that can change something` (R13). All seven Python cases of the draft fail today.
- AC9. `test_a_mark_that_says_nothing_leaves_the_field_missing` (eight marks, six types), `test_a_tick_is_yes`, `test_the_words_for_yes_and_no_read_as_before`, `test_a_dash_in_a_yes_no_field_is_said_on_its_document`, `test_an_answer_that_rests_on_a_dash_alone_is_doubted` and `test_one_mark_in_a_column_is_one_line_however_many_rows_print_it` (R14 to R16). Today the eight marks fail for yes/no and pass for the five other types. The ticks, the dash that is said, the doubt and the one line fail. The words for yes and no pass and have to stay so.
- AC10. `test_a_merged_cell_is_read`, `test_a_place_that_is_not_one_cell_is_named_and_the_other_values_stay`, `test_a_schedule_s_own_cells_are_read_the_same_way` and `test_an_empty_cell_is_passed_over` (R17, R18). 17 of 20 cases fail today. An empty cell is passed over today too.
- AC11. `test_lines_are_read_however_they_are_joined`, `test_lines_in_brackets_are_read`, `test_a_line_we_do_not_take_leaves_the_others_and_is_named`, `test_an_answer_that_names_no_line_we_take_is_refused`, `test_a_loss_run_s_line_is_read_with_an_apostrophe` (R19, R20), `test_the_note_on_an_assumed_line_stays_until_a_person_says_the_lines` and `test_the_note_on_an_assumed_line_goes_when_the_application_names_the_lines` (R21). All joined lines, the brackets, the named line, the apostrophe and the lasting note fail today. The refusal of an answer without any line of ours and the end of the note pass.
- AC12. `test_a_number_is_shown_by_its_own_text_whatever_is_printed_against_it`, `test_a_number_of_the_wrong_size_is_still_doubted` and `test_every_recorded_number_passes_and_each_slip_of_size_is_caught` with "", "sf", "lbs" and "USD" (R22, R23). 13 of 26 cases fail today, among them all recorded numbers with a unit. **Add** "$5mill" for 5,000,000, which is doubted today.
- AC13. `make eval` writes the same `report.md` before and after.
- AC14. The whole of `make check` passes, and only the expectations in KTD12 have changed.

### Scope Boundaries

- No migration, no permission, no new page, no new model call, no change to a prompt.
- **The next change, planned apart:** the values of a submission after one of its emails is deleted, and named insureds that a person took off the list. It touches the same files and adds about 300 lines, so both together would pass the limit.
- **Left for later:** a way for a person to say that nothing is missing, for unopened files and for the assumed line; "Building 1" in place of `buildings[0]` at the start of a finding; pictures inside an attached Outlook message, which are all taken, logos too, as today; several vehicles whose number is "TBD", which become one; the raw error text of a document that failed for another reason.
- **Considered and not built:** emails nested more than three deep (nobody meets them, and the note says it); a header row numbered below 1 (a model does not answer that).

### Known limits

- An email that is signed in the sealed form, not encrypted, also reads "This email is encrypted". The way round it is the same.
- When a person sorts one email twice before it is on a submission, the first reading is no longer kept, as today.
- An email on several submissions: the note ends when the office brings a document to any of them.
- A file of an email with two insureds that the reading gave to neither is noted as "Not matched to a submission: …", as today when nobody had to sort the email. Nothing on the screen ends that note, so the email stays under "Review needed".
- A picture below 20,000 bytes that the text shows is left out without a word. If nothing else came with the email, its page says "This email has no attachments." Pasted into an Outlook email, such a picture is a document today.
- If the email that ended a note is deleted later, the note does not come back.
- If no document ever names a line, the note on the assumed general liability stays, because no screen takes the answer (see "Left for later").
- "Package (GL/Prop)" gives both lines and also names "Package" as no line of ours.
- An email's text that wrongly declares a character set other than ASCII, Latin-1 or UTF-8 shows wrong letters, because any other declaration is believed. A text file in a set other than UTF-8 or Windows shows wrong letters or no page, also when it declares the set. The stored file is right.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **One walk through the message.** `_beside_the_body` yields each part beside the text with its place, and says whether it is a file or more text. `parse_eml` is its only caller. `iter_attachments`, used today, sees one level.
- KTD2. **A picture's place decides, then its size.** It is "in the text" when it sits among the related parts of a formatted text, or when that text calls it by its Content-ID. `PICTURE_BYTES` is the one number.
- KTD3. **The person's decision keeps the reading beside it.** `resolve_email` takes over the entries of the reading and marks what was `given`. `_create_submission` gives each fact its source by field. No new column: both live in the stored `reading`.
- KTD4. **Bytes are never decoded to be stored.** `_data` returns the part as sent. `decoded` in `text.py` is the one place that chooses a character set: the one an email's text declares, except ASCII and Latin-1, which programs write without meaning them, then UTF-8, then Windows. A stored file keeps no declaration, so its page starts at UTF-8. Zero bytes mean that it is no text.
- KTD5. **`UNSEEN_NOTES` names the notes that another pass cannot change.** They are found anew on each pass until the email is on a submission, and carried over from then on.
- KTD6. **The end of a note is worked out from the emails, not stored.** `_brought_since` asks whether a later email of the office brought a document. It is asked when that later email has been worked and on each new pass of the first, so both give the same answer. `can_retry` comes from the API, since the web app holds no such rule.
- KTD7. **`says_something` is the rule for marks in the check of a quote.** A reader's value needs no call of it: numbers, dates, choices and lines refuse such a mark already, and a yes/no field does so once `""` leaves the list of words for "No". Nothing relied on it: an empty text is refused earlier.
- KTD8. **Rows with the same mark share a finding.** It keeps every field in its list. The first row alone keeps today's sentence.
- KTD9. **A place that cannot be read travels on as a missing value with its cell.** `check_result` then says it like any other finding. The workbook reader has one function for its cells, where the same lines stood twice.
- KTD10. **`fields.read` is for readers, `coerce` and `entered` stay strict.** Only a reader's answer may be taken in part, and only with a finding.
- KTD11. **A number is matched whole.** The pattern no longer gives back digits to make a unit fit, which is how 12,000 became 1,200. A lone "B" counts as billions only when printed against the number, since "Building 2 B" is no amount.
- KTD12. **Two existing expectations change.** `test_workbook_application.py` lists places that are passed over in silence; the one on a sheet that does not exist is now said. `test_attached_msg.py` holds the sentence of W9 twice. Name both in the text of the pull request.

### Size

Counted from the draft: 486 lines added and 134 removed that are not tests, 1,052 lines in three new test files, and 46 added in six existing ones. The split by unit is approximate, since some files serve several.

| Unit | Added, about |
| --- | --- |
| U1 Files of an email | 70 |
| U2 An email a person sorts | 40 |
| U3 Letters | 50 |
| U4 Files nobody could open | 135 |
| U5 Marks | 45 |
| **Cut here if needed** | **340** |
| U6 One odd cell | 55 |
| U7 Lines of business | 80 |
| U8 Numbers with a unit | 10 |

The documents add about 15 lines.

### Other work on the same files

| Work | Files | What to do |
| --- | --- | --- |
| Values after a deleted email, and removed named insureds (the next change) | `pipeline.py`, `extraction_runs.py`, `checks.py`, `deletion.py` | Build it after this one. Its draft sits on top of this one |
| Number reading in the summary's check | none of these; it has its own pattern | Nothing. Do not make the two share code here |

---

## Implementation Units

Each unit: write its tests, see them fail for the reason given, build, commit. The draft holds all eight as one patch.

### U1. Every file of an email

- **Goal:** R1, R2, R3; AC1, AC2.
- **Files:** `api/app/intake/emails.py`, `api/tests/test_email_files.py` (new), `docs/plan.md` (section 11, M1, "Decisions it left that still hold").
- **Approach:** Add `_data`, `_text`, `_ADDED_BY_THE_PROGRAM`, `_shown_in_the_text`, `PICTURE_BYTES` and `_beside_the_body`; let `parse_eml` use them. An unnamed calendar part is `invite.ics`, unless one is attached as well.
- **Watch for:** An attached email has to stay byte for byte what it was: recordings are found by the bytes of a document. The sample inbox shows it, since its recorded answers are still found.

### U2. An email a person sorts

- **Goal:** R4 to R7; AC3, AC4.
- **Files:** `api/app/intake/pipeline.py`, `web/src/components/ResolveEmailForm.tsx`, their tests, `docs/contracts/depth.md` (T7: the premium also survives a person's decision), `docs/screens.md` (the form's drawing, W8).
- **Approach:** KTD3. The line stands between "The reading suggested: …" and "This email is", because it says what the click does.
- **Watch for:** An email whose reading failed has no entries. One empty entry then stands in, as today.

### U3. Letters

- **Goal:** R8, R9; AC5.
- **Files:** `api/app/intake/text.py`, `api/app/intake/coverage.py`, `api/app/intake/emails.py`, tests.
- **Approach:** KTD4. `coverage.py` compares a page with the stored file, so it has to decode the same way.

### U4. Files nobody could open

- **Goal:** R10 to R13; AC6, AC7, AC8.
- **Files:** `api/app/intake/pipeline.py`, `emails.py`, `jobs.py`, `msg.py`, `shapes.py`, `api/app/schemas.py`, `web/src/lib/api/intake.ts`, `web/src/pages/Intake.tsx`, tests, `docs/plan.md` (section 14, point 57: how the note ends), `docs/screens.md` (Intake: the notes and when "Try again" is offered).
- **Approach:** KTD5, KTD6. `may_hold_files` steps through the attributes of `winmail.dat` and looks for one at the level of an attachment. It unpacks nothing.
- **Watch for:** Two emails taken in by one transaction have the same time in the database. Each email is committed by itself, so this happens only in a test.

### U5. Marks that say nothing

- **Goal:** R14 to R16; AC9.
- **Files:** `api/app/extraction/fields.py`, `api/app/intake/checks.py`, `api/tests/test_printed_values.py` (new), `docs/contracts/depth.md` (section 13, L1).
- **Approach:** KTD7, KTD8.

**If the change is cut, it ends here.**

### U6. One odd cell

- **Goal:** R17, R18; AC10.
- **Files:** `api/app/extraction/sheets.py`, `api/app/extraction/builtin/spreadsheet.py`, `api/app/intake/checks.py`, `api/tests/test_workbook_application.py` (KTD12), tests.
- **Approach:** KTD9.

### U7. Lines of business

- **Goal:** R19 to R21; AC11.
- **Files:** `api/app/extraction/fields.py`, `api/app/intake/checks.py`, `extraction_runs.py`, `pipeline.py` (W7), `api/app/decisions.py`, `api/app/facts.py`, `api/app/queue/shapes.py`, `api/app/agent/tools/reading.py`, tests.
- **Approach:** KTD10. `lines_assumed` joins `KEPT_ATTENTION`, so the checks across documents keep it. `settle_assumed_lines` ends it, both when a document gives lines and when the API takes them from a person.

### U8. Numbers with a unit

- **Goal:** R22, R23; AC12.
- **Files:** `api/app/intake/checks.py`, tests.
- **Approach:** KTD11.

---

## Verification Contract

| When | Command or action | Passes when |
| --- | --- | --- |
| While building U1 to U4 | `uv run pytest api/tests/test_email_files.py api/tests/test_sorted_emails.py api/tests/test_intake.py api/tests/test_attached_email.py api/tests/test_attached_msg.py api/tests/test_forwarding.py api/tests/test_deletion.py`; `cd web && pnpm vitest run src/components src/pages/Intake.test.tsx src/pages/Email.test.tsx` | The new tests fail before where the criteria say so, all pass after |
| While building U5 to U8 | `uv run pytest api/tests/test_printed_values.py api/tests/test_checks.py api/tests/test_value_limits.py api/tests/test_spreadsheet_rows.py api/tests/test_damaged_files.py api/tests/test_workbook_application.py api/tests/test_delivered_values.py` | The new tests fail before where the criteria say so, all pass after |
| Once, at the end | `make eval` on the base and on the branch, then compare `report.md` | No difference |
| Before the pull request | `make check`, and `uv run alembic check` in `api` | Passes, and there is no migration |
| Before the pull request | The browser tests against the workspace's own stack | Passes |
| Before the pull request | The eight pairs above, by hand, light and dark, 1440 and 390 | Each page shows the words of the table |

### What only a person can judge

- **Real mail programs.** The kinds of email in AC1 and AC2 are written after the standards and known habits of each program. Send one real email with a PDF from Apple Mail, from Outlook with a photo pasted in, and from a phone, and look at the documents.
- **The 20 KB.** After a few weeks: do logos come through, or was a screenshot or a photo missed?
- **W8 on a phone.** It wraps to three lines with two names. With four insureds it is longer.
- **A long schedule.** Does one line for each column tell the underwriter enough, or do they need the rows by name?

### How to undo it

Revert the commit of the unit in question, the last one first: U3 and U4 build on U1 in the same file. Nothing is stored in a new form, so no data needs repair. After reverting U2, submissions already opened keep the facts they have. After reverting U4, a note that stands on an email goes at the next "Try again", as before.

---

## Definition of Done

- AC1 to AC14 hold, and each new test for a fault was seen to fail on the old code for the reason given.
- Each unit has its own commit, and the app code has at most 500 added lines.
- The documents named in the units say what the workbench does.
- The text of the pull request names the two changed expectations, the 20 KB as an estimate, and that an email with two insureds opens two submissions.
- No trial code or temporary test is left in the change.
- The report names the address, what to click, screenshots, test results and what was not done.

---

## Questions for the owner

None. The owner should be told three things: an email that names two insureds now opens two submissions; photos and screenshots in the text count from 20 KB on; a person cannot yet say that nothing is missing, so such an email stays under "Review needed" until the office brings the files or deletes it.

---

## Sources

- **The draft.** All eight units were built on a copy of the base. The whole Python suite passes with them (5,719 tests). The web suite passes (1,958 tests in 75 files), and so do the linters and the type checks of both parts.
- **One number is newer than the draft.** The draft has 50,000 bytes as the limit for pictures in the text (`PICTURE_BYTES`); the plan's 20,000 counts. AC2 was counted again with it: the same six of the eight fail on the base, and all eight pass with the draft's code.
- **What fails today.** The new tests were run on the unchanged base too: 117 of 193 cases fail. The counts stand beside each criterion.
- **Accuracy.** The report from the recorded answers is the same before and after, in all 34,356 values.
- **Not run:** the browser tests, a running stack, and emails sent by real mail programs.
- **Code to follow.** `_open_attached_emails` in `pipeline.py` for notes that go to a person; `out_of_range` in `fields.py` for a value that is kept and flagged; `unknown_field` in `checks.py` for something an answer names and the schema does not have; the new finding `line_not_written` is made the same way.
- **Not reviewed by a second reader.** The document review that normally follows a plan was not started, because this planning task allowed one session only.
