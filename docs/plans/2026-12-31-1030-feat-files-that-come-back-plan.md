---
title: A file comes back when something happens, and rests once it is handed off - Plan
type: feat
date: 2026-12-31
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# A file comes back when something happens, and rests once it is handed off - Plan

This is the second part of "Needs you" and the first of two changes. **Base:** `main` at `ded158e8286c9781d232829b4700d4011775e188`, which holds the change "requests to the broker that end" (`docs/plans/2026-12-31-0430-fix-requests-that-end-plan.md`). Right after it comes the second change, "What a hand-off settles". Its plan comes in with it, as `docs/plans/2026-12-31-1100-fix-what-a-hand-off-settles-plan.md`.

## Goal Capsule

- **Objective:** Two things. An underwriter hands something to a broker or to the AI check and works on another file; when the answer is there, the first file comes back by itself, with the reason. And a file that is handed off stays away: whoever only follows "Next" gets from one handed-off file to the next open one, never back to a finished file, also when a value was corrected just before the hand-off.
- **Means:** The workbench already records when a wait ended, when a person opened a file, when one was assigned or triaged, and when a file reached its stage. The brief's rule now reads these too (KTD1, KTD2). No new table, no migration.
- **Authority:** `AGENTS.md`, then this plan. The owner decided on 29 December 2026 that files appear when they need attention and that the list and the number may change during the day; there is still no pop-up, no sound and no email. On 31 December 2026 the owner agreed that a hand-off settles the warnings that stood before it. The words on the screen are the designer's and are final.
- **Draft:** The coordinator hands over a patch with code and tests, that applies on the base as it is. It was built and run outside the checkout on commit `960ffef3`, which has the same app code as the base: since then only documents and one line of a page test came in. The figures below come from it. The coder reads it against this plan; where they differ, the plan counts. The documents, the manual and its pictures are not in it.
- **Stop conditions:** Stop and report when a word on the screen would have to differ from this plan, when a migration, a new permission or a new library seems necessary, when an existing test other than those under "Existing tests" has to change, when the number of queries for one answer grows with the number of files, or when the build passes 780 added lines of app code, comments included. Repairs from the review may add up to 40 lines more, 820 in all; stop there again. If it gets tight, "one request for one click" (R18) or the order under "Moving" (R22) go to the second change, not the rule of the hand-off or its tests.
- **Execution profile:** One pull request, one commit per unit in the order below.

---

## Product Contract

### Summary

Nine things bring a file to its underwriter: the broker replied, another email arrived for it, the AI check is done, a part of the check is missing, the whole check failed, their own file is ready for a decision, it lacks information for one, somebody gave them the file, or somebody changed a value on it after its hand-off. Each stands on top of "Needs you" with the word "New" until the file is opened. A hand-off settles everything that called before it. After it only what begins later brings the file back.

### Problem Frame

- Today the list says which dates are due, but not that something arrived. A broker's answer even moves a file out of "Waiting on others" into the folded "Moving".
- A broker often writes without being asked. Updated loss runs then lie on a file and nobody says so.
- An AI check takes minutes. Whoever starts it waits beside it or forgets it.
- **The loop.** The SIC code of a file was corrected and the file handed off eleven seconds later. The file said "This file is done for now. The next one is in your work queue." The queue showed the same file first, "2 items need attention", with "Next" on it. The warnings were from before the hand-off. A follow-up that is due, a loss run that is not by line, or a class code outside the table does the same.

### Requirements

**What brings a file back**

- R1. The broker's answer to a wait. News.
- R2. The end of an AI check in review. News when it is done. When a part is missing it is news and also work: it stays after the opening, until another check starts or the review ends.
- R3. The person's own file has been triaged for the first time: "Ready for your decision", or "Information is missing" when there is no score for want of it. News. Only where the file was theirs before the triage, by a person's hand.
- R4. Somebody else, or the assignment rule, gave the person a file. News. It stays until they open it, or until "Nothing has moved" says more.
- R5. Only what happened after the person's last look counts, and nothing from before the file was theirs. Another person's look takes nothing away.
- R6. An answer counts from when its documents have been read, not from when the email came in.
- R7. An email added to a file later that nobody waited for. News. Not the email that started the file, and not for the person who uploaded, forwarded or sorted it: they know of it. To be named among those it was sent to is not enough. If an email ended a wait, only "Broker replied" is said of it. It counts from when it is on this file and its documents are read, as R6. Several are one piece of news.

**The hand-off**

- R8. A hand-off settles what called before it: items needing attention, a date that has passed, a wait on the underwriter, a follow-up that is due, two follow-ups without a reply, and all news. On no later day do they call again.
- R9. After it a file comes back only through what begins later: the news of R1 and R7, a date that passes after it, a wait on the underwriter begun after it, a follow-up that falls due after it, and R10. Whatever brings it back counts by **its own time**.
- R10. A value a decision read, changed after the hand-off by somebody else or by a document: "Changed since the hand-off". News: it leaves when the file is opened. Each value once, however many decisions read it. The same value corrected before and again after the hand-off counts. The underwriter's own change brings nothing back. If the value goes back to what it was, the row leaves by itself.
- R11. A possible sanctions match is never silenced by a hand-off.
- R12. A file taken back from the hand-off counts its warnings again as before, and a second hand-off settles by its own time.
- R13. "Next" never stands on a handed-off file unless something new brought it to "Needs you". If all files are handed off, it stands on nothing.

**Where it shows**

