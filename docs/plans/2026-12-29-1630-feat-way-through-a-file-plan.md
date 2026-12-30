---
title: The way through a file, from the queue to the hand-off - Plan
type: feat
date: 2026-12-29
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The way through a file, from the queue to the hand-off - Plan

## Goal Capsule

- **Objective:** Somebody who has never used the workbench gets from a file's first page to the hand-off by doing what the page says. Nobody is sent to do another person's work, and a decision that is refused or gets no answer is explained once and never happens twice.
- **Means:** The Overview starts with one row that says what comes next and leads there (KTD1, KTD2). "Move on to review" becomes "Start risk review" and leads to the Overview, whose first card is then "Continue review". All five decisions on a file go through one function that reads the file again after a failure (KTD3).
- **Authority:** `AGENTS.md`, then this plan. The owner approved the design on 29 December 2026. Its words are in this plan and are final.
- **Draft:** The coordinator hands over a patch with code and tests. It stands on commit `4023a18` of release 1, whose files are the same as on main, and was built and run outside the checkout; every figure and proof below comes from it. It proves that the plan works, and it is not applied: the coder writes the code from this plan. Its tests may be taken over, each one after it has been read against this plan and against "Two rules for the tests". Where draft and plan differ, the plan counts. Documents, manual and pictures are not in it.
- **Stop conditions:** Stop and report when a word on screen would have to differ from this plan, when an existing test other than those under "Existing tests" fails or would have to change, when a table, stage, permission, route, server file or library would have to change, or when the change passes 1,150 added lines outside tests and documents.
- **Execution profile:** One pull request, one coding session, two groups of commits (U1 to U3, then U4 to U6), each passing its checks. It needs release 1, "Triage in two parts", which is on main as `0269d63`. It is complete by itself: nothing on screen, in the manual or in the documents may promise or mention something still to come.

---

## Product Contract

### Summary

The Overview of a file to work on starts with "Start here", one sentence and one link. After the start of the review the person stands on the Overview again, where "Continue review" names the next step and what is still open. The values page leads back after a value is confirmed. The hand-off leads to "Ready for rating" and from there to the work queue. Ended files say who ended them, when and why. Links that only repeat the menu go.

### Problem Frame

Today the Overview lists what is wrong with a file but not what to do about it. "Move on to review" leaves the person on Triage, where nothing changes but the buttons. After a value is confirmed there is no way back to the file but the menu. A decision that is refused shows the server's sentence, sometimes twice, and a decision whose answer is lost on its way looks like one that never happened.

### Requirements

**What comes next**

- R1. The Overview's first box says what this person can do next, in the words of "Words on screen", tables A and C. It leads there with one link, or offers the one button. It never names a step that the API would refuse this person.
- R2. On somebody else's file, and for a role that does not decide, the row only informs: no link, no grey band. A person who can assign files is told that they may decide too, and may.
- R3. A wait holds the next step only while somebody else has to act: not when it is overdue, and not when the underwriter is the one waited for.
- R4. "Assign to me" stands once on a page: in the row, or in Triage's box, where that is what comes next, else in the file's header.

**Decisions**

- R5. "Start risk review" replaces the words "Move on to review". A start, a sending on and a hand-off lead to the top of the Overview, with the focus on its first heading; a decline and a withdrawal stay on Triage, which says who, when and why.
- R6. After a refusal, or when no answer comes, the file is read again and its stage decides what is said (table D). Nothing is ever sent again by itself. A second click while the first is on its way sends nothing.
- R7. When a decision could not be confirmed and the file has changed meanwhile, the next click says so first and decides nothing.
- R8. A late answer moves nobody who has gone to another page. What was typed stays in its box after a failure.
- R9. For 600 milliseconds after a decision that led on, and after "Assign to me", mouse clicks on the file's page do nothing: in Triage "Start risk review" may stand where "Assign to me" stood. The keyboard works at once.

**The other pages on the way**

- R10. "Check the value and its source" opens the values page with that value's row open and in view. After "Confirm" or "Correct" the row says so and offers the way back, for the person whose way it is and for a role that only checks values.
- R11. Overview, Triage, Endorsements and Outcomes open at their top. Every other topic opens beside its name, as today.
- R12. When something cannot be read, the page says what and why, keeps what is there, and offers "Try again" (table E). It never says "No open findings" when the findings could not be read.
- R13. After a start the Overview fills by itself: it asks for the endorsements, the summary and the score every 1.5 seconds, for each at most 20 seconds, and stops for each as it arrives.

**Links and buttons**

- R14. A link that only repeats the visible menu goes: "View findings" and "View values and sources" in the box "… items to review", and "View sources" in the Conflicts box when there is no conflict. Links to one certain place stay, and so does everything on Findings.
- R15. What leads somewhere is a link; what changes the file is a framed button. No button on this way is dark: "Confirm" and "Assign to me" become plain framed buttons, "Remove…" and "Add an endorsement…" get a frame, and the word "Recommended" loses its own. On the endorsements page the cards of the lines are white, and the box for the note is at most 560 pixels wide, so that the button stands beside it and not at the right edge.

