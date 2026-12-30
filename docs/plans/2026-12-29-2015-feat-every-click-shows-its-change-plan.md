---
title: Every click shows what it changed - Plan
type: feat
date: 2026-12-29
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Every click shows what it changed - Plan

## Goal Capsule

- **Objective:** After every action on a submission file a person can say from the page alone what changed and what did not. The old value is crossed out and the new one stands beside it, as Word shows a tracked change, and one row says it in words. After the start of a review the row also names the results as they arrive, and a list keeps what people have done on the file since.
- **Means:** One hook sends an action, takes "before" at the click and "after" from what the API answered (KTD1). One component draws the row and the marks (KTD3). Both live in this window's memory and are never stored (KTD2). Confirming and correcting a value work out the score before they answer, as the other actions already do (KTD5).
- **Authority:** `AGENTS.md`, then this plan. The owner approved the design on 29 December 2026: "An action on the workbench should produce an equal reaction that is clear for people to know after they clicked what has changed." Its words are in this plan and are final.
- **Draft:** The coordinator hands over a patch with code and tests. It stands on the release "The label Next" as it was finished, commit `501c28f` (pull request 195), and was built and run outside the checkout; every figure and proof below comes from it. It proves that the plan works, and it is not applied: the coder writes the code from this plan. Its tests may be taken over, each one after it has been read against this plan and against "Three rules for the tests". Where draft and plan differ, the plan counts. Documents, manual and pictures are not in it.
- **Stop conditions:** Stop and report when a word on screen would have to differ from this plan, when an existing test other than those under "Existing tests" fails or would have to change, when a stored field, migration, permission, route or library would have to be added, or when the change will pass 1,080 added lines outside tests and documents ("Size").
- **Execution profile:** One pull request, one coding session, two groups of commits (U1 to U5, then U6 to U8), each passing its checks by itself, so that the first can be handed over while the second is written. It needs the release "The label Next" on `main`. It is complete by itself.

---

## Product Contract

### Summary

Sixteen actions and the five decisions on a file each answer in one row, "What changed": what the person did, the old value and the new one, then what stayed the same. The same marks stand at the values themselves: the stage and the underwriter in the header, the tier and the score in Triage, the number of open items in the topic list. They go with the next change, or when the person leaves the file. A refused or lost request never leaves a mark. In "Continue review" two short parts join the end: "Results so far" and "Earlier work".

### Problem Frame

Today most clicks change a number somewhere on the page without a word. Nobody can tell whether the score moved, whether it was looked at again and stayed, or whether nothing was saved. After a confirmed value the new score arrives a moment later than the answer. And after a decline a screen reader is told nothing, and the keyboard loses its place because the form is gone.

### Requirements

**The mark**

- R1. The old value is crossed out in the muted ink, the new one stands beside it at weight 600 on the selected surface. A stage, a tier or a score that has a look of its own keeps it. Something that was not there before has "New:" in front. No red and no green, no signal colour, and no underline, which means a link here. The crossing-out and the words carry the meaning, so it reads in grey and in print. A screen reader hears "before 50, now 35".
- R2. The row has the heading "What changed" and a bar of 3 pixels in the link ink at its left.
- R3. The row moves once, for 700 milliseconds: the old value is crossed out, then the new one appears. Nothing else moves. "Next" starts one second later. With "reduce motion" everything is there at once.

**The row**

- R4. It stands directly below the button, form or list that was used; where "Assign to me" stands in the file's header, in the header. On every other page of the way (Overview, Triage) it stands at the top, above the next step. Never two of them on one page.
- R5. It says, in this order: what the person did, what changed with old and new, what did not change, and where the file is now in the work queue, only if that moved (table A).
- R6. Tier, score and open items are named after every action that can move them, each with its old value or as unchanged. When none moved: "Tier, score and open items are unchanged."
- R7. A result that was not known before the click is never claimed as a change. If another scoring came between the last look and the click, the old score is the server's own record of it, and the open items are not claimed. In the same way nothing is called unchanged on the word of an answer that is older than the click, and an answer the window already knows to be outdated is no "before": somebody else may have changed the file since.

- R19. **Whose change it was.** What followed is named only when it came with this person's own action. A line the guide newly suggests declining is named only if no second scoring lies between. After a start, tier and score are named only if the document checks counted a flag and nobody else had the file scored meanwhile; the open items are then said as a number, never as a change. "Refresh" in the row names nothing more once somebody else has changed the file: "The file has been changed again since."

**When it goes**

- R8. Only the person's last change is marked, in this window. The next change takes the marks of the one before away. They also go when the person leaves the file, loads the page again or signs out. Other topics, the values page and coming back leave them.
- R9. A mark goes by itself when the value beside it is no longer the one the click led to, for example after a colleague's change. The row goes with the marks when a later version of the file has another stage or another underwriter than the row says.
- R10. A second person, or a second window, sees the new values and who did it in "Earlier work" and Activity, and no mark.

**Refused, or no answer**

- R11. Nothing is marked before the API has said that it was saved. A refusal says "Nothing changed." and the reason beside the button; what was typed stays, and so do the marks of the action before (table B).
- R12. When no answer comes, the file and its activity are read. A person's own newest entry for this action gives the normal result, but only if what was read shows it too: the entry may be of the value, line, flag or endorsement they did just before. "Try again" after an unreadable file only reads; nothing is sent twice.
- R13. If a value was saved and only the score could not be worked out, the value counts and the row says so.

**Screen reader and keyboard**

- R14. What the row says is announced once: first what the person did, then what followed when it is known, without the first part again. This holds for every action, a decline included.
- R15. The keyboard keeps its place. Only when the button or form that was used is gone does it go on from the heading of the row. After a start and a hand-off it goes to the page's first heading, as before. **"Assign to me" in the file's header is such a place** (a colleague has the file, nobody has it and another topic is open, or the row could not be read): the button goes with the click, and the keyboard goes on from "What changed" in the header.
- R20. **In a narrow window** (768 and 390 pixels), on a file with a document: after "Confirm" and after "Correct" the row and "Back to the review" are both in the window, also when the document is drawn later and when the new score makes the row longer. The page does not move by itself; only the list of values may.
- R21. **Nothing moves under the finger.** The row stands below the button that was used and pushes it nowhere, "Re-score" included. A topic in the list keeps its height, its width and its place when "New" or a crossed-out number comes or goes (36 pixels, 54 with a reason to look). In the 600 milliseconds after a click in the bar, in which the page takes no click, what follows from the action before may still arrive; the decision the bar has brought up stays where it is.

**After an outcome**

- R16. The row about a recorded outcome, and a form that is free again, appear only together with the new list of outcomes. The form starts afresh with that list, so whatever somebody typed before it arrived would be lost, and the next outcome would be recorded without its premium.

**After the start**

- R17. The row about the start goes on: "New: 9 endorsements recommended.", "New: a summary." and the document checks, each as soon as it is there; after 20 seconds it names what is missing, with **Refresh** (table C). With AI off only the endorsements are named.
- R18. "Continue review" ends with "Results so far" (the endorsements) and "Earlier work (n)": what people did on the file since the review started, newest first, three and then "Show n more".

### Words on screen

Square brackets mark what comes from the file. An old value is written here as ~~old~~, a new one as **new**. [Numbers] stands for tier, score and open items as in R6: "Tier: ~~Considered~~ **Undesirable**. Score: ~~50~~ **35**. Open items: ~~5~~ **4**." and, for what stayed, "The tier is still [Considered] and the score is still [50].", "[4] items are still open.", "1 item is still open.", "No item is open.", or R6's one sentence. A score without a number is named as today, in quotation marks when it stayed: "the score is still “needs information”".

**A. The row, action by action**

