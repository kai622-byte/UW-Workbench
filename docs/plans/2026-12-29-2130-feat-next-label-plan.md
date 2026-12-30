---
title: The label "Next" on the way through a file - Plan
type: feat
date: 2026-12-29
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The label "Next" on the way through a file - Plan

The change was built first, from this plan, and the plan was then corrected to what was built and agreed.

## Goal Capsule

- **Objective:** On every page between the work queue and the hand-off, one small arrow with the word "Next" stands at the thing to click now, so that a newcomer finds it without reading. It never pushes anybody to do another person's work, and it goes by itself for somebody who knows the way.
- **Means:** One component draws the label, its short movement and, while the thing is out of the window, a bar that leads to it (KTD1). Where it stands follows from the function that already words the next step (KTD2). How many files a person has decided on is kept in their browser (KTD4).
- **Authority:** `AGENTS.md`, then this plan. The owner approved the design on 29 December 2026. Its words are in this plan and are final.
- **Draft:** The coordinator hands over a patch with code and tests. It stands on commit `9e021b5` of the release before it, "The way through a file", whose files are the same as on `main`, and was built and run outside the checkout; the figures and proofs below come from it, unless they are called those of the finished change. It proves that the plan works, and it is not applied: the coder writes the code from this plan. Its tests may be taken over, each one after it has been read against this plan and against "Two rules for the tests". Where draft and plan differ, the plan counts. Documents, manual and pictures are not in it.
- **Stop conditions:** Stop and report when a word on screen would have to differ from this plan, when an existing test other than those under "Existing tests" fails or would have to change, when a server file, stored field, migration, permission or library would have to change, or when the change passes 850 added lines outside tests and documents.
- **Execution profile:** One pull request, two groups of commits (U1 and U2, then U3 to U5), and after them the repairs from the designer's walk and the reviews (U6), each passing its checks. It needs the release "The way through a file", which is on `main` as `b26e698`. It is complete by itself.

---

## Product Contract

### Summary

The Overview's first row, the decisions in Triage, the value to check, the endorsements page and the end of the way each carry "Next" on the person's own files. In the work queue it stands behind the insured's name in the first row that is theirs. On every other topic of a file it stands in the topic list, at the way back. It moves for about two seconds when a page opens. After three files nothing moves any more, after ten the labels are gone, and a switch in the person's menu turns them on or off.

### Problem Frame

The pages now say in words what comes next. Somebody who does not know the workbench still has to find those words among everything else, on a window up to 2,500 pixels wide, and in the queue nothing says that the name is what opens a file.

### Requirements

**Where it stands**

- R1. At most one "Next" is on the screen, the bar included, and wherever table A names a place there is exactly one, in the window when the page opens. It stands only on a file that is this person's: assigned to them, or nobody's and theirs to take, to decide on or closed by them. A person who can assign files gets none on somebody else's file; their buttons work as before.
- R2. One exception: a role that only checks values gets it for a value to check, on every file, and nowhere else.
- R3. It never stands on something this person may not do, on a grey button, on a paid button, on a page whose data could not be read, or while a page still loads. On the Overview the row keeps it when only the score, the wait or the names of who did what cannot be read. It appears once, when it is known where it belongs. While the file itself could not be read again it stands nowhere, neither in the topic nor in the topic list, until it has been read.
- R4. On any other topic of the file it stands in the topic list, at the topic that leads back to the way, without movement; nowhere, if that would lead away from the step on the page or back to one already done (table A). That name is a link in colour and underline only while it carries the label.

**How it looks and moves**

- R5. "Next" in a filled arrow in the link colour, 24 pixels high, pointing at the thing: before a link or a button, behind a name. With a link it is one link, at least 36 pixels high. Beside a button, a frame or the box of a form its room stays reserved while the labels are on, also while an answer is on its way, so that the button keeps its place; "Run the recommendations" keeps it without that, at the right end of its row. The rows of the work queue are as high as before this change (42 pixels), with every name on one line with its neighbours: there the link reaches into the row's own space above and below. Names in the topic list keep their height and place. Where something may still move is said under "Known, and left as it is".
- R6. The three decisions in Triage stand in one thin frame, and so do "Confirm" and "Correct". The label points at the frame: the page does not say which. The label and its frame always stand side by side; in a narrow box the buttons wrap inside the frame. "Re-score" stands outside. Without the label's person there is no frame.
- R7. A ring grows out of the thing and fades, twice, starting half a second after the page stands, and once more after 8 seconds; the label takes a small step in the same time. Any click, key or scroll stops it for as long as the label stays at that thing. The movement belongs to the thing, not to the place on the page: when the label comes to it again, because its topic is opened again, the keyboard returns to its row or the labels are switched on again, it plays as on a first visit. "Cancel" after "Correct" does not play it again. A thing that was out of the window may move once more when it comes into it, after the bar has led there. After a refusal, in an open form, and in the topic list nothing moves. With "reduce motion" set on the device nothing moves anywhere.
- R8. While the thing is out of the window, a bar at the lower edge says what comes next and holds the label, pointing up or down, with one link. For a step that only opens a page it is that link. For a decision it is a button that looks like a link and only brings the decision into the window, and the keyboard to it; nothing is ever decided from the bar, also not by a double tap: after every link and button in it the page takes no click for 600 milliseconds, also when the link has opened another page, and an Enter that is held down through this pause decides nothing either. After a jump past the thing (the End key) the arrow points the right way. The bar covers nothing at the page's end, and goes when the thing is in the window or its topic is left.

**The work queue**

- R9. Above "To work" and "In review" stands what to click. The label is in the first row that is the person's own; for a person who can assign and decide, and has no file of their own there, in the first row that nobody has. Pointing at another own row, or reaching its name with the keyboard, takes it there after 150 milliseconds, with one ring; leaving the table brings it back without movement. On a touch screen it stays in the first own row.
- R10. When nothing is left to decide the page says so, and where the person's other files are (table B).

**For somebody who knows the way**

- R11. Counted are the files on which this person started a review, sent on, declined, withdrew or handed off, each once, whatever else happens to it. After three nothing moves. With the tenth the labels go, and one sentence says so until the next click. A colleague's decision, a refused one and one that nobody could confirm do not count.
- R12. In the person's menu, directly below "Start page on this browser", stands a switch. Off stays off. On brings everything back and counts from zero.
- R13. This is kept in the browser, for each organisation and person, across signing out and restarting: at most nine file numbers, and only the word "off" once the labels are gone. Nothing of it goes to the server. If the browser keeps nothing, the labels are there and the switch holds until the page is loaded again. Two windows add to one count.