**For everybody**

- R16. Keyboard, screen reader, 390 to 2,500 pixels wide, light and dark. At 768 and at 390 pixels no page on the way scrolls sideways; the values page does so today, by up to 46 pixels, and that is put right here.
- R17. In Triage's box the three results stand one below the other where it is narrower than 400 pixels. Today on a phone they stand side by side with 4 pixels between them.
- R18. None of these words is on the screen or in the manual: "nothing is charged", "no AI", "Preliminary", "Recalculated", "AI check", "What changed".

### Words on screen

Square brackets mark what comes from the file. A link is **bold**.

**A. The Overview's first box while the file is triaged.** The first line that fits counts.

| State | Heading | Sentence | Link or button |
|---|---|---|---|
| Nobody's, and this person may take it (`claim`) | Start here | "This file is assigned to nobody. Assign it to yourself, then decide in Triage." | Button "Assign to me" |
| It waits on somebody else, not overdue | Next step | "This file waits on [the broker] until [Jan 6]." Without a date: "This file waits on [the broker]." | **Back to the work queue** |
| Needs information, may send it on | Start here | "Information is missing: [industry type]. In Triage you can send the file on without it, or decline it." | **Go to Triage** |
| Needs information, may not | Start here | "Information is missing before this file can be reviewed: [industry type]. Ask the broker for it." Muted: "When you have asked, record the wait under Findings. If you know the answer, enter it in Triage. A person who can send files on can do so without it." | **Review broker requests** |
| The guide suggests declining the file | Start here | "The appetite guide suggests declining this submission. Decide in Triage." | **Go to Triage** |
| Nobody's, and this person may decide | Start here | "This file is assigned to nobody. Decide on it in Triage, or assign it to an underwriter at the top of this page." | **Go to Triage** |
| Everything else, one's own | Start here | "Decide in Triage whether to review this file." Muted: "This only opens a page. The open items can wait." | **Go to Triage** |

| Who, otherwise | Heading | Sentence | Muted |
|---|---|---|---|
| Somebody else's file | Next step for [Priya Venkataraman] | The sentence of the state above, without its second half: "This file waits on the broker until Jan 6.", "Information is missing before this file can be reviewed: [industry type].", "The appetite guide suggests declining this submission.", "Decide in Triage whether to review this file." | The API's reason; for a person who may decide: "You can decide too, because you can assign files." |
| Nobody's, may only assign | Next step | "Assign this file to an underwriter, at the top of this page." | none |
| Nobody's, may do neither | Next step | "Somebody who can assign files gives this one to an underwriter." | The API's reason, if the role decides |
| The role checks values and does not decide, and a value is to check | Start here | The finding's own words, for example "SIC code is unconfirmed", with **Check the value and its source** | "[Priya Venkataraman] decides on this file in Triage." |

For a role that does not decide, on an assigned file: nothing muted. [industry type] is the name alone: "Information is missing: industry type." The reason in brackets stands only in Triage, in the part "What is missing". Before triage (received, extracted, cleared) there is no such box.

**B. Triage, above and below the buttons**

| State | Words |
|---|---|
| One's own, or nobody's and may decide | "Your decision: review this file, decline it or withdraw it." |
| It waits on somebody else | Above that: "This file waits on [the broker] until [Jan 6]. You can decide now anyway." |
| Somebody else's file, may decide | "Next step for [name]: decide on this file. You can decide too, because you can assign files." |
| Somebody else's file, may not | The API's reason |
| Nobody's | May take it: "Assign this file to yourself to decide on it." and "Assign to me". May only assign, or neither: the sentences of table A |
| The role does not decide | "Next step for [name]: decide on this file." |
| Needs information | "Ranking is on hold: [industry type] is missing." "Your decision: …" does not stand there then. Who may decide but not send on, further: "Ask the broker for it, or enter it below if you know it. A person who can send files on can do so without it." and **Review broker requests** |
| Below the buttons, small | "Start risk review records your decision to continue. It starts document checks, a summary and endorsement recommendations where available. Open items stay open. Cannot be undone." Then "Decline and Withdraw ask for a reason first."; who may send on: "All three ask for a reason first."; who may only send on, as today: "Send on asks for a reason first." |
| In the form "Send on to review…" | "Sending on starts document checks, a summary and endorsement recommendations where available. Cannot be undone." |
| Declined or withdrawn | "Declined by [name] on [date and time]." and "Reason: [reason]", two lines, then "Show all". One's own file: **Back to the work queue** |

The buttons are "Start risk review", "Send on to review…", "Decline…", "Withdraw…", in this order. "Re-score" stands 24 pixels apart from them.

**C. The Overview's first box from the review on**

"Continue review", from top to bottom:

1. "Risk review started by [name] on [date and time]". Sent on: "Sent on to review by [name] on [date and time]" and "Reason: [reason]", without the words the server puts before a reason. No name known, or it cannot be read: "In review since [date and time]". When a colleague had started it before this person's click: "This review had already been started."
2. The next step:

| State | Heading | Sentence | Link |
|---|---|---|---|
| A value is to check | Start here | The finding's own words | **Check the value and its source** |
| Nobody's file, and the person cannot simply go on | as in table A | "… Assign it to yourself, then go on with the review."; the others as in table A | "Assign to me" or none |
| It waits on somebody else | Next step | as in table A | **Back to the work queue** |
| The hand-off is held | On hold | "This file cannot be handed off yet. [The API's reason]." | **Clearance** |
| Otherwise | Next step | "Look through the [9] recommended endorsements, then hand the file off." One: "Look through the recommended endorsement, then hand the file off." None: "No endorsement is recommended. Look at the list, then hand the file off." Not there yet: without the number | **Endorsements and hand-off** |

   Somebody else's file: "Next step for [name]", the same sentence, no link; muted the API's reason, or "You can do this too, because you can assign files."
3. "Still open (n)": what the findings list, without the value above; four, then "Show n more"; **Review broker requests** when something is missing. Or "Nothing else is open.", or "No open findings."
4. "Waiting on [the broker]": "[loss runs] · Since [date] · Due [date] (overdue)" and **Manage wait**.
5. "Guide suggestion": "The guide suggests declining [XS]." and **Review XS in Triage**.
6. Muted, not while the hand-off is held: "Open items do not stop the hand-off."

| Stage | First card |
|---|---|
| Ready for rating | "Handed off ready for rating by [name] on [date and time]." Who has the file or handed it off, further: "Next step", "This file is done for now. The next one is in your work queue.", **Back to the work queue**. Last line: "When you have the outcome, record it under **Outcomes**."; who may not record one: "The outcome is recorded under Outcomes." |
| Bound, lost, withdrawn after the hand-off | "Recorded by [name] on [date and time]." and **Outcomes** |
| Declined, withdrawn before it | "By [name] on [date and time]." and "Reason: [reason]" |
| Blocked at clearance | "On [date and time]." and **Clearance** |

**The hand-off:** above the note: "4 items are still open. You can hand off anyway.", "1 item is still open. You can hand off anyway.", or nothing. **The values page:** "Confirmed by you." or "Corrected by you.", then **Back to the review**, before the start **Back to the file**.

**D. After a refusal or without an answer**

| The file, read again | What the person sees |
|---|---|
| In the stage that was asked for, by this person | The normal result, no message |
| In that stage, a start by somebody else | The normal result and "This review had already been started." |
| Beyond that stage | The Overview, no message |
| Declined or withdrawn meanwhile | "Review was not started. This file was declined meanwhile." (or "withdrawn"), and Triage's words for that stage |
| Still where it was | "Review was not started. [The API's reason]". No answer: "Review was not started. The workbench did not answer." |
| Still there, but changed | "Review was not started. This file has changed since you opened it. It has been reloaded: check it and try again." |
| It cannot be read either | "Could not confirm that the review started. [Reason] You can try again: a review starts only once." |

The others begin "Not sent on.", "Not declined.", "Not withdrawn.", "Not handed off."; when the file cannot be read either, "Could not confirm that the file was sent on.", "… declined.", "… withdrawn.", "… handed off.", then the reason and "You can try again." At the hand-off a changed file reads "Not handed off. This file has changed since you opened it. It has been reloaded: check it and try again." with the link **Activity**. The message stands at the button and nowhere else.

**E. What cannot be read:** "Could not load the score.", "… findings.", "… the endorsements.", "… the values.", "… who did this.", "… whether this file waits on somebody.", then the reason and the link-like button "Try again". The values page has **Back to the file** below it. The file itself: today's message and "Try again". When the score cannot be read, Triage has no decision buttons. When the endorsements cannot be read, that page has no hand-off button. When only the score or the wait cannot be read, the Overview's row stays.

### Acceptance

