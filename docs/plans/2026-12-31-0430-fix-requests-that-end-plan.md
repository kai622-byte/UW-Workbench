---
title: Requests to the broker that end, and a follow-up you can find - Plan
type: fix
date: 2026-12-31
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Requests to the broker that end, and a follow-up you can find - Plan

## Goal Capsule

- **Objective:** An underwriter who asked a broker for something is not told to ask again for what has come, or for what they said themselves has come. A file listed as "Follow-up ready to copy" shows where that follow-up is, and the text asks only for what is still missing.
- **Means:** Work out which notes on a file still hold at the moment they are read, in one place for the file, the list, the brief and the manager's column (KTD1). Let a person's "Mark as received" hold (KTD3). Let the file's menu and its follow-up ask the list's own rule (KTD6), and work the text out when it is opened (KTD11).
- **Authority:** `AGENTS.md`, then this plan. The base is commit `127cb321bf3c34e6e63b784ce197abf2e8940764` on `main`, the merge of "Needs you in the work queue" (`docs/plans/2026-12-30-1730-feat-needs-you-in-the-queue-plan.md`). The whole change was drafted and tested outside the checkout on `824131ecc2e516c18a0ae0a19f6fefd1d126a2fc`, the last commit of that change. The two have the same files.
- **Stop conditions:** Stop and report when a migration or a change to what a model is asked seems necessary, when the accuracy report changes, when an existing expectation outside the table "Existing tests that change" has to change, or when the app code passes 560 added lines.
- **Execution profile:** One pull request by one coding session, with one review. A second change, "Papers that disagree with the file", stands on this one and has a plan of its own.

---

## Product Contract

### Summary

A request for loss runs by line of business names the lines that are still missing and ends with the last one. What a person marks as received stays ended, says that the file still lacks it, and can be asked for again. The note about the old loss run goes at the same moment, in the file and in every count. When a follow-up is ready, the file's menu says so under "Drafts for the broker", and the entry on that page says it in the same words. The follow-up asks for what is missing when it is opened, disappears once nothing in it is due, and says until when it is held back when the same contact was written to this week. Two small faults of the list go with it: a thumbs up no longer counts as work on a file, and a file somebody worked on is no longer called "Not started yet".

### Problem Frame

Each point was seen on made-up files that took the same way as real ones.

- **The request that never ends.** A loss run for all lines together comes first, so the workbench asks for loss runs by line. Then the ones for general liability and commercial auto come. The request stays open, the note "Loss run needs to be by line of business" stays, and the file stays under "Needs you" with "1 item needs attention". With only one of the two there, nothing says which line is left.
- **"Mark as received" does not hold.** A person marks a request as received. The same request stands at once under "Not yet requested" as well, and the next draft asks the broker again. This is so for everything the file still lacks, not only for loss runs.
- **The follow-up nobody finds.** The list says "Follow-up ready to copy". The file opens on its overview, and nothing on it says where the follow-up is.
- **It came, but nothing changed.** An application that repeats what the file already holds changes no value. Its request ends only in the night or when the next draft is written.
- **A follow-up for papers that are there.** All requests of a file are marked as received and its reason leaves the list. The file still offers **Read and copy**, with "we are still missing the following" and every paper in it. The text is put right only after pressing [Copy].
- **A follow-up that is held back in silence.** Two files have the same contact at the broker. After a follow-up for the first, the second loses its reason in the list, because one contact gets one follow-up in seven days. Nothing says so, and the file still offers the text.
- **What counts as work.** A thumbs up beside the score takes a file out of "Nothing has moved" for five working days. A note on a file that waits under "To work" does the same, but the list then calls it "Not started yet".

**How often.** The loss run without lines is there on two of the 56 sample files. "Mark as received" is a click for every answer that comes by phone. A follow-up comes up a week after a request was copied, on every file that still waits.

### Key Decisions

- **One paper for each line is enough, whichever paper it is.** The request ends when every line asked for has a policy period. Ending it at the first loss run by line was rejected: the second line would still be missing and nothing would say so. Governs R1 to R3.
- **The person's word ends the request, and the file goes on telling the truth.** Once a person has marked it, the note no longer calls anybody, but it stays readable under Files, because the file still lacks the paper. Without that, a file would stand under "Needs you" for good when the broker has nothing better. Governs R4 to R7.
- **One button, not a new request.** "Ask again" opens the same request with its first date, so the follow-ups count on. Governs R6.
- **The mark leads to the thing.** The menu says "Follow-up ready to copy" and the entry on the page says the same. The yellow bar that other marks draw at the top of their page is left out here, because it would say it a third time. Governs R8 to R10.
- **Reading a page writes nothing.** Whoever opens a follow-up reads the text of that moment. It is stored only when it is copied, or by the nightly run. Governs R11 to R13.

