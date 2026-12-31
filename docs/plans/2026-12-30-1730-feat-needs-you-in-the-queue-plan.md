---
title: The queue opens with the files that need you - Plan
type: feat
date: 2026-12-30
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The queue opens with the files that need you - Plan

This is the first of two changes. The second, "A file comes back when something happens", stands on this one and has a plan of its own. This one is complete by itself.

## Goal Capsule

- **Objective:** An underwriter opens the work queue and sees first which of their own files need them now, and why. Everything else they have is counted and one click away. The number of files that need them stands in the menu on every page and stays right during the day.
- **Means:** The brief already decides each morning which files need their underwriter. That one rule is now also asked at the moment somebody looks (KTD1). One answer of the server fills the page and the number in the menu (KTD2).
- **Authority:** `AGENTS.md`, then this plan. The base is commit `06c1685bf8fb2d2dc2fa73f352e9646f758a41d0` on `main`. It holds the three repairs this change stands on. The owner tried a trial copy on 29 December 2026 and decided to have it built: files appear when they need attention, and the list and the number may change during the day beside the brief. There is still no pop-up, no sound and no email. The words on the screen are the designer's and are final.
- **Draft:** The coordinator hands over a patch with code and tests. It was built and run outside the checkout, on earlier drafts of the last two repairs, and it fits the base as it is. The figures below come from it. It proves that the plan works. The coder reads it against this plan; where they differ, the plan counts. What has to be done by hand stands under Sources.
- **Stop conditions:** Stop and report when a word on the screen would have to differ from this plan, when a migration, a new permission or a new library seems necessary, when an existing test other than those under "Existing tests" has to change, when one answer needs more than 35 queries, or when the change passes 750 added lines of app code, comments included.
- **Execution profile:** One pull request, one commit per unit in the order below.

---

## Product Contract

### Summary

"Work queue" opens for an underwriter with a new first view, "Needs you". Its rows start with the reason: "Past its date", "Follow-up ready to copy", "Effective soon". Below lie two folded groups, "Waiting on others" and "Moving", so that the three numbers always add up to all files the person has. The lists by stage stay as they are, one click away. The same number stands beside "Work queue" in the menu.

### Problem Frame

- The queue opens with "To work", a list by stage and score. A file that has been waiting on the broker since last week, or one that begins in two days, looks like every other row, or stands on another tab.
- The brief knows better. Each morning at 06:00 it sorts a person's files into "Needs you", "Waiting on others" and "Moving". But it is a page of its own, it stands still for the rest of the day, and its link leads back to the list by stage.
- So a person has to remember the brief while they work through the queue.

### Requirements

**Where it is, and for whom**

- R1. Whoever may take files (`submission:claim`) finds "Needs you" under the plain address of the work queue: from the menu, the start page, "Back to the work queue" and the brief's link.
- R2. An address that names a stage, a filter or a search opens the list by stage as before. When the last filter is taken away there, the person stays in that list.
- R3. Everybody else keeps today's queue, and so does everybody while "File status and follow-ups" is switched off.

**What it shows**

- R4. The first list holds the reader's own open files that need them now. Each row has the reason, below it what happened or what to do, and in a third line whatever else is true; then the insured, the score, the tier and the effective date.
- R5. The reasons are those of the brief, and one more: a red flag of the playbook that waits to be confirmed. The brief and the manager's column "Needs them" know it too.
- R6. "Needs you" is ordered by effective date, soonest first and unknown last. "Waiting on others" is ordered by the day the answer is due. In "Moving" the files not started yet come first.
- R7. The three groups together are all open files of the person, from received to ready for rating. The line above the tabs says the sum. The numbers on the tabs count the same files.
- R8. The page says how many files ready to start nobody has, and links to them.
- R9. A file leaves the list when its reason is settled, not when it is opened. Looking changes nothing and stores nothing.
- R10. The two folded groups stay as the person left them, until they sign out or load the page anew.