| Action | Where | Words |
|---|---|---|
| Start risk review | Overview | "You started the review. Stage: ~~Triaged~~ **In review**. In the work queue it is now under In review." Then table C |
| Send on to review | Overview | "You sent the file on to review without [industry type]. Stage: ~~Triaged~~ **In review**. …" Then table C |
| Decline, withdraw | Triage | "You declined this file. Stage: ~~Triaged~~ **Declined**. In the work queue it is now under Closed, in “History and all files”." "You withdrew this file. …" |
| Hand off | Overview | "You handed the file off. Stage: ~~In review~~ **Ready for rating**. The [4] open items stay listed in Findings. In the work queue it is now under Ready for rating." One: "The open item stays listed in Findings." None: without that sentence |
| Re-score | Triage, top box, below the buttons | "The file was scored again." If the guide's version moved: "Appetite guide: ~~v3~~ **v4**." [Numbers] |
| Drop a line | Triage, in the open part | "You dropped [excess]. Lines: ~~3~~ **2**." [Numbers] In review also "Endorsements: ~~9~~ **7**.", if it moved |
| Restore a line | the same | "You restored [excess]. Lines: ~~2~~ **3**." and the same |
| Expiring premium | where it was entered: Triage or the values page | "[Excess: expiring premium]: ~~unknown~~ **$12,000**." With the tick: "**$12,000, estimated**" [Numbers] |
| Another missing value | Triage, "What is missing" | "[Industry type]: ~~unknown~~ **[Restaurants]**." Then "Still missing: [number of employees]." or, if the file can be scored now, is triaged and is this person's to decide: "You can start the review now." [Numbers] |
| Confirm a value | Values page, in its row | "~~Unconfirmed~~ **Confirmed by you**. [SIC code] is still [7025]." [Numbers] |
| Correct a value | the same | "[SIC code]: ~~7025~~ **7021**." [Numbers] |
| Confirm all | Values page, above the list | "You confirmed [12] values. Confirmed by a person: ~~2~~ **14**." [Numbers] |
| Confirm a flag | Triage, at the flag | "You confirmed the flag." [Numbers] |
| Dismiss a flag | the same | "You dismissed the flag; it no longer counts." [Numbers] |
| Assign to me | where the button was: in the next step, in Triage's top box, or in the file's header | "This file is assigned to you now. In the work queue it is under “Assigned to me”." When a colleague had the file: "This file is assigned to you now, no longer to [old name]. …" The header's name carries its mark too: "Assigned to ~~[old name]~~ **[your name]**" |
| Assign to somebody, or to nobody | header only, no row | "Assigned to ~~[old name]~~ **[new name]**", "~~[old name]~~ **Unassigned**". A screen reader hears "Underwriter: before [old name], now [new name]." |
| Record a wait | Findings, below the form | "New: **the file waits on [the broker] for [loss runs], until [Jan 6].**" If the queue moves it: "In the work queue it is now under Waiting on broker." |
| End a wait | the same | "The wait on [the broker] has ended." If the queue moves it: "In the work queue the file is under In review again." |
| Remove, add or add back an endorsement | Endorsements, below its line | "You removed “[name]”. [Excess]: ~~4~~ **3** endorsements." "You added “…”.", "You added back “…”." |
| Run the recommendations again | Endorsements | "Ran again under endorsement rules v[4]. Newly recommended: …. No longer recommended: …. Your changes, kept: …." Nothing differs: "Nothing changed: the same endorsements are recommended." |
| Record an outcome | Outcomes | "New: **[quoted] on [Jan 5, 2027], [$12,000].**" If it ends the file: "Stage: ~~Ready for rating~~ **Bound**. In the work queue it is now under Bound, in “History and all files”." |

After any of them, when the guide now suggests declining a line and did not before: "New: **the guide suggests declining [XS].**" and the link "See why" to that line in Triage. While the numbers are read: "The score is being worked out again." If they cannot be read: "The new score is not there yet." and "Refresh". If the score could not be worked out (R13): "The value is saved, but the score could not be worked out." and "Refresh". If "Refresh" finds that somebody else has changed the file in the meantime (R19): "The file has been changed again since."

The same words stand on every page. No row for notes, thumbs, copying a draft, hiding a finding, rows on claims, premises and vehicles, clearance: they show their result in place, as today.

**B. Refused, or no answer,** beside the button

| Case | Words |
|---|---|
| The API refuses | "Nothing changed. [The API's reason]." |
| Somebody else changed the file | "Nothing changed. This file has changed since you opened it. It has been reloaded: check it and try again." |
| No answer, not saved | "Nothing changed. The workbench did not answer." |
| No answer, saved | the normal row |
| No answer, and the file cannot be read | "Could not confirm whether this was saved. The workbench did not answer." and "Try again" |
| Start, send on, decline, withdraw, hand off | today's words: "Review was not started. …" and so on |
| Decline or withdraw, and somebody handed the file off before it arrived | today's words: "Not declined. This file was handed off meanwhile.", "Not withdrawn. …". A refusal like the others: nothing is marked as changed by this click, the typed reason stays, and only "Cancel" is left beside it. The stage in the header is the new one, without a mark |

**C. After the start,** in the row, in this order

| What | Words |
|---|---|
| Endorsements | "New: **[9] endorsements recommended.**" or "No endorsement is recommended." |
| Summary | "New: **a summary.**" |
| Document checks | "Documents checked against the playbook: [1 red flag and 2 green flags] counted." or "… no flag counted." If a flag counted, the score moved and nobody else had the file scored (R19): tier and score with old and new |
| Open items | "[5] items are still open.", read after the start; a number, never a change |
| Still coming | "[Document checks, a summary and endorsement recommendations] have been started." "A summary has been started." |
| After 20 seconds | "Not there yet: [a summary]." and "Refresh" |

**D. The end of "Continue review"**

| Part | Words |
|---|---|
| Results so far | "[9] endorsements recommended on [3] lines." "No endorsement recommended." "Endorsements: not run yet." The API's reason to wait. If a rule lacks a value: "…; incomplete for [Property]: [industry type] missing." "Could not load endorsements. [Reason]." Always "Refresh" |
| Earlier work ([n]) | Each entry as Activity words it, then the name and the time. The entry of this person's last click has "New:" and the new value's look. None: "Nothing recorded yet. What you confirm, request or decide is kept here." |

**E. Marks at the values themselves:** stage and underwriter in the header; tier and score in Triage, in the box and in the part on the score; "~~0~~ **1** confirmed by a person" on the values page; "~~5~~ **4 items to review**" at Findings in the topic list; "New" there at Endorsements after a start and at Outcomes after a hand-off, small, in the room between two names; where a topic already gives a reason to look, the reason alone.

### Acceptance

