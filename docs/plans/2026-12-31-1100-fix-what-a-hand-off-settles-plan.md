---
title: What a hand-off settles, and where "Next" leads after it - Plan
type: fix
date: 2026-12-31
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# What a hand-off settles, and where "Next" leads after it - Plan

This is the second of two changes. It follows right after the first, "A file comes back when something happens, and rests once it is handed off" (`docs/plans/2026-12-31-1030-feat-files-that-come-back-plan.md`), which is on `main` since #206.

**Base:** `main` at `88b59210f735f1e26e5f9822dbd9d81bd3b3df07`, the merge of the first change. The plan and the draft were written and tried on `ed332beaaa0ed17f3b5af688867e22df9c5d09e0`, the last commit of its branch, with the same content. That commit moved the ending of AI checks left behind into a step of the tick of its own; this change does not touch that step.

## Goal Capsule

- **Objective:** Since the first change, a hand-off settles the warnings that stood before it. Now the page says so before the click, at the button, and the file's history says afterwards what was settled. When something new comes, "Next" leads to it once, on every file, and then on: to the file's own step, or after a hand-off to the next file. And a file that is handed off and needs somebody after all says what for.
- **Means:** The hand-off's entry in the activity log keeps the names of what was settled, beside the endorsements and the note it keeps already. The page reads the warnings the file has. What was looked at is kept in the row "What changed", in the browser's window. No new table, no migration.
- **Authority:** `AGENTS.md`, then this plan. The owner agreed on 31 December 2026 that a hand-off settles the warnings before it and that "Next" then points at what changed. The words are the designer's and are final, but for the four places under "Differs from the designer's words".
- **Draft:** The coordinator hands over a patch with code and tests, built and run on the base outside the checkout. The coder reads it against this plan; where they differ, the plan counts. The documents, the manual and its pictures are not in it.
- **Stop conditions:** Stop and report when a word on the screen would have to differ from this plan, when a migration, a new permission or a new library seems necessary, when a value or the name of a paper would have to stand in the hand-off's log entry, when an existing test other than those under "Existing tests" has to change, or when the build passes 500 added lines of app code, comments included. If it would, leave out R20 first, then R27 ("Next" then passes over a handed-off file with work on it, as in the first change), and say so. Repairs from the review may add up to 60 lines more, 560 in all; stop there again.
- **Execution profile:** One pull request, one commit per unit in the order below.

---

## Product Contract

### Problem Frame

- The click settles warnings the page does not show. After the SIC code was corrected a file had two warnings; the page of the hand-off shows one of them, at its top, far from the button. A warning about a paper is not on that page at all.
- After the click the same lines still stand there as if open, and Activity says nothing of them.
- A value that somebody changes after the hand-off brings the file back, but "Next" on it leads to the queue and not to the value.
- Papers that came in are named in the row "What changed", but "Next" leads past them, on a file in review as on one handed off. On a file still arriving the row has a link to them, but no "Next" stands at it.
- Whoever corrects a value on a handed-off file reads "The tier is still unknown and the score is still “needs information”", as if the score had been worked out again. It is not.
- A file somebody just gave the person stands above work that is overdue.
- The line at the lower edge that says what came hides the last value or link of a page, also when everything is scrolled down.
- A handed-off file can stand in "Needs you" because of work: a wait past its date, a follow-up that is ready. The row does not say that the file is handed off, its box says "This file is done for now", and "Next" in the list never leads there.
- Four pages wait for work in the background and do not ask for the number in the menu when it ends. The number can then be 30 seconds old.

### Requirements

**Before the click**

- R1. Everything the click settles stands in the section "Hand-off", directly above the open items, and nowhere else on the page. The lines at the top of the page go. The button keeps its words and its "Next". No question after the click.
- R2. A value that changed is one line, however many decisions read it, with what the decision read and what it is now, not a value between. Of a value that stands in several places, for example on two premises, the line shows the last change.
- R3. What the click does not settle stands first, says that it stays open, and leads to its topic: a confirmed sanctions match, an open clearance flag, a follow-up that is ready.
- R4. A clearance flag names the other insured only to a reader who may open that file; else it says what the clearance page says to them.
- R5. A file without warnings looks as today, before and after.
- R6. Who may read the file but not hand it off sees the same warnings, without the sentence about handing off.

**After the click**

- R7. The row "What changed" says once that the warnings went to 0 and are kept in Activity.
- R8. Activity and the section "Hand-off" name each warning that was settled. **They name the value or the kind of warning, never a value itself and never the name of a paper** (KTD1).
- R9. Files and "Across documents" keep the warnings about papers, muted, with "· settled by the hand-off on Dec 31, 2026". The menu no longer counts them. The card "Conflicts" on the overview keeps papers that disagree, but no longer asks to check them. A warning about a value that changed before the hand-off is gone from there.
- R10. A file taken back from the hand-off shows its warnings as open again. With an outcome recorded they stay settled.

**When something comes back after the hand-off**

- R11. "Next" on the file leads to the changed value, then, if papers came too, to the documents, then to the work queue. Each once: having followed it is enough. Without news, and without work on the file (R26), it leads to the queue. A value that was taken off the file is not led to, since no page shows it; then the next changed value, the documents or the queue is the step.
- R12. The changed value opens at once on the page that compares values with their source, whatever its state, on the record that changed. There "Next" leads back to the file. Only for the file's underwriter.
- R13. The section "Hand-off" keeps "Changed since", whoever made the change, one line for each value.
- R14. A correction or a confirmation on a handed-off file says that the score is not worked out again.
- R15. On "Files", "Clearance", "Findings" and "Drafts for the broker" of a handed-off file, the pages its steps lead to, "Next" stands at "Overview" in the menu, for its underwriter. At no other topic of such a file does it stand anywhere.

**When a handed-off file needs somebody after all**

- R25. In the list, a handed-off file whose first reason is work says last in its small line "handed off on Dec 28": the day of the last hand-off. Where the first reason is news it does not, for "Changed since the hand-off" says it already.
- R26. The box of such a file names the work, one reason after the other, for its underwriter only: after a changed value and the documents (R11), in the order of the table of words. One click on a step is enough. The browser's window remembers for that day which page was visited, so two reasons that lead to the same page need one visit. Then the box leads to the queue. It says that the file stays in "Needs you", or, once all is settled, that it is done for now. It goes by the reasons of the list, not by the file's own mark "Follow-up ready to copy", which also stands for a follow-up the hand-off settled. As long as the list has not answered since the hand-off, it says "Loading…".
- R27. "Next" in the list leads to a handed-off file with work on it until its underwriter has looked at it that day. The hand-off itself counts as a look. News leads there as before. A file that only waits on somebody else is still passed over, and the row and the number stay as long as the work does.

**When papers come in before the hand-off**

- R16. On a file in To work or in review the first step in the box is to open them, as long as the row "What changed" stands and says that documents came. It goes before every other step: a value to check, a wait, missing information, "On hold". One click on it is enough: then the box shows the file's own step, as today. The row stays, without a link. A value to check stands under "Still open" meanwhile.
- R17. A file still arriving has no box. There the link in the row carries "Next" and its sentence stands in the bar at the lower edge. After the click the row stands without the link, and "Next" nowhere.
- R18. "Open the documents" never stands twice on a page. On a file on which nothing is left to do (blocked, declined, with an outcome) it is a plain link in the row.
- R19. News without documents changes nothing at "Next": an answer without a document, an AI check that ended.

**The list "Needs you"**