- R14. "Needs you" begins with what is new, the newest on top; files given to the person come after the other news. On one file an email nobody waited for comes after any other news, so that it hides no failed check. A changed value comes before the other news of its file. Then the work, by effective date as before.
- R15. A file whose check runs stands first under "Waiting on others", and the folded line counts the checks.
- R16. The tab of a file that is open but not in front says what came back on it, or that its check runs. The name may shorten, the reason may not.
- R17. The number in the menu fades in once when it rises.
- R18. One click asks for the number once, not twice, also where the page itself asks for the lists again.
- R19. On the file itself, the row that says what a click changed also says what came back: the reply, an email, a changed value. It says so once, to its underwriter, with a link to the documents.
- R20. While a check runs, its file says to whom the result comes back.
- R21. No figure of an expiring premium stands in the row or in the warning. A value whose email was deleted is not repeated.
- R22. Under "Moving" files not started stand first and those handed off last; the folded line counts both.

**What counts as opened**

- R23. A file counts as opened when it is in front in a visible window. A window in the background opens nothing.
- R24. What comes back while the file is in front of its underwriter is seen at once. The file is then read again, so it never shows old values beside the news.

**While the list is in use**

- R25. As before no row moves. The line above says what changed and the button is named after it. The rows also keep their place when that sentence is longer than a line. A screen reader hears it, also where the list has moved by itself.
- R26. While a check of the person runs, every page asks every 10 seconds instead of 30.

### Which warnings can come up for the first time after a hand-off

Everything that calls today, one by one. "Comes back" means by its own time, never by the time of the hand-off.

| Warning | Can it begin after the hand-off? | Then |
|---|---|---|
| A value a decision read has changed; a value read again | Yes: by a colleague, a document that comes later, a reading that failed before and is repeated, a deleted email | "Changed since the hand-off", by the time of the change |
| Possible sanctions match | No. Screening runs from "extracted" to "in review", and an open match refuses the hand-off | It counts all the same, whatever was handed off and when (R11). Tested, so that it still holds if screening ever runs later |
| Clearance flag because another broker sends the same company in | It is raised on the **new** file and decided there | Nothing on this file, as today |
| Clearance lapsed or revoked | It refuses the hand-off; after it nobody can act on it | As today |
| Papers that disagree, a loss run not by line, a class code not in the table, a broker's office or retailer not matched | Only with a new paper. A paper reaches a file only with an email, also when an assistant saves it from their own mailbox and uploads it on Intake | "Email arrived" or "Broker replied", unless the underwriter uploaded, forwarded or sorted it. The warning itself stands on the file |
| Hazard grade out of date after an address changed | Only through the changed address | "Changed since the hand-off", for the address |
| Rows added or removed, for example a building | No: only up to "in review" | – |
| Red flag not confirmed | No: it calls only when triaged or in review | – |
| No longer qualifies; a step after a change did not finish | Only through a changed value | "Changed since the hand-off", for the value |
| Triage or endorsements wait; a recommendation without a line | No: those steps do not run after the hand-off | – |
| Premium unclear, lines assumed | From the first email; else through a deleted email | "Changed since the hand-off", if a value went with it |
| A date passes; a wait on the underwriter; a follow-up falls due; two follow-ups without a reply | Yes | In their usual words, only if the date passes, the wait begins or the follow-up falls due after the hand-off (KTD5) |
| Effective soon; nothing has moved | No: they end with "in review" | – |

New or different wording of an old warning brings nothing back.

### Words on the screen

The list. News has "New" beside the reason, and the reason in weight 600.

| Mark | Reason | Second line |
|---|---|---|
| none | Broker replied | "You waited for loss runs · 4 documents arrived · 3 minutes ago"; "… · 1 document arrived · …"; "… · an answer without a document · …" |
| none | Email arrived | "With 2 documents · 20 minutes ago"; "No document for this file · …", when it brought none or they went to another file |
| none | 2 emails arrived | "With 3 documents · 20 minutes ago": all since the last opening, the time of the newest |
| none | AI check done | "Score 50, now 35 · just now"; "Score still 50"; "Score now 50" (there was none); "The guide still suggests declining"; "No score yet: information is missing". Behind it, where it is so: "· the summary could not be written" |
| octagon | AI check not complete | "The property agent failed · the score of 50 stays preliminary · just now"; "The property agent reached its limit of $3.00 · …"; several: "The property agent failed and the check against the playbook failed · …" |
| octagon | AI check failed | "The score of 50 stays preliminary · just now". Every part failed. Without a score only the time |
| none | Ready for your decision | "Cleared and scored · 10 minutes ago" |
| none | Information is missing | "Not known yet: total insured value, construction and 2 more · 10 minutes ago". At most two names |
| none | Assigned to you | "By Constance Achterberg · 2 hours ago"; "By the assignment rule · …" |
| none | Changed since the hand-off | "SIC code 5812, now 1711 · by Constance Achterberg · 3 minutes ago"; "… · by a document · …"; several: "SIC code and 2 more values · by …", the newest first |
| none | Nothing has moved | as before, and for a file never opened: "For 5 working days · you have not opened it yet" |

- A check somebody else started: "… · started by [name] · just now".
- The times: "just now", "3 minutes ago", "2 hours ago", "yesterday", then "Dec 26".
- After "Also:": "the broker replied", "an email arrived", "2 emails arrived", "the AI check is done", "the AI check failed", "the AI check is not complete", and "AI check running" with its dots.
- A value reads as a person writes it: "$1,250,000", "Feb 1, 2027", "yes", "unknown". An expiring premium: "Expiring premium one figure, now another". One whose email was deleted: "a deleted value".