**During the day**

- R11. The number in the menu, the number on the tab and the rows of the list come from one answer. At zero there is no number in the menu.
- R12. The page asks again every 10 seconds, every other page every 30 seconds, a hidden tab not at all. Coming back to the window and the person's own change ask at once.
- R13. No row moves while the list is in use: with the pointer over it, with the keyboard in it, or on a touch screen. A line says that the list has changed, and a click updates it. Otherwise it follows one second after the person has left it.
- R14. If a later answer fails, the last list stays and says since when it stands. If the first answer fails, the page says so and offers the list by stage.

**The way on**

- R15. "Next" stands at the first name in the list. When nothing is due, it stands at the first file under "Moving". When every file waits on others, it stands nowhere.
- R16. At 390 pixels the first file is complete in the window. Nothing scrolls sideways at any width. At 2,500 pixels the list is at most 1,180 pixels wide.

### Words on the screen

| Where | Words |
|---|---|
| Heading, and the field beside it | "Work queue" · "Search all files" |
| The sum | "**8 open files are assigned to you:** 2 need you · 1 waiting on others · 5 moving." One file: "1 open file is assigned to you: 1 needs you · …" |
| Behind it | the link "16 files ready to start are assigned to nobody" ("1 file ready to start is assigned to nobody"), which opens "To work" with "Unassigned"; nothing at zero |
| Views | "Needs you ⚠ 2" · "By stage" · the five stages with their numbers · "History and all files" |
| Views on a small window | "Needs you ⚠ 2" and one choice, "Other views", in two groups: "By stage", "History and all files" |
| Above the list | "Soonest effective date first. A file leaves when its reason is settled, not when you open it." |
| In its place | "The list has changed." **Update the list** · "Not up to date since 3:12 PM. Trying again." |
| Heads | "Why it needs you" (for a screen reader in the folded groups: "Where it stands") · "Insured" · "Score" · "Tier" · "Effective" |
| Folded | "**Waiting on others** 1 · Nothing for you to do. A file comes up above when its date passes or, before the hand-off, when its effective date is close." |
| Folded | "**Moving** 5 · No date is due. New answers from brokers and finished AI checks are in here too. 4 not started yet." |
| Nothing is due | "**Nothing is due on your files right now.** A file comes up here when a date passes or is close, when it waits for you, or when nothing has moved for 5 working days." The number is the setting's |
| Below it | "You could start with [insured]" for a file not started, "You could go on with [insured]" for another. If all wait: "All 3 of your files are waiting on others.", "Your one file is waiting on others." |
| No file at all | "**No open file is assigned to you.** A file comes to you when somebody assigns it to you, or when you upload its email under Intake and choose “Assign to me”." **Show everyone's files** |
| Not loaded | "Could not load your files: [reason]" **Try again** **Open To work** |
| Menu, for a screen reader | "2 files need you", "1 file needs you" |
| On a file, after "Assign to me" | "This file is assigned to you now. In the work queue it is now one of your open files." It said: "it is under “Assigned to me”" |

The reasons. Of several, the highest in this table is the row's own; the others follow after "Also:".

| Reason | Second line |
|---|---|
| Waiting on you | "For the roof report · since Dec 21 · due Jan 6" or "… · no date given" |
| Past its date | "Waiting on the broker for loss runs · due 2 days ago" |
| 1 red flag to confirm | "Found by the AI check on Dec 29" |
| 1 item needs attention | the item itself, in the words it already has |
| Follow-up ready to copy | "The first follow-up to the broker · 3 things asked" |
| Two follow-ups, no reply | "Call the broker or close the file" |
| Effective soon | "Effective in 2 days", "Effective today" |
| Effective date passed | "3 days ago" |
| Nothing has moved | "For 6 working days" |

A wait that is not yet over is added to the others: "Also: waiting on the broker for loss runs, due Jan 6".