- R20. "Assigned to you" keeps "New", because it leaves when the file is opened, but it stands with the work, after all other news, in the order of the work: the soonest effective date first, a date that has passed before all others, an unknown date last. Overdue work gets no place of its own. The line above the list names the file that came last as "the newest", wherever it stands, and leads to it.
- R21. The folded line "Moving" names only what there is.

**The line at the lower edge**

- R22. As long as it stands, every page has that much room at its end, so that the last value, link or field can be scrolled free. That holds for the values page as for every topic.
- R23. On "AI check", when the check itself has ended, "See what changed" brings up the row on that page. All other news leads to the overview.

**The number in the menu**

- R24. The page of an email, Intake, the page that compares values, and the hazard grades ask for the lists of files again when the work they wait for has ended.

### Words on the screen

| Where | Words |
|---|---|
| "Hand-off", first, what stays open; each with the waiting mark | "Clearance flag: possibly the same insured as Quill Kitchen Inc. After the hand-off it can no longer be resolved. **Clearance**" · for a reader who may not open the other file: "Clearance flag: a possible conflict with another file. After the hand-off …" · the confirmed sanctions match in its own words, then "This stays open after the hand-off. **Clearance**" · "A follow-up to the broker is ready to copy. The request stays open after the hand-off. **Review broker requests**" |
| Below it | "**2 warnings. Handing off settles them:** they stay in Activity and no longer bring this file back to you." One: "**1 warning. Handing off settles it:** it stays in Activity and no longer brings this file back to you." |
| A value that changed | "SIC code: ~~4767~~ **5812**. Changed after triage and after the endorsements were recommended." If the endorsements were recommended before the change, it goes on: "“Run the recommendations again”, at the top of this page, uses the new value." Others: "Changed after clearance." · "Changed after a line was dropped." · "Changed after the last hand-off.", on a file that was taken back and on which the value changed since the hand-off |
| A warning about a paper or a class code | its own words, as under Files |
| A red flag of the AI check | "1 red flag is not confirmed." · "2 red flags are not confirmed." |
| More than five | five, then **Show 3 more**, which opens them in place |
| Below the warnings | "32 items are still open. You can hand off anyway." Unchanged, also where it names a preliminary score, and so is the sentence about a check that still runs |
| For a screen reader, the names of the two lists above the button | "Stays open after the hand-off" · "Warnings before the hand-off" |
| "What changed", once | "You handed the file off. Stage: ~~In review~~ **Ready for rating**. Warnings: ~~2~~ **0**, kept in Activity. The 32 open items stay listed in Findings. In the work queue it is now under Ready for rating." |
| Activity | "Handed off ready for rating with 6 endorsements. 2 warnings settled: SIC code changed after triage and after the endorsements were recommended; Loss run not by line" |
| "Hand-off", afterwards | "Handed off ready for rating by Priya Venkataraman on Dec 31, 8:49 AM", below it, where it is so, "Changed since: SIC code ~~5812~~ **1711**, by Constance Achterberg on Dec 31, 9:02 AM", then in muted text "Settled with it:" and the lines of Activity. Nothing at the top of the page |
| Files, "Across documents" | the warning about the paper, then "· settled by the hand-off on Dec 31, 2026" |
| Overview, "Conflicts", once all are settled | "1 conflict across the documents", without "to check", then the warning as under Files |
| "Next step" after a hand-off, a value came back | "This file was handed off with the old value. Check the new one. If the rating uses it, change it in the rating system too." **Check the value and its source** |
| The same, papers came | "This came after the hand-off. If it changes the rating, enter it in the rating system too." **Open the documents** |
| The same, else | "This file is done for now. The next one is in your work queue." **Back to the work queue** |
| To work and in review, papers came, heading "Start here" | "Something new came in. Look at it before you go on." **Open the documents** The same for one document and for several |
| Still arriving, papers came | the row as today, "The broker replied. 1 document arrived. **Open the documents**", with "Next" at the link. In the bar at the lower edge: "Something new came in. Look at it before you go on." |
| A correction after the hand-off | "SIC code: ~~5812~~ **1711**. This file is handed off, so the score is not worked out again. If the rating uses this value, change it in the rating system too." "Next": **Back to the file** |
| A value opened from "Changed" or from "Next step" after the hand-off, while its way back is out of the window | in the bar at the lower edge: "If the rating uses this value, change it in the rating system too." **Back to the file** |
| The list, a handed-off file, first reason work | last in the small line: "Also: a follow-up is ready to copy · handed off on Dec 28"; alone: "Also: handed off on Dec 28" |
| "Next step" of a handed-off file, a sanctions match | "This file has a sanctions match. Look at it before the file is rated." **Look at the match**, to Clearance |
| The same, a wait whose date passed | "The date for this wait has passed. Record a new wait, or clear this one." **Manage the wait**, to Findings at "Waiting on" |
| The same, a wait on the underwriter, begun after the hand-off | "This file waits on you. When it is done, clear the wait." **Manage the wait**, to the same place |
| The same, a follow-up that is ready | "A follow-up to the broker is ready. Copy it into your email." **Go to the follow-up**, to Drafts for the broker |
| The same, follow-ups without an answer | "The broker has not answered the follow-ups. Call, then mark what you received." **Review broker requests**, to Drafts for the broker |
| The same, all of it looked at and something not settled | "This file stays in “Needs you”. The next one is in your work queue." **Back to the work queue** |
| The same, the list has not answered; the list cannot be read | "Loading…" · "Could not check whether this file needs you." with **Try again**, as such lines read elsewhere |
| A confirmation after the hand-off | "… This file is handed off, so the score is not worked out again." |
| "Moving", folded, files not started and files handed off | "In hand, nothing due. 2 not started yet, 3 handed off." |
| Only files not started | "In hand, nothing due. 2 not started yet." |
| Only files handed off | "In hand, nothing due. 3 handed off." |
| Neither | "In hand, nothing due." |
| The line above the list, and the line at the lower edge | unchanged |

**Differs from the designer's words, and why**

1. Activity and "Settled with it" name the warnings without the old and the new value ("SIC code changed after triage"), where the designer wanted the same line as above the button. See KTD1.
2. The card "Conflicts" is not in the designer's table. It said "No conflicting values found" in an earlier state of the draft, which was not true: the papers still disagree. So the conflict stays and only "to check" goes.
3. The next step of a handed-off file that waits on the manager ("This file waits on the manager until Jan 5.") is left out: the row under "Waiting on others" says it already.
4. Three additions the designer has not seen yet: "Changed after the last hand-off.", and the names of the two lists above the button for a screen reader. They follow the pattern of the designer's own lines. The designer looks at them on the running app.

### Acceptance