### Requirements

**What the broker was asked for**

- R1. The request for loss runs by line names the lines that are left once some have come: in the list, in the next draft and in a follow-up.
- R2. It ends when every line asked for, and not dropped, has a policy period. The note about the loss run without lines goes at the same moment from the file, "Files: N things to check", "Needs you", the manager's column and the brief.
- R3. A paper that has been read ends its request at once, also when it repeats what the file holds.

**Marked by a person**

- R4. What a person marked as received is neither under "Not yet requested" nor in the next draft or follow-up, although the file still lacks it. This holds for every kind of request.
- R5. The list under "Resolved" says who marked it, when, and that the file still does not have it. For a single value that Triage takes, it says so.
- R6. "Ask again" opens the same request with its first date.
- R7. The note about the loss run stays under Files with the words added that it was marked. It no longer counts in "Needs you", the manager's column and the brief. It counts again after "Ask again", and when another loss run without lines comes after the mark.

**The follow-up**

- R8. The file's menu shows "Follow-up ready to copy" exactly when the list says it to the same person, and only to a person who may copy it.
- R9. The entry on the page has the same words, the contact, and the number of files when there is more than one.
- R10. After copying, the mark goes at once from the menu and the page of every file the follow-up covers.
- R11. Whoever opens a follow-up, on the file or in the brief, reads what is still missing at that moment. Opening it writes nothing.
- R12. The file has no entry once nothing on it is due in the follow-up.
- R13. [Copy] takes the text the person read if it still says what is due, also when it was written again in between. Otherwise it is refused and the new text is shown. When nothing is left to ask, the brief and the file say that instead, and offer no text. What is recorded is what the server works out, never what the page sent.
- R14. Something is due on the file, but the contact is held back by the rule of one follow-up in so many days: the entry's place says from which day one can go out and how many days lie between two. The day and the number come from the rule and its setting.

**The list**

- R15. A thumbs up or down is no work on the file. Asking the manager about a clearance, with a reason, is.
- R16. A file under "To work" that a person has worked on since it came there says "To work" and the day of its last change. Opening it, giving it to somebody and scoring it again are not work.

**Kept as it is**

- R17. What a model is asked does not change. The stage, the tier, the score and the rules read none of this.
- R18. Nothing stored is rewritten. No migration.

### Words on the screen

All names are made up. A link is **bold**, a button is [in brackets].

| # | Where, and when it shows | Before | After |
| --- | --- | --- | --- |
| W1 | Drafts for the broker, an open request, in a draft and in a follow-up, when some lines have come | "Loss runs by line of business, with the policy periods for each line" | "Loss runs by line of business: still missing for property". Two: "… for commercial auto and property" |
| W2 | The same, before any line has come | the same sentence | unchanged |
| W3 | Beside an open request | **Mark as received**, a link | [Mark as received], an outlined button, because it changes the file |
| W4 | "Resolved", a paper came | "…: received Dec 30, 2026 by email", with a tick | unchanged |
| W5 | "Resolved", marked by a person, the file still lacks it | "…: received Dec 30, 2026 by a person", with a tick, and once more under "Not yet requested" | "…: marked as received Dec 30, 2026 by a person. The file still does not have it." [Ask again]. No tick, first in the list |
| W6 | The same, for a single value that Triage takes | as W5 | "… The file still does not have it: enter it in Triage." |
| W7 | Below the list, after the click | nothing | "What changed: […]: ~~open request~~ **marked as received**. The next draft leaves it out." After "Ask again": "[…]: ~~marked as received~~ **open request**, still asked Dec 17, 2026." |
| W8 | Files, and the overview's note, after the mark | "combined_loss_runs.xlsx: Loss run needs to be by line of business: it gives no policy periods by line" | the same, then ". Marked as received Dec 31, 2026 by a person. The file still does not have them." |
| W9 | Activity | "Ticked off by hand: …" | "Marked as received: …" and "Asked for again: …". Entries already written stay |
| W10 | The file's menu, under "Drafts for the broker" | nothing | "Follow-up ready to copy", with the warning triangle |
| W11 | Drafts for the broker, the entry, when it is ready | "Part of a follow-up to Rosalind Lindqvist at Greywether Risk Partners covering 3 files" **Read and copy** | "Follow-up ready to copy" with the triangle; below it "To Rosalind Lindqvist at Greywether Risk Partners, covering 3 files" **Read and copy**. One file: without "covering" |
| W12 | The same, when nothing on this file is due in it | as W11 before, with the old text | no entry. The line "A follow-up to … was last copied …" stays |
| W13 | In place of the entry, when something is due and the contact is held back | as W11 before, or nothing | "The next follow-up to Rosalind Lindqvist at Greywether Risk Partners can go out on Jan 15. There are 7 days between two follow-ups to one contact." |
| W14 | The text itself, when something has come since the night | every paper it was written with | what is still missing |
| W14a | The brief and the file, [Copy] refused because nothing in it is due any more | the old text stays, with "This follow-up has changed since it was written. It has been written again: read it and copy it again." | "No longer ready to copy." in its place, the words the brief has already. When something is left, the sentence stays and stands beside the new text |
| W15 | Work queue, "Moving", a file under "To work" somebody worked on | "Not started yet" · "Assigned to you on Dec 21" | "To work" · "Last change on Dec 31" |
| W16 | Beside "Moving", and when nothing is due | "4 not started yet" counts such a file; "You could start with …" | it is not counted; "You could go on with …" |

