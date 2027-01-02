---
title: Papers that disagree with the file, one line each - Plan
type: fix
date: 2027-01-01
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Papers that disagree with the file, one line each - Plan

## Goal Capsule

- **Objective:** When a broker sends a paper that says something else than the file holds, the underwriter sees it on the file's first page and in "Needs you", with the name of the paper and what it is about. It goes away when they have looked at each value or hand the file off, and not before.
- **Means:** The reader already finds each value a paper gives otherwise. It now keeps them in one note for each paper (KTD1). Whether a value in it is settled is worked out by one rule when the note is read, for the file, the list, the brief, the manager's column, the hand-off and "Next" (KTD2, KTD3, KTD12, KTD13). The sentences of the check across papers follow the same rule (KTD5).
- **Authority:** `AGENTS.md`, then this plan. It stands on four plans that are merged: "Requests to the broker that end" (`docs/plans/2026-12-31-0430-fix-requests-that-end-plan.md`), which made `api/app/intake/notes.py`; "Files that come back" (`docs/plans/2026-12-31-1030-feat-files-that-come-back-plan.md`); "What a hand-off settles" (`docs/plans/2026-12-31-1100-fix-what-a-hand-off-settles-plan.md`); and "Clearance before the hand-off" (`docs/plans/2027-01-01-0230-fix-clearance-before-hand-off-plan.md`). The base of the build is `main` at `690c3f535f712b186d65d185c76a3d7c40fc59e3`.
- **Stop conditions:** Stop and report when a migration or a change to what a model is asked seems necessary, when the accuracy report changes, when an existing expectation outside the table "Existing tests that change" has to change, or when the app code passes 450 added lines.
- **Execution profile:** One pull request by one coding session, with one review, from `main` at `690c3f535f712b186d65d185c76a3d7c40fc59e3`.

---

## Product Contract

### Summary

A revised application that gives another effective date and another tax ID has one line: "revised_application.xlsx differs from the file in 2 values: effective date and federal tax ID". The line stands on the card "Conflicts", under Files and on the values page, and counts as one thing to check in "Needs you", the manager's column and the brief. A value leaves it when a person confirms or corrects it after the paper came. The last one takes the line. A value somebody had confirmed before comes back under "Needs attention", with [Confirm] beside [Correct], and "Next" leads to it once if a decision read it. A hand-off settles the lines that stand, as it settles every warning. The sentences that stay for good today end by the same rule.

In this plan "paper" is any document of a file. On the screen the word is always "document".

### Problem Frame

Each point was seen on made-up files that took the same way as real ones.

- **The card says that all is well.** A revised application differs from the file in nine values, among them the effective date, a limit and the tax ID. The card says "No conflicting values found.", or is not there. In "Needs you" the file stands as "Email arrived" until the underwriter opens it, and then it is gone. A revised list of 40 buildings with 45 other values: the same. Only the values page marks each value.
- **The worst case.** An underwriter confirms the tax ID. Then an application comes with another one. The card, the counts and "Needs attention" say nothing, and confirming the value again is refused with "This value is already confirmed".
- **A sentence that nobody can end.** For the insured's name, the effective date, the carrier and the address of a premises there is a sentence, "Across documents: The named insured differs: …". It stays after the person has confirmed the value. "location 3 is on statement_of_values.xlsx but not on application.pdf" stands on no value at all, so there is nothing to click.
- **Two papers called application.pdf.** Nothing tells them apart, neither in the remark at the value nor in the list of files.
- **"Next" passes it by.** On a file in review "Next" leads to each value nobody has confirmed, then to the hand-off. A confirmed tax ID that a later application gives otherwise is not among them.

**How often.** A revised application is ordinary, and it usually differs in several values. The sample book has no two papers that disagree, so this shows only on files that somebody makes.

### Key Decisions

- **One line for each paper** (the owner, 30 December 2026). One for each value was rejected: a revised list of buildings could give forty lines and push everything else down. Showing only the values that decide something was rejected: it would hide the rest. Governs R1, R2.
- **The file keeps its value until a person decides.** A newer paper is not better by being newer. Taking it over in silence was rejected. Governs R12.
- **Only a person's word, given after the paper came, settles a value.** A later paper that agrees with the file does not: two against one is no decision. Governs R3, R4.
- **Nothing stands twice.** Where a paper's line names a value, the older sentence about the same value is left out. Governs R7.
- **A value confirmed before is a question again, and "Confirm" answers it.** Making the person type the same value again under "Correct" was rejected. Governs R9.
- **A hand-off settles a paper's line by time.** What came before the click is settled with it, what comes after it is open. A line that outlives the hand-off and calls again was rejected: the person read it above the button. Governs R14 to R17.
- **"Next" leads only to what decided something.** A contradicted value is a step only when a standing decision read it, and only once. Leading through every value was rejected: a list of buildings can have 45. Governs R18, R19.

### Requirements

**A line for each paper**

- R1. Each paper that gives a value otherwise than the file holds has one line on the card "Conflicts", under Files and on the values page. It counts as one in "Files: N things to check", "Needs you", the manager's column and the brief, however many values it names.
- R2. The line says how many values differ and names the first three kinds: first effective date, lines, limits, the insured's name, federal tax ID, sales and payroll in this order, then the kind with the most values. A kind with several values has their number in brackets. The rest is counted.
- R3. A value leaves the line when a person confirms or corrects it after the paper came; when its record, or the premises of its building, is removed; or when the file now holds what the paper says. The last value takes the line with it. A restored record brings its values back. Where two files share one insured, a word given in one settles nothing in the other.
- R4. A later paper that repeats what the file holds settles nothing. Reading an email or a paper again does not bring a settled value back.
- R5. Another spelling, and another way to write the same date or amount, are no difference: "1.25M" is $1,250,000. A rounded amount is one: $1,300,000 is not $1,250,000. The reader's own comparison decides.
- R6. When a paper is deleted, its line goes. A value the deleted paper had given is taken from the oldest other paper that gives it, and each line is worked out against that.