| | Check | Held by |
|---|---|---|
| AC1 | Every warning the click settles stands above the button once, and afterwards in Activity by name | `test_settled_by_a_hand_off.py` "a value is one line above the button and in the log without its values"; `handoff.test.tsx` "names above the button what the click settles, …" |
| AC2 | What stays open stands first and is not said to be settled | `test_settled_by_a_hand_off.py` "what the click cannot settle stands first and stays out of the log" |
| AC3 | A clearance flag tells a reader nothing of a file they may not open | the same file, "a flag names no file that the reader may not open" |
| AC4 | Without warnings, page and log are as before | the same file, "a file without warnings is handed off as before" |
| AC5 | With an outcome they stay settled; taken back they are open again | the same file, "they stay settled with the outcome and are open again when taken back" |
| AC6 | After an email is deleted, none of its values stands above the button or in the log | the same file, "a deleted paper leaves none of its values …" |
| AC7 | Handed off, a value and documents: "Next" leads to the value, the file, the documents, "Overview", the queue, each once, and the row is gone | `needs-you.spec.ts` "Next leads from a hand-off to the next file, …"; `first-card.test.tsx` "leads to what came back after the hand-off, each once, …"; `next-step.test.ts` "after a hand-off leads its underwriter back from where its steps lead to, …" |
| AC8 | A correction after the hand-off does not speak of a score | `Review.test.tsx` "on a file that is handed off" (5) |
| AC9 | Each of the four pages asks when its work has ended | `Email.test.tsx`, `Intake.test.tsx`, `Review.test.tsx`, `grades.test.tsx`: "asks for the lists of files again once …" |
| AC10 | Papers that disagree are still named after the hand-off | `test_settled_by_a_hand_off.py` "papers that disagree are still named on the overview"; `index.test.tsx` "lists a conflict that a hand-off settled, …" |
| AC11 | In review, an answer with documents: "Next" goes to the documents, "Overview", the file's own step. The documents are not offered twice | `needs-you.spec.ts` "documents that come in during a review are looked at once, …"; `first-card.test.tsx` "are the first step once, and then the file's own is: …" (a value to check, a wait, on hold, to work and others) |
| AC12 | An answer without a document: the file's own step at once | `first-card.test.tsx` "come once more with the next ones, and an answer without any changes no step" |
| AC13 | Still arriving: "Next" stands at the link in the row, and nowhere after the click | `first-card.test.tsx` "are the only step of a file still arriving, in the row itself" |
| AC14 | "Open the documents" stands once on every page, at every stage | the same file: each case counts the links |
| AC15 | Three files just assigned and one overdue: all four by effective date, below the other news. The line above the list names the one that came last and leads to it | `test_what_comes_back.py` "the newest comes first and a file given to them stands with the work"; `NeedsYou.test.tsx` "names the one that came last, …" |
| AC16 | The four sentences of "Moving" | `NeedsYou.test.tsx` "counts in the folded line only what there is" |
| AC17 | With the line at the lower edge the last link on "AI check" and the last value on the values page can be scrolled free | `needs-you.spec.ts` "documents that come in during a review …", which measures both |
| AC18 | On "AI check" the end of a check leads to the row on the same page; other news to the overview | `index.test.tsx` "how an AI check ended is said there too, and leads to the nearest row", and its limit "how an AI check ended is not said there while its own page shows the row" |
| AC19 | A value taken off the file is no dead end | `open-file.test.tsx` "of a value that was taken off the file leads …" |
| AC20 | No way through a file is a circle | the table below |
| AC21 | The row of a handed-off file: work alone, work beside another "Also", news first (then without the words) | `test_after_a_hand_off.py` "for work after the hand-off its underwriter has looked once a day", "a follow-up that waited for the broker's day …", "news on a file handed off does not say that it was" |
| AC22 | Each of the five reasons: sentence, button, the right place, "Overview", queue | `first-card.test.tsx` "leads to it once, and then on: …" (5); `next-step.test.ts` "after a hand-off leads its underwriter back from where its steps lead to, …" |
| AC23 | Clicking only "Next", nothing settled: every such file once, then the end. The rows are still there | `needs-you.spec.ts` "who clicks nothing but Next …" |
| AC24 | The next day "Next" leads there once more, and the file names the work again | `test_after_a_hand_off.py` "for work after the hand-off …"; `first-card.test.tsx` "takes what is new first, then each page once, and the day after all of it again" |
| AC25 | Settled on the page: back on the file the box says "done for now" at once | `needs-you.spec.ts` "who clicks nothing but Next …", its last part |
| AC26 | A past date and a ready follow-up on one file: both steps, each once | `first-card.test.tsx` "takes what is new first, …"; `next-step.test.ts` "after a hand-off names what came first, then the work in its own order, …" |
| AC27 | What the hand-off settled is not named: neither a follow-up from before it nor what an older answer of the list says | `test_after_a_hand_off.py` "for work after the hand-off …" (no work right after it); `first-card.test.tsx` "says nothing of it before the list has answered, …" |

### Every way through a file ends

The owner's words were "this is creating a loop". Each path was gone through once more on the real code, from the news to the queue. "Queue" is **Back to the work queue** and the next file there.

| | Path | Where it ends | Held by |
|---|---|---|---|
| L1 | Handed off, no news and no work | queue; the list never leads back to it | `needs-you.spec.ts` "Next leads from a hand-off …"; `NeedsYou.test.tsx` "never leads back to a file that is handed off" |
| L2 | A value corrected before the hand-off | settled by it, calls no more | `test_after_a_hand_off.py` "what called before …"; `test_settled_by_a_hand_off.py` |
| L3 | Handed off, a colleague changes a value | value, file, queue | the browser test; `test_after_a_hand_off.py` "a value somebody else changes after it comes back once" |
| L4 | Handed off, papers come | documents, "Overview", queue | `first-card.test.tsx` "leads to what came back …"; `next-step.test.ts` |
| L5 | Handed off, both | value, file, documents, "Overview", queue | the browser test |
| L6 | The underwriter corrects the value themselves on the way | their own change is no news to them; file, queue | the browser test; `test_after_a_hand_off.py` "their own change after it brings nothing back" |
| L7 | A colleague changes the same value once more | one new round of L3, then queue | the browser test |
| L8 | More papers later | a new row, and with it the step once more | `first-card.test.tsx` "come once more with the next ones …" |
| L9 | In review, papers come | documents, "Overview", the file's own step | the new browser test; `first-card.test.tsx` |
| L10 | To work, papers come | documents, "Triage", the decision | `needs-you.spec.ts` "a broker's answer is said wherever its underwriter is, …"; `first-card.test.tsx` |
| L11 | Still arriving, papers come | documents, then "Next" nowhere, as today | `first-card.test.tsx` "are the only step of a file still arriving, …" |
| L12 | Somebody opens "Files" from the menu, not through "Next" | the step still stands on the overview and goes with the click | the new browser test |
| L13 | News comes while another page of the file is open | the line at the lower edge, the row, then as above | `index.test.tsx`, `Review.test.tsx`; the new browser test |
| L14 | The value was taken off the file | the next value, the documents or the queue | `open-file.test.tsx` |
| L15 | Taken back and handed off again | the second hand-off settles by its own time | `test_after_a_hand_off.py` "a file taken back counts as before …" |
| L16 | All files handed off | "Next" nowhere on the list | `NeedsYou.test.tsx` |
| L17 | A file that waits on somebody else stands in the list without news | the list passes over it, since its page would lead straight back | `needs-you.spec.ts` "who clicks nothing but Next comes to every file with a step of its own, and to an end" |
| L18 | A file that waits on somebody else, and papers come | the list leads to it once, it leads to the documents, then **Back to the work queue**, and the list passes over it | `first-card.test.tsx` "are the first step once, …: in review, waiting on somebody"; then as L17 |
| L19 | Handed off, work on it, not looked at that day, and nothing is settled | the list leads there; the page of the work, "Overview", each once; "stays in “Needs you”", queue; the list passes over it for the rest of the day | the same browser test; `NeedsYou.test.tsx` "stands at it once a day, for the work on it" |
| L20 | The same, and it is settled on the page | "done for now", queue; the row is gone | the same browser test, its last part |
| L21 | The same, and something new too | value, file, documents, "Overview", the work, "Overview", queue | `next-step.test.ts` "after a hand-off names what came first, …"; `first-card.test.tsx` "takes what is new first, …" |
| L22 | Two reasons that lead to one page | one visit, then on | `first-card.test.tsx` "takes what is new first, …" |
| L23 | The next day, still not settled | L19 once more, then queue | `test_after_a_hand_off.py` "for work after the hand-off …"; `first-card.test.tsx` |
| L24 | Work begins on the day of the hand-off | the row stands, the list passes over it until the next day | `test_after_a_hand_off.py` "for work after the hand-off …" |
| L25 | An administrator has moved "today" ahead, on a copy that allows it | as L19: a look counts by the real day, as it is written | `test_after_a_hand_off.py` "a look counts by the real day where today was moved" |