The words W5, W6 and W8 come from one function, `marked_by_hand` in `api/app/intake/notes.py`. `_by_hand` in `api/app/risk/shapes.py` adds the end of W6.

**Pairs to look at before and after,** as an underwriter, light theme, the same clicks on both. The made-up file asks for general liability and property. It got a loss run without lines, then a request that is eight days old, then the loss run for general liability.

1. The file, "Drafts for the broker", 1440 wide: the request with the line that is left, and the buttons.
2. The same at 390.
3. There, [Mark as received] at "Loss runs by line of business …", 1440. Before: the request stands in two places.
4. The file's overview as it opens from the list, 1440: the menu with and without the mark.
5. The menu's "Files" after step 3, 1440: the note with the added words.
6. Work queue, a file of the reader for general liability and commercial auto whose three loss runs have come, 1440: "1 item needs attention" before, under "Moving" after.
7. "Drafts for the broker", the entry of the follow-up, then **Read and copy**, [Copy], 1440: the mark goes from the menu.
8. The same file with one request marked as received, then **Read and copy**, 1440: the text without it. Then with all of them marked: no entry.
9. A second file at the same contact after step 7, "Drafts for the broker", 1440 and 390: the day the next one can go out.
10. Work queue, "Moving" opened, a file under "To work" with a note of today, 1440.

### Files that exist already

| What | On an existing file |
| --- | --- |
| The note about a loss run without lines (R2, R7) | right at once, because it is worked out when it is read |
| A request for loss runs by line that is open although every line has come | ends with the next change of a value, the next paper, the next draft or in the night. Its note is gone at once |
| A request a person marked as received earlier | holds from now on: it leaves "Not yet requested" and gets "Ask again" |
| Lines already in Activity | stay as they are |
| A follow-up already written with the old words | opens with the words of now, and is stored that way when it is copied |
| A brief of this morning that names a follow-up in which nothing is due any more | opened, it says "No longer ready to copy.", as today for one that was withdrawn |
| Files that only a thumbs up kept out of "Nothing has moved" | come up there |

### Acceptance criteria

New Python tests are in `api/tests/test_requests_that_end.py` and go through the app's own routes. The page's tests are in `web/src/pages/submission/drafts.test.tsx` and `index.test.tsx`, and in `web/src/pages/Brief.test.tsx` and `NeedsYou.test.tsx`. No new browser test: every rule here is held without one.