**The sentences there are today**

- R7. The sentences about the insured's name, the effective date, the carrier and an address end by the same rule. They stand only where no paper's line names the same value. The words "Across documents:" go, because the heading above says so.
- R8. The sentence about a premises that only the list of values has says what ends it, and stands on that value. The button that confirms all verified values leaves this value out.

**A value somebody had settled**

- R9. When a later paper says something else, the value counts under "Needs attention" again, with "Check" and with [Confirm] beside [Correct]. A corrected value stays a corrected one when it is confirmed. A value that nobody contradicts cannot be confirmed twice, as today.
- R10. At a value, lines of business are written by their names.

**Two papers with one name**

- R11. When two papers of a file have the same name, each says when it was received: in the line, in the list under Files and in the tabs of the values page. When the day is the same, with the time.

**The hand-off**

- R14. The click settles each line that stands. Before it, the line is above the button in its own words. After it, the line stays to read on Files, on the values page and on the card, with "settled by the hand-off on …", and its values ask no more: no "Check", nothing in "Needs attention", nothing in "Needs you".
- R15. The log and "Settled with it" say what differed and in which values, never a value or the name of a paper. An entry of the log cannot lose a name when somebody deletes the email later.
- R16. A paper that comes after the hand-off has an open line of its own, and its values can be confirmed again. The file comes up as it does for every email. Once the underwriter has seen it, the file rests and the line stays. Reading an old paper or email again, or deleting another one, opens nothing and writes no value into the log.
- R17. A file taken back to work has its lines open again. An outcome recorded after the hand-off leaves them settled.

**"Next", and the number of open items**

- R18. On a file with an open review "Next" leads to each contradicted value of the file itself or its insured that a person had settled and a standing decision read (clearance, triage, the endorsements), in the order of the line and before the values nobody has confirmed. A value no decision read, and every value of a list such as the buildings, is never a step.
- R19. "Next" leads to each such value once. From the values page it leads back to the file after [Confirm] or [Correct], and on to the following one. Who leaves without a word is led on as well, and the value stays under "Still open". After a decision on another value "Next" leads once more to what was left. Then it goes on to the unconfirmed values and the hand-off.
- R20. Above the button the sentence about the open items says how many of them are in the warnings above it. After the click the number of open items leaves them out, because the hand-off settled them.

**Kept as it is**

- R12. The file keeps the value it held. The stage, the tier, the score and the rules read none of this. What a model is asked does not change.
- R13. Nothing stored is rewritten. No migration.

### Words on the screen

All names are made up. A link is **bold**, a button is [in brackets].

| # | Where, and when it shows | Before | After |
| --- | --- | --- | --- |
| W1 | Conflicts, Files and the values page: a paper gives one value otherwise | "No conflicting values found.", or no card | "application.pdf differs from the file in 1 value: federal tax ID" |
| W2 | The same, several values of one kind | the same | "statement_of_values-3.xlsx differs from the file in 45 values: building value (40) and year built (5)" |
| W3 | The same, more than three kinds | the same | "revised_application.xlsx differs from the file in 52 values: effective date, building value (40), year built (5) and 6 more". 6 counts values, so the numbers add up |
| W4 | The same, two papers have one name | the same | "application.pdf (received Dec 30, 2026) differs from the file in 1 value: federal tax ID". Both on one day: "(received Dec 30, 2026, 2:05 PM)" |
| W5 | Files, the list; the values page, the tabs | "application.pdf" twice | the same name with "(received Dec 30, 2026)" behind it, in the tab below it. Only for papers that share a name |
| W6 | A premises only one paper lists | "Across documents: location 3 is on statement_of_values.xlsx but not on application.pdf" | "Premises 3 is on statement_of_values.xlsx but not on application.pdf. Confirm or correct its street, or remove it under Property exposures." Without a street in the paper: "… its address, …" |
| W7 | The other sentences | "Across documents: The current carrier differs: …" | "The current carrier differs: …" |
| W8 | The values page, a confirmed or corrected value a later paper contradicts | a small tick, and only [Correct] | "Check" with the triangle, in "Needs attention", [Confirm] and [Correct] |
| W9 | There, after [Confirm] | an error, "This value is already confirmed" | "What changed: ~~Needs attention~~ **Confirmed by you**. Federal tax ID is still 00-7310031. …" |
| W10 | The remark at the value "Lines requested" | "The application (…) says ['general_liability', 'property']" | "The application (…) says General liability, Property" |
| W11 | "Needs you" and the brief, when the paper is all there is to check | "Email arrived" until the file is opened, then the file is not there | "Email arrived" until the file is opened, with "1 item needs attention" behind it. Then "1 item needs attention" with the line of W1 under it. With more to check, their number and the words of the first, as today |
| N1 (new) | "Start here" with "Next", "Still open" and Findings: a value a person had settled, a later paper gives otherwise and a decision read | nothing; "Next" passes it by | "Effective date differs in a later document", with the link **Check the value and its source** as at every other value |
| N2 (new) | Activity, and "Settled with it" beside the hand-off | the sentence of the check, for the few values that have one: "Address differs" | "A document differs from the file in 2 values: effective date and federal tax ID", "… in 1 value: …" for one |
| N3 (new) | Above the hand-off button, when a warning there names some of the open items | "3 items are still open and the score of 35 is preliminary. You can hand off anyway." | "3 items are still open, 2 of them in the warning above, and the score of 35 is preliminary. You can hand off anyway." |