Reloading the page or leaving the file ends the step with the row. The file is then in "Needs you" no more, because it was opened.

### Scope Boundaries

**A question for the owner, not part of this change:** should an open clearance flag hold the hand-off, as a possible sanctions match does? Until it is decided, the flag is named first above the button.

**Left out, because an ordinary office hardly meets it:** opening the changed value in another window; a list of what changed since the hand-off for a manager; a button to take a file back.

**Left out by the designer:** a mark on new papers in the list. The list has the oldest first, so new papers stand at its end, and the row says how many came. "Open the documents" leads to a list of names that cannot be clicked, as before; the papers open through "Review values against their source" on the same page.

**Unchanged:** scores, tiers, rules, who may hand off, what refuses a hand-off, what counts as news and when it leaves.

### Known, and left as it is

- Activity says which value changed, and at the correction itself who changed it. The numbers stand in the log's records, but no page shows them after the hand-off.
- Values of the same name on several premises or buildings are one line, as their warnings always were. It shows the last change and does not say in which place.
- If a value changed twice after the hand-off, "Changed since" names the value before the last change.
- If a reason begins later on a day on which the file was looked at, its row stands and "Next" leads there the next day. If it leads to a page visited that day, the file does not name it until then.
- Reloading the window forgets which pages were visited. The file then names the work once more; the list still passes over it.
- Nobody can decide a sanctions match after the hand-off. So "Next" leads to a file with a confirmed one once a day until its outcome is recorded.
- A file handed off before this change has no list of what was settled. Its warnings about papers then stand on it as before. They call nobody.
- A follow-up that is ready counts as staying open, also if it was prepared a minute before.
- One row "What changed" at a time, as before. If a value and papers came, and the underwriter corrects the value on the values page before opening the papers, the row now tells of the correction and the step to the papers goes with the old row. The papers stand on Files.
- If a colleague hands the file off while the row about new papers stands in the underwriter's window, the box says "This came after the hand-off."

---

## Planning Contract

### What the first change built differently from its draft, and what follows here

| In the code | What this change does with it |
|---|---|
| The warning about a changed value keeps a list, `changed`, with the last change of each place where a value of that name stands. It was one change in the draft | The line above the button shows the last one of the list. A warning is settled only when every change in it is older than the hand-off (`notes.of`) |
| "Next" in the list passes over files whose own page would lead straight back (`leadsOn` in `next-step.ts`), unless something on them is new | R11 and R16 rest on it: what is new has a step of its own on its page, and once it was opened the list passes over it again. R27 changes the one rule for a handed-off file: with R26 its page has a step for the work too |
| News is one row per field of the file, newest first (`returned._changed`) | `changed_since` holds that rule for the queue and for the section "Hand-off". "Changed since" and the way to the value go by `field`, not by the label |
| The answer about news is asked with every page of the file, so the row and its line come up while a page is open | The step in the box reads the row (`useLastChange`), not an answer of its own. It is there the moment the row is |
| The line at the lower edge is drawn by `AiCheckWatch` for every kind of news, on every topic and on the values page | R22 and R23 are in that one place, and in the frame of the bar (`next.tsx`) |
| A file still arriving has a row without a box | R17: "Next" stands in the row there |
| "Assigned to you" stood after the other news but above all work | R20 changes this one place, `standing._order` |
| Deleting an email writes "a deleted value" into the last change | It now does so for what the decision read as well |
| A broker's answer beside a deleted one names a number of documents only where the others brought some | Without a number there is no step to the documents: the answers that are left brought none |

### Decisions

- **KTD1. The log names, it does not quote.** An entry of the activity log cannot lose a single word later: when a person deletes an email, an entry can only be blanked as a whole, and the hand-off's entry has to stay. So it keeps the name of a value and the kind of a warning, not what the paper said and not what the paper is called. The values stand in the entries of the corrections themselves, which a deletion already covers.
- **KTD2. The list of what was settled is in the hand-off's entry** (`details["settled"]`: `code`, `fields`, `text`, and `same` for a paper's). Only the pages of one file read it, never the list of files. So 700 files cost nothing more, and no migration is needed.
- **KTD3. The warnings above the button and the entry come from one function,** `app/handoff/settled.py`. What a person read is what is kept.
- **KTD4. A warning of a value is settled by its own time, a warning of a paper by the list.** A paper's warning is written anew with every reading and has no time of its own. So the list keeps a short digest of its words (`same`): the same warning again stays settled, and one about a later paper is not called settled. Neither calls anybody; the later paper itself is news.
- **KTD5. The words of a clearance flag are clearance's own** (`clearance.shapes.item`), asked for this reader.
- **KTD6. What was followed is kept in the browser's window,** with the row "What changed" it belongs to (`value`, `documents`), as every such row (plan section 14, point 82). Nothing is stored. The row and the step go together, so the step cannot outlive its reason and cannot come back without a new one.
- **KTD7. `useAskAfter(working)`** asks for the lists of files when `working` turns from true to false. Two pages have their own place for it already and use that.
- **KTD8. The step to new papers needs no other answer.** It does not wait for the findings, the score or the wait, and stands also when the findings could not be loaded. All others wait as today.
- **KTD9. The room for the line comes from the line.** It stands in the flow of the sticky bar, above the bar's own content, and no longer floats over the page. So the page ends below it, whatever its height on a phone, and no page needs a margin of its own.
- **KTD10. "The newest" is found by time, not by place.** Since R20 the two can differ. Only the line above the list needs it.

- **KTD11. "Opened that day" is told from what is stored and read already.** For the news, the list reads the last opening of each file by its underwriter (an event) and when it was handed off (on the file). `Returned.looked` keeps the later of the two, and the answer says `looked`: whether that was today. So there is no new record and no further query. The day is the real one in the organisation's time zone, because an opening is written with the real time, also where an administrator has moved "today" ahead. By the moved day no look would ever count, and "Next" would come back to the file without end.
- **KTD12. The box reads the answer the frame already holds** (`useNeedsYou(user, false)`): `work`, the kinds of what there is to do. The frame asks again after every click that saves something, so "done for now" follows at once and no page needs a request of its own. An answer that still has the file in review is from before the hand-off and counts as none.
- **KTD13. The pages visited are kept in the window under the day of the list's answer** (`today`), as the folded groups are kept. So the page and the list begin the new day together, whatever the clock of the computer says.
- **KTD14. What a hand-off settled, and what calls after it, is taken from the marks of `standing.file_entry`.** The list, the brief and the manager's count read them, and the box on the file's page reads the list's `work`, which is made of them. Nothing works it out a second time, so the list, the brief and the page cannot disagree.

### What it costs

The list of files: nothing. With a handed-off file that waits on its underwriter it asked the database 74 times before and after. The page of the hand-off of one file in review asked the database 30 instead of 14 times in the trial, on a file with a changed value and a clearance flag: it asks clearance for the words of the flag and the follow-ups whether one is ready. After the hand-off that page costs what it cost before, and the header of the file one query more, when the file has warnings.