| | Proven by |
|---|---|
| AC1. Tables A and C, for each person and state (R1 to R3) | new `web/src/lib/next-step.test.ts` (25 cases) and `first-card.test.tsx` (23 cases) |
| AC2. Table B (R4, R5) | `triage.test.tsx`: "above the buttons, for the person looking" (6 cases), "says above and below the buttons …", "with information missing, …"; `index.test.tsx`: "offers “Assign to me” once: …" |
| AC3. Table D, never twice, never on a version unseen (R6 to R8) | new `decide.test.tsx` (21 cases, on the requests that are sent) |
| AC4. Landing, focus, one sentence for a screen reader, the pause and its end (R5, R9) | `index.test.tsx`: "leads to the overview after the start: …", "after “Assign to me” takes no second click either, …", "keeps the focus where the person takes it, …", "stays in Triage after a decline, …" |
| AC5. The value's row, what it says, the way back (R10) | `Review.test.tsx`: "a value a link came for" (8 cases) |
| AC6. The pages of the way start at their top (R11) | `index.test.tsx`: "adds no room above …" (4 cases) |
| AC7. Nothing read, nothing lost (R12) | `index.test.tsx`: "keeps the page when a later read fails, …"; new `handoff.test.tsx`; `first-card.test.tsx`; `Review.test.tsx`: "offers another try and the way back …" |
| AC8. Asking stops (R13) | `first-card.test.tsx`: "after a start made here asks until each result is there, …", "opened from the queue asks for nothing twice", "asks for recommendations that are still to come, …" |
| AC9. The whole way in a browser with the mouse, double clicks included (R1, R5, R6, R9 to R11, R13) | new `web/e2e/next-step.spec.ts`: "from the queue to the hand-off by doing what each page says" |
| AC10. On a phone, and at 768 × 900 for the width: a request that never arrives, a start by a colleague, an answer that is lost; Triage, the Overview, the values and the endorsements do not scroll sideways (R6, R16) | same file: "on a phone: a decision refused, already made or without an answer is said once, where the file stands" |
| AC11. The links of R14 are gone, the words of R18 nowhere | `overview-attention.test.tsx`; `rg` in the checks; the walk |

### Scope Boundaries

- Not here: any change in the server, in what a start sets off, in who may do what, in the work queue, in Findings, Clearance or Drafts.
- The score can still change some seconds after a start, when the documents are read against the playbook. The page shows the new number, as today, and does not say that it was different.
- "Read for the playbook", "Write it again" and the agents' run buttons keep their words and look.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **One pure function per page says what comes next, `web/src/lib/next-step.ts`.** It reads only what the API answers: the stage, `allowed_actions` with `allowed`, `role_allows` and `reason`, who has the file, what is missing, the wait. No role is named and no rule of the business is repeated. "Whose decision is it" is one function, `whose()`, used by the Overview, Triage and the values page, so that two pages never say two things. In review it asks `adjust_endorsements`, because `hand_off` is also refused for other reasons.
- KTD2. **One new card, `first-card.tsx`,** for all stages. It has the queries of the boxes beside it, so opening a file costs no second answer. Who started, declined or handed off comes from the activity's `submission.stage_changed`; a name is shown only when a person did it.
- KTD3. **One hook for every decision, `decide.ts`.** Send once; on failure read the file; its stage decides. It remembers the version a decision went out on when nobody could confirm it, and compares it with the version on the screen before it sends anything again. A lock in the hook stops the second click, because the button is drawn as locked only after it: without the lock the browser test saw two requests. The server refuses a repeated decision by the file's stage in any case.
- KTD4. **The page owns the landing.** It goes to the Overview, puts the focus on the first heading once for each decision, and marks itself with `data-settling` and `pointer-events: none` for 600 ms. A browser test waits for the end of the pause by that mark and never by a time.
- KTD5. **An error becomes words in one place, `lib/api/client.ts`:** what the API said, or "The workbench did not answer." The message at the top of the page about a changed file is left out only for a decision, which says it itself at the button.
- KTD6. **`Failed` in `states.tsx`** gets "Try again". A page goes away only when the file is gone or may not be seen (403, 404), never because a later read failed.

### Beyond the approved design

Three states the design does not name. The coordinator agreed; the design's author checks them in the walk.

1. **Nobody's file that is already in review:** "This file is assigned to nobody. Assign it to yourself, then go on with the review." with "Assign to me". A person who may decide gets the normal row.
2. **The guide's suggestion for one line** is a plain sentence, "The guide suggests declining XS.", without the coloured mark, so that `AGENTS.md` needs no further place for it.
3. **The file cannot be read after an unanswered decline, withdrawal, sending on or hand-off:** "Could not confirm that the file was declined. [Reason] You can try again."

### Size

1,028 lines added and 203 removed outside tests and documents: the first group 931 and 155, the second 97 and 48. The largest: `first-card.tsx` 326, `next-step.ts` 202, `decide.ts` 129, `triage.tsx` 112/92. Tests: about 1,140 added, 30 removed. The size comes from the states: about a third is for what is refused, lost, unread or somebody else's.

### Requests

Counted in a browser, on release 1 and with this change:

| Page | Before | After | Added |
|---|---|---|---|
| Overview, triaged | 8 | 8 | none |
| Overview, in review | 8 | 10 | activity, endorsements |
| Overview, ready for rating or ended | 8 | 9 | activity |
| Triage, triaged or in review | 11 | 11 | none |
| Triage, declined or withdrawn | 11 | 12 | activity |
| Endorsements; Outcomes; values | 10 | 10 | none |

After a start: the endorsements, the summary and the score at most 15 times each, and in the draft one to three times. All of them only read.

---

## Implementation Units

### First group: what comes next, and the start