| Where | Words |
|---|---|
| Above the list | "News leaves when you open the file. Work leaves when it is done." It takes the place of the sentence about the order |
| One file came back while the list stands still | "**Emberton Climate Services LLC** is back: Broker replied, you waited for loss runs, 4 documents arrived." **Show it** |
| Several | "**2 files are back.** The newest: [insured], AI check failed." **Show them** |
| Files left | "[Insured] no longer needs you." · "2 files no longer need you." **Update the list** |
| Something else changed | "The list has changed." **Update the list** |
| Folded | "**Waiting on others** 2 · ●●● 1 AI check running · Nothing for you to do. A file comes up above as soon as it needs you, for example when its date passes." The last sentence is the one on `main` |
| A file whose check runs | "●●● AI check running", below it "Started by you 2 minutes ago" or "Started by [name] 2 minutes ago" |
| Folded | "**Moving** 5 · In hand, nothing due. 2 not started yet, 3 handed off." Without any handed off: "… 4 not started yet." |
| Nothing needs the reader | "**None of your files needs you right now.** A file comes up here when the broker replies or another email arrives, when an AI check ends, when a date passes or is close, or when nothing has moved for 5 working days." Then "You could start with …" or "You could go on with …" and "Next" on that file, never on one handed off |
| The rest waits or is handed off | "2 of your files are waiting on others, 3 handed off." |
| All are handed off | "**All 5 of your files are handed off.** Nothing to do right now. One comes back here when the broker replies, another email arrives or a value on it changes. When you know an outcome, record it on the file under Outcomes." One: "**Your one file is handed off.** Nothing to do right now. It comes back here when …" |
| On a tab | "Broker replied", "AI check done" and so on with the waiting mark, a failed or incomplete check with its octagon; "●●● AI check running" |
| On the file, once | "What changed: The broker replied. 4 documents arrived. **Open the documents**" · "The broker replied without a document." · "An email arrived with 2 documents. **Open the documents**" · "An email arrived. It has no document for this file." · "2 emails arrived with 3 documents. **Open the documents**" · "SIC code: ~~5812~~ **1711**, changed by Constance Achterberg after the hand-off." Several stand one after the other: values, the answer, other emails |
| AI check runs, for the file's underwriter | "Running. You can go on working here or open another file. This one comes back in “Needs you” when the check is done." |
| For everybody else | "Running. You can go on working here or leave this file. The result comes back to [underwriter]." |
| Nobody has the file, or "File status and follow-ups" is off | "Running. You can go on working here or leave this file. The check goes on." |

### Acceptance

| | Check | Held by |
|---|---|---|
| AC1 | Value corrected, handed off, only "Next" clicked: the next file opens, never the same one | `needs-you.spec.ts` "Next leads from a hand-off to the next file, also after a value was corrected just before it" |
| AC2 | The same with a request that is due, a date of the day and a wait on the person; also on every later day | `test_after_a_hand_off.py` "what called before the hand-off calls no more" |
| AC3 | What begins later calls: a date, a wait, a follow-up | "what begins after the hand-off calls" (3), "a follow-up that waited for the broker's day …", "two follow-ups without a reply …" |
| AC4 | A value changed later comes back once, by its own time, also after a correction before the hand-off; the person's own change does not | "a value somebody else changes after it comes back once", "their own change after it brings nothing back", "a value set back leaves" |
| AC5 | A possible sanctions match calls whatever was handed off | "a possible sanctions match calls …" |
| AC6 | Taken back, it counts as before; the next hand-off settles by its own time | "a file taken back counts as before …" |
| AC7 | A paper that a colleague saves on a handed-off file comes back, the person's own does not | "an email a colleague saves on it comes back and its own does not" |
| AC8 | The list, the brief and the manager's count say the same after a hand-off | `Desk.says()`, used by every test of that file that asks where the file stands |
| AC9 | Each reason has its words | `test_what_comes_back.py`; for a changed value `test_after_a_hand_off.py` |
| AC10 | The queue and the file say the same of a check | `test_ai_check.py` "the queue says how a check ended as the file does" |
| AC11 | News leaves with the opening, by its underwriter alone; work stays | "the broker's answer is news until the file is opened", "how the last AI check ended" |
| AC12 | The order of R14 | "the newest comes first, a file given to them after, and then the work" |
| AC13 | More files do not mean more queries | `test_needs_you.py` "more files ask the database no more often" |
| AC14 | A visible window opens a file, a hidden one does not; old values do not stand beside news | `open-file.test.tsx` "opening a file" |
| AC15 | An email nobody waited for is news to its underwriter, once, and not to who brought it; one that lay in Intake is not lost | "an email …" (6) and "the email that started the file is no news" in `test_what_comes_back.py` |
| AC16 | From the broker's email to the tab, the file and the list, in a browser; no row moves at 768 pixels | `needs-you.spec.ts` "a broker's answer is said wherever its underwriter is, …" |
| AC17 | "Next" stands on no handed-off file | `NeedsYou.test.tsx` "never leads back to a file that is handed off" |

The requirements that no line above names are held by:

- R15: `test_what_comes_back.py` "a check at work waits …" and "the newest comes first, …"; `NeedsYou.test.tsx` "says which checks run, …".
- R16: `layout.test.tsx` "says of the files behind the one in front what came back, …".
- R17, R18, R26: `AppShell.test.tsx` "lets the number fade in …", "asks once for one click, …", "asks three times as often …".
- R19: `open-file.test.tsx` "says at the top …" (3); `results.test.tsx` "leads from the broker's reply to the documents it brought".
- R20: `ai-check.test.ts` "where the result of a running check turns up".
- R21: `test_after_a_hand_off.py` "the row and the note give no figure …" and "a deleted paper leaves nothing …".
- R22: `test_needs_you.py` "where the others stand"; `NeedsYou.test.tsx` "never leads back …", for the count.
- R25, for a screen reader: `NeedsYou.test.tsx` "the list while it is in use".