| | Check | Held by | Today |
|---|---|---|---|
| AC1 | R1, R2, W1, W2, W4: three lines, one paper after the other; the words in the list and in the draft; the request ends "by email" and the note goes | `test_a_request_by_line_names_the_lines_left_and_ends_with_the_last` | fails |
| AC2 | R2: a line that was dropped is not waited for | `test_a_dropped_line_is_not_waited_for` | fails |
| AC3 | R3: an application that repeats what the file holds ends its request when it has been read | `test_a_paper_that_repeats_what_the_file_holds_ends_its_request` | fails |
| AC4 | R2: list, brief and manager's column give the same number, and the file moves to "Moving" with the last line | `test_the_file_leaves_needs_you_with_the_last_line` | fails |
| AC5 | R4 to R7, W5, W8, W9: mark, look at every place, ask again, look again | `test_marked_as_received_it_ends_and_can_be_asked_again` | fails |
| AC6 | R7: a second loss run without lines after the mark counts again, and only its note does | `test_a_combined_loss_run_after_the_mark_counts_again` | fails |
| AC7 | R4 for all five kinds of request; what came after all cannot be asked for again | `test_whatever_is_marked_by_hand_stays_out_of_the_next_draft` | fails |
| AC8 | R5, W6 | `test_a_single_value_says_where_a_person_enters_it` | fails |
| AC9 | R1, R11, R13, W14: one line has come and one request is marked; the file, the brief's address and the person's list give the text of now and none of them writes it; the old text is refused; the right one is copied although it was written again since | `test_whoever_opens_a_follow_up_reads_what_is_still_missing` | fails |
| AC9a | R13: a text changed on the way is refused; what is stored are the server's text and the requests due | `test_copying_records_what_is_due_and_never_what_the_page_sent` | fails |
| AC9b | R14, W13: two files at one contact; the day and the number follow the setting; nothing is said while follow-ups are switched off | `test_a_follow_up_held_back_says_until_when` | fails |
| AC10 | R8, R12: list, menu and entry say the same: before it is due, when it is ready, to the manager, with everything marked (then nobody can open it), after "Ask again", after copying | `test_the_file_says_that_a_follow_up_is_ready_when_the_list_does` | fails |
| AC11 | More files with such a note ask the database no more often | `test_more_files_with_a_combined_loss_run_ask_the_database_no_more_often` | passes, and has to stay so |
| AC11a | R16, W15, W16: a note, a draft or a confirmed value makes it "To work"; opening it, scoring the whole book again, the click that brought it to triage, taking it away and giving it back, and a thumbs up do not | `test_a_file_somebody_worked_on_says_to_work` | fails |
| AC11b | R15: "Nothing has moved" stays after a thumbs up and goes after the question to the manager | `test_a_thumbs_up_is_no_work_and_asking_about_the_clearance_is` | fails |
| AC12 | R5, R6, W3, W5, W7: buttons, no tick, first in the list, what changed, the file asked again | `drafts.test.tsx` "marks a request as received with a button, holds it, and asks for it again" | fails |
| AC13 | R9, R10, W10, W11: three files, one file; after copying the file is asked again | `drafts.test.tsx` "says at the follow-up what the menu says, …" | fails |
| AC13a | R12, R14, W12, W13: no entry, 7 days, 1 day | `drafts.test.tsx` "offers no follow-up with nothing due, or held until …" | fails |
| AC13b | R13, W14a: [Copy] refused in the brief, once with something left and once with nothing | `Brief.test.tsx` "refuses an old text and says what is so now: …" | the second case fails |
| AC13c | R13, W14a: the same on the file; and a follow-up of one's own, once copied, makes the page ask again | `drafts.test.tsx` "takes an open follow-up away once nothing in it is left to ask", "asks for the follow-up again after one of the person's own was copied" | fail |
| AC13d | W16: "You could go on with …" and "0 not started yet" for a file somebody worked on | `NeedsYou.test.tsx` "goes on with a file in hand when none is left to start: …" | the second case fails |
| AC14 | R8, W10: the mark is in the menu and no bar is on the page | `index.test.tsx` "names a follow-up that is ready in the menu, and at the top of no page" | fails |
| AC15 | R17 and R18 get no new test. The tests of the stage, the tier, the score and the rules pass unchanged, `alembic check` finds nothing, and the accuracy report is the same | the existing ones | pass |

### Existing tests that change

The first four rested on a request that a file no longer has: general liability had a policy period, and the workbench still asked for loss runs by line. The two prepared follow-ups in `test_needs_you.py` used the fault itself to get requests of two ages: they marked a request as received and let the next draft ask for it anew. In those two only the set-up changes. The coder changes no expectation in them.

| Test | It proved | It proves now |
|---|---|---|
| `test_drafts.py` `test_a_loss_run_by_line_is_received_when_one_came` (2 cases) | Beside an older loss run by line, the request ends as received only when another one came, not when the paper without lines is deleted | The same on a file without an older one |
| `test_drafts.py` `test_a_clean_run_sent_again_answers_the_request_for_runs_by_line` (2 cases) | The same loss run sent again answers the request, one for another line does not | The loss run for the line asked for answers it, one for another line does not. Its name is now `test_only_a_run_for_the_line_asked_for_answers_the_request_for_runs_by_line`. That a loss run already on the file does not leave the request open is now R2, held by AC1 |
| `test_after_a_deletion.py` `test_the_same_claims_by_line_were_received` (the case with periods) | Six requests end: the loss run and each of the five years | Seven: the request by line ends too |
| `test_after_a_deletion.py` `test_what_a_deletion_writes_again_was_not_received` | On a file with one covered line, what a deletion writes again is not "received" | The same with one covered line and one open line on the same file |
| `test_needs_you.py` `test_a_prepared_follow_up_has_to_be_due_now` (the case "one") | A follow-up counts the things due now, not those asked today | The same. Two drafts of the first day ask for the named insureds and the loss runs, a later one for the rest |
| `test_needs_you.py` `test_a_follow_up_between_attention_and_older_unanswered_requests` | The order of the reasons with requests of two ages on one file | The same, set up the same way |
| `test_needs_you.py`, the test that sorts every action into work and not work | `feedback.given` is work on the file and `clearance.escalated` is not | The other way round (R15). The rest of the list is unchanged |
| `test_followups.py` `test_copying_a_text_written_again_since_it_was_read_is_refused` | A text written again since it was read is refused, the new one is given back and can be copied | The same. The page now sends the text it showed in place of the time it was written, so the two calls send that; no expectation changes |