- AC1. One review from the start to the hand-off by mouse: start, confirm, remove an endorsement, hand off. After each the row says what table A says, with the numbers of the file, and the header and the topic list carry their marks (`what-changed.spec.ts`).
- AC2. After the confirmation a second person sees the entry and no mark; the same window after loading the page again, and after a visit to the work queue, has none (`what-changed.spec.ts`, `open-file.test.tsx`).
- AC3. A request that never arrives, one whose answer is lost, and one after which the file cannot be read: table B, no mark before it is certain, and nothing sent twice (`what-changed.spec.ts` on a phone, `use-change.test.tsx`). The same with an entry of the person's last action of this kind on top: nothing is claimed for a value, a flag, a line, an endorsement or a missing value (`Review.test.tsx`, `actions.test.tsx`).
- AC4. After a decline the keyboard stands at "What changed", the row is in the window, and a screen reader's region holds the sentence once (`what-changed.spec.ts`, `index.test.tsx`, `what-changed.test.tsx`).
- AC5. Every action of table A once with a change and, where it can be, once without (`actions.test.tsx`, `decide.test.tsx`, `Review.test.tsx`, `index.test.tsx`).
- AC6. Tables C and D, every line (`results.test.tsx`).
- AC7. The answer to a confirmed or corrected value comes with its score; several values are scored once; a score that fails leaves the value, says so, leaves nothing half done, and is tried once more; a colleague's older page is refused as before (`test_review_scores.py`).
- AC8. After an outcome nothing typed for the next one is lost (`actions.test.tsx` "after an outcome nothing typed for the next one is lost: …").
- AC9. Each of the sixteen calls goes out on the version on the page with what the person gave, and a refusal is said once, at the button and not by the shell too (`decision.test.ts`, `test_web_contract.py`).
- AC10. With "reduce motion" nothing plays; without it the two movements do (`what-changed.spec.ts` hears them start, and does not wait; it also reads that "Next" waits a second longer).
- AC11. "Assign to me" from the header, for nobody's file on another topic, for a colleague's file and for a row that could not be read: the row stands in the header, names the old underwriter if there was one, and the keyboard is on its heading (`index.test.tsx` "“Assign to me” in the header says so there, marks the name, and the keyboard goes on from there: …", three cases).
- AC12. At 768 and 390 pixels, after "Confirm" and after "Correct", with the document drawn before the click and after it: the row and "Back to the review" are wholly in the window, the page stands where it stood, and once the new score is there two more lines have room below the link (`next-step.spec.ts` "at … keeps the linked row in view with a … PDF", eight tests).
- AC13. A colleague's work between the last look and the answer is never named as this click's: another scoring, a line newly suggested for declining, another stage or underwriter, a decision that arrived first (`use-change.test.tsx`, `results.test.tsx`, `open-file.test.tsx`, `decide.test.tsx`).
- AC14. The topics have the same sizes with "New", with a crossed-out number and with neither. "Re-score" stands on the same pixel before and after its row. On a phone, two taps on the bar while the new score is held back: no decision is sent, and the decisions stand on the same pixel before and after it arrives (`what-changed.spec.ts`, both tests).
- AC15. The four points under "From step 3's review" hold ("From step 3's review"), each by the test named there.

### Scope Boundaries

- No stored field, migration, permission, route or library. One field more in an answer (`score_failed`), and two activity summaries name the value as the screen does.
- Not here: the preliminary score, the one paid button, and the list "Needs you". Starting the review still starts the summary and the document checks, and the words say so. No text on the page says "Preliminary", "Recalculated", "AI check" or that something is free.
- **For the list "Needs you" later:** nothing is stored here as "seen", and every action already leaves an entry in Activity with its time, which that list can take as its pointer to what a person has seen.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **One hook, `web/src/lib/use-change.ts`.** `useChange(file, { send, read, entry, shows, done, saved })` replaces `useMutation` for the sixteen actions. It takes what the window shows (`seen`), sends, and only after the answer calls the page's `done` and shows the change. It waits for `done`: R16 needs that. Without an answer it reads the file and, if the version moved, the activity: only this person's own entry that matches `entry`, and only while it is the newest a person has left, counts as saved. That alone is not enough where people do the same thing several times in a row: background work raises the version too, and then the entry of the value confirmed before would stand for a click that was never saved. So these actions also say what must be seen in what was read (`shows`): the value has another time of review, the flag another state, the line is gone or back, the endorsement is chosen or not, the missing value is no longer asked for. Without it nothing is claimed: "Nothing changed. This file has changed since you opened it. …" "Refresh" in the row asks the same before it names anything (R19). `useDecision` keeps sending the five decisions; it calls the same `showChange` once a decision is known to be this person's.
- KTD2. **The last change is kept in memory, `web/src/lib/what-changed.ts`:** one value for the window, not in the address, the browser's storage or the server. That gives R8 and R10 without a rule for each case. The shell forgets it when the path leaves the file or the user changes (`useForgetChange` in `lib/open-file.ts`). The change holds the version of the file it led to; each time a page reads the file again, `lastChange.check` takes it away when a later version has another stage or underwriter than its marks name. A later version alone is no reason: a colleague may have confirmed another value, and what the row says still holds.
- KTD3. **One component file, `web/src/components/what-changed.tsx`:** `WhatChanged` (the row), `Marks` (a value with its old one), `SpokenChange` (the one region for a screen reader), `Unsaved` (table B). The region stands in the shell, on a file's pages only, because a region must be there before its text; inside the row it would come together with its text and often not be read. The change once and what followed are two paragraphs in it, so the first is not read again.
- KTD4. **After an action the pages read what they show anyway:** the triage answer, the findings and, if they were loaded, the endorsements. Before comes from the table below. Nothing is compared that was not on the screen or in a record, and nothing that the window has already marked as outdated (`isInvalidated`), as after "It has been reloaded". **What followed is read after the action was saved, never taken from the window's memory:** the app treats an answer as fresh for 15 seconds, and with that a score that has just moved would be called unchanged. So these readings are made with `staleTime: 0`, and a reading that was still under way when the action was saved is dropped first. The rule that the release before this one wrote above `type Known` stays in force: what ends a step takes away the answer that offered it. `reviewed` in `Review.tsx` and `done` in `risk/waiting.tsx` still do so, before the row is shown, and the row's own words come from these fresh readings only.
- KTD5. **Confirm and Correct work out the score before they answer.** `run.follow_review` calls the same `on_facts` as the listener, in a savepoint: if it fails, the person's value stays and the answer says `score_failed`; the listener after the commit then tries once more, as today. When it did not fail, the listener finds the score up to date and does nothing.
- KTD6. **The movement is CSS on `data-changed="moving"`,** taken away after 700 milliseconds so that it does not play again when a topic is shown again. It is written with `text-decoration-color` and `opacity`: the design rules allow no gradient. The pause before "Next" is an `animation-delay` on `main:has([data-changed]) [data-moving]`, with one value for each of its two animations. Measured on the running page after a start: the change ends after 0.7 seconds, "Next" moves from 1.55 seconds on and once more at 9.05.

**Where the old value comes from**

| What | Before | Is it recorded? |
|---|---|---|
| Tier and score | `earlier[0]` of the triage answer: the server's own last score | Yes, with every score |
| Stage | the page's, at the version the API accepted | Yes, `submission.stage_changed` with from and to |
| Underwriter | the same | Yes, from and to |
| A corrected value | the same | Yes, `fact.overridden` with from and to |
| Confirmed, entered, an outcome, a wait | there was none: "Unconfirmed", "unknown" or "New" | Yes, each its own entry |
| Lines of a file, endorsements on a line, the guide's version, values confirmed by a person | counted in the answer before and in the answer after | The single steps are; the counts are not |
| **Open items** | the number this window showed at the click | **No.** The nearest thing is that number, and it is not claimed when a scoring came between (R7). On a values page opened directly the findings are not loaded, so the first row does not name the open items. To record it, the entry `triage.scored` would carry the number in its details; that needs no migration, and nothing here waits for it |

**Why the score was worked out in the background until now.** Not for speed. In November the parts were built side by side, and the contract let one part react to another through a list of listeners, without editing the other's files (`docs/contracts/whole-path.md`, section 3; `docs/lanes/m2-contract.md`). Entering a value, dropping or restoring a line, and deciding on a flag came later and call the score directly. Confirm and Correct now do the same.

**Measured** on the largest made-up files, ten times each, on one computer:

| | Answer | New score there |
|---|---|---|
| One value, today | 25 ms | 104 to 109 ms, slowest 231 |
| One value, with this change | 43 to 44 ms, slowest 127 | 56 to 62 ms, slowest 143 |
| All values, today | 35 to 37 ms, slowest 116 | 86 to 87 ms, slowest 170 |
| All values, with this change | 62 to 65 ms, slowest 143 | 82 to 85 ms, slowest 163 |