**U1. The words and the decision.** R1 to R3, R6 to R8, R12. Files: `web/src/lib/next-step.ts` and its test, `web/src/pages/submission/decide.ts` and its test, `web/src/lib/api/client.ts`, `handoff.ts`, `triage.ts` (the five decisions go through `decide()`), `web/src/lib/open-file.ts`, `format.ts` (`formatDay`, `firstLower`), `url-state.ts` (`useTopicLink` of release 1 also without a place), `web/src/components/ui/states.tsx`.

**U2. The Overview and the landing.** R1, R4, R5, R9, R11 to R13. Files in `web/src/pages/submission/`: `first-card.tsx` and its test, `index.tsx`, `index.test.tsx`, `shared.tsx`, `assignment.tsx`, `layout.tsx` (`FROM_THE_TOP`), `overview-attention.tsx` and its test, `submission.tsx`, `risk/waiting.tsx`.

**U3. Triage.** R4, R5, R14, R17. Files: `triage.tsx` (`Decisions` and what stands around it), `triage.test.tsx`; `web/e2e/triage-parts.spec.ts`, `triage.spec.ts`, `ingestion.spec.ts`.

Verification of the group: AC1 to AC4, AC6, AC8. In the draft: 62 test files, 1,097 tests, types and lint without errors. In between, the link to the value opens the values page without the row open; that comes with U4.

### Second group: the values, the hand-off, the documents

**U4. Values and conflicts.** R10, R12, R14, R15. Files: `web/src/pages/Review.tsx`, `Review.test.tsx`, `web/src/pages/submission/file.tsx`. The two columns of the values page get `min-w-0`, so that a long line no longer widens the page on a phone.

**U5. Endorsements and hand-off.** R6 to R8, R12, R15. Files: `handoff.tsx`, `handoff.test.tsx` (new), `web/e2e/handoff.spec.ts`, `web/e2e/next-step.spec.ts` (new).

**U6. Documents and manual.** Files: `AGENTS.md`, `docs/plan.md`, `docs/screens.md`, `docs/contracts/whole-path.md`, `docs/manual/`.

- **`AGENTS.md`, one addition** under "Web", after the point on a submission's content: "What comes next in a submission file is worked out in one place, `src/lib/next-step.ts`, from the stage, `allowed_actions`, who has the file, what is missing and the wait. A page takes its words from there and never words it itself. A decision on a file goes through `useDecision` (`pages/submission/decide.ts`), which never sends one twice."
- **`docs/plan.md`, section 14, point 80** (or the next free number): "**The way through a file** (decided by the owner, 29 December 2026; `docs/screens.md` section 3). No record, permission, route or migration. The Overview's first box says what comes next for the person who looks and leads there. "Move on to review" is now "Start risk review" and leads to the Overview, as the hand-off does. After a refusal or without an answer the file is read again and its stage decides; nothing is sent twice. Links that only repeat the menu go, and no button on this way is dark."
- **`docs/screens.md`:** in section 3 a new part "What comes next" with tables A to E, and "The overview starts with the Findings count" becomes "Below what comes next stands the Findings count"; in section 4 the button's new name and table B; in the drawing the button's name.
- **`docs/contracts/whole-path.md`:** in the two tables where the action is named, "Move on to review" becomes "Start risk review (move on to review)". The action's name `move_to_review` and its label in the API stay; the label is on no screen.
- **Manual, texts**
  - `underwriter/slides/file.html`, third and fourth step: "The first box on Overview says what comes next and leads there. Below it: Score, Key figures, Summary, Insured and Conflicts." and "Each summary sentence ends with a count of its sources; Write it again rewrites it. Open files stay as tabs above the header." Note: "The summary is written by itself when the risk review starts."
  - `underwriter/slides/triage.html`, the step with the buttons: "Choose Start risk review, Decline… or Withdraw…. Decline and Withdraw ask for a reason first. After the start, Overview says what to do next." In the picture's description, "Start risk review" for "Move on to review".
  - `underwriter/slides/review.html`, first and third step: "From a file, open “Review values against their source”, or follow “Check the value and its source” on Overview." and "Press Confirm, or Correct with the right value and a reason; the link beside it leads back. ✦ marks a value from AI, not yet confirmed."
  - `underwriter/slides/handoff.html`, third step: "Add a note for the log if you wish and press Hand off ready for rating. Overview then leads back to your work queue."
  - `underwriting_assistant/slides/role.html` and `triage.html`: "Start risk review" for "Move on to review". `review.html`, first step: "From a file, open “Review values against their source”, or follow “Check the value and its source” on Overview. The AI mark means no person has confirmed it."
  - `underwriting_manager/slides/triage.html`: the note "A file that is ready also offers Start risk review."; second step, last sentence: "It moves to In review, and Overview opens."
  - `docs/manual/README.md`, under "How it was made": one line naming the pictures taken again and the date.