`results.test.tsx` lists every action a person can leave in Activity, and `test_review_scores.py` compares that list with the code. "ask.item_asked_again" joins it. Page fixtures get the new fields; in `NeedsYou.test.tsx` "not started" is said by the new field `fresh` and no longer by the stage.

### Scope Boundaries

- **In the second change:** papers that disagree with the file, their lines on the card "Conflicts", and the day a paper was received.
- **An item of its own:** entering a missing value on a building or a premises that is already there.

### Known limits

- The request compares lines with policy periods. A loss run that gives a line's claims but no period leaves that line open, as today.
- Two loss runs without lines that have the same file name cannot be told apart. When the second comes after the mark, both notes count again and neither says that it was marked, until a person marks the request once more.
- The note names the paper and not the line that is left. The request beside it names the line.
- A request that ended because a person entered a record, and whose record is removed again, reads like one that was marked by hand, with "Ask again".
- A follow-up that is due on a file since this morning and not yet written is not shown before the night's run, as today. Opened from another file of the same contact, the text names it already.
- When a follow-up was copied twice without an answer and something else on the file is due but held back, the list says "Two follow-ups, no reply" and the file says from which day the next can go out.
- [Copy] is still refused when something comes between opening the text and pressing the button. That is meant.
- "Ask again" is offered only while the file lacks the thing. Marked by mistake although it is there, nothing is open, so there is nothing to ask.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Whether a note still holds is worked out when it is read, in one new module, `api/app/intake/notes.py`.** `Submission.attention` stays what the check of the papers wrote. `of` gives the file's own pages their notes; `counted` gives the lists those that call somebody. Both rest on one function that takes many files and asks at most three questions of the database, none when no file has such a note. Rewriting the stored note at every change was rejected: thirteen modules write to that column, and existing files would need a repair. The second change adds its rule here.
- KTD2. **A line is covered by a policy period, not by a claim.** That is what the check of the paper asks for, and what the five years rest on.
- KTD3. **A mark by hand is a request closed by a person that the file still lacks.** Both are stored already, so there is no new column. Of several requests for the same thing the newest decides. `ask.marked` is the one place; the draft, the list and "Ask again" ask it.
- KTD4. **"After the mark" compares `Document.updated_at` with `AskItem.updated_at`.** Both are set by the database's clock when the row is written. A document's time also stands for when its paper came onto the file (`docs/plans/2026-12-30-1620-fix-headings-conflicts-and-requests-plan.md`, "What sets the time of a document"). A new write to either row, for whatever reason, moves this comparison; the comment beside it says so.
- KTD5. **The end of a reading is told by a listener.** `process_email` queues `app.risk.ask:on_paper` for each file. A direct call is refused by `test_module_boundaries`, because intake and risk would then depend on each other. Listeners are off in most tests, so the test runs it itself.
- KTD6. **The menu asks the list's own rule for one file.** `standing.follow_up_ready` first asks whether a text is written that names the file, which most files answer with no. Only then does it build the list's entry for this one file and read its state. So a step that is not due, a contact that was written to this week, or a request that ended takes the mark away in both places. The follow-up's own address asks the same function, `standing.follow_up`, and gets the day it is held back until from it.
- KTD7. **The words of an open request are worked out, the stored label stays.** The label is what the broker was asked first, and Activity repeats it. `ask.words` gives the narrowed words while the request is open. A follow-up holds its text, so what is shown and what is copied are worked out anew (KTD11, KTD12).
- KTD8. **An underwriter agent reads the notes the page shows.** Its tools `get_standing` and `get_conflicts` answer from the same place as the page. They no longer report a loss run as not by line when each line has come, and they give the added words after a mark. What the agent is asked, and the list of its tools, stay as they are. Keeping the old note for the agent alone was rejected: it would record a finding that the page contradicts.
- KTD9. **"Ask again" counts as a person's work on the file** (`FILE_WORK` in `api/app/events.py`), as marking does through its event. "Nothing has moved" starts anew.
- KTD10. **"Ask again" needs what "Mark as received" needs**: the action `copy_draft` and the permission behind it. No new permission; one row in the access table.
- KTD11. **A follow-up not yet copied is worked out when it is read, by the function that writes it.** `ready_out` asks `plan` and `body` and gives their answer under the stored follow-up's number; the row stays as it is. The three addresses that give one (the file's, the brief's, the person's list) use it. Writing the text again at each mark or paper was rejected: it would need the lock of all follow-ups in every such request, and a paper read at night would write into an open page. Writing it on opening was rejected because a page that is read does not write.
- KTD12. **[Copy] sends the text that was read, in place of the time it was written.** After KTD11 that time no longer says what the person saw. The server brings the follow-up up to date first (`prepare`), then compares. Equal: it marks it as copied and records its own text and requests. Different: it answers 409 with the new one, as today. The text from the page goes nowhere else.
- KTD13. **"Somebody worked on it" is one more column in the question the list asks already** (`last_movements`), and no question more. The day of the last change alone is not enough: when the CUO scores the whole book again, that is a person's event on every file, and each untouched file would read "To work". So it leaves out coming to triage, being given to somebody or taken away, and being scored. The day shown stays the last change, as for files in review. The end of the module's description says that the queue asks the same rule all day, and what a new reason needs (the text is in the draft).