Where a file stands in the folded groups: "Waiting on the broker" with the same second line as "Waiting on you"; "Not started yet" with "Assigned to you on Dec 29"; "In review" with "Last change on Dec 29"; "Ready for rating" and "Arriving" with "Since Dec 29".

### Acceptance

| | Check | Held by |
|---|---|---|
| AC1 | Each reason has its two lines, in the order of the table | `test_needs_you.py`, one test for each reason |
| AC2 | The three groups are all open files, and the link's number is what its list shows | "every open file of the reader and no other", "the files nobody has taken are the ones the link opens" |
| AC3 | The view and the brief say the same, a red flag included, and the manager's column "Needs them" counts it | "the brief written at that moment says the same" |
| AC4 | Switched off, or without `submission:claim`: today's queue | `NeedsYou.test.tsx` "opens the stage views as before for …" |
| AC5 | Looking changes nothing | "asking marks nothing as seen and changes no file" |
| AC6 | More files do not mean more queries | "more files ask the database no more often" |
| AC7 | The list stands still while it is in use and follows afterwards | `NeedsYou.test.tsx` "the list while it is in use" (6), and in a browser `needs-you.spec.ts` |
| AC8 | Menu, tab and list have the same number | `needs-you.spec.ts` |
| AC9 | Every width, with letters 3% wider and 2% narrower | `needs-you.spec.ts` "the first view fits every width, …" |
| AC10 | "Next" stands where R15 says | `NeedsYou.test.tsx`, by `nexts()` |
| AC11 | A waiting file comes up when its effective date is close, with and without a date for the answer; after the hand-off it does not | "a waiting file comes up when its effective date is close, until the hand-off" |
| AC12 | Coming back to the window and the person's own change ask at once | `NeedsYou.test.tsx` "asks again every ten seconds, and not in a hidden tab" and the other tests of "the list while it is in use" |

### Scope Boundaries

**In the second change:** files that come back because something happened (a broker answered, an AI check ended, somebody assigned a file, a new file is ready for a decision), what a person has already seen, the running check, and what the browser tab of an open file says. Until then these files lie under "Moving", and its line says so.

**Not planned:** a pop-up, a sound or an email; a personal order or hiding a file by hand; the same view for a team; results of an underwriter agent that wait to be released.

### Known, and left as it is

- A colleague ends a wait by hand: the file moves to "Moving" and nobody is told. The brief does not say it today either.
- The brief shows how things stood at 06:00 and says so. After that the queue is newer.
- If the pointer rests on the list all day, the list stands still all day. The number in the menu goes on, and the line says that the list has changed.
- Loading the page anew folds the two groups.
- A file that is ready for rating and still waits on others does not come up when its effective date is close, only when the date of the answer passes. The brief has the same rule (F6).
- **January fills the list.** See KTD13.

---

## Planning Contract

### Decisions

- **KTD1. The brief's rule is asked again, not written again.** `app/tick/standing.py` gets `of_person`, which works out one person's files now with the code that writes the brief. A second calculation would sooner or later differ from the brief. Reading the brief's stored picture would show 06:00 all day.
- **KTD2. One answer for the page and the menu.** `GET /submissions/needs-you` gives all open files of the reader, their groups, their words, the numbers for the tabs and the number of files ready to start that nobody has. It has no pages: a person with 35 files gets 13 KB. Two answers could show 5 in the menu and 4 in the list.
- **KTD3. The words come from the server.** `app/queue/needs_you.py` words each file from what the rule gives. The page only draws them, as with the brief.
- **KTD4. "Received" counts too.** The brief left out files in Received. Then the sum would not add up. Both now use `workflow.OPEN_STAGES`.
- **KTD5. A red flag counts when a person can confirm it:** current, found in the document, red, not yet decided, and the file triaged or in review. `red_to_confirm` stands beside `counts` in `app/guide/flags.py`, which already decides which flags count.
- **KTD6. The order is part of the rule.** The brief takes the same order, so its "Waiting on others" and "Moving" change slightly too.
- **KTD7. The needless question is left out.** The rule asked for every file when its broker's contact may next be written to, also where no follow-up was due. Now it asks only where one is due: the rule takes 13 instead of 43 queries for one person.
- **KTD8. The list stands still in the page, not at the source.** The page goes on asking, so the number in the menu is always true. Only the rows wait. When the page opens with what it kept from before, the first new answer is taken at once: nobody has aimed at a row yet.
- **KTD9. The shared table.** Five columns, or one on a small window. No column sorts, because the order is the point of this view.
- **KTD10. The open groups are kept with the answers of the page,** which are forgotten when somebody signs out. Nothing new is stored in the browser.
- **KTD11. No new permission.** Whoever may take files is whoever has files to be told about.
- **KTD12. The queue's tabs are drawn once.** `QueueViews` draws them for the new view and for the lists by stage. They moved out of `WorkQueue.tsx`; 24 of the added lines are these.