**For everybody**

- R14. A screen reader hears "Next step" with the link, the button or the group, never the label itself, and the label never moves the focus. Keyboard, 390 to 2,500 pixels, light and dark.

### Words on screen

Square brackets mark what comes from the file. A link is **bold**.

**A. Where the label stands, on a file that is the person's**

| Page and state | At | In the bar |
|---|---|---|
| Overview, to work or in review | the row's link, or "Assign to me" | the row's sentence and its link; for the button **Go to “Assign to me”** |
| Overview, in review and on hold | nowhere | |
| Overview, ready for rating, also for who handed it off | **Back to the work queue** | the same sentence and link |
| Triage, to work, with "Start risk review" or "Send on to review…" | the frame around the decisions | "Review this file, decline it or withdraw it." **Go to your decision** |
| Triage, nobody's and theirs to take | "Assign to me" | "Assign this file to yourself to decide on it." **Go to “Assign to me”** |
| Triage, information missing, not allowed to send on, while the file waits on somebody else and is not overdue | "Overview" in the topic list; the link "Review broker requests" stays, without the label | none |
| Triage, information missing, not allowed to send on, otherwise | **Review broker requests** | "Ask the broker for it." and the link |
| Triage, a form for a reason is open | the box until something is written, then the form's button | none |
| Triage, after a refusal that leaves only the typed words and "Cancel" | the frame again, if there is still something to decide; else nowhere | as above |
| Triage, declined or withdrawn, one's own file, or one that nobody has and this person closed | **Back to the work queue** | "[Declined]." and the link |
| Values, opened by "Check the value and its source" | the frame around "Confirm" and "Correct"; afterwards **Back to the review** or **Back to the file**. For any other value nowhere, before and after the click | "Confirm the value or correct it." **Go to [SIC code]**; afterwards "Confirmed by you." and the link |
| Endorsements, in review | "Hand off ready for rating" | "Look through the [9] endorsements, then hand off." **Go to the hand-off** |
| Endorsements, the rules never ran | "Run the recommendations" | "No recommendations have run on this submission yet." **Go to “Run the recommendations”** |
| Endorsements, while they are being worked out, or on hold | nowhere | |
| Endorsements, in review, nobody's and only theirs to take | nowhere, because the file has to be taken before it can be handed off; on its Overview the label stands at "Assign to me" | |
| Overview, at any other stage | nowhere | |
| Any other topic, to work, while the file waits on somebody else and is not overdue | "Overview" in the topic list | none |
| Drafts for the broker, information missing, not allowed to send on, otherwise | nowhere | |
| Findings, information missing, not allowed to send on, before a wait is recorded | nowhere | |
| Any other topic, to work, otherwise | "Triage" in the topic list | none |
| Clearance, in review and on hold | nowhere | |
| Any other topic, Triage included, in review | "Overview" in the topic list | none |
| Any other topic, at any other stage | nowhere | |

For another topic the first line that fits counts. The topic list takes the wait from the answer the file's header has read already. Until that answer is there it shows no label, and if it cannot be read, "Triage" carries it. For somebody who may only take the file it is "Triage" at once, whatever the wait. While a form for a reason is open in Triage, the topic list shows none.

With one endorsement the bar says "Look through the endorsement, then hand off."; with none "No endorsement is recommended. Look at the list, then hand off."; with a number not known "Look through the endorsements, then hand off."

**B. The work queue**

| State | Words | "Next" |
|---|---|---|
| "To work" or "In review" with rows | Above the table: "Choose a file: click the insured’s name." The bar, if the row is out of the window: the same sentence and the name | in the first own row, or nowhere |
| "To work" is empty, "In review" is not | Above the table: "No files to decide right now. [3] files are in review." ("1 file is in review.") **Open In review** | at the link, if the queue shows "Assigned to me" |
| Both are empty, whatever tab is open | Above the table: "Nothing waits for your decision right now." | nowhere |
| "Assigned to me", and every tab is empty | In the table: "No files are assigned to you yet. A file comes to you when somebody assigns it to you, or when you upload its email under Intake and choose “Assign to me”." **Show everyone’s files** | nowhere |
| Filters without a match; other tabs; the queue cannot be read | Today's words | nowhere |

**C. The person's menu and the tenth file**

| Where | Words |
|---|---|
| Switch, below "Start page on this browser", for everybody who may read submissions | "Show the next step on this browser" |
| At the top of the page, once, until the next click | "You know the way now, so the “Next” labels are off. You can switch them on again in your menu." |
| For a screen reader, with the thing that carries the label | "Next step"; the frame of the values page is named "Confirm or correct" |

### Acceptance

- AC1. From the queue to the hand-off and back to the queue by clicking only what carries "Next": the insured's name, "Go to Triage", "Start risk review" in the frame, "Check the value and its source", "Confirm", "Back to the review", "Endorsements and hand-off", "Hand off ready for rating", "Back to the work queue". On each page exactly one label, and its thing in the window without scrolling (`next-step.spec.ts`, by mouse).
- AC2. On a phone, Triage opens with the bar. Its link brings the decisions into the window and the keyboard to "Start risk review", and nothing was sent. At 768 and at 390 pixels the label stands beside its frame (`next-step.spec.ts`; `next.test.tsx`).
- AC3. The ring and the step play when the page opens, stop with the first click, key, wheel or touch, and do not play again while the label stays there. With reduced motion the label stands and nothing plays. The browser test reads this from the page's running animations, not by waiting (`next-step.spec.ts`; `next.test.tsx`).
- AC4. The third decided file ends the movement. The tenth ends the labels and shows the sentence until the next click; after a reload they are still gone; the switch brings label and movement back (`next-step.spec.ts`; `knows-way.test.ts`; `AppShell.test.tsx`).
- AC5. Somebody else's file has no label on any page, also not for a person who can assign, whose buttons work; the CUO gets none in the queue (`next-step.spec.ts`; `triage.test.tsx`, `handoff.test.tsx`, `index.test.tsx`, `WorkQueue.test.tsx`).
- AC6. With a form open the label is at the box, then at the form's button; the three buttons keep their places (`triage.test.tsx`).
- AC7. On the endorsements page there is none while the recommendations are being worked out, one at "Run the recommendations" when they never ran, and one at the hand-off otherwise, also after a refusal, then without movement (`handoff.test.tsx`).
- AC8. In the queue it follows the pointer only to own rows and comes back; every line of table B (`WorkQueue.test.tsx`).
- AC9. Only a decision of this person's counts, once for each file; two people do not share a count; two windows do; without storage the switch holds until the page is loaded again (`knows-way.test.ts`, `decide.test.tsx`).
- AC10. On a phone two taps at the same point, 120 and 400 milliseconds apart, on "Go to the hand-off" send nothing, though the second lands on "Hand off ready for rating"; nor does Enter pressed twice or held down on "Go to your decision". After the pause a new tap or a new Enter decides (`next-step.spec.ts`, the taps at 390 and 480 pixels, Enter at 390; `next.test.tsx`).
- AC11. Whoever leaves a topic while its bar is shown, by the bar's own link or by the topic list, finds one label on the next page and no bar of the old one, and the right one after coming back (`next-step.spec.ts`, on real pages, without a stand-in for the observer).
- AC12. At 390, 1440 and 2,500 pixels the row with the label is as high as its neighbours and every name stands on the line of its broker; the marked name in the topic list keeps its height of 36 pixels; the hand-off keeps its place while its answer is on its way (`next-step.spec.ts`).
- AC13. A file with information missing that the person may not send on, followed through its links before a wait is recorded, during it and after it is overdue: the label never stands at a step already done and never leads back to where the person came from (`index.test.tsx`).