### Cost

Measured with 700 files on 110,000 values, 175 of the files with a note about a loss run without lines, on one Mac, the versions in turn. The fastest of nine runs each, and the questions put to the database:

| | Before | After |
|---|---|---|
| Work queue, "Needs you", all 700 files of one reader | 107 ms, 75 | 112 ms, 77 |
| The night's picture of the whole team, for the brief | 65 ms, 61 | 70 ms, 64 |
| One file with such a note and a follow-up that is ready | 13 ms, 27 | 21 ms, 51 |
| A file's follow-up, opened | 8 ms, 22 | 19 ms, 41 |

The number of questions does not grow with the number of files (AC11). A file that no follow-up names pays one question more. The two dearer rows are the price of KTD6 and KTD11: the list's rule and the text are worked out for one file when somebody opens it.

### Size

Counted from the draft with `git diff --numstat`, without tests and documents: 457 lines in the API and 93 on the page, 550 added in all, and 178 removed. The limit is 560.

It was thought to be 220. The difference has four reasons, all inside the agreed scope:

- The rule for notes is a module of its own, `notes.py`, with 113 lines, because the file, the list, the brief and the manager's column have to read one rule, and the second change adds to it.
- "Mark as received" was wrong for all five kinds of request and not only for loss runs, and "Ask again" needs its route, its words and its entry in Activity.
- Four points from a second look at "Needs you" came in after the count: the text of now, the day a follow-up is held back until, the thumbs, and "To work". They are 178 of the added lines and 96 of those removed.
- 122 of the added lines are a comment, a description or blank.

### Other work on the same files

- "Needs you" (the base) last touched `api/app/tick/standing.py`, `api/app/queue/needs_you.py`, `api/app/events.py`, `api/app/decisions.py`, `api/app/followups/records.py`, `api/tests/test_needs_you.py`, `web/src/lib/api/submission.ts`, `web/src/pages/NeedsYou.tsx`, `web/src/pages/NeedsYou.test.tsx`, `web/src/pages/submission/index.test.tsx`, `docs/screens.md`, `docs/contracts/depth.md` and `docs/manual/underwriter.html`. The draft stands on its last commit, which has the same files as the base.
- "Papers that disagree with the file" follows and adds to `api/app/intake/notes.py`, `api/app/queue/shapes.py` and `web/src/pages/submission/file.tsx`.

---

## Implementation Units

One commit for each unit, in this order. The draft holds all four as one patch. The test of AC1 also reads `by_hand`, which comes with U2: that line goes in with U2.

### U1. Requests that end with the last line, and at once

- **Goal:** R1 to R3; AC1 to AC4, AC11.
- **Files:** `api/app/intake/notes.py` (new), `api/app/decisions.py` (`conflicts`), `api/app/queue/shapes.py`, `api/app/queue/needs_you.py`, `api/app/tick/standing.py`, `api/app/risk/ask.py`, `api/app/risk/drafts.py`, `api/app/followups/job.py` (`body`), `api/app/intake/pipeline.py`, `api/tests/test_requests_that_end.py` (new), `api/tests/test_drafts.py`, `api/tests/test_after_a_deletion.py`, `docs/contracts/depth.md` (`ask_item`, F3), `docs/screens.md` (the note about a loss run by line).
- **Approach:** KTD1, KTD2, KTD5, KTD7.
- **Watch for:** `file_entry` gets the count from outside; it no longer reads the stored column. Every query names the organisation, or the closer look reports it. The rows one test writes all have the same time, so the test sets the earlier ones back an hour before a paper comes, or it passes by chance. The sample book's own papers have no stored reading; use files opened through intake.

### U2. Marked as received, and asked again