W1 to W11 are the words agreed on 31 December 2026, unchanged. For W11 only the moment is new: since "Files that come back" a file with a new email comes up by itself, and W11 follows once it has been opened. N1 to N3 came with the hand-off and "Next", and the designer has agreed to them.

**The forms of N3.** All of two: "2 items are still open, both in the warning above, and the score …". All of three or more: "… all in the warning above …". The only one: "1 item is still open, the one in the warning above, and the score …". With more than one warning on the page: "in the warnings above". Without a preliminary score the sentence ends after "above": "3 items are still open, 2 of them in the warning above. You can hand off anyway." When no open item is in a warning, the sentence is today's. The number counts open items, not the values in the warning: a list of buildings can have 45 there and none among the open items.

On Files and the values page a settled line ends with the words every settled warning has there: "revised_application.xlsx differs from the file in 2 values: effective date and federal tax ID · settled by the hand-off on Jan 1, 2027".

"N conflicts to check across the documents", **Review conflicts** and "2 more are on the review page." stay as they are. So does the remark at each value, "The application (revised_application.xlsx) says 00-7310032": it tells what the other paper says, also after the value is confirmed.

**Pairs to look at before and after,** as an underwriter, light theme, the same clicks on both. The made-up file asks for property. It has an application with a mailing address (without one "Not a qualifying submission" would be the first thing to check) and a list of 12 buildings, and its tax ID is confirmed. Then a revised application (other tax ID, other effective date) and a revised list (12 other values, 5 other years) come.

1. The file as it opens from the list, 1440 wide: the card "Conflicts".
2. The same at 390.
3. Work queue, "Needs you", 1440, after the file was opened once: before the file is not there, after its row says "2 items need attention" with the line of the revised application under it.
4. There **Review conflicts**, then "Federal tax ID", 1440: before only [Correct], after [Confirm] and [Correct].
5. [Confirm] at that value, 1440: before not possible, after "What changed" and the line with one value less.
6. [Confirm] at "Effective date", then back to the file, 1440: the line of the revised application is gone, the other one stays.
7. A file with two papers called application.xlsx, "Files", 1440 and 390: when each was received.
8. The same file, **Review values against their source**, 390: the tabs.
9. A file whose list of values has a premises the application lacks, "Files", 1440: the sentence with what ends it. Then that street is confirmed: the sentence is gone.

Three more on a file in review whose effective date and tax ID the underwriter had confirmed, before a revised application gave both otherwise. "SIC code" is unconfirmed, and no AI check has run.

10. The file, 1440 and 390: "Start here" with "Next" at the effective date, and the other two under "Still open". Then the whole way: look at the date and go back, confirm the tax ID, go back, look at the date once more, and on to the SIC code.
11. Endorsements and hand-off, 1440: the line above the button and N3 under it.
12. After [Hand off ready for rating], 1440: the overview ("The open item stays listed in Findings."), "Settled with it" and Activity with N2, and Files with the settled line.

### Files that exist already

| What | On an existing file |
| --- | --- |
| A paper that was read before this change and disagrees | has no line. The reader did not keep which values it was about. The remarks at the values stay, and each unconfirmed one stays in "Needs attention", as today |
| A sentence "Across documents: …" written before | stays word for word, still counts, and cannot be ended by a click, as today. When the next paper comes or one is deleted, the check runs again: then the sentence gets the new words, and it goes at once if a person has confirmed the value since |
| A value confirmed before this change and contradicted by a paper that came before it | stays confirmed. It comes back when another paper contradicts it |
| A note about a loss run, about a missing value, or of an outside delivery | unchanged |
| A file that was handed off before this change | rests, as today. Its old sentences stay settled. A paper that comes now has an open line |

So nobody loses a note that still holds. The next paper that comes to an old file gets its line at once. The older papers of that file get none, because they are not compared again. Comparing them all in one run was rejected: it would write into files nobody has touched, and it is not needed for the papers that come from now on.

### Acceptance criteria

New Python tests are in `api/tests/test_papers_that_disagree.py` and `api/tests/test_papers_and_the_hand_off.py` and go through the app's own routes. The page's tests are in `Review.test.tsx`, `next-step.test.ts`, and under `web/src/pages/submission/` in `first-card.test.tsx`, `handoff.test.tsx`, `decide.test.tsx` and the new `intake.test.tsx`.

**No new browser test.** Every rule is held by a test of the API or of a page, also the way of "Next" from the file to the value and back. What only a browser shows is how the pages look and that the steps follow each other on a running stack; the coder walks pairs 10 to 12 by hand.