SUB-2026-00058 with 360 values, triaged, and SUB-2026-00007 with 331, in review. The answer takes 20 to 30 ms longer, which nobody notices (the limit was 300 ms), and the new score is there sooner or as soon. The version check still comes first and takes the file's row lock, as for the three actions that call the score directly; the lock is held no longer than theirs.

### Differences from the approved design

The coordinator knows of them; the design's author checks them in the walk.

1. **"Results so far" names only the endorsements.** In the version the owner tried it also had the summary and the document checks. The Summary card and the Score card on the same page say the same with more detail, and release 5 takes both out of the start.
2. **The header shows the person's name, not "you":** "Assigned to ~~nobody~~ **Priya Venkataraman**". It is the same line for everybody who looks.
3. **One sentence on every page.** The design words a confirmation differently on the Overview ("You confirmed the SIC code."). The words of the button's place now stand there too, so nobody has to compare two versions.
4. **After recording a wait** the row does not lead to the work queue itself; the Overview's next step does.
5. **The same value entered again** shows the API's reason after "Nothing changed.".
6. **"You can start the review now."** stands before tier and score, next to the value that made it possible, and only for the person who decides.
7. **A score without a number** is set in quotation marks when it stayed, or it reads as part of the sentence.
8. **Two added wordings:** "…, no longer to [old name]" when a colleague had the file, and "The file has been changed again since." after "Refresh". The version the owner tried knew neither case.
9. **After a start the open items are a number, not a change.** They move with what everybody does on the file, and the start alone cannot be told from that.

### Size

Counted in the draft, without tests and documents: **1,078 lines added, 211 removed**, the points from step 3's review included. The first group by itself is 924 added and 209 removed, the second 159 added. The largest new files: `what-changed.tsx` 164, `what-changed.ts` 159, `use-change.ts` 155, `results.tsx` 134. The largest changed ones: `triage.tsx` 85, `Review.tsx` 62, `handoff.tsx` 57. Tests: 2,064 lines added, 32 removed.

**The limit is 1,080 added lines, and it is a stop condition.** It is there so that no line is squeezed for a number: each line is needed, and the code stays easy to read. Whoever sees that the finished change will pass 1,080 stops, adds nothing more, and tells the coordinator what they would leave out.

### Requests

Counted in the browser, over one review of the same made-up file, with step 3 and with this one:

| | Before | After |
|---|---|---|
| Open Triage | 11 | 11 |
| Start risk review | 10 | 10 |
| Open the Overview | 11 | 11 |
| Open the values | 3 | 3 |
| Confirm a value | 3 | 6 |
| Back to the review | 4 | 3 |
| Hand off | 9 | 9 |

Two more in all. After "Confirm" the score, the findings and the endorsements are read at once, because the row speaks of them; the findings are then not read again on the way back. No page asks again on a timer that did not before.

---

## Implementation Units

### First group: the row and the marks, for every action

**U1. The score with the answer.** R13, KTD5. Files: `api/app/triage/run.py`, `api/app/routers/facts.py`, `api/app/schemas.py`, new `api/tests/test_review_scores.py`. The answer's new field `score_failed` is false by default, so no other reader changes.

**U2. The change, the hook, the component.** R1 to R3, R7 to R12, R14, R15. Files: new `web/src/lib/what-changed.ts`, `web/src/lib/use-change.ts`, `web/src/components/what-changed.tsx` and their tests, new `web/src/test/changed.ts` (`changes()`: the rows on the screen as a person reads them, ~~old~~ and **new**; `marked()`: the same for any place), `web/src/index.css`, `web/src/lib/open-file.ts` with a new test, `web/src/components/AppShell.tsx`.

**U3. The calls.** Files: `web/src/lib/api/` `guide.ts`, `handoff.ts`, `intake.ts`, `risk.ts`, `submission.ts`, `triage.ts`, new `decision.test.ts`. The sixteen calls get the kind `"decision"`, which keeps the shell from saying the refusal a second time. **Whoever changes a call in `web/src/lib/api` runs `api/tests/test_web_contract.py`, and writes the address, the method and the body so that this test can read them:** `post<T>(path, body, undefined, "decision")` in place, no helper around it.

**U4. The decisions, Triage, endorsements, outcomes, waits, assignment.** R4 to R6, R16. Files in `web/src/pages/submission/`: `decide.ts`, `triage.tsx`, `flags.tsx`, `handoff.tsx`, `risk/waiting.tsx`, `assignment.tsx`, `first-card.tsx`, `index.tsx`, `layout.tsx`, their tests, and new `actions.test.tsx`. Each action names where its row stands (`triage/score`, `triage/lines`, `endorsements/excess`, `header` …). Confirming and dismissing a flag are one action with two words, and so are dropping and restoring a line. Where two actions share the place of their refusal (a wait recorded or ended, "Assign to me" and the list beside it), each click clears the refusal of the other: it would stand beside a row that says what was saved. The list "Assign underwriter" is not switched off while it is saved, or the keyboard would lose its place. `RerunWords` and the region "Risk review started." go: the row and the shell's region say it.

**U5. The values page.** Files: `web/src/pages/Review.tsx` and its test; `web/e2e/what-changed.spec.ts`, `web/e2e/next-step.spec.ts`, `web/e2e/helpers.ts`, `web/e2e/triage.spec.ts`, `web/e2e/handoff.spec.ts`. The row stands in the open value's box if it is about that value, else above the list, so it stays in sight when the value leaves the filter. "Confirmed by you." and "Corrected by you." no longer stand beside the way back; the bar of "Next" keeps them. The link back has a scroll margin of 64 pixels (`scroll-mb-16`), so that taking the focus leaves room below it: without it the link stands at the very edge of the list on a phone, and the first line the new score adds pushes it out (R20).

Verification of the group: AC1 without the results, AC2 to AC5, AC7 to AC10. In the draft: 1,505 unit tests, types and lint without errors.

### Second group: what the start brings, what has been done, the documents

**U6. Results and earlier work.** R17, R18. Files: new `web/src/pages/submission/results.tsx` and its test, its use in `first-card.tsx`; `started`, `entry` and the summary's id in `what-changed.ts` and `use-change.ts`, `started` in `decide.ts`. The asking again after a start is today's, in `first-card.tsx`; only the words are new. A result counts as new by comparing it with what the window had at the click: the summary's id, the time of the document check, the number of open items read after the start.

**U7. The names in Activity.** File: `api/app/intake/review.py`, a test in `test_review_scores.py`. "Confirmed insured sic code" becomes "Confirmed SIC code", "Corrected building stories" becomes "Corrected Stories (building)": the label the screen uses, and the kind of record if it is not the submission or the insured. Entries already written stay as they are.

**U8. Documents and manual.** Files: `AGENTS.md`, `docs/plan.md`, `docs/screens.md`, `docs/manual/`.

- **`AGENTS.md`, under "Web", a new point** after the one on the label "Next": "**What a click changed** (the owner, 29 December 2026; plan section 14, point 82). An action on a submission file goes through `useChange` (`src/lib/use-change.ts`), a decision through `useDecision`: both show the old value crossed out and the new one beside it, only once the API has said that it was saved, and say it once to a screen reader. The row and the marks are drawn only by `components/what-changed.tsx`; they live in this window until the next change and are never stored. A new action says what it changed and what stayed, and tests it with `changes()` from `src/test/changed.ts`. A form that starts afresh with a new list is free again only with that list."
- **`AGENTS.md`, the point on motion:** add ", the row that says what a click changed (`data-changed`, once, 700 ms)". **The same file, the point on the API client:** add "Whoever changes a call there runs `api/tests/test_web_contract.py` and writes address, method and body so that it can read them."
- **`docs/plan.md`, section 14, point 82** (or the next free number): "**Every click shows what it changed** (decided by the owner, 29 December 2026; `docs/screens.md` section 3). After an action on a file the old value is crossed out beside the new one, one row says what changed and what did not, and it is announced once. It is this person's last change in this window and is not stored. Confirming or correcting a value works out the score before it answers; if that fails the value stays and the page says so. After a start the results are named as they arrive, and “Earlier work” lists what people have done since. No record, permission, route or migration."
- **`docs/contracts/whole-path.md`, section 3,** where the listeners are described, one sentence: "A person's confirmed or corrected value is scored in the request itself, in a savepoint; the listener then finds nothing left to do, or tries once more."
- **`docs/screens.md`, section 3:** after "What comes next" a new part "What a click changed" with R1 to R12 in short and tables A to E; in "What comes next" part C, points 7 and 8 for the end of the box, and the sentence on the values page.
- **`docs/screens.md`, section 3, "What comes next": what step 3 repaired.** In the table "Page and state":