- **KTD13. "Effective soon" begins 14 days before the date, as in the brief** (decided by the coordinator on 30 December 2026, for the normal case). In the sample book moved to January 4, 1 of 21 files needs somebody on the first day and 6 of 21 on January 20. But many policies begin on the first of a month. If every file of that book that begins in February began on February 1, it would be 11 of 21 from January 18 on, and for one person 5 of 6. These files do have to be finished in those two weeks, and the soonest stand on top. With 7 days it would be as many files, only a week later. The number is a setting ("Days to the effective date within which a file is effective soon") that holds for the brief and the queue together and can be changed without a release.

### What it costs

Measured on this change with 700 open files, 20 underwriters and 35 files each: 30 to 33 queries, 13 ms in the middle, 14 ms for 95 of 100 answers, 13 KB. The very first answer after the server's start took 52 ms. A list by stage takes 15 queries and 10 to 15 ms today. With 20 people signed in that is below two requests a second.

### Size

680 added and 62 removed lines of app code, comments included: 277 on the server, 403 in the web app. Of these, 24 moved from `WorkQueue.tsx`.

---

## Implementation Units

### U1. The rule can be asked for one person

**Files:** `api/app/tick/standing.py`, `api/app/guide/flags.py`, `api/tests/test_needs_you.py`

- `_entries(…, person=None)` holds what `_gather` did; `of_person` sorts one person's.
- `OPEN_STAGES` instead of the follow-ups' stages; the new order; the red flag's mark with the day it was found; the contact asked only where a step is due.
- **Tests:** a red flag to confirm is a reason, one confirmed or dismissed is none; the brief written at that moment says the same, a file whose only reason is a red flag included, and the manager's column counts that file.

### U2. The answer

**Files:** `api/app/queue/needs_you.py` (new), `api/app/routers/submissions.py`, `api/tests/access/rows_submission.py`, `api/tests/test_needs_you.py`

- The words of the two tables above. `on: false` while the switch is off.
- **Tests:** every reason; the order of several; where the others stand; a waiting file whose effective date is close; the link's number; the score as in the list; switched off; asking changes nothing; a constant number of queries; a role that takes no files is refused.

### U3. The page

**Files:** `web/src/pages/NeedsYou.tsx` (new), `web/src/pages/WorkQueue.tsx`, `web/src/lib/needs-you.ts` (new), `web/src/lib/use-media.ts` (new), `web/src/lib/api/submission.ts`, `web/src/pages/queue-score.ts`, `web/src/pages/NeedsYou.test.tsx` (new)

- `WorkQueuePage` decides between the first view and the lists by stage. A list opened by a filter alone writes its stage into the address before the last filter goes.
- **Tests:** the 22 of `NeedsYou.test.tsx`. The one on the ten seconds also comes back to the window and is asked at once. The next answer in all of them is asked for as the pages ask after a change, with the key `["submissions"]`.