- **Manual, 15 pictures**, 2160 × 1350 in 256 colours (window 1440 × 900 at 1.5), made-up data, the same person and file where the book still has it: the five Overviews `file.png` (underwriter, underwriting_assistant, configuration_approver, administrator, pricing_actuary); Triage: `triage.png` (underwriter, underwriting_assistant, underwriting_manager) and `configuration_owner/screens/queue.png`; Endorsements: `handoff.png` (underwriter, underwriting_manager); values: `review.png` (underwriter, underwriting_assistant), `underwriting_manager/screens/values.png`; `underwriter/screens/outcomes.png`. Then `uv run python scripts/manual/build-pages.py`.
- **Left alone:** `docs/manual/reports/` and `docs/lanes/`, which are records.

Verification of the group: AC5, AC7, AC9 to AC11; `build-pages.py --check`; every sentence of the manual checked against the running app.

---

## When release 1 is on main

The draft stands on commit `4023a18` of release 1. Release 1 is on main as `0269d631be1a32b0b95a5f4f774ea288a0601e1c`, and both commits have the same tree, `b8044b5b4e706379a349c605d6e1b77d24f1d469`, so this table holds as it stands.

| What | As the draft expects it |
|---|---|
| `web/src/pages/submission/triage.tsx` | `Decisions` takes `explain` and is drawn three times, the last time with it; the words above and below the buttons are inside it. This change replaces the whole function and drops `explain`. `Detail` has `id`, `title`, `hint`; "What is missing" is the first of them. `openPart` and `FlagsHint` come from `flags.tsx` |
| `web/src/lib/url-state.ts` | `useTopicLink(topic)` gives `(place) => { to, state }` and keeps the open files. Every link of this change goes through it |
| Places in Triage | `#tier`, `#line-<line>`, `#premium-<line>`, `#missing`, on `details[data-detail]` |
| Words | "Your decision: move this file on to review, …", "Moving on to review starts …", "In review since …", "Ranking is on hold. To check for …", "Send on asks for a reason first." This change replaces the first, the second and the fourth |
| `web/e2e/helpers.ts` | `fileToWork(page, name, ...lines)` returns `{ id, version }`; `fileInReview(page, ...lines)` |
| `web/e2e/triage-parts.spec.ts` | three tests, the first ending with a click on "Move on to review" and "In review since …"; in the third the results stand side by side at 390 pixels. If release 1 stacks them already, R17 is done and that test does not change |
| `triage.test.tsx` | the block "Triage in two parts" with its helpers `part`, `title`, `ready`; the three tests named under "Existing tests" |
| The server | reading a file leaves its version alone (`api/app/activity.py`, `reading`). The lost-answer cases count on it: a version that rises by a read would read as a change by a colleague |
| Test counts | 1,008 unit tests before, 1,112 after |
| Documents | point 79 in `docs/plan.md` section 14; the manual's Triage pages and pictures as release 1 left them. The draft has not seen them |

In `triage.tsx` this change writes `Decisions`, `DecisionWords`, `FORMS` and `STARTS`; the rest of that file needs only the sentence "Ranking is on hold: …", `Failed` where the score cannot be read, and the three results of R17. The counts in this plan are the draft's; the report names those of the finished change beside them.

---

## Existing tests

No picture-comparing tests exist. No server test changes.

**Browser tests: four files.**

| Test | What changes | What it still proves |
|---|---|---|
| `ingestion.spec.ts` "a fresh … delivery reaches ready for rating" (5) | the button's new name; after the hand-off the stage is read in the header, then the endorsements are opened for "Handed off ready for rating by Priya" | a delivery is taken in, cleared, triaged, moved on or sent on, and handed off. **Goes on with the mouse** after the start |
| `triage-parts.spec.ts`: renamed to "on a phone, by keyboard: Triage opens as a summary, and one click starts the review" | the button's new name; the focus is on "Continue review"; Triage is opened again, by keyboard, for "In review since …" | everything release 1 made it for |
| `triage-parts.spec.ts` "the readings fit the box at phone, tablet and desktop widths, including both score chips" | at 390 pixels the results stand one below the other, as at 768 (R17) | at seven widths: nothing overflows, each result stands under its heading |
| `triage-parts.spec.ts` "closing a second file while typing a reason leaves the tier closed and the page in place" | before the click on the other file's close button the test scrolls the page and makes sure that `window.scrollY` is above 0; where the page is too short to scroll, it makes the window lower first. Run alone, the page starts at 0 today, and the test proves nothing | closing another file leaves the page where it was, the tier closed and the typed reason in its box |
| `triage.spec.ts` "a person declines a submission whose decline is suggested, with a reason" | the reason is looked for in Activity, because Triage and the Overview now show it too | the reason is asked for, and it is logged |
| `handoff.spec.ts` "adjust the endorsements, hand off, record quoted then bound" | after the hand-off the endorsements are opened again by their address | the topic says who handed off; then quoted and bound |