| | Check | Held by | Today |
|---|---|---|---|
| AC1 | R1, R2, R10, W1, W3, W10: the order, the third kind and the rest; a paper that disagrees with nothing has no line | `test_a_paper_has_one_line_with_the_values_that_decide_something_first` | fails |
| AC2 | R2, W2, W3: 12 buildings, the kinds with their numbers, the rest counted in values | `test_a_revised_list_of_buildings_counts_a_name_once` | fails |
| AC3 | R1, R3, R4: values settled one by one, one confirmed and one corrected. After each step the file, the list, the brief and the manager's column say the same; a paper that agrees changes nothing | `test_each_value_leaves_the_line_and_the_last_takes_it` | fails |
| AC4 | R9: a confirmed and a corrected value; no second confirmation before the paper came, one after it; the corrected one keeps its reason and its first value | `test_a_later_paper_brings_a_value_back_that_a_person_had_settled` (2 cases) | fails |
| AC5 | R3: confirmed while the paper is being read, the value is still open | `test_a_value_confirmed_while_the_paper_is_read_is_not_settled` | fails |
| AC6 | R5: a name in capitals with blanks, "February 1, 2027", "1.25M" against $1,250,000; then a rounded $1,300,000, which differs | `test_another_spelling_or_form_of_a_number_is_the_same_value` | fails |
| AC7 | R6: the paper a value came from is deleted; then the last one is | `test_when_the_paper_a_value_came_from_goes_the_line_says_what_is_left` | fails |
| AC7a | R6: a paper that also disagrees about another premises keeps that value after the deletion | `test_a_deletion_leaves_what_a_paper_says_of_another_premises` | fails |
| AC7b | R3: a value whose row is gone is open, not settled. No way through the app leads there, so the test deletes the row itself | `test_a_value_that_is_gone_is_not_settled` | fails |
| AC7c | R3: two files of one insured with the same paper; confirmed in one, the other still asks | `test_two_files_of_one_insured_are_settled_apart` | fails |
| AC8 | R3, R6: a correction outlives the paper of its value and stays settled | `test_a_correction_that_outlives_its_paper_stays_settled` | fails |
| AC9 | R3: a building and a premises, removed and restored | `test_a_removed_record_leaves_the_line_and_comes_back_with_it` (2 cases) | fails |
| AC10 | R4: the paper and the email read again | `test_reading_an_email_again_does_not_bring_a_settled_value_back` | fails |
| AC11 | R7: name, date and carrier; one word ends it, an agreeing paper does not bring it back, a disagreeing one does | `test_a_sentence_ends_with_a_word_on_its_value` (3 cases) | fails |
| AC12 | R7, R6: a name both a line and a sentence would name; after the deletion neither is left, nor a remark at the value | `test_no_sentence_says_what_a_line_says` | fails |
| AC13 | R8, W6: the sentence stands on the street, the button for all leaves it out, one click on the street ends it in every count | `test_a_premises_only_one_paper_lists_waits_for_its_street` | fails |
| AC14 | R8: removed and restored; a paper without a street | `test_a_premises_only_one_paper_lists_ends_when_it_is_removed`, `test_a_premises_without_a_street_waits_for_its_address` | fail |
| AC15 | R11, W4, W5: on one day and on two, in the line and in the list; other papers say nothing | `test_two_papers_with_one_name_say_when_they_were_received` (2 cases) | fails |
| AC16 | R13: a sentence of the old form stays and counts; the next paper writes it anew | `test_a_note_written_before_papers_were_compared_stays_as_it_was` | fails, at its last step |
| AC17 | One, five and twenty files with two such lines ask the database equally often, in review and handed off, in both kinds of office (all files for everybody, or each person their own) | `test_twenty_files_with_a_line_ask_the_database_as_often_as_one` (4 cases) | fails: there is no line to count |
| AC17a | R1 beside an open clearance flag: the row says the line once. Where the flag is somebody else's to decide, the row names what this underwriter can do | `test_beside_an_open_flag_the_line_is_said_once_and_is_what_they_can_do` (2 cases) | fails |
| AC18 | R9, W8, W9: a confirmed and a corrected value; "Check", both buttons, what changed, the number under "Needs attention", the word afterwards | `Review.test.tsx` "asks for a … value again when a later paper gives another one" (2 cases) | fails |
| AC19 | R11, W5: the tabs | `Review.test.tsx` "tells two papers with one name apart by when they came" | fails |
| AC20 | R11, W5: the list under Files, only at a shared name | `intake.test.tsx` "says when a paper came only beside a name that two papers share" | fails |
| AC21 | R12 gets no new test. The tests of the stage, the tier, the score and the rules pass unchanged, `alembic check` finds nothing, and the accuracy report is the same | the existing ones | pass |
| AC22 | R14, R15, N2: above the button, the click, "Settled with it", the log without a value or a name, and nothing asks any more | `test_the_click_settles_a_papers_line_and_logs_it_without_a_value` | fails |
| AC23 | R16: the same paper and the same email read again after the hand-off | `test_reading_again_after_the_hand_off_opens_nothing` | fails |
| AC24 | R16: a paper after the hand-off; the row says "Email arrived"; once seen, the file rests and the line stays | `test_a_paper_after_the_hand_off_is_open_and_comes_as_news` | fails |
| AC25 | R17: an outcome, and the way back to work | `test_taken_back_the_line_is_open_again_and_an_outcome_leaves_it_settled` | fails |
| AC26 | R16: after the hand-off the paper itself is deleted, and another one | `test_a_deletion_after_the_hand_off_logs_no_value_and_opens_nothing` (2 cases) | fails |
| AC27 | R18, N1: what "Next" is given, after each word of the person; the request to the broker and the sources of the summary hold none of it | `test_next_is_given_each_settled_value_the_decisions_read_until_it_is_looked_at` | fails |
| AC28 | R18: 47 confirmed values that no decision read, 46 of them of 23 buildings, are all contradicted, and none becomes a step; nor does a building's value that triage did read | `test_next_is_never_given_a_value_of_a_list_nor_one_that_no_decision_read` | fails |
| AC29 | R19: the way from the file to each value once, on to the unconfirmed one and to the hand-off, and once more after a decision | `first-card.test.tsx` "for values that a later paper gives otherwise" (2 tests), `next-step.test.ts` "finds the value to check only for who may check it" | fails |
| AC30 | R19: the link opens the value of the record it names; after [Confirm] "Next" stands at **Back to the review** | `Review.test.tsx` "opens the value of the record it names, and once that is decided the file leads to those left as they were" | fails |
| AC31 | R20, N3: each form of the sentence | `handoff.test.tsx` "says which of the open items the warnings above name" (8 cases) | 6 fail; the 2 without such an item pass, and have to stay so |
| AC32 | R20: the number after the click | `decide.test.tsx` "a hand-off leaves out the values of a later paper, which it settles" (2 cases) | fails |
| AC33 | R11: the day a paper came is the same for everybody who has the file | `test_the_day_a_paper_came_is_the_same_where_its_email_is_hidden` | fails |