| Line | Becomes | Held by |
|---|---|---|
| "Triage, information missing, not allowed to send on" | "…, not allowed to send on, **and the file waits on nobody else, or the wait is overdue**" | `next-step.test.ts` "returns to Overview from Triage only when the broker request is already waiting" |
| new, below it | "The same, while the file waits on somebody else and the wait is not overdue" · "Overview" in the topic list; **Review broker requests** stays, without the label · none | the same, and `index.test.tsx` "leaves the broker link alone while waiting on someone else in Triage" |
| "Drafts for the broker, information missing, cannot send on, no wait" | "Drafts for the broker, **and Findings until a wait is recorded**, information missing, cannot send on" · nowhere | `index.test.tsx` "stays in Findings to record a wait, then follows it until it becomes overdue" |
| "Any other topic, Triage included, in review" | "…, in review, **except Clearance on hold**" | `next-step.test.ts` "does not point back from Clearance while the hand-off is on hold" |
| new, below it | "Clearance, in review and on hold" · nowhere | the same |
| "Triage, a form for a reason is open" | "Triage, **to work**, a form for a reason is open" | `triage.test.tsx` "points at the three decisions together, then in the form at the box and at its button" |
| new, below it | "Triage, in review, "Decline…" or "Withdraw…" open" · nowhere, also not in the topic list, because declining and withdrawing lead off the way; after "Cancel" the label is back at "Overview" · none | `index.test.tsx` "leads nowhere while the form of … is open in review", two cases, new in this step |
| "Triage, declined or withdrawn" | "…, **one's own file, or one that nobody had and this person closed**" | `index.test.tsx` "leads back only for the person who closed the unassigned file (…)" |

  In table B, the line "Declined or withdrawn": "One's own file, **or one that nobody had and the reader closed**: **Back to the work queue**."

  Below the sentence on the bar ("While the control is out of view …"): "The label and the bar belong to the topic that is open. After a click in the bar the page takes no click for 600 milliseconds, also on the page the link opens, and holding Enter does nothing: a second tap would land on the decision that the bar has just brought under the finger." Held by `next-step.spec.ts` "the bar belongs only to the open topic …", "a second tap on the bar never hands off the file at …" and "pressing Enter twice or holding it on the bar cannot start a review".

  The paragraph "Triage keeps its decisions while the file waits. …" gets at its end: "Where the reader can only ask the broker, the label moves to Overview for that time in Triage too."

  Below table A, a check for whoever adds or moves a place: "A new or moved place for the label is checked by following one file through its links, for each person it can stand before, and before and after each wait. The label never stands at a step already done, and never leads to a page whose label leads straight back. See `stays in Findings to record a wait, then follows it until it becomes overdue` in `web/src/pages/submission/index.test.tsx`."
- **Manual, texts**
  - `underwriter/slides/review.html`, third step: "Press Confirm, or Correct with the right value and a reason. “What changed” then says what it did to the tier, the score and the open items, and the link below it leads back. ✦ marks a value from AI, not yet confirmed."
  - `underwriter/slides/triage.html`, last sentence of the third step: "After the start, Overview says what changed and what to do next."
  - `underwriter/slides/file.html`, third step, one sentence more: "In review it ends with the results so far and what has been done on the file."
  - `underwriting_assistant/slides/review.html`, third step, one sentence more: "“What changed” says what it did to the score."
  - `underwriting_manager/slides/assign.html`, second step: "Choose another underwriter, or Unassigned. The header shows the old name crossed out beside the new one, and Activity logs it."
  - `underwriting_manager/slides/triage.html`, first step: "On the Triage topic, Re-score works the file out again. “What changed” says what moved; Activity logs the new score and the versions."
  - `docs/manual/README.md`, under "How it was made": one line naming the pictures taken again and the date. And after "The screenshots here are 256-colour copies of the uploaded ones, to keep the folder small.": "A plain reduction can merge a colour that fills few pixels: the orange of “Considered” in the tier legend came out in the red of “Undesirable”. Keep the four `--tier-*` colours of `web/src/index.css` as fixed entries of the palette, and compare their pixels in the saved picture with the full one."
- **Manual, pictures.** Take again, in the way of the last release (2160 × 1350 in 256 colours, window 1440 × 900 at 1.5, made-up data, the same person and file). **The four `--tier-*` colours are fixed entries of the 256**, and their pixels in the saved picture are compared with the full one: `underwriter/screens/file` and `underwriting_assistant/screens/file` (both show a file in review, whose first box is longer now); `underwriter/screens/review`, after Confirm, so that the row is in it; `underwriting_manager/screens/assign`, after another underwriter was chosen, and `underwriting_manager/screens/triage`, after Re-score. Five. Then `uv run python scripts/manual/build-pages.py`. The other pictures show no row, because nobody has just clicked there.
- **Left alone:** `docs/manual/reports/` and `docs/lanes/`, which are records.

Verification of the group: AC1, AC6; `build-pages.py --check`; every sentence of the manual checked against the running app.

---

## What this step takes from step 3

"The label Next" (item 125) stands at `501c28f` (pull request 195) and has passed its review. It was merged to `main` as the one commit `2e42d66`, with exactly the same files (both commits have the tree `7ad341a`), so nothing below has moved. Before the first line is written, the coder compares this table with what is on `main`.

| Where | What this step uses, as it is there |
|---|---|
| `web/src/lib/next-step.ts` | `whose(file, me)` and `goesOn(whose(file, me))`, `missingNames(triage)`, `recommendedCount(handoff)`; above `type Known` the comment that what a caller passes in from the API must be current |
| the same, the hand-off | `handoffStatus(file)` tells whether the hand-off is clear. Whoever may not hand off reads the shorter sentence, because the page cannot know of a hold for them. The row adds nothing to it: no word of table A or C promises a hand-off |
| `web/src/lib/api/client.ts` | `post(path, body, version, kind)`; a call of the kind `"decision"` tells the shell's listeners so |
| `web/src/pages/submission/index.tsx` | `claimReadFailed` and `inTopic` decide whether "Assign to me" stands in the header. `menuLabel(file, me, topic, waiting)` is asked here and goes to the topic list as `next`; while a form for a reason is open in Triage (`onTriageForm`) there is none. `settle()` and `data-settling` guard the second click after a decision. `NextScope` tells the label and the bar whether their topic is the open one |
| `web/src/pages/submission/layout.tsx` | the topic list draws the name, then the label, in a row of 36 pixels that the label does not raise; the reason to look stands below them. "New" takes no room (R21) |
| `web/src/pages/submission/triage.tsx` | the block of decisions with `mine`, `frame`, `inForm` and `point`; `inForm` is false as soon as the open form's action is no longer offered, and the label goes back to the decisions. `refresh` reads the triage, the findings and the wait afresh |
| `web/src/pages/submission/handoff.tsx` | `missing`, `expecting` and `NOT_RUN` say whether the recommendations have run. The hand-off button keeps its place while "Handing off" shows: `reserve` for the label, and `Working` on a line of its own (`w-full`). The row "What changed" stands above the list, never beside that button |
| `web/src/pages/submission/decide.ts` | `mine` is false when no answer came and the activity does not name this person; `decidedOn` counts the decision |
| `web/src/pages/submission/first-card.tsx` | the order in the box, and `stageChange(activity, stage)` for the start of the review; `step` is null while its parts load |
| `web/src/pages/submission/assignment.tsx` | `claim(sentence)` draws the button |
| `web/src/pages/Review.tsx` | `cancelled` keeps the label still after "Cancel". `guide` decides about the frame and the way back; `done.words` holds "Confirmed by you." for the bar; `focusLink` takes the row and focuses its link. The document's pane is held (`data-linked-source`) also after "Confirm" and "Correct" (`fromLink`) |
| `web/src/components/next.tsx`, `index.css` | the movement hangs on `data-moving`, on the thing and on the arrow, and is two animations: after half a second, twice, and after 8 seconds, once |
| `web/src/components/AppShell.tsx` | `NextBar` at the end of the content. After a click in it the page takes no click for 600 milliseconds (`data-settling` on the body), and a held Enter does nothing |