### U4. The number in the menu, and the sentence after "Assign to me"

**Files:** `web/src/components/AppShell.tsx`, `web/src/components/AppShell.test.tsx`, `web/src/pages/submission/assignment.tsx`, `web/src/pages/submission/index.test.tsx`

- Switching "File status and follow-ups" asks the queue again.
- **Tests:** the number and its words; asks every 30 seconds; asks nothing for who takes no files.

### U5. The browser tests

**Files:** `web/e2e/needs-you.spec.ts` (new), and the specs under "Existing tests"

- Each test makes its own file and looks for it by name. It counts nothing that another test may change.

### U6. The documents and the manual

- `docs/contracts/depth.md`: in F2 "from received to ready for rating", and "The work queue's first view asks the same rule for its reader at that moment". In F3 the red flag and the new order. In DP16 and in section 18 the owner's decision of 29 December 2026: "The list 'Needs you' and the number in the menu may change during the day. There is still no pop-up, no sound and no email." Section 18 also says that both are gone while the switch is off.
- `docs/plan.md`: design decision 16 gets the same sentence. Section 14 gets point 84 with the owner's words.
- `docs/screens.md`: section 1, the number in the menu; section 2, the first view with the words of this plan; section 3, the sentence after "Assign to me"; the brief, the red flag.
- `AGENTS.md`: under "Unattended work", the same sentence. Under "Web", one point: "The work queue's first view and the number in the menu are one answer (`src/lib/needs-you.ts`); a new reason goes into `app/tick/standing.py`, never into the page."
- The manual: the underwriter's page on the queue (`docs/manual/underwriter/slides/queue.html`), with new pictures. Then `uv run python scripts/manual/build-pages.py`.

---

## Verification Contract

```sh
uv run pytest -n 2 --dist loadfile api/tests/test_needs_you.py api/tests/test_standing.py api/tests/test_standing_switch.py api/tests/test_queue_tabs.py api/tests/test_web_contract.py api/tests/access
cd web && pnpm typecheck && pnpm lint && pnpm test
bash scripts/ci/browser-tests.sh
PART=1/3 uv run pytest -n 2 --dist loadfile   # then 2/3 and 3/3, as on a pull request
SEND_AGAIN=1 uv run pytest -n 2 --dist loadfile api/tests/test_needs_you.py
make check
```

### Tests that fail today

- `api/tests/test_needs_you.py`: all of them; the address does not exist.
- `web/src/pages/NeedsYou.test.tsx`: all but "opens the stage views as before for …", which must hold before and after.
- `web/src/components/AppShell.test.tsx`: "says beside Work queue how many files need who takes files" (2), "asks again by itself, puts no zero there, and asks nothing for who takes no files".
- `web/src/pages/submission/index.test.tsx`: the tests of "Assign to me", with the new sentence.
- `web/e2e/needs-you.spec.ts`: "a file comes up by itself when it waits for the reader, and no row moves under the pointer", "the first view fits every width, with letters a little wider or narrower too".

### Existing tests

Changed only in where they start, in the sentence this plan names, or because of the new address. None proves less than before.

| Test | What changes, and why |
|---|---|
| `web/e2e/review-link.spec.ts` "an underwriter sees the seeded work queue and a submission" | one click on "To work" before it reads that list, because an underwriter now lands on "Needs you" |
| `web/src/pages/submission/index.test.tsx`, the tests of "Assign to me" | the sentence after the click, from the table of words |
| `web/src/components/AppShell.test.tsx` | the made-up server also answers `needs-you` |
| `api/tests/access/rows_submission.py` | one row for the new address |

No other browser test starts at the plain queue as an underwriter and reads a list by stage there.

### Slips to try

Make each one, see the named test fail, take it back. All were tried on the draft, those in AC3, AC11 and AC12 on the base with the draft and the lines by hand.