### Existing tests that change

| Test | It proved | It proves now |
|---|---|---|
| `test_checks.py` `test_the_current_carrier_is_in_doubt_when_no_current_loss_run_is_that_carriers` (the cases with a doubt) | The note about the carrier names each current carrier | The same, without "Across documents: " in front, on the file (W7) |
| `test_review_headings.py` `test_only_conflicts_are_listed_as_conflicts` | Of all notes of a file only a conflict is on the card, there the sentence about the insured's name | The same. The second application's line names the name, so the line stands there and the sentence does not (R7) |
| `test_settled_by_a_hand_off.py` `test_papers_that_disagree_are_still_named_on_the_overview` | A sentence about an address stands above the button and on the overview, is settled by the click, and the log says "Address differs" | The same for the paper's line, which takes the sentence's place (R7). The log says "A document differs from the file in 1 value: street" (N2) |

No other expectation changes. In `Review.test.tsx` the answers the page gets for its list count a contradicted value under "Needs attention", and "finds the value to check only for who may check it" in `next-step.test.ts` has three more lines.

### Scope Boundaries

- **Items of their own:** entering a missing value on a building or a premises that is already there. The remark at a value, "The application (…) says …", stays amber with the triangle after [Confirm]. Another word on that button where a document says something else, for example "Keep 00-7310031".
- **Not built:** taking a paper's value over with one click. [Correct] does it, with a reason, as today.

**What stays, and why.** An outside delivery and its notes are left alone. A delivery always opens a file of its own, so it can never contradict a value a file held before. What its own papers say against each other is found when it lands and stands in a note of its own kind, `delivery_conflict`. That note counts as today and is not on the card. No line for a paper would say more.

### Known limits

- The values page heads a premises "Location 3", as today, and the sentence calls it "Premises 3", as the other pages do.
- The line names kinds of values, not which building. The values page marks each value.
- Papers read before this change get no line (see "Files that exist already").
- A paper that gives a value the file lacks does not disagree: the file takes the value, as today.
- A value of a line that was dropped still counts until somebody confirms it, as it does under "Needs attention" today.
- A loss run's own insured name and carrier are on no value of the file. They stay sentences.
- Two papers with one name that came in the same minute have the same words. Built for nobody.
- The premises are compared with the first application of the file only, as today. A premises that only a revised application lists gets no sentence.
- The brief keeps the picture of the morning. The file and "Needs you" say what is so now.
- The card shows three lines and counts the rest, as today.
- What "Next" has led to is remembered in the window. In a new window it leads to each such value once more.
- A file goes back to work from the hand-off only inside the program; no button does it. R17 holds it all the same.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **One note for each paper, written when it is read.** The reader compares each value of a paper with the file already, in `apply.py`. It now collects those that differ, and `notes.add_paper` keeps them in `Submission.attention`: the paper, when its reading finished, and each value with what the paper says. Working it out from the stored readings each time was rejected after measuring: looking through the values of 700 files takes 13 ms, on a list that every open page asks for every ten seconds and that answers in 14 ms on the sample book. Asking only for the values the notes name takes 2 to 3 ms for 420 values in 70 files.
- KTD2. **A value is named by its record and its field, never by the row that holds it.** So a value whose row is written anew is found again. This is every way in which a value goes or gets a new row:

  | What happens | What becomes of the row | What the line says |
  |---|---|---|
  | A person confirms or corrects the value | the same row, a later time | the value is settled |
  | The email with the paper that disagrees is deleted | the values' rows stay | the line goes with the paper |
  | The email with the paper that gave the value is deleted | a new row, from the oldest other paper that gives it | compared with the new value. A paper that says the same is settled, the others stay open |
  | The same, after a person corrected the value | a new row with the correction and the time of the correction | settled, as before |
  | A single document | cannot be deleted by itself; it goes with its email | as above |
  | A paper or an email is read again | refused once a paper gave values; a retry does only what is missing | as before, settled values stay settled |
  | A premises, a building, an exposure, a vehicle, a named insured or an underlying policy is removed | the rows stay, the record is marked | its values leave the line. A premises takes its buildings with it. Restoring brings them back |
  | A line of business is dropped, or the lines are corrected | the rows stay | the value "lines requested" is settled by the correction, the others stay open |
  | The row is gone for a reason nobody thought of | none | the value counts as open, never as settled |