**What this step changes in step 3's lines.** No place of the label changes, and none of its words.

| Change | Why |
|---|---|
| "Confirmed by you." and "Corrected by you." no longer stand beside the way back. The bar keeps them | The row directly above says it, with old and new. A screen reader would hear it twice |
| The way back has a scroll margin (`scroll-mb-16`) | The row above it grows by a line when the score arrives (R20) |
| The movement starts a second later while a row "What changed" is on the page: `animation-delay: 1.5s, 9s` on `main:has([data-changed]) [data-moving]` | First the change, then the next step (R3). **One value for each of the two animations:** with three, the second would start after 2.65 seconds, and nothing would report it. The rule stands after the one for `[data-moving]` |
| `inTopic` is worked out before `useAssignment`, while the file may still be missing | The row stands where the button was (R4) |
| The hidden sentence "Risk review started." goes | The region in the shell says the row |
| In `decide.ts` one name, `own`, for "this person's decision, and the file is there" | The label's count and the row ask the same |

### From step 3's review

Three points the review left open, because none of them held the release up, and a fourth found on 30 December 2026. They belong here, since this step works on the same places.

| | Change | Test |
|---|---|---|
| 1 | **"Cancel" in a form of Triage** ("Decline…", "Withdraw…", "Send on to review…") no longer plays the movement again. `Decisions` in `triage.tsx` keeps `cancelled`, as `Review.tsx` does, and gives it to the label at the decisions and at **Review broker requests** | `index.test.tsx` "does not play the movement of … again after “Cancel” in Triage", two cases. A refused "Re-score" keeps its own test, because the old one cancels a form first: `triage.test.tsx` "stays still after a refused re-score though no form was opened" |
| 2 | **The arrow of the bar** also turns when the list of the values page jumps past the value. In `next.tsx` the listener for `scroll` on `window` gets `true` (`capture`), when it is added and when it is removed: a list's own scroll does not come up to the window | `next.test.tsx` "turns the arrow when a scroll of … jumps past the target …", two cases |
| 3 | **`docs/screens.md`** gets what step 3 repaired after its walk, and says that an open form carries the label only while the file is still to work; the words are in U8 | each sentence has a test, named beside it in U8. One of them is new: the app was right, but no test held it |
| 4 | **The bar at the lower edge goes for good once its thing is in view.** This repairs a fault of step 3: on a phone the bar could stay although the decision was already in view. In `next.tsx`, `turn` no longer writes over `"here"` | `next.test.tsx` "keeps the bar away when the page scrolls once more just as the thing has come into view"; `next-step.spec.ts` "the bar goes for good once the decision is in view, also where Triage ends with it", both new |

How 4 happens: the bar takes room at the end of the page. When the decision comes into view the bar goes, the page gets shorter, and a page that stands at its end moves back by that much. This move is a scroll. If it is heard before React has taken the listener away, `turn` says "down" after the observer has said "here"; the observer sees no further change and reports nothing, and the bar is back and stays. So:

```ts
// What the observer has just seen stays: the page gets shorter when the bar goes and scrolls once more,
// while this still listens. The observer reports nothing then, and the bar would come back for good.
const turn = () => setPlace((was) => was === "here" ? was : target.getBoundingClientRect().top < window.innerHeight / 2 ? "up" : "down");
```

The browser test makes the page hear the scroll at once, every time: without the line the bar stays, with it it was gone in 10 of 10.

With 2, in the same file, the comment above `const NextVisible`:

```ts
// The topic says whether it is shown, because the observer cannot: hiding something that is
// already out of the window changes nothing it reports, and a bar would stay behind on the
// next topic. A stand-in observer in a unit test does not show this.
```

---

## Existing tests

No picture-comparing tests exist. No existing server test changes. No existing test loses anything it proves.

**A test helper changes: `fileStage()` in `web/e2e/helpers.ts`.** It looked for a stage's name in every `header` inside the page. Triage's top box is a `header` too, and the new row in it names the stage, so the helper found two. It now looks only in the header that holds the file's name. It still proves what it proved: that the file stands at that stage, in the one place that says so. It is used by four files (`ingestion`, `triage-parts`, `next-step`, `handoff`), and by `triage.spec.ts` from now on.

**Browser tests**

| Test | What changes |
|---|---|
| `next-step.spec.ts` "from the queue to the hand-off by doing what each page says" | the row stands in place of "Confirmed by you."; the findings are held back before the click on "Confirm" and no longer before the way back, because they are now read at the click |
| `next-step.spec.ts` "at 768 …" and "at 390 …, Confirm and Correct keep the linked row in view" (eight tests) | the row's words in place of "Confirmed by you." and "Corrected by you."; more is proven: the row is in the window too, and there is room under the link once the score is there. The made-up document has a name as long as in the book |
| `next-step.spec.ts`, new: "the bar goes for good once the decision is in view, also where Triage ends with it" | point 4 under "From step 3's review" |
| `triage.spec.ts` "a person declines a submission whose decline is suggested, with a reason" | asks `fileStage()` instead of every header |
| `handoff.spec.ts` "adjust the endorsements, hand off, record quoted then bound" | looks for the premium in the list of outcomes, because the row names it too |

New: `what-changed.spec.ts` with two tests, the second on a phone with "reduce motion".

**Unit tests**

| Test | What changes |
|---|---|
| `Review.test.tsx` "once confirmed says so and leads back, …" (5 cases), "opened from the header, leads back without the label, …", "once corrected says so too, and only there", "keeps the linked source in its pane while editing and after a refused correction" | the row's words in place of "Confirmed by you." and "Corrected by you." |
| `Review.test.tsx` "gives a line's expiring premium not yet held…" | the made-up triage answer has `missing` |
| `Review.test.tsx`: the common part | the made-up app keeps an answer fresh for 15 seconds, as the real one does, and gives a decided value its time of review, as the API does; the last change is forgotten after each test |
| `decide.test.tsx`, `index.test.tsx`: the common part | the made-up file has the names of its stages; the made-up answer to a decision also serves "Assign underwriter" |
| `first-card.test.tsx` "leads to the value to check, lists what else is open, …" | the box ends with the two new parts; the made-up lines have a label |
| `index.test.tsx` "leads to the overview after the start: …", "stays in Triage after a decline, with the reason" | the row in place of the hidden sentence "Risk review started."; after the decline the focus is on the row |
| `index.test.tsx` "drops the previous answer while recording and clearing a wait in Findings" | more is proven: the row about the wait stands there while the label already leads on |
| `next.test.tsx` "turns the arrow when a scroll jumps past the target …" | becomes two cases, the window and a list that scrolls by itself; its name says which |
| `triage.test.tsx` "opens the part an error stands in" | the refusal begins with "Nothing changed." |
| `flags.test.tsx`: the common part | a signed-in person, whom the hook asks for |