### Scope Boundaries

- No server file, route, stored field, migration, permission or library. No request is added.
- The words and links of the release before stay as they are, with and without the label.
- Not here: marks at what a click has changed, and anything about the score or paid work.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **One component, `web/src/components/next.tsx`.** `Next` takes a function and gives it two things: the label (`tag`) and what the thing itself needs (`thing`: a ref, `aria-describedby`, `data-moving`). So a link, a button, a frame of buttons, an input and a name in a table all use it without wrappers of their own, and for a link the bar draws the same link a second time. It asks an `IntersectionObserver` where the thing is, minus the height of the header that stays in view. Until the first answer the label's room is there and empty. A thing without a size gets neither label nor bar, but a size alone does not say that a topic is hidden: the observer reports nothing when a thing that is out of the window already is hidden, and its bar would stay. `NextScope` in the same file says it. `index.tsx` puts it around every topic, visible only while the topic is the open one and the file could be read. What was measured, and whether the movement was stopped, goes with the thing it belongs to. While the bar is shown, a scroll of the window turns its arrow.
- KTD2. **Where it stands is not decided there.** `whose()` and the steps of `lib/next-step.ts` decide it, as they decide the words. New in that file: `goesOn()`, whether the way goes on with this person ("yours" or "open"); `menuLabel()` for the topic list, which also takes the wait, and asks `beforeReview()` itself whether the step is the request to the broker, so that the list and the row cannot drift apart; `recommendedCount()`, taken out of `first-card.tsx`; and a shorter form of `lookThrough()` for the bar, which stands only at a hand-off that is allowed. A step that is `held` gets no label, and "Assign to me" in the file's header gets none: there it is an offer (a colleague has the file, or the row could not be read), not the next step.
- KTD3. **The movement is CSS on `data-moving`,** with the delays in `index.css`: a ring drawn by `outline`, so that it needs no element, no shadow and no room, and the label's step by `translate`. The rule that switches every animation off under reduced motion covers it. The component only sets and removes the attribute, so tests read an attribute or `document.getAnimations()` and never wait. Use no timer for it; the two timers of this change are the 150 milliseconds of R9 and the 600 of R8.
- KTD4. **`web/src/lib/knows-way.ts` keeps the count** in `localStorage` under `uw.next.<organisation>.<person>`, as `lib/start-page.ts` does for the start page: up to nine file numbers, or `off`. It reads again before it writes, and follows the other windows by the `storage` event. The one place that counts is `decide()` in `decide.ts`, when the file's stage is the one that was asked for. After a failed answer it reads the activity for every decision, not only for a start as today, and counts only when the activity names this person.
- KTD5. **The bar's place is one element at the end of the page's content,** `NextBar` in `next.tsx`, drawn by `AppShell.tsx`: `position: sticky` at the lower edge, so it takes room at the end of the page and covers nothing there. During the pause after a decision (`data-settling`) it takes no clicks either. `NextBar` holds the pause after a click in the bar as well, because it outlives the link that leaves the page: for 600 milliseconds it stops every click in the window before it reaches anything, and marks `body` with `data-settling`. A new Enter in that time is such a click. The repeats of an Enter that was pressed on the bar or during the pause are stopped until the key is let go.
- KTD6. **A design rule holds the label together:** `NextTag` and the class `next-tag` only in `next.tsx` and in the topic list's file, `layout.tsx` (`design-rules.test.ts`). Its colours are the pair link and panel, which that test already holds at 4.5:1 in both themes.

### Beyond the approved design

The coordinator agreed; the design's author checks them in the walk.

1. **The bar's words for two buttons** the design does not name: "Go to “Assign to me”" and "Go to “Run the recommendations”", after the pattern "Go to [SIC code]".
2. **In the topic list the label stands behind the name** and points back at it, as in the queue, so that no name moves.
3. **On the values page only the value the way led to carries it.** The design gives it to "Confirm" and "Correct" however somebody came. But every value a reader gave is unconfirmed, often more than a hundred in a file, and opening any one of them would call it the next step, while the Overview names one. Decided by the design's author: this stays so, before and after the click. The way back stands at every value, the label only at this one.
4. **An open form has no bar.** Who scrolls away from it sees no label until it is back in the window.
5. **The column "Insured" is at least 240 pixels wide while it holds the label** (before 144), or a name with "Renewal" beside it would have no room. Only tables with many columns notice, as a manager's at 1440 pixels, which scrolls sideways inside its card already.

### Known, and left as it is

**Left open on purpose, for step 4:**

1. `docs/screens.md` does not have the repairs yet: in Triage and under Findings while information is missing, on Clearance on hold, on a file that nobody has after this person closed it, and the pause after a click in the bar. Until then this plan counts there.
2. "Cancel" in a form in Triage plays the movement again. After "Correct" on the values page it does not.
3. The list on the values page scrolls by itself. After one jump in it past the value, the bar's arrow can point the wrong way until the value crosses the edge of the window.

**Stays:**