After a decision a test may go on with an ordinary click: Playwright waits until the page takes clicks again. `next-step.spec.ts` and `ingestion.spec.ts` do so, and the first also waits for `[data-settling]` to be gone, so a pause that never ends fails both. No test may wait a number of milliseconds for it.

**Unit tests**

| Test | What changes | What it still proves |
|---|---|---|
| `overview-attention.test.tsx` "separates unconfirmed checks from missing information and opens the existing requests" | the line about "View values and sources" goes with the link | the two lists, the counts and the way to the requests |
| same, "keeps findings available without a broker action" becomes "has no link that repeats the menu, and none at all without a broker action" | "View findings" is gone | the count stays, and no link or button is offered that leads nowhere |
| same, "reports when the review items could not be checked" becomes "…, and reads them again on demand" | the reason and "Try again" | the failure is said, and a second try fills the box |
| `triage.test.tsx` "only names missing values that block the decline check in the ranking message" | the new sentence | the same: only values that block are named |
| same, "says above and below the buttons what they do, and only to who has them" and "with information missing, explains sending on only when allowed" (2) | the new words; the sentence about sending on stands in the form | each person reads only what they may do |

The common parts of `triage.test.tsx`, `index.test.tsx` and `Review.test.tsx` give the page a signed-in person and answers for the topics it now reads; no existing case of theirs changes for it. The recorded summary test passes as it is.

---

## Verification Contract

Run on a stack, a database and ports of your own, with made-up data and no model key.

1. After each group: `cd web && pnpm exec tsc --noEmit && pnpm exec eslint src e2e recorded-e2e && pnpm exec vitest run`.
2. On freshly seeded copies of the book, side by side: `next-step`, `handoff`, `triage`; `ingestion`; `triage-parts`, `triage-depth`, `tier-score`, `submission-file`, `playbook`, `property`; then `brief`, whose follow-ups the new tests must not add to.
3. The recorded summary: `uv run python -m app.seed --as-of 2026-11-16` in `api/`, `MODEL_MODE=replay`, `cd web && pnpm test:recorded-summary`.
4. `rg -n "Move on to review|View findings|View values and sources" web/src docs/screens.md docs/manual -g '!reports'` finds one line, the link "View values and sources" on the Findings topic (`risk/findings.tsx`), which stays. `rg -n "nothing is charged|Preliminary|Recalculated|AI check|What changed" web/src docs/manual` finds nothing.
5. `uv run python scripts/manual/build-pages.py --check`
6. `make check`, then `bash scripts/ci/browser-tests.sh`. The coordinator says where whole runs go.

Run with the draft: 1, 2 and 3, and every other file of the browser tests. Not run: the Python tests (no server file changes), the runs as of other days, with requests sent again, and of the whole set in one go.

### Two rules for the tests

Learned in release 1. They hold for every test that this change adds or changes. The draft does not follow them everywhere yet.

1. **Two sources, two values.** Where a title, a count or a line sums up content that is drawn elsewhere, the test gives the two sources different values, so that reading the wrong one fails. Here these are "Still open (n)", "… items to review", "4 items are still open", the number of recommended endorsements, the names of what is missing, and the time of the start. In the draft's `first-card.test.tsx` the file's `stage_entered_at` and the start in the activity have the same time, and every endorsement is a recommended one: both need a second value.
2. **A link with its page, scroll and focus with the mouse.** A link inside a file is tested with the page that owns the address (`SubmissionPage`; `ReviewPage` for the values), not on its card alone. Where a check of scroll or focus follows a click, the browser test clicks with `page.mouse` at the element's box, because `Locator.click` may scroll the page first. `page.mouse` does not wait for the pause of R9: after a decision the test first waits until `[data-settling]` is gone. The draft's new browser test clicks through the locator everywhere.

### Slips to try

Make each one, see the named test fail, take it back. All were caught in the draft.

| Slip | Caught by |
|---|---|
| No lock against the second click | `decide.test.tsx` "goes out once for a double click, …"; AC9 |
| The lock never opens again | `decide.test.tsx`, seven cases |
| A lost answer counts as a failure without reading the file; a decision is sent again by itself | `decide.test.tsx`, six and seven cases |
| The next try goes out on a version a colleague made meanwhile | `decide.test.tsx` "after a lost answer says that a newer version has come by itself …" |
| A colleague's start is not said; a late answer pulls the person away; "declined meanwhile" reads as "changed" | `decide.test.tsx` |
| A decline leads to the Overview; the start stays on Triage; no focus on the heading | AC4 |
| No pause after a decision; a pause that never ends | AC4; the second also AC9 |
| No pause after "Assign to me": the second click starts the review | AC4 |
| The reason in brackets in the sentence | `triage.test.tsx` "names what is missing in the message, …" |
| On hold, and yet "Open items do not stop the hand-off." | `first-card.test.tsx` "on hold leads to the clearance, …" |
| A failed later read takes the page, or the note typed on it, away | AC7 |
| "Assign to me" twice | AC2 |
| Endorsements opens beside its name | AC6 |
| A person who can assign is told that the file is theirs; a role that only checks values is sent to decide | AC1, AC5 |
| An overdue wait, or the underwriter's own, holds the next step | `next-step.test.ts` |
| Asking never stops; it never starts | AC8; the second also AC9 |
| The server's words before a reason are shown | `first-card.test.tsx` "says who sent a file on …" |
| The number of open items at the hand-off, or the way to Activity, is gone | `handoff.test.tsx` |
| The value's row stays closed; no way back; a way back also on somebody else's file | AC5 |
| Triage says "Your decision" to everybody, or leaves out why not | AC2 |
| The values page is wider than a phone | AC10 |