### Scope Boundaries

**In the second change:** the warnings above the hand-off button and what the log keeps of them; "Next" from the news of a handed-off file to its value or its documents; the words of a correction after a hand-off; four pages that wait for work in the background. Until then the pages of a handed-off file stay as they are: its warnings still read as open there, and call nobody.

**Left out, because an ordinary office does not meet it, or hardly ever:**

- A delivery from another program to a handed-off file. A delivery opens a file of its own.
- New wording of an old warning.
- Taking a file back from the hand-off: the program has no button for it. The rule and its test are there (R12), a way back is not.
- A part of the check is run again and fails, while its earlier result still counts. The list says "AI check done", as the file does. The file names the part.
- The email that brought the answer was deleted before the person looked. The list then says only "Broker replied" and the time.
- The result of an underwriter agent that waits to be released.

**Not planned:** a pop-up, a sound or an email; "seen" marks per topic of a file; the same for a manager's team.

**A question for the owner, not part of either change:** whether an open clearance flag should hold the hand-off.

### Known, and left as it is

- A follow-up that was due before the hand-off and was not copied is afterwards shown only on the file ("Follow-up ready to copy" in its menu).
- The row leaves when the file is opened. Whoever opens it and forgets is not reminded.
- A value that changes twice after the hand-off is named with the value before the last change.
- A value of the same name on several premises or buildings is one line, as its warning always was.
- Only values a decision read come back. A changed phone number does not, as today.
- An email without any document that the workbench sorts by itself counts from its arrival, for nothing on the file keeps the later moment. Whoever opens the file in the seconds in between gets no news of it. An email with a document, and one a person sorts, are not affected.
- A colleague ends a wait by hand: the file moves to "Moving" and nobody is told.
- An answer already on its way at the moment of a click can keep the number old until the next one, at most 30 seconds later (R18).
- **The first day on a copy that is already in use.** Files that were given to somebody and never opened by them now say so once, each until its first opening. In a copy where people work, the files they have opened are recorded already and do not come up. The seed step of U6 changes only new copies.
- **Files handed off before this change** leave "Needs you" on the first day, since the time of their hand-off is known. A value changed on them before this change brings no row, for the warning does not say when it was.
- A file counts as opened from any of its pages, also from the page that compares values with their source.
- The time on a row goes on every half minute, not every second.

---

## Planning Contract

### Taken over from "requests to the broker that end"

| What that change already does | What fell away here |
|---|---|
| Which items count as needing attention is worked out when read (`app/intake/notes.py`) | An own count, and an own part for settled items |
| A follow-up counts only while a step is due and the contact is not held | Own checks for it |
| "To work" and what counts as work | An own query for the day of the assignment; the event is read once, with the others |
| Red flags to confirm in the one rule | An own part for them |
| The words of the folded "Waiting on others" | The designer's earlier sentence for it |

Also gone: the waiting mark before each reason. In a list where every row waits on the reader it said nothing; only a failure keeps its octagon.

### Decisions

- **KTD1. Nothing new is recorded about news.** `app/tick/returned.py` reads, for all files of a person, the last event of each kind that is there already: the end of a wait and who ended it, the opening, the assignment, the triage. It reads which emails were added later, and the state of a check from the check. A table of messages would have to be kept true against all of these, and a migration belongs to a contract step.
- **KTD2. The time of the hand-off is `submission.stage_entered_at`.** It is on the row the list already reads, so 700 files cost nothing more, and no old file has to be brought up to date. Taking a file back and handing it off again moves it, which gives R12.
- **KTD3. Times are compared, never sentences.** A warning reads the same when its value changes again. So the warning about a changed value now keeps the last change: when, by whom, which value, from what to what. That is one more key in the JSON it already has. A later change replaces it.
- **KTD4. News counts from the latest of three moments:** the underwriter's last opening, the last assignment, and the hand-off.
- **KTD5. A date, a wait and a follow-up are compared with the hand-off one by one.** A date of the day of the hand-off or later calls when it passes. A follow-up counts from the day it fell due, not from the day of the request; if the broker's own date held it back, from the day after that date.
- **KTD6. A sanctions match is exempt by its kind,** not by its time. The two are different rules, and only the first cannot be got wrong by a clock.
- **KTD7. An answer counts from when its documents were read.** Intake ends the wait when it places the email, then reads the documents, and saves everything together at the end. With a real model that takes minutes. A file opened in between would have shown nothing and still would have used up the news. The first reading counts, so reading one again brings nothing back. When an email was put on the file stands in the file's own part of the activity log. Read only that part: the whole log has no index for it.
- **KTD8. The queue takes the check's own word.** Whether something is missing is the check's `gap`, the same the file shows. A failed summary alone leaves nothing missing. "Failed" only if every part of every check on the file failed.
- **KTD9. The brief and the manager's count get the same marks,** since it is one rule. At 06:00 the brief also names files given to somebody and not opened, checks that ended, and values changed since a hand-off.
- **KTD10. Opening a file answers.** `POST /submissions/{id}/opened` said nothing until now. It now says what was new to this person, so that the file can say it once. Only its underwriter gets that answer, and only while the switch is on. What it records is unchanged.
- **KTD11. A file with news is read again on opening.** Its tab may hold what was read before the news. Without this the page said "The broker replied" above "Waiting on the broker for loss runs".
- **KTD12. A check that was left behind is ended by the list too.** If the server stopped during a check, the file ends it after 10 minutes when somebody opens it (`check.reap`). The list asks for the same, else it would say "running" for ever. It is the only thing a look at the list may write.
- **KTD13. A deleted email takes the value out of the warning.** When a person deletes an email, the warning about a value that went with it says "a deleted value" and who deleted it.
- **KTD14. The line lies over its place.** It covers the usual sentence and, on a small window, a part of the table's head. So its length moves nothing.
- **KTD15. One request for one click.** The shell asks for the number after every saved click. Where the page itself has asked already, that request is enough: `cancelRefetch: false`.
- **KTD16. The condition for the follow-ups a person may read names the organisation once, for all its parts.** Every caller filters by it as well, so no answer changes; the condition now also holds by itself.
- **KTD17. The sample book is opened.** Everybody has opened the files that are theirs but the last one received. Without it every file of a new copy says "Assigned to you".
- **KTD18. The dots stand on the line of their words.** `Working` sat two pixels low beside other text. Its look alone stays as it was.