- **Goal:** R4 to R7; AC5 to AC8, AC12.
- **Files:** `api/app/intake/notes.py` (`marked_by_hand` and what a mark changes), `api/app/risk/ask.py` (`marked`, `to_request`, `ask_again`), `api/app/risk/shapes.py`, `api/app/risk/schemas.py`, `api/app/triage/shapes.py` (`enterable`), `api/app/routers/risk.py`, `api/app/events.py`, `api/tests/access/rows_risk.py`, `api/tests/test_requests_that_end.py`, `api/tests/test_needs_you.py`, `web/src/lib/api/risk.ts`, `web/src/pages/submission/drafts.tsx`, `web/src/pages/submission/drafts.test.tsx`, `web/src/pages/submission/results.test.tsx`, `docs/screens.md` (new part "Requests to the broker and the follow-up").
- **Approach:** KTD3, KTD4, KTD9, KTD10. The page uses `useChange` and `WhatChanged` for both buttons. "Enter it in Triage" is said only when Triage offers the field.
- **Watch for:** the call is named `askItemAgain`. The client joins one file for each stage, and `askAgain` is taken by the guide's chat; the second one silently replaces the first, and only the type check says so.

### U3. The follow-up in the file's menu

- **Goal:** R8 to R14; AC9 to AC10, AC13 to AC13c, AC14.
- **Files:** `api/app/tick/standing.py` (`follow_up`, `follow_up_ready`), `api/app/followups/shapes.py` (`ready_out`), `api/app/followups/job.py` (`due_now`), `api/app/followups/records.py`, `api/app/followups/copying.py`, `api/app/routers/followups.py`, `api/tests/test_requests_that_end.py`, `api/tests/test_followups.py`, `web/src/lib/api/followups.ts`, `docs/contracts/depth.md` (F8 and the routes), `api/app/queue/shapes.py`, `api/app/schemas.py`, `web/src/lib/api/submission.ts`, `web/src/pages/Brief.tsx`, `web/src/pages/Brief.test.tsx`, `web/src/pages/submission/drafts.tsx`, `web/src/pages/submission/drafts.test.tsx`, `web/src/pages/submission/index.tsx`, `web/src/pages/submission/index.test.tsx`, `docs/screens.md` (the follow-up in the new part, and the line "On a file" of the brief), `docs/manual/underwriter/slides/drafts.html`, `docs/manual/underwriting_assistant/slides/drafts.html`, their pictures `docs/manual/underwriter/screens/drafts.png` and `docs/manual/underwriting_assistant/screens/drafts.png`, and the two pages built from them, `docs/manual/underwriter.html` and `docs/manual/underwriting_assistant.html`.
- **Approach:** KTD6, KTD11, KTD12.
- **Watch for:** a mark on the page has to ask for the follow-up again as well as for the file, or the entry stays until the page is opened anew. So does copying a follow-up of one's own, which holds back the prepared one. The picture on both manual slides shows the old link and entry, so it is taken again. `scripts/manual/build-pages.py --check` tells whether the pages follow their slides.

### U4. What counts as work in the list

- **Goal:** R15, R16; AC11a, AC11b, AC13d.
- **Files:** `api/app/events.py`, `api/app/tick/standing.py` (`last_movements`), `api/app/queue/needs_you.py`, `api/tests/test_requests_that_end.py`, `api/tests/test_needs_you.py`, `web/src/lib/api/submission.ts`, `web/src/pages/NeedsYou.tsx`, `web/src/pages/NeedsYou.test.tsx`, `docs/screens.md` (the table of the folded groups), `docs/contracts/depth.md` (F5).
- **Approach:** KTD13.
- **Watch for:** the sample book comes to triage on the day of the run, while the list's tests stand on a day of the book. A test of work done "after" has to take its day from `stage_entered_at`.

---

## Verification Contract

| When | Command or action | Passes when |
| --- | --- | --- |
| While building | `uv run pytest api/tests/test_requests_that_end.py api/tests/test_drafts.py api/tests/test_after_a_deletion.py api/tests/test_needs_you.py api/tests/test_followups.py api/tests/test_review_scores.py api/tests/test_module_boundaries.py`; `cd web && pnpm vitest run src/pages/submission src/pages/Brief.test.tsx src/pages/NeedsYou.test.tsx` | Before the change those fail that the table names, after it all pass |
| At the end of each unit | `uv run pytest api/tests/test_module_boundaries.py`, which needs no database | Passes: no two parts of the program depend on each other anew |
| Before the pull request | `make check`, and `uv run alembic check` in `api` | Passes, and there is no migration |
| Before the pull request | `make eval` before and after | The two reports are the same |
| Before the pull request | The whole set twice, as on a pull request: `uv run pytest -n 4 --dist loadfile`, and `SEND_AGAIN=1 uv run pytest -n 4 --dist loadfile --tb=no -rN --ignore=api/tests/test_web_contract.py` | The first passes. Neither says anything under "closer look". `old_places.txt` is not changed: on the draft no place was new and none was gone. In the second run tests that count calls may fail; only the closer look's part decides it |
| Before the pull request | The browser tests against the workspace's own stack | Passes |
| Before the pull request | The slips below, one at a time | Each is noticed by a test |
| Before the pull request | The pages of the ten pairs, by hand, in light and dark, at 1440 and 390. The pictures are taken as the list says | Each page shows the words of the table |