- KTD3. **"After the paper came" compares the end of its reading with the time of the person's word.** The end and not the beginning, because a person who confirms while the model reads has not seen what it will say. While a paper is read into a file, the reader holds that file. Tried with two connections, a confirmation sent while the model reads, or between the end of the reading and the writing of the file, waits, is refused with "This file has changed since you opened it", and the value stays open. The comparison of the times is for a word that comes before the reader holds the file. The time in the email's head was rejected: a paper from last week can come today.
- KTD4. **`fields.same` decides whether two values differ,** the comparison the reader has used so far. For the sentences it is `name_key`, as in the check that writes them.
- KTD5. **A sentence names the value it is about and the last paper that says something else than the file.** The check knows both, so it hands them on (`Finding.about`, `Finding.said`), and they are left out of what a reading stores. Taking the newest paper instead was rejected: a loss run that agrees would bring a settled sentence back.
- KTD6. **Whether a line or a sentence names the value is decided when the note is read,** after the settled values are taken out. The remark at the value follows the same order when the paper is read.
- KTD7. **`FactOut.contradicted` comes from the same function,** `notes.contradicted`, and so does the answer to [Confirm]. The page draws what the API says and compares nothing. The button for all takes only unconfirmed values without a remark, as today, so it can never answer the question by accident.
- KTD8. **The note is a whole sentence without this code,** "revised_application.xlsx differs from the file". If the change is taken back, the card stays readable.
- KTD9. **"Received" is the time the email came,** and for a paper without an email the time it was stored, in the organisation's time zone. The API words it once, for the line, the list and the tabs.
- KTD10. **An underwriter agent reads the notes the page shows.** Its tool `get_conflicts` gets the lines from the same place. Its instructions and the list of its tools stay as they are.
- KTD11. **The question for the values asks for four lists side by side: file, kind, record, field.** The database's `unnest` joins them, so it gives back one row for each value and uses the index on the subject. The file is one of the four because two files can share one insured: a broker of record letter opens a second file for the insured of the first. Without it a confirmation in one file settled the value in the other. Records that were removed are asked for by kind, only the kinds the notes name.
- KTD12. **The hand-off settles by the time in the note, with the code that is there.** `notes.of` already compares the times of a warning with the last hand-off that stands. A paper's line carries `came`, so it is compared too. Nothing is written at the click but the log's entry, whose words come from `logged` in the same place as the line's. The time an email or a paper is read again is no `came`: a paper that gave values is refused a second reading, and a comparison after a deletion uses the old one.
- KTD13. **The findings for the screen name the contradicted values that decided something.** `app/risk/findings.py` asks what the standing decisions read (`DecisionBasis.current`) and keeps those of `notes.contradicted`. Clearance and triage alone would leave out what the endorsements read, which goes into the hand-off too. Only values of the file and its insured are taken, because "Next" opens one value and a list has none of its own. The kind is `contradicted_value`, with the record it stands on. Requests to the broker and the summary ask for the findings without the screen's part and do not get it.
- KTD14. **"Once" is kept by the window.** `["looked", file, "values"]` holds the fields "Next" has led to; a decision on the values page empties it. Keeping it on the server was rejected: it would be a record of who looked at what, for a label.
- KTD15. **One count for the sentence before the click and the one after it.** `inWarnings` in `next-step.ts` counts the open items of the new kind. Before the click N3 says where they are; after it the number leaves them out.

### Cost

Measured on the first draft, before the base of this plan, and not repeated since; the number of questions was checked again on this one (AC17). With 700 files of one reader on 110,000 values, on one Mac, the versions in turn. For the last column 70 of the files got a paper that disagrees in six values. The fastest run of seven rounds, and the questions put to the database:

| | Before | After, no paper disagrees | After, 70 files with one |
|---|---|---|---|
| Work queue, "Needs you", and the number in the menu | 88 ms, 77 | 92 ms, 77 | 95 ms, 79 |
| The night's picture of the whole team, for the brief | 56 ms, 64 | 58 ms, 64 | 63 ms, 66 |
| One file | 24 ms, 30 | 25 ms, 30 | 26 ms, 32 |
| Its values page | 23 ms, 16 | 24 ms, 16 | 24 ms, 18 |

On a book of the sample's size, six files of it with such a paper, the list goes from 12 to 14 ms and the picture from 7 to 8 ms. The number in the menu is counted from the same answer as the list, so it has no cost of its own. (These numbers cannot be compared with those of the plan before: there the copied files shared their records.)

There are at most two questions more, however many files have a line (AC17): one for the values the notes name, one for records that were removed. The findings of one file ask one question more, for what the standing decisions read, and those of the notes only where the file has any.

**The first draft took 40 ms more, not 7.** It asked for the values by three conditions, "one of these files, one of these records, one of these fields", and got every such field of every such record: 2,278 rows for 420 values. And it looked through ten tables for removed records, each time for all of them. Now it asks for exactly the values (KTD11). A coder who rewrites this question measures it again.

### Size

Counted from the draft with `git diff --numstat`, without tests and documents: 373 lines in the API and 61 on the page, 434 added in all, and 91 removed. The limit is 450, which leaves sixteen lines for what the review finds.

The first draft had 367, for a limit of 385. The hand-off and "Next" took about 50, the sentence above the button 15. The rule itself is in `notes.py`, 233 of the lines, because the file, the list, the brief, the manager's column, the hand-off and "Next" have to read one rule. 83 of the added lines are a comment, a description or blank.

### Other work on the same files

- The four plans named under Authority last touched `notes.py`, `settled.py`, `next-step.ts`, `first-card.tsx`, `docs/contracts/depth.md` and `docs/screens.md`.
- Two small repairs come before this one: clearance compares with the whole office after a person's answer, and the score counts the whole office. They touch none of the same lines; the draft is made on top of both.
- "Enter" for a missing value on a building follows. It will write a value with a person's word, which `notes.py` then counts like any other.

---

## Implementation Units

One commit for each unit, in this order. The draft holds all five as one patch.

### U1. A line for each paper