### What it costs

One answer for 700 open files, 20 underwriters and 35 files each, measured in turns with the base on the same book: always 32 queries instead of 29, about 30 ms instead of 20 in the middle. The number of queries does not grow with the files. The hand-off adds nothing to it. Stop at 35 queries.

### Size

779 added and 139 removed lines of app code, comments included. New: `api/app/tick/returned.py`, 268 lines. The largest others, in added lines: `needs_you.py` 114, `NeedsYou.tsx` 79, `open-file.ts` 45, `decisions.py` 40, `standing.py` 38. **The draft leaves one line of room below the stop of 780, which holds for the build.** Repairs from the review may add up to 40 lines more, 820 in all.

### Other work on the same files

None is known. If something else reaches `main` first, look at `api/app/intake/notes.py` (`counted`), `api/app/tick/standing.py` (`file_entry`), `api/app/followups/steps.py`, `api/app/followups/records.py` and `api/tests/test_requests_that_end.py`.

---

## Implementation Units

### U1. The hand-off settles

**Files:** `api/app/intake/notes.py`, `api/app/tick/standing.py`, `api/app/followups/steps.py`, `api/app/followups/records.py`, `api/app/decisions.py`, `api/app/extraction/fields.py`, `api/app/intake/deletion.py`, `api/tests/test_after_a_hand_off.py` (new), `api/tests/test_follow_up_records.py`

- `notes.counted` gives a handed-off file only a sanctions match. `notes.of`, which the file's own pages read, stays as it is.
- `file_entry` compares a passed date, a wait on the person and a follow-up with the hand-off (KTD5). `steps.ItemStep.since` is the day a step fell due.
- `decisions._last_change` writes the last change into the warning: `at`, `user_id`, `by`, `label`, `field`, `subject_id`, `was`, `now`. `field` and `subject_id` are read only by the second change; they are written now, so that warnings from the time between the two are complete.
- `fields.words` says a value as a sentence names it. An expiring premium is never said.
- `deletion.py`: KTD13. `records.readable`: KTD16.
- **Tests:** AC2 to AC8, each on the list, the brief and the manager's count; R21; KTD16. AC4 to AC7 also read the words of a row (U3) or the answer of an opening (U4), so the new file is green as a whole only with U4.

### U2. What came back

**Files:** `api/app/tick/returned.py` (new), `api/app/tick/standing.py`, `api/tests/test_what_comes_back.py` (new), `api/tests/test_needs_you.py`, `api/tests/test_requests_that_end.py`

- `returned(db, organisation_id, files)` gives each file its marks, the running check and when it was assigned. Four queries for all files together: events with the score and the log's details, later emails with their documents, checks, and their runs.
- `file_entry` puts these marks first. "Nothing has moved" takes the place of a first look. A running check puts a file under "Waiting on others". The orders of R14, R15 and R22.

### U3. Its words

**Files:** `api/app/queue/needs_you.py`, `api/app/ai_check/check.py`, `api/tests/test_what_comes_back.py`, `api/tests/test_ai_check.py`

- The table above; `new`, `failed`, `running`, `at`; a check left behind is ended.

### U4. Opening a file

**Files:** `api/app/routers/unattended.py`, `api/app/tick/schemas.py`, `web/src/lib/open-file.ts`, `web/src/lib/what-changed.ts`, `web/src/lib/api/client.ts`, `web/src/lib/api/unattended.ts`, `web/src/pages/submission/results.tsx`, and their tests; `api/tests/test_depth_machinery.py`, `api/tests/test_needs_you.py` and `api/tests/test_requests_that_end.py` for the answer that is no longer empty

- The answer of KTD10; visible windows only; once more for what comes back in front; the row with its link.

### U5. The page, the tabs, the menu and the check's sentence

**Files:** `web/src/pages/NeedsYou.tsx`, `web/src/lib/needs-you.ts`, `web/src/lib/format.ts`, `web/src/components/AppShell.tsx`, `web/src/components/ui/marks.tsx`, `web/src/pages/submission/layout.tsx`, `web/src/lib/ai-check.ts`, `web/src/pages/submission/ai-check.tsx`, `web/src/lib/api/agent.ts`, `web/src/lib/api/submission.ts`, and their tests with `web/src/test/ai-check.ts` and `web/src/test/marks.ts` (new)

- `NeedsYou.tsx`: `handed` keeps "Next" off a handed-off file under "Moving".
- `AppShell.tsx`: KTD15, and above the subscription this comment, word for word:

```ts
// This hears a person's request end, not the job that the request may have started. A page
// that watches a job to its end asks for the number itself (`refresh` in
// `pages/submission/ai-check.tsx`); without that the number can be 30 seconds old.
```

### U6. The sample book and the browser tests

**Files:** `api/app/seed/brief.py`, `web/e2e/needs-you.spec.ts`, `web/e2e/ai-check.spec.ts`

- The openings of KTD17, written by the code that records a person's opening.
- "Next leads from a hand-off to the next file …" makes two files of its own, corrects the SIC code on one, hands it off and from there clicks only "Next". The queue then shows the other file and not this one, and "Next" opens a file that is not the one handed off. After that a colleague changes the value, and the file comes back once. It fails on the base.
- "A broker's answer is said wherever its underwriter is …" sends emails with an attachment, and an underwriting assistant ties each to the file. No model is asked.

### U7. The documents and the manual

- `docs/contracts/depth.md`: DP4 gets one sentence, "A file counts as opened when it is in front in a visible window; what its underwriter has not yet seen is worked out from this and from nothing else." Section 15: F3 the new marks, the running check, the rule of the hand-off (R8 to R12) and the table of warnings above; F5 what takes the place of "Assigned to you"; the last change in a warning. Section 5, `file_opened`: also when something comes back while the file is in front. Section 18: with the switch off, none of it is said.
- `docs/screens.md`: "Needs you" in section 2 with the words of this plan; in section 3 "What a click changed" for what came back, "The AI check" for the sentence of a running check, and "What comes next" for where "Next" stands when files are handed off; in section 12, under "The submission file, one topic at a time", the tabs of open files.
- `docs/plan.md`, section 14: point 35, "Where your files stand", gets the rule of the hand-off, since it counts files up to ready for rating; point 84, "Needs you in the work queue", stays; one new point after it holds both decisions of the owner and the kinds left out.
- `AGENTS.md`: the point of the first part gets two sentences more: "What came back is worked out in `app/tick/returned.py` from events that exist; do not store a second record of it. After a hand-off a warning, a date or a follow-up calls only by a time of its own that is later (`submission.stage_entered_at`); a possible sanctions match always calls."
- The manual: the underwriter's page on the queue and the page on the AI check, with new pictures.

---

## Verification Contract

```sh
uv run pytest -n 2 --dist loadfile api/tests/test_after_a_hand_off.py api/tests/test_what_comes_back.py api/tests/test_needs_you.py api/tests/test_requests_that_end.py api/tests/test_follow_up_records.py api/tests/test_after_a_deletion.py api/tests/test_ai_check.py api/tests/test_standing.py api/tests/test_standing_switch.py api/tests/test_depth_machinery.py api/tests/test_seed.py api/tests/test_web_contract.py api/tests/test_module_boundaries.py api/tests/access
SEND_AGAIN=1 uv run pytest -n 2 --dist loadfile api/tests/test_after_a_hand_off.py api/tests/test_what_comes_back.py api/tests/test_needs_you.py api/tests/test_ai_check.py api/tests/test_depth_machinery.py
cd web && pnpm typecheck && pnpm lint && pnpm test
bash scripts/ci/browser-tests.sh 1/2   # then 2/2, as on a pull request; all in one go is red on 31 December, see below
PART=1/3 uv run pytest -n 2 --dist loadfile   # then 2/3 and 3/3, as on a pull request
PART=1/3 bash scripts/ci/another-day.sh 2026-12-31T20:30   # all three parts, and 2026-12-19T20:30: as on a pull request
make check
```

**`test_module_boundaries.py` belongs to the quick checks:** `ai_check.check` loads the queue, which loads the rule, which loads `returned.py`. The one import back stands inside the function that needs it.

**Look at how the Python run ends, not only at the tests.** Every whole run and every part of one also takes the closer look. A run in which each test passes can still end red, with a line under "closer look" such as "6 on the list are gone". This change adds no place to `api/tests/closer_look/old_places.txt` and takes none away. If a run says otherwise, find the reason first; do not only write the list anew.

**New browser tests:** three green runs on GitHub before the merge.

**On 31 December one browser test is red when all of them run in one go on one stack, with this change and without it:** `web/e2e/portfolio.spec.ts`, "the views, and a count followed through to the queue", with "no target" twenty times.

- **Why:** the files run in the order of their names, on one database. `depth-machinery.spec.ts` moves the workbench's day on to the next working day, which on 31 December is in 2027, and the day stays there. `portfolio.spec.ts` comes later and looks for the targets of that year, but the sample book has targets for its own year only.
- **Which way of running is red:** `bash scripts/ci/browser-tests.sh` without a half, and `pnpm test:e2e` on a stack whose day can be moved. On GitHub only the job "Browser tests on Azure" runs them so, and it is no part of a pull request.
- **The halves are green.** Each half fills a database of its own. `depth-machinery.spec.ts` is in `1/2` and `portfolio.spec.ts` in `2/2`, also with the two new tests of this change. On 31 December all 188 tests passed on `main` in halves, on GitHub and in our own runs, before and after the last update of the documents.
- **So a red `portfolio.spec.ts` on a pull request is a real finding,** on 31 December too.

In one go it passes again in January. Do not repair it here.

### Tests that fail today