---

## Verification Contract

Run on a stack, a database and ports of your own, with made-up data and no model key.

1. After each group: `cd web && pnpm exec tsc --noEmit && pnpm exec eslint src e2e recorded-e2e && pnpm exec vitest run`; `uv run pytest api/tests/test_review_scores.py api/tests/test_web_contract.py api/tests/test_review.py api/tests/test_triage.py`.
2. On freshly seeded copies of the book, side by side: `what-changed`, `next-step`, `handoff`, `handoff-depth`; `ingestion`, `playbook`; `triage`, `triage-parts`, `triage-depth`, `tier-score`; `submission-file`, `clearance`, `clearance-depth`, `risk`, `risk-depth`, `brief`, `depth-machinery`.
3. The recorded summary: `uv run python -m app.seed --as-of 2026-11-16` in `api/`, `MODEL_MODE=replay`, `cd web && pnpm test:recorded-summary`.
4. `rg -n "useMutation" web/src/pages/submission web/src/pages/Review.tsx -g '!*.test.*'`: none is left for an action of table A.
5. `uv run python scripts/manual/build-pages.py --check`
6. `make check`, then `bash scripts/ci/browser-tests.sh`, then the Python tests with requests sent again (`SEND_AGAIN=1`), because two routes answer with more. The coordinator says where whole runs go.

Run with the draft: 1 for both groups (`test_review.py` and `test_triage.py` with the whole change only) and the browser files of 2. Not run: 3, the whole Python set, the runs as of other days, with requests sent again, and of the whole browser set in one go.

### Three rules for the tests

Learned in releases 1 and 3. They hold for every test that this change adds or changes.

1. **Two sources, two values.** Where a sentence or a count sums up content that is drawn elsewhere, the test gives the two sources different values, so that reading the wrong one fails. Here these are the old score (the server's record, not the window's number), the open items (before the click, read before it but late, and read after it), the recommended endorsements (not those a person added), the counted flags (not all flags), and the newest entry in Activity (one's own, not a colleague's of the same kind). The tests of the hook and of the values page keep an answer fresh for 15 seconds, as the app does; without that they would not see that a number came from memory.
2. **A link with its page, scroll and focus with the mouse.** A row is tested with the page that owns the action, not on its component alone, and the two topics that both hold a row are both in the page: the hidden one must not count. Where a check of scroll or focus follows a click, the browser test clicks with `page.mouse` at the element's box, because `Locator.click` may scroll the page first. After a decision the test first waits until `[data-settling]` is gone. **After a key such as "End", or the wheel, the page glides on for about a tenth of a second.** A click in that time is carried on by the glide: in the draft the decision came to stand 218 pixels higher after a tap at once, 29 after 40 milliseconds, and where it belongs after 80. So a test that measures a place waits until `window.scrollY` stands still before it clicks, and compares exactly; it does not allow a pixel. A new address in the bar does not mean that the old page has gone: before going back, the test waits for something of the new page.
3. **Green on a Mac is not green on GitHub.** Letters are a little wider or narrower there. A test of a place or a size takes a window whose width is well away from the point where a row wraps. A link is looked for inside its card, panel or table, or inside `#next-bar`, never on the whole page, because the bar repeats it while the original is out of the window. Before the push `next-step`, `what-changed` and `handoff` run once with every letter 0.01em wider and once 0.01em narrower: in a throwaway copy of the spec, `page.addInitScript` adds the style `* { letter-spacing: 0.01em !important }`, then `-0.01em`.

### Break each condition, not only the slips

**The list of slips below is not the list of rules.** The release "The way through a file" passed every slip of its plan, and its review still found rules that no test held. So the coder goes through the rules one by one: in every line this change adds or changes, each condition is broken by itself (each part of an `&&` or `||` left out, each `===` turned round, each `? :` and each `if` held at one side, each limit moved by one), and a test has to fail. Where none does, either a test is added or the report says why nobody can notice the difference.

In the draft all 533 conditions on its new and changed lines were broken, one at a time. 487 are held by a named unit test. For the 46 others nobody could see a difference in the draft: a second guard for an answer the API always gives in full or for a button that is switched off anyway, a check the types ask for, two times within the same millisecond, a mark whose old and new value are the same and which is left out anyway, a field left out of an answer in place of an empty one, or an answer read once more than needed. The coder goes through their own, because their lines will differ. **Two of them no unit test can hold,** both in the box in Triage at less than 400 pixels: the narrower edge of a score without a number (`score.state !== "scored"`). They are looked at there ("What only a person in a browser can judge", point 2).

**Not broken by the planner, so the coder does it:** what is no condition. These are the numbers for time (700 milliseconds, the second before "Next", 20 seconds after a start, `staleTime: 0`), every rule in `index.css`, the order of the parts in a row, what is awaited before the row appears (`done` first, then the change), and the conditions on the server, of which the six slips hold those that matter.

### Slips to try

Make each one, see the named test fail, take it back. In the draft 124 were made, 118 in the pages and 6 on the server, and each was caught by the test named here.