4. When the file's header cuts a few pixels off a link (more than a tenth of its height), the link counts as out of the window and stands in the bar as well, while its words can still be read above. Both lead to the same place, and there is one "Next", in the bar.
5. In the work queue no room is reserved. Behind a short name, "Renewal" moves aside while the label is there; a long name is cut earlier.
6. On a phone the topic list is a row that wraps. When the label comes while a file loads, the names after it can move once. After a decline on a phone the sentence about the tenth file can stand above the window.
7. Rare cases in the queue and the count: an underwriter chosen by hand, "Anyone" included, is a filter, so today's words for a filter stand there instead of table B's; after the pointer has left the table, the label on the other tab does not move; going with the keyboard from a row into the bar brings the label back to the first row; a damaged entry in the browser can stop the movement or keep the labels, until the switch is used.
8. Older than this change: at 390 pixels the work queue is 406 pixels wide, and a reading that ends just short of the 20 seconds leaves "Recommending endorsements" standing until the page is read again.

### Size

The finished change adds 680 lines and removes 126 outside tests and documents (the draft: 733 and 122). `WorkQueue.tsx` and `AppShell.tsx` have 118 and 16 of them. The largest: `next.tsx` 183, `WorkQueue.tsx` 102/16, `triage.tsx` 68/33, `knows-way.ts` 65, `index.css` 51, `next-step.ts` 44/5, `handoff.tsx` 38/19, `Review.tsx` 37/18. Tests, with the browser tests and the helpers in `web/src/test/`: 1,987 added, 44 removed.

### Requests

None is added. Counted in a browser with and without the label: Overview 8, 10 and 9 (to work, in review, ready for rating), Triage 11, Endorsements, Outcomes and values 10 each. The topic list follows the wait that the file's header has read (`waitingQuery`, not enabled, in `index.tsx`) and asks nothing itself.

---

## Implementation Units

### First group: the label on a file's pages

**U1. The label, the bar and the count.** R3, R5, R7, R8, R11, R13, R14. Files: `web/src/components/next.tsx` and its test, `web/src/lib/knows-way.ts` and its test, `web/src/index.css`, `web/src/components/AppShell.tsx` (draws `NextBar`), `web/src/pages/submission/decide.ts` and its test, `web/src/design-rules.test.ts`, `web/src/test/setup.ts` (jsdom says neither what has a size nor what is in the window: everything is), `web/src/test/next.ts` (`nexts()`: what carries the label on the screen, by its words; it fails when a label has no thing or a thing no label).