- `api/tests/test_after_a_hand_off.py`: all but "a value set back leaves", which holds a limit of the rule.
- `api/tests/test_what_comes_back.py`: all but "a wait a person ended is no news" and "the email that started the file is no news", which hold a limit.
- `api/tests/test_follow_up_records.py`: "only its own organisation reads a follow-up that was removed", asked of the condition alone.
- `api/tests/test_ai_check.py`: "the queue says how a check ended as the file does".
- `web/src/pages/NeedsYou.test.tsx`: "never leads back to a file that is handed off", "says that … is handed off, and Next stands nowhere" (one, all), "tells those that wait from those handed off", "what came back and what the workbench is doing".
- `web/src/lib/open-file.test.tsx`: "opening a file". `web/src/lib/format.test.ts`: "ago". `web/src/lib/ai-check.test.ts`: "where the result of a running check turns up".
- `web/src/pages/submission/layout.test.tsx`: "says of the files behind the one in front what came back, …". `web/src/pages/submission/results.test.tsx`: "leads from the broker's reply to the documents it brought".
- `web/src/components/AppShell.test.tsx`: "asks three times as often …", "lets the number fade in …", "asks once for one click, …".
- `web/e2e/needs-you.spec.ts`: "a file is new until it is opened, …", "a broker's answer is said wherever …", "Next leads from a hand-off to the next file, …".

### Existing tests

| Test | What changes, and why |
|---|---|
| `api/tests/test_requests_that_end.py`, four places | three open the file first, so that it is not new; one expected an empty answer from an opening (204) |
| `api/tests/test_needs_you.py` | its helper opens the files it gives, so that they are not new; "where the others stand" expects a handed-off file last; one place expected an empty answer from an opening (204) |
| `api/tests/test_depth_machinery.py`, "opening a file is an event and moves nothing", one line | it expected an empty answer (204). The opening now answers what is new to the person (KTD10) |
| `web/e2e/needs-you.spec.ts`, first test | a file somebody gives is now new. The test says so and opens it, then goes on as before. The helper that makes a file no longer signs in, so the last test does it itself |
| `web/e2e/ai-check.spec.ts`, two sentences; `web/src/pages/submission/ai-check.test.tsx`, `web/src/lib/ai-check.test.ts` | "Running. You can go on working." is now the sentence of the table |
| `web/src/pages/NeedsYou.test.tsx` | the words of the line, of the folded groups and of the box when nothing is due |
| `web/src/lib/open-file.test.tsx`, `web/src/pages/submission/layout.test.tsx`, `web/src/components/AppShell.test.tsx`, and the made-up check in `web/src/test/ai-check.ts` | the made-up answers also say what is new, whether a check runs, or to whom it comes back |

### Slips to try

Make each one, see the named test fail, take it back. All were tried on the draft, and each was caught by a test, not by an error while preparing one.

| Slip | Caught by |
|---|---|
| **The hand-off** | `test_after_a_hand_off.py` |
| It settles no item, no date, no wait, no follow-up, or no news | "what called before the hand-off calls no more" |
| It silences what begins later: a date, a wait, a follow-up, a second follow-up without a reply | "what begins after the hand-off calls", "two follow-ups without a reply …" |
| A follow-up counts from the request; the broker's own date is forgotten | the same, "a follow-up that waited for the broker's day …" |
| It silences a sanctions match | "a possible sanctions match calls …" |
| A warning keeps its first change, or names who gave the value first; a change from before the hand-off is news; the person's own is news; one row for each decision; the oldest first | "a value somebody else changes after it comes back once", "their own change …" |
| "Changed since the hand-off" on a file not handed off | "a file taken back counts as before …" |
| The hand-off takes the place of a later opening, or the opening that of the hand-off | "a value somebody else changes after it …" |
| The expiring premium is said; money has no sign | "the row and the note give no figure …", "a value reads as a person writes it" |
| A deleted value stays in the warning; who deleted it is not said | "a deleted paper leaves nothing it said in the row" |
| With the switch off the opening or the AI check speaks of the list | "switched off neither the opening nor the AI check …" |
| Handed-off files stand first under "Moving" | `test_needs_you.py` "where the others stand" |
| **What came back** | `test_what_comes_back.py` |
| A colleague's opening takes the news; news from before the file was theirs; a file the person took themselves is new | "the broker's answer …", "a file somebody gave them …" |
| A file given by the rule, or triaged before it was theirs, is "ready for your decision"; missing information is called ready; a value no decision needs is named; the score before the last is read | "what a rule gives …", "their own file triaged" |
| A wait ended by hand counts as an answer; the answer counts from the wait's end; reading a document again brings it back | "a wait a person ended …", "an answer is news from when …" |
| An email the person uploaded, forwarded or sorted is news; the one that started the file; the one that ended a wait a second time; a document of another file is counted; it counts from its arrival; it hides a failed check | the tests named "an email …" |
| A failed check leaves with the opening; a done one stays; a missing summary makes it incomplete; a repeat that failed counts as work | "how the last AI check ended", "a failed repeat …" |
| A running check lies under "Moving"; one left behind runs for ever; who started it is not said | "a check …" (3) |
| News does not come first | "the newest comes first, …" |
| The sample book opens nothing | "in the sample book one file of everybody is new to them" |
| **Web** | `NeedsYou.test.tsx`, unless another is named |
| "Next" on a handed-off file; the usual box when all are handed off; they are not counted | "never leads back …", "says that one is handed off, …", "tells those that wait …" |
| Two requests for one click | `AppShell.test.tsx` "asks once for one click, …" |
| A change after the hand-off is not said on the file, or without a name | `open-file.test.tsx` |
| No "New"; normal weight; a failure looks like the rest; the time stands still; a running check has no dots or is not counted; a file already in the list is never "back" | "what came back and what the workbench is doing" |
| A hidden window opens the file; what comes back in front is not opened again; old values stand beside the news; the list is not asked after an opening; an email's documents have no link | `open-file.test.tsx` "opening a file" |
| The tab in front says it too; a tab says old work; a tab is silent about a running check | `layout.test.tsx` |