- **Goal:** R1 to R6, R10; AC1 to AC3, AC5 to AC10, AC17, AC17a.
- **Files:** `api/app/intake/notes.py` (`add_paper`, `papers`, `_differs`, `_unsettled`, `_disagreements`), `api/app/intake/apply.py`, `api/app/intake/extraction_runs.py` (`refresh_submission`), `api/tests/test_papers_that_disagree.py` (new), `docs/contracts/depth.md` (section 25, F3), `docs/plan.md` (section 14, point 87), `docs/screens.md` (the card, and "Papers that disagree with the file").
- **Approach:** KTD1 to KTD4, KTD8.
- **Watch for:** `apply_again` runs after a deletion and compares only where something went, so `add_paper` adds to the paper's note and does not replace it. Every question names the organisation, and the one for the buildings of a removed premises also asks that the building itself is not removed, or the closer look reports it. The number 87 is the next free one in the draft; take the next free one on the day of the build, and the same for section 25 of the contract.

### U2. The sentences end by the same rule

- **Goal:** R7, R8; AC11 to AC14, AC16.
- **Files:** `api/app/intake/checks.py` (`Finding`, `cross_document`), `api/app/intake/notes.py` (`across`), `api/app/intake/extraction_runs.py`, `api/tests/test_checks.py`, `api/tests/test_review_headings.py`.
- **Approach:** KTD5, KTD6.
- **Watch for:** `Finding.as_dict` is stored with each reading, so the two new fields stay out of it. The remark at the value keeps "Across documents: " in front, because that is how the next check finds and replaces its own remarks.

### U3. A settled value that a later paper contradicts

- **Goal:** R9; AC4, AC18.
- **Files:** `api/app/intake/review.py`, `api/app/routers/facts.py`, `api/app/schemas.py`, `web/src/lib/api/intake.ts`, `web/src/pages/Review.tsx`, `web/src/pages/Review.test.tsx`, `docs/screens.md` ("What a click changed").
- **Approach:** KTD7. The page keeps `useChange`; only the crossed-out word is another one.
- **Watch for:** `confirm` must not turn a corrected value into a confirmed one, or its reason and its first value are lost from the page.

### U4. Two papers with one name

- **Goal:** R11; AC15, AC19, AC20, AC33.
- **Files:** `api/app/intake/notes.py` (`received`), `api/app/intake/shapes.py`, `api/app/routers/documents.py`, `api/app/schemas.py`, `web/src/lib/api/intake.ts`, `web/src/pages/Review.tsx`, `web/src/pages/submission/intake.tsx`, `web/src/pages/submission/intake.test.tsx` (new).
- **Approach:** KTD9.
- **Watch for:** the day is the organisation's day. A paper received at 11 PM in New York is not of the next day. Ask the email's table for the time it came, not the email as the reader may open it: where each person has their own files, a colleague's upload would else show the day it was stored.

### U5. The hand-off and "Next"