**U2. The pages of a file.** R1 to R4, R6. **First in `lib/next-step.ts`, two things that step 2 left for this release:** the comment directly above `type Known`, in the words given below, and the sentence "This file is done for now. The next one is in your work queue." as `HANDED_OFF` beside `QUEUE`. It stands in `first-card.tsx` now, and `AGENTS.md` says that no page words the next step itself. Files: `web/src/lib/next-step.ts` and its test; in `web/src/pages/submission/` `first-card.tsx`, `assignment.tsx`, `shared.tsx` (`claim` becomes a function that takes the row's sentence), `triage.tsx`, `handoff.tsx`, `layout.tsx`, `index.tsx` and their tests; `web/src/pages/Review.tsx` and its test. `Way` in `first-card.tsx` draws a link of the card; given the row's sentence it carries the label, and Triage uses it for **Review broker requests** too. The look of a link that carries the label is `nextLink` in `next.tsx`.

The comment, word for word:

```ts
// Whatever a caller passes in from the API must be current. After a change made elsewhere the
// old answer is still in memory: `invalidateQueries` keeps drawing it until the new one has
// arrived, and an answer nobody invalidated counts as fresh for 15 seconds (`main.tsx`). So
// what ends a step removes or resets the answer that offered it (`reviewed` in
// `pages/Review.tsx`, `done` in `pages/submission/risk/waiting.tsx`), or the step just done
// is offered again.
```

For the label this means: it is drawn from the same answers as the row's words, never from one of its own, so it cannot point at a step that the words no longer name.

Verification of the group: AC1 without the queue, AC2, AC3, AC5 to AC7, AC9. In the draft: 1,257 tests, types and lint without errors. In between, the labels go after the tenth file without the sentence, and there is no switch; both come with U4.

### Second group: the queue, the switch, the documents

**U3. The work queue.** R9, R10. Files: `web/src/pages/WorkQueue.tsx` and its test. The rows know nothing of the label: a context around the table names the row, and the handlers for pointer and focus stand around the table.

**U4. The switch and the sentence.** R11, R12. Files: `web/src/components/AppShell.tsx` and its test, `web/e2e/next-step.spec.ts`.

**U5. Documents and manual.** Files: `AGENTS.md`, `docs/plan.md`, `docs/screens.md`, `docs/manual/`.

- **`AGENTS.md`, under "Web", a new point** after "What comes next in a submission file is worked out in one place, …": "**The label "Next"** (the owner, 29 December 2026; plan section 14, point 81) is drawn only by `components/next.tsx` and, without movement, in the submission file's topic list; at most one is on the screen, at the thing itself or in the bar at the window's lower edge. Where it stands comes from `src/lib/next-step.ts`: only on the reader's own way, never on something refused, grey or paid, and never on another person's file. It goes for who knows the way (`src/lib/knows-way.ts`, kept in the browser). A page that gives it a new place tests it with `nexts()` from `src/test/next.ts`."
- **`AGENTS.md`, the point on motion:** after "`animate-enter` for new rows and opened panels" add ", the ring and the step of "Next" when a page opens (`data-moving`; any click, key or scroll ends it)".
- **`docs/plan.md`, section 14, point 81** (or the next free number): "**The label "Next"** (decided by the owner, 29 December 2026; `docs/screens.md` sections 1 to 4). One arrow at the thing to click now, from the queue to the hand-off, only on the reader's own files, with a bar at the lower edge while the thing is out of the window. It moves briefly when a page opens, stops moving after three files the person has decided on and goes after ten; a switch in their menu turns it on and off. Kept in the browser, for each organisation and person; no record, route, permission or migration."
- **`docs/screens.md`:** section 1, "Select your name in the top bar for Theme, Start page on this browser and Sign out" gets "Show the next step on this browser" and table C; section 2 gets table B; in section 3 the part "What comes next" gets table A and requirements R5 to R8 in two sentences; the topic list gets R4.
- **Manual, texts**
  - `underwriter/slides/queue.html`, last step: "“Next” stands behind the first file that is yours. Click the insured’s name to open the submission file." Note: "“Next” marks what to click on your own files. After ten files it goes; the menu at your name brings it back."
  - `underwriting_manager/slides/queue.html`, first step, one sentence more: "“Next” stands behind the first file that is yours, or else that nobody has."
  - `underwriting_assistant/slides/review.html`, first step, one sentence more: "“Next” marks the value to check."
  - `underwriter/slides/findings.html`, fourth step, the link as the page names it: "“View values and sources”, under What is missing, opens the review screen."
  - `docs/manual/README.md`, under "How it was made": one line naming the pictures taken again and the date.
- **Manual, pictures.** Take again every picture in which the person now sees the label, the frame or the queue's sentence, in the way of the last release (2160 × 1350 in 256 colours, window 1440 × 900 at 1.5, made-up data, the same person and file): `underwriter/screens/` `queue`, `file`, `triage`, `review`, `handoff`, `drafts`, `findings`, `lossruns`; `underwriting_assistant/screens/` `queue`, `file`, `review`; `underwriting_manager/screens/` `queue` and `triage`; `pricing_actuary/screens/queue`. 14 in all. `underwriter/screens/agent` stays the old one, because it shows a paid run. In the underwriter's queue the label stands behind the first file that is theirs, with the reasons of its score open. Take them after the movement has ended (press a key first). Then `uv run python scripts/manual/build-pages.py`.
- **Left alone:** `docs/manual/reports/` and `docs/lanes/`, which are records.

Verification of the group: AC1, AC4, AC5, AC8; `build-pages.py --check`; every sentence of the manual checked against the running app.

### After both groups: what was agreed and repaired later

**U6. The agreements and repairs.** R1, R3 to R5, R7, R8. No word on the screen, request, route or permission is added. Browser tests are in `next-step.spec.ts`.

| What | Where in this plan | Where in the code | Held by |
|---|---|---|---|
| While the file waits on somebody else, the topic list leads to "Overview" | table A | `menuLabel()`; `waiting` in `index.tsx` | `index.test.tsx` "waits for the answer before pointing from Coverages, …" (4), "drops the previous answer while recording and clearing a wait in Findings" |
| Information missing, not allowed to send on: Drafts, Findings, and Triage during a wait | table A, AC13 | `menuLabel()`; `DecisionWords` in `triage.tsx` | `index.test.tsx` "follows the request to Drafts without pointing back to Triage", "stays in Findings to record a wait, then follows it until it becomes overdue", "leaves the broker link alone while waiting on someone else in Triage", "on Drafts for the broker, …" (4); `next-step.test.ts` "returns to Overview from Triage only when the broker request is already waiting" |
| The Overview at any other stage | table A | `Ended` in `first-card.tsx` | `index.test.tsx` "on the Overview after the file is …" (6) |
| Clearance, in review and on hold | table A | `menuLabel()` | `next-step.test.ts` "does not point back from Clearance while the hand-off is on hold" |
| A file nobody has, declined or withdrawn by this person | R1, table A | `Ended` | `index.test.tsx` "leads back only for the person who closed the unassigned file (…)" (2), "leads nobody from a colleague's declined file" |
| Label and bar go with their topic | R8, KTD1, AC11 | `NextScope` | browser "the bar on Overview leaves with its link to Triage and comes back on Overview", "the bar belongs only to the open topic from … to … and back" (2) |
| No label while the file could not be read again | R3, KTD1 | `index.tsx` | `index.test.tsx` "takes the label off the open topic until the file has been read again", "no longer points along the topic list when the file itself fails to reload" |
| The pause after a click in the bar, and Enter held down | R8, KTD5, AC10 | `NextBar`; `body[data-settling]` in `index.css` | browser "a second tap on the bar never hands off the file at …" (2), "pressing Enter twice or holding it on the bar cannot start a review"; `next.test.tsx` "lets a bar link open its page, then blocks clicks there for 600 milliseconds" |
| The arrow of the bar after a jump | R8, KTD1 | `Next` | `next.test.tsx` "turns the arrow when a scroll jumps past the target without crossing an observer threshold" |
| The movement belongs to the thing | R7 | `Next`; `cancelled` in `Review.tsx` | `next.test.tsx` "plays again after the switch is turned off and on in the same window"; `WorkQueue.test.tsx` "goes along with the keyboard, and stays in the first row for a finger"; `Review.test.tsx` "does not replay the movement when a correction is cancelled" |
| The rows of the queue, and the names on their line | R5, AC12 | `InsuredName` in `WorkQueue.tsx` | browser "queue names align with brokers without making the marked row taller" |
| The height of the names in the topic list | R5, AC12 | `layout.tsx` | browser "the bar belongs only to the open topic …" (2) |
| "Hand off ready for rating" and "Assign to me" keep their places while the answer is on its way. "Handing off" stands on a line of its own below, so that the button stays beside the note at 1,200 and 1,280 pixels too | R5, AC12 | `reserve` in `handoff.tsx` and `assignment.tsx`; `Working` in `handoff.tsx` | browser "the hand-off stays beside the note while the answer is on its way"; `handoff.test.tsx` "points at nothing while the hand-off is on its way"; `index.test.tsx` "points at taking a file that nobody has, …" |

---

## When step 2 is on main

The draft stands on commit `9e021b5` of "The way through a file" (item 124), with its documents and pictures, after its designer's walk. That release is on `main` as `b26e698`. Both commits have the same tree, `73f2936`, so every line of this table holds as it stands:

| What | As the draft expects it |
|---|---|
| `web/src/lib/next-step.ts` | `whose()` answers "yours", "take", "open", "manage", "theirs", "role", "assign" or "nobody"; `Step` with `heading`, `sentence`, `note`, `link`, `claim`, `held`; `BROKER_REQUESTS`, `QUEUE`; `handoffStatus(s)`, whether anything is known to hold the hand-off; `lookThrough(count, clear)`, not exported; `proposedValue(findings)`, the first open value for every reader, and `valueToCheck()`, the same one for a reader who may check it |
| `web/src/pages/submission/first-card.tsx` | `Row` draws every row and `Way` its link; `Next` (this change calls the label `NextLabel` there) works out `recommended` in place; its `step` is null until the waits, the findings and Triage are loaded; `Ended` also stands in Triage, and gives only the date when no change of stage is recorded |
| `web/src/pages/submission/triage.tsx` | `DecisionWords`, where "In review since …" stands alone; `Decisions` with one group "Triage decisions" that holds "Re-score" too (this change takes it out of the group); `ReasonForm`, also used for dropping a line, which stays without the label; its `onSubmit` is missing when a refusal leaves only the typed words |
| `web/src/pages/submission/handoff.tsx` | `HandOff` with `unavailable`, the note and the button; `EndorsementsPanel` with `EXPECT_FOR_MS` |
| `web/src/pages/submission/decide.ts` | one `decide()` for all five decisions, with `already` for the start alone; a decline or withdrawal that meets a hand-off is refused in words |
| `web/src/pages/Review.tsx` | `leadBack`, `done`, `back`, `focusLink`, and `field` from the address; `FactRow` draws `next` below the buttons; the document's pane says `data-linked-source` while the value a link led to is open, also after "Confirm" and "Correct" (`fromLink`; also in `components/review/PdfViewer.tsx`), which this change leaves alone |
| `web/src/pages/submission/index.tsx`, `assignment.tsx` | `data-settling` on the page's outer element, also after "Assign to me"; `inTopic` says whether "Assign to me" stands in the topic or in the header, and `claimReadFailed` (it listens to the one reading behind the row, `claimRead`) brings it to the header when the row or the box could not be read; `useAssignment` gives `claim` as an element (this change makes it a function) |
| `web/src/lib/url-state.ts` | `useTopicLink(topic)` gives `(place?) => { to, state }` |
| `web/e2e/next-step.spec.ts` | its tests, with `clickScrolled()` (a click by mouse on a page that is scrolled), `clickInView()` and `besideItsText()`. The ones at 768 and 390 pixels, "a linked value stays in view when its PDF arrives" (2) and "[Confirm, Correct] keeps the linked row in view with a [late, drawn] PDF" (8), go on proving what they proved; only where they look for a link changes ("Existing tests") |
| Test counts | Unit tests: 1,198 before, 1,273 in the draft, 1,345 in the finished change. Browser tests in the two halves: 76 and 70 before, 76 and 79 in the finished change, 21 of them in `next-step.spec.ts` (12 before) |
| Documents | the part "What comes next" in `docs/screens.md`; point 80 in `docs/plan.md`; the manual's pictures as that release left them |

If a name differs, take the name on `main`. If a word differs, the words of this plan count for what this plan adds, and the words on `main` for the rest.

---

## Existing tests

No picture-comparing tests exist. No server test changes. No existing test loses anything it proves.

**Browser tests: one file, `next-step.spec.ts`.** All its tests go on proving what they proved.

| Test | What changes |
|---|---|
| "from the queue to the hand-off by doing what each page says" | before each click, in a window of 1440 × 900, the one thing that carries "Next" is the one the test clicks, and it is in the window; one visit to another topic and back. Links and words that the bar can carry too are looked for in their table, card or panel |
| "on a phone: a decision refused, already made or without an answer is said once, where the file stands" | Triage opens with the bar, whose link is clicked first; after the refusal nothing moves |
| "a linked value stays in view when its PDF arrives" (2), "[Confirm, Correct] keeps the linked row in view with a [late, drawn] PDF" (8) | the link, the way back and the words after the click are looked for in their card or panel, because the bar can carry the same ones for a moment. No check, wait or retry changes |

New in the same file (9): "the label moves until somebody does something, and goes for who knows the way", and the eight named under U6. The double tap is tested at 390 and 480 pixels. At about 540 the row with the note and the button is just about to wrap, and a small difference in the width of letters decides whether the button stands under the finger. At both widths the test also requires that the second tap lands more than 8 pixels inside the button.

**Unit tests**

| Test | What changes |
|---|---|
| `first-card.test.tsx` "leads to the value to check, lists what else is open, …", "then leads to the endorsements, by their number", "shows the wait and the guide's suggestion for a line, …", the two cases "ready for rating, …" of who had or handed off the file, and the cases "Priya" and "Dexter" of "names the same open value for %s and links only for …" | the link that carries the label is listed as "Next: …" |
| `first-card.test.tsx` "on hold leads to the clearance, …" | one line more: no label |
| `triage.test.tsx` "above the buttons, for the person looking" (6) and "with information missing, explains sending on only when allowed" (2) | one line more each: what carries the label |
| `triage.test.tsx` "leaves no empty explanation after Re-score alone" | looks beside "Re-score", which no longer stands in the group of the decisions |
| `first-card.test.tsx` "offers the whole reason only when it no longer fits, leaving focus where it is" | its stand-in for `ResizeObserver` answers only for the paragraph with the reason, because the label watches its thing too |
| `Review.test.tsx` "once confirmed says so and leads back, …" (5) | two lines more: the label before and after |
| `handoff.test.tsx` "refused says it once, keeps the note, and leads to what changed" | two lines more: the label is back, nothing moves |
| `decide.test.tsx` "leads on after the answer", "says it once, and stays: …" (7), "goes on where the file is: …" (4) | one line more: what counts |
| `index.test.tsx`, `Review.test.tsx`, `decide.test.tsx`, `first-card.test.tsx`, `handoff.test.tsx`: the common parts | the signed-in person has an organisation; `handoff.test.tsx` gives the file to them |
| `WorkQueue.test.tsx`: the common part | its stand-in for the API knows which rows the tab "In review" holds |
| `design-rules.test.ts`: the samples each rule is tried on | three more: the label and its class outside their two files are found, inside they are allowed |

**New unit tests,** beside the new files `next.test.tsx` and `knows-way.test.ts`:

| File | What it holds |
|---|---|
| `next-step.test.ts` | where the topic list points, by person, stage, topic and wait; the order in which owner, wait and missing information are asked; the bar's words; what counts as recommended |
| `first-card.test.tsx` | the files the person goes through go along to the value and nowhere else; a file handed off by its own underwriter and by a manager; the label when only one of the readings fails |
| `triage.test.tsx` | the frame, the form's box and its button; no label in the form for dropping a line, while a decision is on its way (3), or on somebody else's file for a manager who may ask the broker; the frame around "Start risk review" alone; the link to the broker's requests in a form, during "Re-score" and after a refusal |
| `handoff.test.tsx` | where the label stands in each state of the recommendations, before, at exactly and after 20 seconds; nothing while the hand-off is on its way; a file that is not in review expects none |
| `index.test.tsx` | one label on the page, on every topic; none on a colleague's file or beside "Assign to me" in the header; after a refusal, and while a reading fails; the way back from another topic before, during and after a wait; who closed a file that nobody had |
| `Review.test.tsx` | the linked value alone; nothing while a confirmation, of one value or of all, is on its way, or after a failed reading; "Cancel" after "Correct"; opened from the header |
| `decide.test.tsx` | a file declined when the answer was lost counts only as one's own; a start nobody can name counts for nobody; every other decision counts from its own answer; another stage or a change by the system does not count |
| `WorkQueue.test.tsx` "the way on" (26) | table B's sentences, the row, pointer, keyboard and finger, the 150 milliseconds, a manager, the right to decide on each tab, a queue that cannot be read or is still loading, filters |
| `AppShell.test.tsx` (2) | the switch, and who has none |

---

## Verification Contract

Run on a stack, a database and ports of your own, with made-up data and no model key.

1. After each group: `cd web && pnpm exec tsc --noEmit && pnpm exec eslint src e2e recorded-e2e && pnpm exec vitest run`.
2. On freshly seeded copies of the book, side by side: `next-step`, `handoff`, `triage`; `ingestion`; `triage-parts`, `triage-depth`, `tier-score`; `submission-file`, `playbook`, `start-page`, `table-toolbars`; `portfolio-links`, `session-switch`, `brief`.
3. The recorded summary: `uv run python -m app.seed --as-of 2026-11-16` in `api/`, `MODEL_MODE=replay`, `cd web && pnpm test:recorded-summary`.
4. `rg -n "next-tag|NextTag" web/src -g '!*.test.*'` finds `next.tsx`, `index.css` and one use in `layout.tsx`.
5. `uv run python scripts/manual/build-pages.py --check`
6. `make check`, then `bash scripts/ci/browser-tests.sh`. The coordinator says where whole runs go.

Run with the draft: 1, 2 and 3, and every other file of the browser tests. Not run: the Python tests (no server file changes), the runs as of other days, with requests sent again, and of the whole set in one go.

The counts of the finished change, to compare a run with: 1,345 unit tests in 65 files, and 76 and 79 browser tests in the two halves.

### Two rules for the tests

Learned in release 1. They hold for every test that this change adds or changes.

1. **Two sources, two values.** Where a sentence or a count sums up content that is drawn elsewhere, the test gives the two sources different values, so that reading the wrong one fails. Here these are the number of endorsements in the bar (the recommended ones, not those a person added), "[3] files are in review" (the tab's count, not the rows on the page), and the count of decided files (one file decided twice, and two files).
2. **A link with its page, scroll and focus with the mouse.** The label is tested with the page that owns the address (`SubmissionPage`, `ReviewPage`, `WorkQueue`), not on its component alone. Where a check of scroll or focus follows a click, the browser test clicks with `page.mouse` at the element's box, because `Locator.click` may scroll the page first; that counts above all for the bar, whose link is there to scroll. After a decision the test first waits until `[data-settling]` is gone. The bar's own test in `next.test.tsx` renders the component; the way through the bar is proven in the browser. That a bar goes with its topic is proven only there, with the browser's own observer: a stand-in that is called by hand never shows the fault.

### Break each condition, not only the slips

**The list of slips below is not the list of rules.** Release 2 passed every slip of its plan, and its review still found rules that no test held. So the coder goes through the rules one by one: in every line this change adds or changes, each condition is broken by itself (each part of an `&&` or `||` left out, each `===` turned round, each `? :` and each `if` held at one side, each limit moved by one), and a test has to fail. Where none does, either a test is added or the report says why nobody can notice the difference.

In the draft all 382 conditions on its new and changed lines were broken, one at a time. 343 are held by a named unit test; many of the new tests listed under "Existing tests" come from it. The 39 others are named here, so that the coder looks at them in the finished code:

- **At their edge, nobody broke them so that a test notices:** the 20 seconds after which the recommendations count as never run (`handoff.tsx`); nine tenths of the thing in the window, and the middle of the window as the line between "up" and "down" (`next.tsx`).
- **Held only in the browser:** the click in the bar brings the keyboard to the first button inside the frame (`lead()` in `next.tsx`; `next-step.spec.ts` on a phone).
- **Seen only by who looks for it:** the frame of the decisions when "Start risk review" is allowed and nothing else is (`triage.tsx`); a mouse click on something else in a row of the queue takes the label to that row (`WorkQueue.tsx`); the table's name and its empty sentence while no tab is known; two columns for the name in the topic list (`layout.tsx`, seen in the walk).
- **No difference to see,** because another line says the same or the type asks for the check: the rest, in `next.tsx` (10), `WorkQueue.tsx` (10), `triage.tsx` (6) and one each in `next-step.ts`, `first-card.tsx`, `layout.tsx` and `decide.ts`.

In the finished change these are held by a named test, other than in the draft: the 20 seconds (`handoff.test.tsx` "waits until a reading exactly twenty seconds after opening to mark the run"), the nine tenths and the middle of the window (`next.test.tsx` "needs nine tenths in view and looks up only above the middle of the window"), the first button inside the frame (`next.test.tsx` "leads to the first button in a group"), the frame around "Start risk review" alone (`triage.test.tsx` "frames a start even when the only decision shown is the start"), and the table's name and its empty sentence (`WorkQueue.test.tsx` "keeps the name and the empty sentence before any tab is known"). In a row of the queue, reaching anything but the name with the keyboard leaves the label where it is (`WorkQueue.test.tsx` "stays put when a manager reaches the checkbox of another eligible row").

**Not broken by the planner, so the coder does it:** what is no condition. These are the numbers for time (half a second, 8 seconds and "twice" in `index.css`, 150 milliseconds in the queue), the order in which `whose()` and the steps are asked, the clean-up of the two observers and of the timer when a page closes, every rule in `index.css`, and the conditions on lines of the release before it that this change leaves alone but relies on (`whose()`, `goesOn()`'s list of answers, `claimReadFailed`).

### Slips to try

Make each one, see the named test fail, take it back. All were caught in the draft. For the repairs, take back each row of the table under U6 and see its test fail.

| Slip | Caught by |
|---|---|
| The label stands before it is known where the thing is; the bar and the thing both carry it; a topic that is not shown brings up the bar | `next.test.tsx` |
| The bar makes the decision; the bar's link is not "Next step" for a screen reader | AC2 |
| Nothing stops the movement; a wheel does not; it plays again whenever the thing comes back; it plays after a refusal | AC3 |
| It moves for ever; a file counts for every decision; the labels never go; the sentence stays; switching off by hand shows it too; no sentence at all | AC4 |
| Two people share a count; another window is overwritten; without storage the switch does nothing; a colleague's decision counts; none counts | AC9 |
| On hold carries it | `first-card.test.tsx` "on hold leads to the clearance, …" |
| The label and the frame may wrap | AC2 |
| A person who can assign is pushed on somebody else's file, in Triage, at the hand-off, at a value or in the topic list | AC5 |
| It stands at the hand-off before the recommendations are there, or at two things when they never ran | AC7 |
| The bar counts an endorsement a person added | `next-step.test.ts` "counts what the rules recommended, …" |
| In a form it stays at the box, or points at the grey button; the three buttons jump | AC6 |
| Every opened value carries it, or the way back at every value | `Review.test.tsx` "carries the label for the value the way led to, …", "opened from the header, leads back without the label, …" |
| The topic list points beside the hand-off's own label, or ignores the switch; the header's "Assign to me" carries it too | `next-step.test.ts`, `index.test.tsx` "points at nothing when “Assign to me” stands in the header: …" |
| After a refusal that leaves only the typed words, the label is at them, or nowhere | `index.test.tsx` "goes back to what can still be done when a refusal leaves only the typed words of a form" |
| The queue points at the first row, whoever has it; at a file the CUO may not decide on; follows the pointer to anybody's row; moves again when it comes back; points on other tabs; says two things when it is empty | AC8 |
| It stays at a button while the answer is on its way | "points at nothing while …" in `triage.test.tsx` (3), `handoff.test.tsx`, `Review.test.tsx` and `index.test.tsx` |
| It points into the form for dropping a line; a manager who may ask the broker for somebody else's file is pointed at it | `triage.test.tsx` "never points into the form for dropping a line", "tells a manager to ask the broker for somebody else's file, and points at nothing" |
| When the recommendations never ran and 20 seconds are over, it stands on somebody else's file or nowhere | `handoff.test.tsx` "twenty seconds later it stands …" |
| The files the person goes through are lost on the way to the value, or are added to other links | `first-card.test.tsx` "takes the files the person goes through along to the value, and only there" |
| What a header that stays in view covers counts as seen, or a header that scrolls away counts as covering | `next.test.tsx` "counts what a … header of the file covers as out of the window" |
| In the queue a finger or another button of the table takes the label along, the keyboard does not; it is lost when its row goes; "In review" has none; a manager's own file does not come first | `WorkQueue.test.tsx` "the way on" |

### Before and after, to slide

The owner decided on 29 December 2026 that every change people will see is shown to them with a picture before and a picture after, and a slider between the two. The designer makes the pairs; they are not part of the coding session. Each of these eight pages is taken at 1440 and at 390 pixels wide: before from main with "The way through a file", after from the finished change, with the same made-up file, person, window and place on the page, and after the movement has ended.

| | Page | File and person | What the pair shows |
|---|---|---|---|
| 1 | Work queue, "To work" | an underwriter with files of their own and of others | "Choose a file: …" above the table; the label behind the first name that is theirs |
| 2 | Work queue, "To work" | a manager without files of their own | the label at the first file nobody has; the column "Insured" is wider |
| 3 | Overview, triaged | one's own file, an underwriter | the label inside "Go to Triage" |
| 4 | Triage, triaged | the same | the thin frame around the three decisions, "Re-score" apart; at 390 pixels the bar |
| 5 | The values page, opened by "Check the value and its source" | the same file in review | the frame around "Confirm" and "Correct" |
| 6 | Endorsements and hand-off, in review | the same | the label at the hand-off, or the bar |
| 7 | Findings, in review | the same | the label behind "Overview" in the topic list |
| 8 | The person's menu | the same person | "Show the next step on this browser" |

Not in a pair: the movement, the sentence after the tenth file, and an empty queue. Points 1, 4 and 7 of the walk show them.

### What only a person in a browser can judge

At 1440 × 900, 2500 × 1300, 768 × 900 and 390 × 844, light and dark:

1. Does the eye go to the label first, on every page of the way, at 2,500 pixels too? Is the movement seen, and is it over before it disturbs?
2. Somebody who has never seen the workbench: from the queue to the hand-off without a word from outside.
3. Is it clear that the frame offers a choice, and that "Next" does not recommend one of the three?
4. The queue with the mouse running across it, and with Tab: calm enough? A very long name with "Renewal" beside it.
5. The bar on a phone: is it noticed, and is it clear that it only leads there?
6. As second underwriter, manager, assistant and CUO: does it ever stand on something that is not this person's?
7. After three files, after ten, after signing out and in, in a second browser, and with a second person on the same computer.
8. Keyboard only, and once with a real screen reader: "Next step" heard once with the right thing.
9. The points under "Beyond the approved design".

---

## For the owner before the merge

- **New on screen:** the arrow "Next" from the queue to the hand-off, on one's own files only; the bar at the lower edge on small windows, after which the page takes no click for 600 milliseconds; a thin frame around the three decisions and around "Confirm" and "Correct"; the sentence above the work queue, and four sentences for an empty one; the switch "Show the next step on this browser" in the menu.
- **It goes by itself:** no movement after three files, no labels after ten, on each computer on its own. The sentences, links and frames stay.
- **A manager** gets no arrow on somebody else's file. In the queue it stands at the first file nobody has, if none is their own.
- **Beyond the approved design:** the five points under that heading, and the table under U6.
- **Left as it is:** the points under "Known, and left as it is".
- **Tests:** one browser test file and the unit tests under "Existing tests"; they prove more than before, nothing less.
- **`AGENTS.md`:** one new point on the label, and a few words in the point on motion.
- **Manual:** sentences on four pages, one line in its README, 14 new pictures. The published copies do not change by themselves.
- **GitHub:** about one minute more of browser tests. The nine tests of `portfolio-depth.spec.ts` move from the first half to the second.

---

## Definition of Done

- AC1 to AC13 hold, every slip was seen to fail its named check, and every condition of the change was broken once ("Break each condition, not only the slips").
- Only the existing tests named above changed, in the way described.
- "When step 2 is on main" was gone through before this plan was handed in. The report names the counts of the finished change.
- All checks of the Verification Contract pass; what was not run is named in the report.
- The documents, the manual and `AGENTS.md` say what the app does; what `docs/screens.md` still lacks is named under "Known, and left as it is".
- No code of attempts that were given up is left, and no file of the draft that is not named here.
- **Undo:** revert the pull request. The pages keep their words and links. A few letters stay in people's browsers under a key nothing reads any more.