### What a coder can get wrong

1. **Comparing sentences.** See KTD3. "Since triage" reads the same before and after.
2. **Settling in `notes.of`.** The file's pages would then lose their warnings before the second change says where they went. Settle only in `counted`.
3. **Days of the tests.** The tests stand on 14 December, while the seed's events carry later days: those of the week the run stands in, or 1 January when a pull request runs the set as of New Year's Eve. A fixed day after the hand-off passes on every ordinary run and fails there. So `Desk` takes its first day from the file's last event, and sets the effective date and the end of the clearance from it. A test asks `Desk` for its days, and hands off on none of a weekend: the brief is not written then.
4. **An opening in a test comes after the events it is to cover,** else "Assigned to you" stands first.
5. **`returned.py` and `check.py` need each other.** The import inside `_ended` stays there.
6. **A whole run that ends red with every test green.** See above.

### Before and after, to slide

Before is `main` without this change. The same made-up sample book filled on the day of the pictures, light theme, windows 900 pixels high (844 at 390, 1,300 at 2,500), signed in as Priya Venkataraman. The script `states-for-pictures.py`, handed over with the draft, sets the states on a scratch copy: no model is called and nothing is paid.

| | Page | Width | Clicks and states | What the pair shows |
|---|---|---|---|---|
| N2-1-1440 | The queue after a hand-off | 1440 | on a file in review correct the SIC code, hand off, "Next" | before: the same file on top with "Next"; after: the next one |
| N2-2-1440 | The queue after a colleague's change | 1440 | as Constance Achterberg change the SIC code of that file; wait 30 seconds | "Changed since the hand-off" |
| N2-3-1440 | That file | 1440 | open it | the row "What changed" with the old and the new value |
| N2-4-1440 | The file while its check runs | 1440 | open "Moving", then "Ironvale Builders Group LLC"; `running`; topic "AI check" | to whom the result comes back |
| N2-5-1440 | The queue meanwhile | 1440 | "Work queue", then "Waiting on others" | the running check |
| N2-6-1440 | Another file when the check ends | 1440 | "Moving", "Wrenfield Security Systems Corp."; `end`; wait 10 seconds | the tab and the number in the menu |
| N2-7-1440 | The queue afterwards | 1440 | `part`, `email`, `reply`, `ready`; "Work queue" | six kinds of news on top, then the dates |
| N2-8-2500 | The same | 2500 | the same | on a wide screen |
| N2-9-390 | The same | 390 | the same | on a phone |
| N2-10-1440 | Something comes back while the pointer is in the list | 1440 | pointer on the last row; `reply`; wait 10 seconds | the line with "Show it"; the rows stand still |
| N2-11-1440 | The broker's answer on the file | 1440 | open "Emberton Climate Services LLC" | the row "What changed" with its link |

Pictures without a pair: the queue in the dark theme; four open files with three reasons on their tabs; all files handed off (1440).

### What only a person in a browser can judge

1. Hand off three files one after the other with "Next" alone: does it feel like getting on?
2. A check ends while you work on another file: do you notice it, and does it leave you in peace?
3. Is it clear why one row leaves when you open the file and another stays?
4. Four files open, two of them with a reason: can you still read the names on the tabs?
5. "Email arrived" and "Broker replied" side by side: is it clear that the one was waited for and the other not?
6. Once with a real screen reader: "New", the octagon's row, and the line when a file comes back.
7. With a real model and a real email: do the row, the tab and the file agree from the arrival to the opening? The draft was tried with made-up answers only.

---

## For the owner before the merge

- **New on screen:** "New" and nine reasons on top of "Needs you"; "AI check running" with its dots; the reason on the tabs of open files; what came back, once, on the file; the number in the menu fades in when it rises; a box when all files are handed off.
- **A hand-off now ends what called before it.** A follow-up that was due and not copied is then shown only on the file.
- **A change after the hand-off leaves the list when the file is opened.** There is no reminder.
- **Until the second change** the page of a handed-off file still shows its old warnings as open. They call nobody.
- **The brief and the manager's count** follow the same rule.
- **Everybody's first day:** each file somebody was given and never opened comes up once, and files handed off earlier leave.
- **The list takes about a hundredth of a second longer** with 700 open files.
- **"Has this person opened the file?"** was already recorded. It now decides what is new for that person. It is shown to nobody else, and no manager's view reads it.
- **No migration, no new permission, no new library, no paid call.**

## Definition of Done

- AC1 to AC17 hold, the tests listed below their table pass, and every slip was seen to fail its named check.
- Only the existing tests named above changed, in the way described.
- All checks of the Verification Contract pass; what was not run is named in the report. Three runs on GitHub are green.
- The documents, the manual and `AGENTS.md` say what the app does.
- **Undo:** revert the pull request. The first part of "Needs you" and the requests that end stay complete, and the loop is back. Nothing is left in the database but openings, which were recorded before too, and one more key in warnings, which nothing else reads. Without a release, switching off "File status and follow-ups" takes the list off the screen, but it also stops the follow-ups.

## Sources

- The owner's decisions of 29 and 31 December 2026; the designer's words for what comes back and for the hand-off.
- `docs/contracts/depth.md` DP4, sections 5, 15 and 18; `docs/plans/2026-12-30-1730-feat-needs-you-in-the-queue-plan.md`; `docs/plans/2026-12-31-0430-fix-requests-that-end-plan.md`.
- The draft patch, its script for the pictures and its measurements, held by the coordinator.