- **Goal:** R14 to R20; AC22 to AC32.
- **Files:** `api/app/intake/notes.py` (`of`, `contradicted`, `order`), `api/app/handoff/settled.py` (`logged`), `api/app/risk/findings.py` (`_contradicted_read`), `api/app/schemas.py`, `api/app/activity.py` (the description of `record`), `web/src/lib/api/contract.ts`, `web/src/lib/next-step.ts`, `web/src/pages/Review.tsx`, and in `web/src/pages/submission/` `first-card.tsx`, `overview-attention.tsx`, `ai-check.tsx`, `handoff.tsx` and `decide.ts`; `api/tests/test_papers_and_the_hand_off.py` (new) and `api/tests/test_settled_by_a_hand_off.py`; `docs/contracts/depth.md` (PD9, PD10) and `docs/screens.md` (the review's table, "Hand off", the sentence above the button).
- **Approach:** KTD12 to KTD15.
- **Watch for:** the description of `activity.record` says what an entry never holds: a value, a warning's sentence, a paper's name. The link to a value names its record, because two records can have a field of one name. The list "looked at" is emptied only by a decision, never by opening the page, or "Next" goes in a circle.

---

## Verification Contract

| When | Command or action | Passes when |
| --- | --- | --- |
| While building | `uv run pytest api/tests/test_papers_that_disagree.py api/tests/test_papers_and_the_hand_off.py api/tests/test_settled_by_a_hand_off.py api/tests/test_after_a_hand_off.py api/tests/test_checks.py api/tests/test_review_headings.py api/tests/test_after_a_deletion.py api/tests/test_needs_you.py api/tests/test_requests_that_end.py api/tests/test_module_boundaries.py`; `cd web && pnpm vitest run src/pages src/lib` | Before the change those fail that the table names, after it all pass |
| At the end of each unit | `uv run pytest api/tests/test_module_boundaries.py`, which needs no database | Passes: no two parts of the program depend on each other anew |
| Before the pull request | `make check`, and `uv run alembic check` in `api` | Passes, and there is no migration |
| Before the pull request | `make eval` before and after | The two reports are the same |
| Before the pull request | The whole set twice, as on a pull request: `uv run pytest -n 4 --dist loadfile`, and `SEND_AGAIN=1 uv run pytest -n 4 --dist loadfile --tb=no -rN --ignore=api/tests/test_web_contract.py` | The first passes. Neither says anything under "closer look". `old_places.txt` is not changed. In the second run tests that count calls may fail; only the closer look's part decides it |
| Before the pull request | The Python tests on two other days: `bash scripts/ci/another-day.sh 2026-12-19T20:30` and `bash scripts/ci/another-day.sh 2026-12-31T20:30` | Both pass |
| Before the pull request | The browser tests against the workspace's own stack | Passes |
| Before the pull request | The slips below, one at a time | Each is noticed by a test |
| Before the pull request | The twelve pairs, by hand, light and dark, 1440 and 390. Press only after the page has settled (no `[data-settling]` left) | Each page shows the words of the table |

### Slips to try

Each was tried on the draft and noticed by the test of the requirement it breaks.

- In `notes.py`: a value is settled by a word given at any time, or by none; a removed record still waits, or the building of a removed premises does; a value that is gone counts as settled; a word in one file settles the value in another file of the same insured; another spelling, or a value the file has taken over, still differs; one paper's note replaces another's; comparing again forgets what the paper said about another premises; a deleted paper keeps its line; a sentence says what a line says; a sentence never ends, or comes back with a paper that agrees; it keeps "Across documents:"; the names stand in the order of the paper; the kind with the most values is not first; "(1)" is written; the rest counts names; the day stands at every paper; the time never does; the day is London's, that of the storing, or another one where the email is hidden; a hand-off does not settle a line, or settles that of a later paper too; a settled line still asks for its values; the log takes the paper's own line, or says only that papers differ.
- Elsewhere in the API: a paper came when its reading began; lines of business stand as a list; the sentence stands on no value; the value says it twice; the premises' sentence names the number, or asks for a street the paper does not give; a contradicted value does not count; a corrected value becomes a confirmed one; a contradicted value cannot be confirmed; any value can be confirmed again; the list of files does not say when; the values are asked for file by file; a value of a list becomes a step of "Next", or one no decision read; an unconfirmed value is said twice; the steps do not stand in the line's order; a step does not name its record; the sources of the summary hold the new kind.
- On the page: a contradicted value is not under "Needs attention"; it keeps its tick; only [Correct] is offered; [Confirm] stays at every value; "What changed" says "Unconfirmed"; the tab, or the list, does not say when; the list says it at every paper; "Next" leads to a looked-at value again, or passes an unconfirmed one once it was looked at; the link names no record, opens the value of another record or none that was settled; nothing is kept of what was looked at, or only the last; a decision does not bring back what was left; a value left as it was stands among the missing; the number after the click counts what it settled; N3 never says which, counts unconfirmed values too, says "all" of two or "both" of three or of one, has the wrong number of warnings, lacks the comma, or names a warning that is gone.

### What only a person can judge

- Is one line enough to know what to do, or does somebody new look for the values in the line itself? **Review conflicts** leads to the page where each one is marked.
- Does "Check" at a value that was confirmed yesterday say clearly enough that the question is new? The remark below it names the paper.
- Is "differs from the file" understood as "the file still has the old value"?
- Does "Next" at a value one has just looked at, after another was decided, feel like help or like nagging? It comes once.

### How to undo it

Revert the pull request. No stored value has changed. Notes already written stay as "revised_application.xlsx differs from the file" and count as one thing to check until the next paper comes to that file; then they are gone, because the earlier check rewrites its own notes. Values that were confirmed again keep the later time. An entry of a hand-off keeps its words.

---

## Definition of Done

- AC1 to AC33 hold, and each new test that the table calls failing was seen to fail on the code before for the reason given.
- The app code has at most 450 added lines, there is no migration, and the accuracy report is unchanged.
- The contract, the wireframe and the plan say what the workbench does.
- No trial code or temporary test is left in the change.
- The report names the address, what to click, screenshots, test results and what was not done.

---

## Questions for the owner

None.

---

## Sources

**The draft.** A patch with app, tests and documents, handed over beside this plan and not part of the repository. It applies to `main` at `690c3f535f712b186d65d185c76a3d7c40fc59e3`. It is not meant to be merged unread: the coder goes through it unit by unit.

**What was run on the draft,** on one Mac:

- All Python tests as of Saturday 19 December 2026 and as of Thursday 31 December 2026, both 20:30 in New York: pass (6,304 and 6,306; 2 expected failures on the Saturday).
- All Python tests in their ordinary week: pass. This run was made before the three changes of words the designer asked for (N1 to N3). The six test files those touch were run again afterwards and pass.
- All 2,287 page tests, the type check of both parts, both linters, `alembic check`: pass.
- The accuracy report from recorded answers, without and with the change: the same.
- The five Python test files around the change with every request sent again: pass, and the closer look says nothing. The whole set was not sent again on this draft.
- The new tests and the changed expectations on the code without the change: each fails, 49 cases in Python and 16 on the page. Two cases of AC31 pass there, as they have to.
- 47 slips in the API and 27 on the page, one at a time: each is noticed. Two were not at first: a value of a list that a decision did read became a step, and the sources of the summary held the new kind. The tests of AC27 and AC28 are stricter since.
- By hand in a browser at 1440, light: the way of "Next" from the file to each value and out to the hand-off, without a circle; the sentence above the button; the overview, "Settled with it", Activity and Files afterwards.
- On the first draft, before this base: two connections to the database, a person confirming the tax ID while the model reads the paper, and once more between the end of the reading and the writing of the file. Both times the click waited, was refused with "This file has changed since you opened it", and the value stayed open under the new line.

These runs were made before the change to the PDF reader (#212) came to `main`; on the base named here the draft was only checked to apply.

**What was not run.** The browser tests of the repository, the twelve pairs on the owner's own stack, pairs 10 to 12 at 390 and in the dark theme, and papers read by a real model: the made-up papers were read by the tests' stand-in. The skill's document review was left out on request.

**Read for this plan.** `AGENTS.md`; `docs/contracts/depth.md` (section 15, F2 to F4; the tools of the agents); `docs/screens.md`; the four plans this one stands on; the code named in the units.