| Slip | Caught by |
|---|---|
| **Server** | `test_needs_you.py` |
| Files in Received are left out; waiting files are ordered by effective date; files not started are not first; an unknown date comes first; the first assignment instead of the last | "where the others stand" |
| A red flag already decided, without evidence, green, or of an earlier check asks for the reader | "red flags wait until a person decides" |
| A red flag after the hand-off asks | "a red flag nobody can decide any more asks for nothing" |
| A waiting file stays folded although its effective date is close; one that was handed off comes up | "a waiting file comes up when its effective date is close, until the hand-off" |
| The brief does not get the red flag | "the brief written at that moment says the same" |
| The broker's contact is asked for every file | "more files ask the database no more often" |
| The reasons stand in the brief's order; a wait that is not over is not said | "the most pressing reason comes first and the others follow" |
| A wait is said twice | "a wait on the reader and one past its date" |
| The switch is not read | "switched off it says so and names no file" |
| The link counts the reader's files; the tabs count everybody's | "the files nobody has taken are the ones the link opens", "every open file of the reader and no other" |
| **Web** | `NeedsYou.test.tsx`, unless another is named |
| Everybody gets the first view; the switch is not heeded | "opens the stage views as before for …" |
| An address with a filter opens the first view; the list is lost with its last filter | "goes to a stage view and back, …", "stays in a stage view when its last filter goes" |
| Rows move while in use, under a finger, under the pointer, under the keyboard; they never follow; the first answer after a visit is held back; the click updates nothing, or loses the keyboard's place | "the list while it is in use" (6) |
| A group folds again after a while in a file; an empty one opens; "Next" stands in it | "folds what waits on others …", "cannot open a group without a file" |
| "Next" at every name | "opens with the files that need the reader, …" |
| A triangle on the stages too, or none for everybody else | "goes to a stage view and back, …", "opens the stage views as before for …" |
| The search keeps to the reader's files | "searches everybody's files, open and closed" |
| "Start" and "go on" are mixed up; the line on the order stands over an empty list | "while nothing needs the reader" |
| An old list is not called old; five columns on a small window | "keeps the last list and says since when", "puts every other view in one choice …" |
| The menu does not ask again, counts every open file, or its number has no words | `AppShell.test.tsx` |
| A hidden tab asks too; coming back to the window does not ask | "asks again every ten seconds, and not in a hidden tab" |
| A person's own change does not ask | "the list while it is in use" (all 6), "keeps the last list and says since when" |

### Before and after, to slide

Before is `main`, after is the finished change. The same made-up sample book, light theme, windows 900 pixels high (844 at 390, 1,300 at 2,500). Sign in as Priya Venkataraman unless another person is named. Fill the book on the day the pictures are taken, so that two of her files begin within 14 days.

| | Page | Width | Clicks | What the pair shows |
|---|---|---|---|---|
| N1-1-1440 | The queue as it opens | 1440 | sign in | "To work" by score, then "Needs you" with the reason first |
| N1-2-2500 | The same | 2500 | sign in | the list keeps together on a wide screen |
| N1-3-390 | The same | 390 | sign in | the first file is complete in the window |
| N1-4-1440 | A list by stage | 1440 | then "In review" | the new tab in front, otherwise as before |
| N1-5-1440 | A file | 1440 | N1-1, then the first name | the number beside "Work queue" on another page |
| N1-6-1440 | Nothing is due | 1440 | as Constance Achterberg: "Anyone", search "Pinecastle Auto", assign the file to Priya Venkataraman; then sign in as Tobias Ferreira | what the page says then, and where it leads |