### Size

486 added and 109 removed lines of app code, comments included: 250 on the server, 116 of them in the new `settled.py`, and 236 in the web app. The limit of 500 holds for the build. Repairs from the review may add up to 60 lines more, 560 in all. Of the additions, R15 to R19 and R22 and R23 take about 30 lines, R20 and R21 about 10, R25 to R27 about 64.

### Other work on the same files

The first change is on `main`. Both change `api/app/decisions.py`, `api/app/intake/deletion.py`, `api/app/intake/notes.py`, `api/app/queue/needs_you.py` and, in `api/app/tick/`, `returned.py`, `schemas.py` and `standing.py`. In `web/src/` both change `components/next.tsx`, `lib/api/submission.ts`, `lib/api/unattended.ts`, `lib/needs-you.ts`, `lib/next-step.ts`, `lib/open-file.ts`, `lib/what-changed.ts`, `pages/NeedsYou.tsx`, `pages/Review.tsx` and, in `pages/submission/`, `ai-check.tsx`, `first-card.tsx` and `results.tsx`. Of the browser tests both change `web/e2e/needs-you.spec.ts`. This change leaves alone which emails and answers count, and which follow-ups are offered. Which file the list leads to it changes for handed-off files alone (R27).

---

## Implementation Units

### U1. What stands before a hand-off, and what is kept

**Files:** `api/app/handoff/settled.py` (new), `api/app/handoff/handoff.py`, `api/app/handoff/schemas.py`, `api/app/handoff/shapes.py`, `api/app/routers/handoff.py`, `api/app/decisions.py`, `api/app/intake/deletion.py`, `api/tests/test_settled_by_a_hand_off.py` (new)

- `warnings(db, file, user)` in the order of the table; `entry(found)` for the log.
- "Changed after the last hand-off." has no test in the draft. Add it to `test_settled_by_a_hand_off.py`: a value changes after the hand-off, the file is taken back, and its line above the button says so.
- `decisions._last_change` also keeps `read`, what the decision read. A warning from before this change has none: then `was` stands for it. For a premium it names no figure, as `was` does. A deletion blanks both.
- `HandoffOut.warnings` in review only; `HandedOff.settled` and `HandedOff.changed_since`.

### U2. The file's pages afterwards

**Files:** `api/app/intake/notes.py`, `api/app/tick/returned.py`, `api/app/tick/schemas.py`, `web/src/pages/submission/file.tsx`, `api/tests/test_after_a_hand_off.py`, `web/src/pages/submission/index.test.tsx`

- `notes.of` for a handed-off file and one with an outcome: R9 and R10. `returned.changed_since` serves the row in the queue (`others=True`) and the section "Hand-off".
- A warning about a value is settled when every change in its list is older than the hand-off. A later change in another place opens it again.
- `ChangedValue` names `field` and `subject_id`, the way to the value.

### U3. The page of the hand-off

**Files:** `web/src/pages/submission/handoff.tsx`, `web/src/pages/submission/decide.ts`, `web/src/lib/use-change.ts`, `web/src/lib/what-changed.ts`, `web/src/lib/api/handoff.ts`, `web/src/pages/submission/actions.test.tsx`, and their tests

- The old and the new value are drawn by `Value` from `components/what-changed.tsx`, the lines by `NoticeList`.

### U4. "Next" from the news, once

**Files:** `web/src/lib/next-step.ts`, `web/src/lib/open-file.ts`, `web/src/lib/api/unattended.ts`, `web/src/pages/submission/first-card.tsx`, `web/src/pages/submission/results.tsx`, `web/src/pages/Review.tsx`, `web/e2e/needs-you.spec.ts`, and their tests

- `handedOff({ value, documents })` and `CAME_IN` in `next-step.ts` hold the sentences; the page takes them from there. `menuLabel` gives "Overview" on Files of a handed-off file; U7 adds the other three pages of R15.
- `looked` in `first-card.tsx` takes off what was followed, the value first. `Arrived` moves there from `results.tsx`: the row's link, which is the step on a file still arriving, a plain link where nothing is left to do, and absent where the box has it.
- `open-file.ts` leads to the first changed value that is still on the file.
- The browser test of the hand-off goes on: a colleague changes the value and an email brings a document, the row comes, then L5, L6 and L7. A new one goes L9 and measures R22.

### U5. The list and the line at the lower edge

**Files:** `api/app/tick/standing.py`, `api/tests/test_what_comes_back.py`, `web/src/pages/NeedsYou.tsx`, `web/src/components/next.tsx`, `web/src/pages/submission/ai-check.tsx`, and their tests

- `_order`: a row whose first news is "Assigned to you" gets the place of the work. A file on which something else came too stands with the news only if that is said first.
- `difference` sorts a copy by `at` for the newest. `stands` joins the parts that are not 0.
- `#next-bar` is a column; the line stands first in it and in its flow.

### U6. The four pages ask

**Files:** `web/src/lib/needs-you.ts`, `web/src/pages/Email.tsx`, `web/src/pages/Intake.tsx`, `web/src/pages/Review.tsx`, `web/src/pages/submission/property/grades.tsx`, and their tests; `grades.test.tsx` is new

### U7. A handed-off file that needs somebody

**Files:** `api/app/tick/returned.py`, `api/app/tick/standing.py`, `api/app/queue/needs_you.py`, `api/tests/test_after_a_hand_off.py`, `api/tests/test_needs_you.py`, `web/src/lib/api/submission.ts`, `web/src/lib/next-step.ts`, `web/src/pages/submission/first-card.tsx`, `web/e2e/needs-you.spec.ts`, and their tests

- `Returned.looked` takes the place of `opened`. `NeedsYouFile` gets `work` and `looked`, `NeedsYou` gets `today`.
- `WORK` in `next-step.ts` holds the five reasons with their words and pages; `handedOff` puts them after the news. A warning that still calls after a hand-off is a sanctions match (`notes.counted`), so the kind `attention` means one here.
- `AfterHandOff` in `first-card.tsx` reads the list, keeps the pages visited, and says "Loading…" where the list has not answered.
- `leadsOn` and `menuLabel`: R27 and R15.

### U9. One test judges one send

**Files:** `api/tests/test_what_comes_back.py`

A commit of its own. The program does not change, and no other unit needs it.