### What only a person in a browser can judge

At 1440 × 900, 2500 × 1300, 768 × 900 and 390 × 844, light and dark:

1. From the queue to the hand-off with Ironvale Builders Group (three lines) and Vesperhill Construction (one line), doing only what the page says. Would somebody know at each page what to do, without a word from outside?
2. Tables A to C as underwriter, second underwriter, manager, assistant and CUO: does the row ever ask for something that is not this person's?
3. A wait on the broker, then overdue, then on the underwriter.
4. A start with the network off, with the server stopped, answered late while another topic is open, and in two windows.
5. Each part that can fail to load, one at a time, and "Try again".
6. Keyboard only, and once with a real screen reader: is "Risk review started." heard once, and is it clear where one stands?
7. The three points under "Beyond the approved design".

---

## For the owner before the merge

- **New on screen:** the first box on the Overview at every stage from triage on; "Start risk review" for "Move on to review"; the page goes to the Overview after a start, a sending on and a hand-off; the values page says "Confirmed by you." and leads back; "Try again" behind every message that something could not be loaded.
- **Gone:** "View findings", "View values and sources", and "View sources" when there is no conflict. The wish about the link "Triage" is applied to the whole way.
- **Look:** "Confirm" and "Assign to me" are no longer dark; "Remove…" and "Add an endorsement…" have a frame.
- **On a phone** the values page no longer scrolls sideways, and in Triage's box the three results stand one below the other.
- **A manager** gets no link on somebody else's file, but may do everything there and is told so.
- **Beyond the approved design:** the three points under that heading.
- **Tests:** the four browser test files and the six unit tests under "Existing tests". They change because the button has a new name and the page now leads on; the scroll test in `triage-parts.spec.ts` changes because it proved nothing when run alone.
- **`AGENTS.md`:** one addition: where the words for the next step stand, and that a decision goes through one hook.
- **Manual:** sentences on eight pages, one line in its README, 15 new pictures. The published copies do not change by themselves.
- **GitHub:** about 15 seconds more in all. No existing browser test moves to the other half.

### Before and after, to slide

The owner decided on 29 December 2026 that every change people will see is shown to them with a picture before and a picture after, and a slider between the two. The designer makes the pairs; they are not part of the coding session. Each of these eight pages is taken at 1440 and at 390 pixels wide: before from main at `0269d63`, after from the finished change, with the same made-up file, person, window and place on the page.

| | Page | File and person | What the pair shows |
|---|---|---|---|
| 1 | Overview, triaged | nobody's file, an underwriter who may take it | "Start here" with "Assign to me" in the box and no longer dark; "View findings", "View values and sources" and "View sources" gone |
| 2 | Overview, triaged | somebody else's file, a manager who can assign | "Next step for …", without a link, and "You can decide too, because you can assign files." |
| 3 | Triage, triaged | one's own file, an underwriter | "Start risk review" and the words above and below the buttons; at 390 pixels the three results one below the other |
| 4 | Triage, declined | one's own file, an underwriter | who, when and why, and the way back to the work queue |
| 5 | Overview, in review | one's own file with a value to check, an underwriter | "Continue review" |
| 6 | The values page, right after "Confirm" | the same file and person | "Confirmed by you." and "Back to the review"; at 390 pixels no scrolling sideways |
| 7 | Endorsements and hand-off, in review | one's own file with open items, an underwriter | "4 items are still open. You can hand off anyway.", the frames, the white cards, and the note's box beside the button |
| 8 | Overview, ready for rating | one's own file, an underwriter | who handed off and when, and the way back to the work queue |

Not in a pair: the row on one's own triaged file with "Go to Triage", the messages of table D, and "Try again". Points 1, 4 and 5 of the walk show them.

---

## Definition of Done

- AC1 to AC11 hold, and every slip was seen to fail its named check.
- Only the existing tests named above changed, in the way described.
- "When release 1 is on main" was gone through before this plan was handed in. The report names the counts of the finished change.
- All checks of the Verification Contract pass; what was not run is named in the report.
- The documents, the manual and `AGENTS.md` say what the app does.
- No code of attempts that were given up is left, and no file of the draft that is not named here.
- **Undo:** revert the pull request. No data, record or setting changes, and files that were moved on or handed off meanwhile stay as they are.