| Slip | Caught by |
|---|---|
| **An outdated reading is taken for the state before; a line suggested by a colleague's scoring is this click's; "Refresh" shows what a colleague did since** | `use-change.test.tsx`, `what-changed.test.tsx` |
| **The row stays when a colleague moves the file on; an older answer takes it away** | `open-file.test.tsx`, `index.test.tsx` |
| **A colleague's score is this start's: without a counted flag, or with two scorings** | `results.test.tsx` "does not take a colleague's score for its own: …" |
| **"Assign to me" in the header is said in the topic, or without the name of the one who had the file; the focus is not taken when it is lost** | `index.test.tsx` "“Assign to me” in the header says so there, …" |
| **The link back has no room below it** (`scroll-mb-16` left out) | `next-step.spec.ts` "at 390 Confirm …" and "at 390 Correct keeps the linked row in view with a … PDF" |
| A colleague's entry, another action's, or this person's last one of the same kind is claimed after a lost answer; "Try again" sends again; a refusal clears the marks; somebody else's change is not read again; what followed lands on a later change | `use-change.test.tsx` |
| **What followed is taken from the window's memory, or from a reading that began before the action was saved** | `use-change.test.tsx` (four tests; "does not take a reading that was under way when it was saved for what followed") |
| **An older entry of one's own stands for a click that was not saved** (`shows` left out, at each of the seven places that have it, and not asked by the hook) | `use-change.test.tsx`, `actions.test.tsx`, `Review.test.tsx` "… without an answer is saved only if the value shows it, …" |
| A failed score is said to be on its way; a mark with two equal values | `use-change.test.tsx`, `Review.test.tsx` |
| The old score is the one this window showed; the open items are claimed though a scoring came between; three times "still"; a line the guide suggested declining before is "New"; the queue is named though the file did not move | `what-changed.test.ts` |
| A mark stays when the value has moved on; the row shows on another file; two rows on one page; it moves again when the topic is shown again, or never; the focus is always taken, or not when it is lost; no "before" and "now"; the first part is said again; nothing is said for the header alone; the region stands on every page | `what-changed.test.tsx`, `index.test.tsx` |
| The change is not forgotten when the person leaves the file, or for the next person | `open-file.test.tsx` |
| The row stands in the box and above the list, or goes with the filter; the count has no mark; a correction shows the typed value and not the saved one | `Review.test.tsx` |
| A colleague's decision is claimed; what was missing, or the open items at the hand-off, are not named; a decline's row stands on the Overview | `decide.test.tsx`, `index.test.tsx` |
| Lines, endorsements, the guide's version, "estimated", "Still missing", "You can start the review now." for somebody else, "added back", the ended wait's place in the queue | `actions.test.tsx` |
| **The pause has another number of values than the label has animations** | `what-changed.spec.ts` "each click of a review …" |
| **The row and the label after a wait: no row, or the label stays with the old answer** | `index.test.tsx` "drops the previous answer while recording and clearing a wait in Findings", `actions.test.tsx` |
| Nothing is read aloud, because the region is not in the shell | `what-changed.spec.ts` "each click of a review …" |
| "Confirmed by you." still stands beside the way back | `Review.test.tsx` "once confirmed says so and leads back, …" |
| No row at the decisions | `index.test.tsx` "stays in Triage after a decline, with the reason" |
| No row after "Re-score", or after the recommendations ran again; a refused run, re-score or decision is not said | `actions.test.tsx`, `triage.test.tsx` |
| **Something moves under the finger:** "New" stands on a line of its own, or beside a reason to look; the row of "Re-score" stands above its button | `what-changed.spec.ts` (the first: "each click of a review …"; the last: "on a phone: …"), `index.test.tsx` "marks what the start changed …" |
| **"Cancel" plays the movement again,** at the decisions or at the link to the broker requests | `index.test.tsx` "does not play the movement of … again after “Cancel” in Triage" |
| **The bar comes back for good** (`was === "here"` left out) | `next.test.tsx` "keeps the bar away when the page scrolls once more …", `next-step.spec.ts` "the bar goes for good …" |
| **The arrow of the bar misses a jump inside a list that scrolls by itself** (`true` left out) | `next.test.tsx` "turns the arrow when a scroll of … jumps past the target …" |
| **One action for two buttons does the wrong one:** a dropped line is put back, a restored one is said to be dropped, "Dismiss" confirms | `actions.test.tsx` "a dropped line, and the line back again", "a flag confirmed, and one dismissed" |
| The refusal of one action stays after the other is saved: the wait, the claim, the choice of an underwriter | `actions.test.tsx` "a refusal of the one goes when the other is saved", `index.test.tsx` "a refusal beside “Assign underwriter” goes when the file is taken instead, …" |
| **An outcome is said before the new list is there** | `actions.test.tsx` "after an outcome nothing typed for the next one is lost: …" |
| The list of underwriters is switched off while it is saved; the header or the topic list has no mark; the old name is lost | `index.test.tsx` |
| What stood there before the start is new; open items from before the start; AI is off and it still waits; a flag that does not count is counted; a person's endorsement is a result; nothing is said after 20 seconds; "Earlier work" lists what came before the review, all of it, or marks a colleague's entry | `results.test.tsx` |
| The shell says the refusal too; the typed date of a wait, the note at its end or the tick "estimated" is not sent | `decision.test.ts` |
| The value is lost with a failed score, or a half-written score stays; the score is worked out twice; two values are scored twice; the older page is accepted | `test_review_scores.py` |

### Before and after, to slide

The owner decided on 29 December 2026 that every change people will see is shown to them with a picture before and a picture after, and a slider between the two. The designer makes the pairs; they are not part of the coding session. Each page is taken at 1440 and at 390 pixels wide: before from main with "The label Next", after from the finished change, with the same made-up file, person, click, window and place on the page, after the movement has ended.

| | Page, just after | File and person | What the pair shows |
|---|---|---|---|
| 1 | Overview, "Start risk review" | one's own triaged file, an underwriter | the row with the results; "Results so far"; "Earlier work (0)"; the stage in the header; "New" at Endorsements |
| 2 | The values page, "Confirm" | the same file | "~~Unconfirmed~~ **Confirmed by you**" and the numbers; "~~0~~ **1** confirmed by a person" |
| 3 | Overview, after going back from 2 | the same | the row at the top; the entry with "New" in "Earlier work (1)" |
| 4 | Triage, "Drop the line" | a file with three lines | tier and score with old and new, in the row and in the box |
| 5 | Triage, "Re-score" with nothing different | the same | "Tier, score and open items are unchanged." |
| 6 | Triage, "Decline" | another file of one's own | the row above "Declined by …" |
| 7 | Endorsements, "Remove" | the file of 1 | "~~4~~ **3** endorsements" below its line |
| 8 | Any page, another underwriter chosen | a manager | the old name crossed out in the header |
| 9 | Triage, "Re-score" refused | a file whose request is stopped in the browser | "Nothing changed." beside the button |

Not in a pair: the movement. Point 1 of the walk shows it.

### What only a person in a browser can judge

At 1440 × 900, 2500 × 1300, 768 × 900 and 390 × 844, light and dark:

1. After each action, without looking for it: is it clear what changed and what did not? Is the movement seen, and does "Next" wait for it?
2. Is a long row still read, for example after dropping a line, or after a start with everything in it? Does the page jump when a result arrives? On a phone the row after a start begins below the window's edge, under the file's header and the topics; the crossed-out stage and "New" at Endorsements are in sight. Is that enough? In Triage's box at 390 pixels: does a score without a number still fit beside the tier?
3. Does crossed out read as "before" everywhere, also beside a removed endorsement, which is crossed out as well?
4. In grey, and printed: old and new told apart.
5. Is it enough that the marks go with the next change? Does anybody look for them after loading the page again?
6. Once with a real screen reader: every action heard once, after a start each result once, after a decline a place to go on from.
7. Keyboard only: after every action, where does the next Tab lead?
8. Two people on one file at the same time.
9. The points under "Differences from the approved design".

---

## For the owner before the merge

| | |
|---|---|
| **New on screen** | After every action on a file one row, "What changed", with the old value crossed out and the new one beside it, and what stayed the same. The same marks at the stage, the underwriter, the tier, the score and the number of open items |
| **After the start** | The row names the results as they arrive. "Continue review" ends with "Results so far" and "Earlier work" |
| **Different from the version you tried** | "Results so far" starts with the endorsements only. The boxes for the summary and the document checks on the same page say the same, and release 5 takes both out of the start. The header shows the person's name, not "you" |
| **How long it stays** | Until the next change, or until you leave the file or load the page again. Nobody else sees it: they see the new values, and who did it in "Earlier work" and Activity |
| **If something goes wrong** | "Nothing changed." and the reason, at the button. Nothing is crossed out before it has been saved |
| **Confirming a value** | The new score is there with the answer. It takes a few hundredths of a second more. If the score cannot be worked out, your value counts and the page says so |
| **Not recorded anywhere** | How many items were open before. The page uses the number it showed at the click, and says nothing about it when it cannot know |
| **In Activity** | "Confirmed SIC code" instead of "Confirmed insured sic code", for new entries |
| **Size** | About 1,080 new lines of the app, in two groups that are each checked by themselves. It stays one release, so that you see one kind of answer on every action |
| **Tests** | Three existing browser tests, the eight on narrow windows, one helper for them and the unit tests under "Existing tests"; they prove more than before, nothing less |
| **`AGENTS.md`** | One new point, and a few words in two others |
| **Manual** | Sentences on six pages, one line in its README, five new pictures. The published copies do not change by themselves |
| **GitHub** | About 15 seconds more. No browser test moves to the other half |

---

## Definition of Done

- AC1 to AC15 hold, every slip was seen to fail its named check, and every condition of the change was broken once ("Break each condition, not only the slips").
- Only the existing tests named above changed, in the way described.
- "What this step takes from step 3" was compared with `main` before the first line. The report names the counts of the finished change: 1,345 unit tests before, 1,533 in the draft after.
- All checks of the Verification Contract pass; what was not run is named in the report.
- The documents, the manual and `AGENTS.md` say what the app does.
- No code of attempts that were given up is left, and no file of the draft that is not named here.
- **Undo:** revert the pull request. Nothing was stored for it, so nothing is left behind; the activity keeps the entries with the better names. Confirming a value then scores in the background again.