- "Switching on ends a check left behind before it waits for the follow-ups" notes the statements of a request and wants the lock of the files before that of the follow-ups. With `SEND_AGAIN=1` the closer look sends each request several times on the same connection, and the lock of one send stood against that of the next: the test was red, though the order is right.
- Each send begins with an empty list (`event_hooks["request"]` of the test's client, for this one request). The test's own send is the last, so that one is judged.

### U8. The documents and the manual

- `docs/contracts/depth.md`, section 15, F3: in the row, "the newest on top and a file given to the person after the other news, then the soonest effective date" becomes "the newest on top, then the soonest effective date; a file given to the person stands with the work". In the part "What comes back, and what a hand-off settles": what the log keeps of a hand-off and why without values; what stays open. The section on the hand-off: the new field of its entry.
- `docs/screens.md`, section 2: the paragraph on the groups ("a file somebody gave the person after the other news, then the rest by effective date") says the same as F3. The row "Folded", "Moving": the four sentences. The line above the list: "The newest" is the one that came last. The small line of a handed-off file: "handed off on". The paragraph that begins "Put “Next” at the first insured": the list leads to a handed-off file with work on it, once a day (R27).
- `docs/screens.md`, section 3:
  - "What comes next": in the table of where "Next" stands, a row "Overview, to work or in review, documents came in" at **Open the documents**, a row "Still arriving, documents came in" at the link in "What changed", and "Files, handed off, its underwriter" at "Overview" in the topic list, before "Any other topic, at any other stage". In both tables of the next step a first row: documents came in, "Start here", with its words. The row "Ready for rating": the three sentences. "**The hand-off:** above the note" and "**The values page:**": what stands there now.
  - "What a click changed": the row "Hand off" with the warnings. In table F, "**Open the documents**" stands in the box where the file has one, else in the row.
  - The paragraph on the bar at the lower edge: it takes its own room at the end of the page; on "AI check" the end of a check leads to the row there.
  - In the table of where "Next" stands: in the row "Overview, ready for rating, also for who handed it off" the steps before **Back to the work queue** (R11, R26), and instead of "never back to one that is handed off" what R27 says; "Clearance, Findings, Drafts for the broker, handed off" beside "Files". The row "Ready for rating": the five reasons with their words, and the sentence for a file that stays.
  - What Files and Conflicts say of settled warnings. In "The AI check" the row "Above the hand-off button" stays; it now stands below the warnings.
- `docs/plan.md`, section 14, point 85: what the page says before and after, that "Next" leads once to what came in, the place of a file just given, and what a handed-off file says that needs somebody after all.
- `AGENTS.md`: "What a hand-off settles is worked out in `app/handoff/settled.py`, for the page and for the log. Its log entry names a value or a kind of warning, never a value or a paper's name: an entry can only be blanked as a whole."
- The manual: the page on the hand-off, with a new picture. The page on the queue names the place of a file just given, if it speaks of it.

---

## Verification Contract

```sh
uv run pytest -n 2 --dist loadfile api/tests/test_settled_by_a_hand_off.py api/tests/test_after_a_hand_off.py api/tests/test_what_comes_back.py api/tests/test_needs_you.py api/tests/test_after_a_deletion.py api/tests/test_limited_reader.py api/tests/test_requests_that_end.py api/tests/test_web_contract.py api/tests/test_module_boundaries.py api/tests/access
SEND_AGAIN=1 uv run pytest -n 2 --dist loadfile api/tests/test_settled_by_a_hand_off.py api/tests/test_after_a_hand_off.py api/tests/test_what_comes_back.py
cd web && pnpm typecheck && pnpm lint && pnpm test
bash scripts/ci/browser-tests.sh 1/2   # then 2/2, as on a pull request; all in one go is red on 31 December, see below
PART=1/3 uv run pytest -n 2 --dist loadfile   # then 2/3 and 3/3, as on a pull request
PART=1/3 bash scripts/ci/another-day.sh 2026-12-31T20:30   # all three parts, and 2026-12-19T20:30: as on a pull request
make check
```

**Behind an installed sign-in too.** There a person who cannot assign files is given no email but those they uploaded (`restrict` in `api/app/auth/cases.py`), in ORM reads and joins and without an error. The local app leaves out nothing. So a list or a count that draws on emails can lose rows there while every test is green.

- `asked_behind_a_gateway_too` in `test_after_a_hand_off.py` asks the list and the opening of a file both ways. It holds for a test file only if that file imports it.
- `page()` and `file()` in `test_settled_by_a_hand_off.py` ask the page of the hand-off and the file's warnings both ways and want the same answer. Only the words of a clearance flag may differ (R4).
- A list that has to know of other people's emails reads their times and who brought them, from the table itself, never their sender, subject or text (`_later_emails` in `returned.py`). This change adds none.
- Every new state of a file goes through `Desk.says()`: it wants the same from the list, the brief, the manager's count and the follow-ups on offer.

Look at how each Python run ends, not only at the tests: the closer look can turn a run red in which every test passed. This change adds no place to `old_places.txt` and takes none away.

Two browser tests are longer than before and one is new: three green runs on GitHub before the merge. The tests of `needs-you.spec.ts` sign in as the same person, so run them one after the other, as the file does by itself; side by side one opens the other's file.

**On 31 December one browser test is red when all of them run in one go on one stack, with this change and without it:** `web/e2e/portfolio.spec.ts`, "the views, and a count followed through to the queue".

- **Which way of running is red:** `bash scripts/ci/browser-tests.sh` without a half, and `pnpm test:e2e` on a stack whose day can be moved. The script stops there, so the groups that move the day or the settings after it do not run either.
- **Why:** the files run in the order of their names, on one database. `depth-machinery.spec.ts` moves the workbench's day on to the next working day, which on 31 December is in 2027, and the day stays there. `portfolio.spec.ts` comes later and looks for the targets of that year, but the sample book has targets for its own year only.
- **The halves are green.** Each half fills a database of its own. On 31 December both were green on GitHub for the first change, whose content is this base. With the new test of this change `depth-machinery.spec.ts` still stands in `1/2` and `portfolio.spec.ts` in `2/2`: 93 and 92 tests, then the 8 that come after the others in `2/2`.
- **So a red `portfolio.spec.ts` in a half is a real finding,** on 31 December too.

In one go it passes again in January. Do not repair it here.

### Tests that fail today

Today is `main`, the first change alone.

- `api/tests/test_settled_by_a_hand_off.py`: all of them; "a file without warnings is handed off as before" only because the answer has no `warnings` yet, since it holds a limit.
- `api/tests/test_after_a_hand_off.py`: "what called before the hand-off calls no more" and "a value somebody else changes after it comes back once", in the lines that change.
- `api/tests/test_what_comes_back.py`: "the newest comes first and a file given to them stands with the work".
- `api/tests/test_needs_you.py`: "switched off it says so and names no file", because the answer has no `today` yet.
- `web/src/pages/submission/handoff.test.tsx`: "names above the button …", "speaks of one, …", "promises nothing to who may only read, …", "says afterwards what was settled …".
- `web/src/pages/submission/first-card.test.tsx`: "leads to what came back after the hand-off, …" and all of "documents that came in" but for two that hold a limit: "are there at once, …" and "are a plain link on a file on which nothing is left to do". `web/src/lib/next-step.test.ts`: "after a hand-off leads its underwriter back from where its steps lead to, …".
- `web/src/pages/submission/decide.test.tsx`: "a hand-off says that it settled 2 warnings". `web/src/pages/submission/index.test.tsx`: "lists a conflict that a hand-off settled, without asking to check it"; "how an AI check ended is said there too, …" for the topic "AI check".
- `web/src/pages/NeedsYou.test.tsx`: "names the one that came last, …"; "counts in the folded line only what there is", for the two without files not started.
- `web/src/pages/Review.test.tsx`: "on a file that is handed off", but for "leads nobody else back".
- `api/tests/test_after_a_hand_off.py`: "for work after the hand-off its underwriter has looked once a day" (3), "news on a file handed off does not say that it was", "a look counts by the real day where today was moved", and the changed lines in "a follow-up that waited for the broker's day is due after it" and "a possible sanctions match calls whatever was handed off".
- `web/src/pages/submission/first-card.test.tsx`: "with work on it" (9). `web/src/lib/next-step.test.ts`: "after a hand-off names what came first, …". `web/src/pages/NeedsYou.test.tsx`: "stands at it once a day, …", "stands at it also where it waits on somebody else besides". `web/e2e/needs-you.spec.ts`: "who clicks nothing but Next …".
- `web/src/lib/open-file.test.tsx`: "of a value that was taken off the file leads …" (2). This file and `results.test.tsx` also fail wherever they draw the row, because they take `Arrived` from the file it moves to.
- `api/tests/test_what_comes_back.py`: "switching on ends a check left behind before it waits for the follow-ups", with `SEND_AGAIN=1` alone (U9).
- AC9's four tests. `web/e2e/needs-you.spec.ts`: "Next leads from a hand-off …", in its new part, and "documents that come in during a review …".
- The changed lines of tests named under "Existing tests": `web/src/pages/submission/index.test.tsx`, wherever the row stands without the link; `web/src/pages/NeedsYou.test.tsx`, "goes on with a file in hand …" and "never leads back …"; `web/e2e/needs-you.spec.ts`, "a broker's answer is said …" and "what comes in while its file is in front …".

### Existing tests

| Test | What changes, and why |
|---|---|
| `api/tests/test_after_a_hand_off.py` | the file's own pages no longer show a settled warning about a value as open; the answer names the value's field and record |
| `api/tests/test_what_comes_back.py`, "the newest comes first …" | a file just given stands with the work, by date (R20) |
| `api/tests/test_after_a_hand_off.py`, "a follow-up that waited for the broker's day …" and "a possible sanctions match …" | the small line says since when the file is handed off |
| `api/tests/test_what_comes_back.py`, "switching on ends a check left behind …" | judges the order of the locks within one send (U9) |
| `api/tests/test_needs_you.py`, "switched off it says so and names no file" | the answer has `today`, empty there |
| `web/src/pages/submission/handoff.test.tsx`, `actions.test.tsx`, `index.test.tsx` | the made-up server also answers `warnings` |
| `web/src/pages/NeedsYou.test.tsx`, `first-card.test.tsx` | the made-up list also answers `work`, `looked` and `today`; the made-up person may take files, or the page would not read the list |
| `web/src/pages/submission/index.test.tsx` | the row stands without the link where the box has it; the end of a check leads to the row on its own page |
| `web/src/pages/submission/results.test.tsx`, one test | moves to `first-card.test.tsx` with the link it tests |
| `web/src/lib/open-file.test.tsx`, one test | the answer names the value's field and record, and the row the way to it |
| `web/src/pages/Review.test.tsx` and `web/src/pages/submission/index.test.tsx`, where a colleague changed a value | the made-up answer names the value's field and record |
| `web/src/pages/NeedsYou.test.tsx`, "goes on with a file in hand …" and "never leads back …" | "0 not started yet" is not said |
| `web/e2e/needs-you.spec.ts`, "a broker's answer is said …" | "Next" leads to the documents first, then to Triage |
| The same, "what comes in while its file is in front …" | the link in the bar is the one to the documents; the line stands above it |
| The same, "Next leads from a hand-off …" and "who clicks nothing but Next …" | both show the list with their own files only, through one helper: a file just given no longer stands on top, so the first test would open one of the sample book. The second also comes to the handed-off file; the helper lets it stand as handed off days ago |

### Slips to try

Make each one, see the named test fail, take it back. All were tried on the draft.

| Slip | Caught by |
|---|---|
| **Server** | `test_settled_by_a_hand_off.py` |
| The log keeps a value, or a paper's name | "a value is one line above the button and in the log without its values" |
| The value between is shown; a line for each decision; "run again" is not said; two full stops after "Inc." | the same; "what the click cannot settle …" |
| What stays is settled too, or does not stand first; a sanctions match is settled; the follow-up is not named | "what the click cannot settle …", "a flag names no file …" |
| The other insured is named to everybody | "a flag names no file that the reader may not open" |
| The log says "0 warnings settled"; the log says nothing | "a file without warnings …", "a value is one line …" |
| The person's own later change is missing beside the hand-off, or calls them | "a change after it stands beside the hand-off whoever made it"; `test_after_a_hand_off.py` |
| A settled value stays on the page; a later change goes from it; a paper's warning is not marked, or that of a later paper is | "a value is one line …", "a change after it …" |
| A red flag, or that a conflict was settled, is not said; a resolved clearance flag is named | "a red flag nobody confirmed is named and settled", "papers that disagree …", "what the click cannot settle …" |
| Settled is forgotten with the outcome; a file taken back stays settled | "they stay settled with the outcome …" |
| What the decision read outlives its paper | "a deleted paper leaves none of its values …" |
| Of several places the first change is shown; an earlier change in one place settles a later one in another | "a value that stands in several places is one line with its last change" |
| A row does not say that the file is handed off, says it where news stands first, or says it before the rest | `test_after_a_hand_off.py` "for work after the hand-off …", "news on a file handed off …" |
| A look counts by a day set ahead; one look is enough for good; the hand-off is no look; anybody's look counts; news counts as work | the same file, "for work after the hand-off …", "a look counts by the real day …", "news on a file handed off …" |
| A file just given is news like any other; news does not stand first; the oldest stands first | `test_what_comes_back.py` "the newest comes first …" |
| Above the button, or below the hand-off, something is left out where an email is hidden from the reader | `test_settled_by_a_hand_off.py` "a value that stands in several places …", by asking both ways |
| The follow-up lock is taken before that of the files | `test_what_comes_back.py` "switching on ends a check left behind …", with and without `SEND_AGAIN=1` |
| **Web** | |
| "Next" goes to the queue first; the value or the documents stay after they were followed; the link stands twice | `first-card.test.tsx` "leads to what came back …" |
| The documents are not the first step, wait for the rest of the page, are hidden when the findings failed, or come again after the click | `first-card.test.tsx` "documents that came in" |
| No "Next" on a file still arriving, or "Next" where nothing is left to do; the row's link stays after the click | the same |
| No way back from Files after a hand-off; "Next" at every topic of such a file; a stranger, or nobody's file, is led back | `next-step.test.ts` |
| A value that was taken off is led to; the way names the value wrongly | `open-file.test.tsx` |
| "0 not started yet"; "0 handed off"; the first in the list is called the newest | `NeedsYou.test.tsx` |
| The end of a check leads away from its page; all news leads to the page it is read on; the line is missing on the check's own page | `index.test.tsx`, `ai-check.test.tsx` |
| "Next" goes back to such a file all day, never leads to its work, leads to one without work, or passes over one that waits on somebody besides | `NeedsYou.test.tsx` "where Next stands", "never leads back …" |
| No way back from the pages of the work; a page is offered again after the visit; a reason the file does not have is named; the wrong order; looked at counts as done | `next-step.test.ts` "after a hand-off …"; `first-card.test.tsx` "with work on it" |
| The click is not kept; the day after it is still known; done for now before the list has answered, from an answer before the hand-off, or where the list cannot be read; settled work is named; somebody else's work is named; the wait opens at the top of its page | `first-card.test.tsx` "with work on it" |
| The line lies over the page's end again (`absolute`) | `needs-you.spec.ts` "documents that come in during a review …" |
| The line stands below "Next" and not above it | the same file, "what comes in while its file is in front …" |
| The warnings are not said after the click; what stays is counted among them | `decide.test.tsx` "a hand-off says that it settled 2 warnings" |
| No warnings above the button; one long list; the old lines stand at the top too; one in the plural; promised to who may only read | `handoff.test.tsx` |
| What was settled, or changed since, is not listed afterwards; two equal lines share one key | `handoff.test.tsx` "says afterwards …" |
| The score is said to be worked out again; the rating system is not named, after a correction or in the bar; a corrected value is not opened, or that of another record is; no way back; a stranger is led back | `Review.test.tsx` "on a file that is handed off" |
| A settled conflict is still to be checked | `index.test.tsx` "lists a conflict that a hand-off settled, …" |
| One of the four pages does not ask | AC9 |

### What a coder can get wrong

1. **Writing the lines above the button into the log.** They hold values. `entry()` is there to leave them out.
2. **Calling every warning of a kind settled.** A second loss run that is not by line, come after the hand-off, was not settled by it. The digest tells them apart; take it from the words before the date is added.
3. **Asking for `notes.of` in the list of files.** It reads the log. The list uses `counted`.
4. **Taking the insured's name from the flag.** The reader may not be allowed to know it.
5. **Leaving settled warnings out of "Conflicts".** The card then says that no values disagree.
6. **A field of the answer that the web types do not name.** `test_web_contract.py` fails; it belongs to the quick checks.
7. **Made-up servers in web tests without `warnings`:** 37 tests failed that way in the draft before the fixtures had it.
8. **Taking the step off when the page is shown instead of when the link is followed.** Then who is called away before the click never sees it again. Only the click counts.
9. **Putting "Next" at "Overview" on every topic of a handed-off file.** Then a file that is done leads round itself. Only the four pages its steps lead to need it (R15).
10. **Giving a page a margin for the line.** The line's height differs from phone to laptop and goes with it; the flow of the bar gives the room.
11. **Reading `changed` as one change.** It is a list, and it can be missing on a warning from before the first change.
12. **In a browser test, measuring the bar and not the line in it.** Around something that floats the bar has no height, and the test passes while the line covers the page.
13. **In a browser test, looking for the row under a resting pointer.** The list waits while the pointer is on it. Move the pointer away first.

14. **Taking the file's own mark "Follow-up ready to copy" for the box.** It also stands for a follow-up the hand-off settled. Only the list knows the difference.
15. **Asking for the list once more after copying a follow-up.** The frame does it after every click; a second request makes "asks again when the request settles" in `AppShell.test.tsx` fail.
16. **Comparing a look with `clock.today`.** Where "today" was moved ahead, no look ever counts (KTD11).
17. **Testing a list or a count only as the local app asks.** See "Behind an installed sign-in too". And a test for it needs an email somebody else uploaded: without one it is green whatever the code does.
18. **Working out on a page what the hand-off settled.** It is in the marks (KTD14).

### Before and after, to slide

Before is the first change alone. Same book, theme and windows as there, signed in as Priya Venkataraman.

| | Page | Width | Clicks | What the pair shows |
|---|---|---|---|---|
| N3-1-1440 | "Endorsements, hand-off" before the click | 1440 | on a file in review correct the SIC code; open the topic; "Go to the hand-off" | the warning at the button, with both values |
| N3-2-390 | The same | 390 | the same | on a phone |
| N3-3-1440 | The overview after the click | 1440 | "Hand off ready for rating" | "Warnings: before 1, now 0" |
| N3-4-1440 | Activity | 1440 | topic "Activity" | the entry names what was settled |
| N3-5-1440 | The file after a colleague's change | 1440 | as Constance Achterberg change the SIC code; as Priya "Next" in the queue | the next step and where "Next" leads |
| N3-6-1440 | The value | 1440 | "Check the value and its source" | the value is open, "Next" leads back |
| N3-7-1440 | "Hand-off" afterwards | 1440 | the topic again | "Changed since" and "Settled with it" |
| N3-8-1440 | A clearance flag at the button | 1440 | on another file in review enter the tax ID of one that was received before it; the topic | the flag stands first and stays open |
| N3-9-1440 | A file in review, papers came | 1440 | save the broker's answer with two papers onto it, as a colleague; open the file from the queue | "Start here" with **Open the documents**; before, the file's own step, and the link in the row |
| N3-10-390 | The same | 390 | the same | on a phone, with the bar |
| N3-11-1440 | Files of a handed-off file | 1440 | papers come after the hand-off; the file; "Open the documents" | "Next" at "Overview"; before, nowhere |
| N3-12-390 | A file still arriving | 390 | the answer comes before clearance; open the file | "Next" at the link in the row |
| N3-13-1440 | The values page, scrolled to its end | 1440 | open it; the answer comes meanwhile; scroll down | the last value stands free above the line |
| N3-14-390 | "AI check", scrolled to its end | 390 | another topic's news comes while it is open; scroll down | the last link stands free |
| N3-15-1440 | The list | 1440 | a colleague gives Priya a file while another is effective soon | before, the new file stands on top; after, both stand by date |
| N3-16-1440 | The list, a handed-off file with work | 1440 | hand a file off; as a colleague let it wait on Priya | "Also: handed off on …" |
| N3-17-1440 | The same file | 1440 | open it | "This file waits on you. …" with **Manage the wait**; before, "This file is done for now" |
| N3-18-390 | The same | 390 | the same | on a phone, with the bar |
| N3-19-1440 | Findings of that file, and the file after it | 1440 | "Manage the wait"; "Overview" | "Next" at "Overview"; then "This file stays in “Needs you”" (only after) |

Pictures without a pair: N3-1, N3-5, N3-9 and N3-17 in the dark theme.

### What only a person in a browser can judge

1. Is it clear before the click what handing off does to the warnings?
2. With five warnings and a flag: is the button still found at once?
3. "Settled with it: SIC code changed after triage" without the numbers: is that enough?
4. After a colleague's change: is it clear that the rating system has to be looked at?
5. A handed-off file that stays in "Needs you": is once a day right for "Next"?
6. After "Open the documents": is it clear on Files which papers are new, and that the way on is "Overview"?

---

## For the owner before the merge

- **New on screen:** the warnings directly above "Hand off ready for rating", with the sentence that handing off settles them; "Settled with it" and "Changed since" below the hand-off; a new next step when something came back.
- **"Next" leads once to papers that came in,** on every file, before the file's own step. After one click it goes on as before.
- **A file somebody gives an underwriter stands with their work, by effective date,** and no longer above work that is overdue.
- **Activity names the warnings that were settled, without the old and the new value.** An entry of the log cannot lose a single word later, when somebody deletes the email the value came with.
- **An open clearance flag is now named above the button.** The hand-off is still possible. Whether it should be is an open question.
- **A handed-off file that needs somebody after all** says so in the list ("handed off on Dec 28") and names the work on its page, where it said "This file is done for now". "Next" leads there once a day until the work is settled. A file with a confirmed sanctions match comes up that way every day until its outcome is recorded, because nobody can decide a match after the hand-off.
- **After a correction on a handed-off file** the page says that the score is not worked out again.
- **No migration, no new permission, no new library, no paid call.**

## Definition of Done

- AC1 to AC27 hold, and every slip was seen to fail its named check.
- Only the existing tests named above changed, in the way described.
- All checks of the Verification Contract pass; what was not run is named in the report. Three runs on GitHub are green.
- The documents, the manual and `AGENTS.md` say what the app does.
- The document review of this plan was left out, as the coordinator ordered.
- **Undo:** revert the pull request. The first change stays complete: a hand-off still settles, only the pages do not say so, and "Next" leads past new papers. The entries written meanwhile keep their list; nothing else reads it.

## Sources

- The owner's decision of 31 December 2026; the designer's words for the hand-off, points B and C, for the five additions, and for a handed-off file that needs somebody after all.
- `docs/contracts/depth.md`, section 15; `docs/plan.md` section 14, points 81, 82 and 85.
- The draft patch, held by the coordinator.