Pictures without a pair, because `main` has nothing like it: both groups opened; the dark theme; the first day without a file (as Constance Achterberg assign Tobias's files to Priya, then sign in as Tobias). All at 1440.

### What only a person in a browser can judge

1. After a week of real work: is the list short enough that somebody starts at its top?
2. Does somebody new understand why a file is in the list, and what makes it leave?
3. Is it clear that new answers from brokers still lie under "Moving"? This ends with the second change.
4. The pointer rests on the list and something changes: is the line above it noticed, and is it calm?
5. The number in the menu while working on a file: helpful, or restless?
6. Once with a real screen reader: the number, the line "The list has changed.", and the rows of the folded groups.

---

## For the owner before the merge

- **New on screen:** the work queue opens with "Needs you"; the number beside "Work queue"; two folded groups; the field "Search all files".
- **Moved:** "To work" is now one click away for underwriters. Managers, assistants and everybody else see no change.
- **The brief** gets one more reason, red flags to confirm, and so does the manager's column "Needs them". It now lists files in Received, and orders two of its groups a little differently.
- **January:** from about January 18 the list can hold half of a person's files, because those that begin on February 1 then count as "effective soon" (KTD13, with the numbers). The number of days is a setting.
- **"Assign to me"** says that the file is now one of your open files. "Assigned to me" was the name of a filter you no longer see first.
- **No migration, no new permission, no new library, no paid call.**

## Definition of Done

- AC1 to AC12 hold, and every slip was seen to fail its named check.
- Only the existing tests named above changed, in the way described.
- All checks of the Verification Contract pass; what was not run is named in the report.
- The documents, the manual and `AGENTS.md` say what the app does.
- **Undo:** revert the pull request. The queue opens with "To work" again, and nothing is left in the database or in the browser. Without a release, switching off "File status and follow-ups" brings back today's queue too, but it also stops the follow-ups.

## Sources

- The owner's decision of 29 December 2026 after trying the trial copy; the designer's words for this change.
- `docs/contracts/depth.md` sections 15 (F1 to F10) and 18, DP4 and DP16; `docs/plan.md` design decision 16.
- The draft patch and its measurements, held by the coordinator.
- **What the base changes for the draft.** Nothing: checked with `git apply --check`, all 19 files fit. In `web/src/lib/api/submission.ts` and `web/src/pages/submission/index.test.tsx` the places have moved by a few lines.
- **By hand, on top of the draft:**
  - `web/src/pages/NeedsYou.tsx` and its test: the link on the files assigned to nobody and the sentence beside "Waiting on others". The draft has earlier words. The table of words counts.
  - `api/tests/test_needs_you.py`: the test of AC11. In "red flags wait until a person decides" one flag is confirmed and the other dismissed; the draft confirms both. In "the brief written at that moment says the same" one more file has a red flag, and the count in the manager's column is checked. Record a movement on that file on the Monday of the test, or "Nothing has moved" is a second reason and hides the slip.
  - `web/src/pages/NeedsYou.test.tsx`: the two additions named in U3.
  - Not in the draft at all: everything in U6, the documents, `AGENTS.md`, the manual and its pictures.
- **What the three repairs changed, and this change reads.** The code that decides whether a file needs somebody is the same as when the draft was written: `api/app/tick/standing.py`, `api/app/followups/`, `api/app/guide/flags.py` and `api/app/queue/`. A request to the broker still closes when the thing is no longer missing; only when it counts as received is stricter. `conflicts` took the place of `conflict_count`, and this change uses neither. The kinds of note in `KEPT_ATTENTION` are the same, and every note still counts as an item. The note that a decision may no longer hold goes when the value is again what the decision rested on; then the file leaves the list, as R9 says.
- **Tried on a throwaway copy of the base** with the draft, the lines by hand and databases of its own: `test_needs_you.py` (23 cases), `test_standing.py`, `NeedsYou.test.tsx` (22), `AppShell.test.tsx`, the tests of "Assign to me", both tests of `needs-you.spec.ts` with the final words, and the type check of the web app. All pass. The numbers of KTD13 and the 13 queries of KTD7 were counted again there and are the same. Times and size of the answer come from the draft. Whole suites were not run there.
- **Not reviewed by a second reader.** The document review that normally follows a plan was not started, because this planning task allowed one session only.