### Slips to try

Each was tried on the draft and noticed by the test of the requirement it breaks.

- In `notes.py`: the note stays when every line has come; a dropped line is still waited for; a marked note still counts; a loss run after the mark does not count; the paper the mark was about counts again; any closed request is taken for a mark; the added words are missing.
- In `ask.py`: the next draft asks for what was marked; the request names every line; "Ask again" counts from today.
- Elsewhere in the API: a paper that changes no value is not noticed; a follow-up is shown or copied with what has come; the text sent by the page is stored; the hold is not said, or says a fixed number; the entry stays with nothing due; a thumbs up is work; being scored, given to somebody, taken away or brought to triage is work; a note, or a confirmed value, is not; the menu asks only whether a text is written; the menu says it to everybody; the row in the list shows a note that does not count; anything can be asked for again; a single value does not say where it is entered.
- On the page: the file is not asked again after a mark; a mark by hand has a tick, or stands last; "Ask again" sends the mark once more; one file is "covered" too; the menu says "ready" although nothing is due; the entry stays after a mark; the mark stays after copying; the prepared follow-up stays after one's own was copied; the hold is not said, or "1 day are"; an open entry goes without a word; the brief keeps the old text with nothing left; the new text is not fetched after a refusal; a file is called new by its stage; a yellow bar stands on Drafts.

### What only a person can judge

- Is a list with a dozen outlined buttons too heavy? A file with everything missing has one for each request.
- Is it clear, after "Mark as received", that the file still lacks the paper and that the choice is between leaving it and "Ask again"?
- Does the sentence about the held follow-up answer the question somebody has at that moment, or does it sound as if they may not write to the broker at all? They may: a follow-up of one's own is never refused.
- Does the mark in the menu lead somebody new from "Follow-up ready to copy" in the list to the text itself?

### How to undo it

Revert the pull request. Nothing is stored in a new form. Requests that ended stay ended; those a person marked stand again under "Not yet requested", and the notes about loss runs without lines come back where the paper is still there. Activity keeps "Asked for again: …".

---

## Definition of Done

- AC1 to AC15 hold, those with a letter included, and each new test that the table calls failing was seen to fail on the old code for the reason given.
- The app code has at most 560 added lines, there is no migration, and the accuracy report is unchanged.
- The contract, the wireframe and the two manual slides say what the workbench does, and the pictures on the slides are new.
- No trial code or temporary test is left in the change.
- The report names the address, what to click, screenshots, test results and what was not done.

---

## Questions for the owner

None.

---

## Sources

**The draft.** A patch with app, tests and documents, made on `824131e` and good for the base as it is, handed over beside this plan and not part of the repository. It is not meant to be merged unread: the coder goes through it unit by unit.

**What was run on the draft,** on one Mac with two test workers:

- All Python tests: pass. The closer look says nothing, in the ordinary run and with every request sent again. In that second run 17 tests outside this change fail, as they do because calls are counted or a job breaks on purpose.
- All 1,472 page tests under `src/pages` and `src/lib`, the type check of both parts, both linters, `alembic check`: pass.
- The accuracy report from recorded answers, before and after: the same.
- The tests that the table calls failing, on the unchanged base: each fails, 21 cases in Python and 11 on the page. Eight of the Python cases stop at the new field `fresh`, which the base does not have.
- 33 slips in the API and 18 on the page, one at a time: each is noticed. Three were not at first. Two led to a missing assertion and a missing case. The third showed a condition that did nothing, and it was removed. The missing case also found a fault in the draft: a file taken away and given back read "To work". It is repaired.
- By hand in a browser at 1440 and 390, light and dark: marking, asking again, the menu, the entry, the text of now, copying, the held follow-up, the work queue.

**What was not run.** The browser tests of the repository, the new pictures for the two manual slides, and the ten pairs on the owner's own stack. The skill's document review was left out on request.

**Read for this plan.** `AGENTS.md`; `docs/contracts/depth.md` (F1 to F9, `ask_item`); `docs/screens.md`; `docs/plans/2026-12-30-1620-fix-headings-conflicts-and-requests-plan.md`; `docs/plans/2026-12-30-1730-feat-needs-you-in-the-queue-plan.md`; the code named in the units.
