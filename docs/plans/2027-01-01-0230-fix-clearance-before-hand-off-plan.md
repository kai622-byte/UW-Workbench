---
title: An open clearance flag holds the hand-off - Plan
type: fix
date: 2027-01-01
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# An open clearance flag holds the hand-off - Plan

**Base:** `main` at `9d0045f22d2efaf43e5f51028e63b9310f2bf7ca`, with "“Next” keeps moving at every next step" merged (#208). The whole change was drafted and tried on `1b32629` with an earlier state of that change on top. What is called "tried" below was run there, not assumed. What has altered since stands under "Where the draft follows the merged code". With those corrections the draft type-checks on this base; no test has run on it here yet.

## Goal Capsule

- **Objective:** A file in review with an open clearance flag cannot be handed off until somebody has decided the flag. Everybody who meets the hold sees what is to be decided, who decides it and where, and "Next" leads from there to the hand-off.
- **Means:** One rule on the server, `api/app/clearance/holds.py`, asked by the hand-off itself, its page, the Overview, the list "Needs you" and the number in the menu (KTD1).
- **Authority:** `AGENTS.md`, then this plan. The owner has decided: first the flag, then the hand-off, as with a possible sanctions match today.
- **Stop and ask** if a requirement would need a migration, a permission, a route or other words than those below, if keeping the note (R11) needs more than a few lines, or before the app code passes its limit. None is expected.
- **Profile:** one pull request, API and web, about 400 added and 90 removed lines of app code in 23 files. The limit is 500 added lines of app code for the build; repairs from the review may add up to 60 more. The coder opens the pull request; the owner tries it before the merge.

## Product Contract

### Problem Frame

A file can be handed off today while clearance still asks whether it is a duplicate, the same insured as another file or a second broker's. After the hand-off nobody can decide the flag any more. The page names it above the button and lets the click through.

### Requirements

**The hold**

- **R1.** An open flag on a file in review refuses the hand-off, on the server and on every page, until it is decided. "Carry on" is a decision, so nobody waits for a letter.
- **R2.** A flag held as "too early" holds nothing: it waits for a day, not for a person. A later broker's file does not hold the first one: clearance compares a file only with earlier ones.
- **R3.** Who may decide stays as it is: whoever holds `clearance:resolve` and may open the other file.
- **R4.** Order, when several things are in the way: documents that came in, a value to check, a wait on somebody else, then a possible sanctions match, then a flag. The reader's own flags come before those somebody else decides.

**What a reader learns**

- **R5.** About a file the reader may not open, no page, message, list row, brief, log entry or answer of the API says anything: no name, insured, broker, number, kind of flag or answer. This holds before, during and after the decision.
- **R6.** They read who decides it, that it is found in Clearance, and that the file comes up again by itself.

**Nobody is shut in**

- **R7.** For every kind of flag and every role somebody can end the hold, and "Next" alone leads from the flag to the hand-off or out of the file, never in a circle. The two tables below say how.
- **R8.** A file that waits for somebody else's decision is not forgotten: it says what it waits for and since when, it counts at Clearance for the manager, and after the quiet days it stands under "Needs you" again.
- **R9.** A decision by somebody else is news in the list. With the page open the button comes back by itself within 30 seconds.

**Files that exist already**

- **R10.** A file handed off with an open flag stays handed off and does not call. Its Overview says that the flag is open. The same for a flag that a correction raises after the hand-off. Taken back into review, the file is held.
- **R11.** If a flag comes while the page is open, the click is refused in place. The box for the note goes with the button and comes back with it, with every letter that was typed. The note stays while the file is open, also on the way to Clearance and back, and when somebody else ends the hold meanwhile. Whoever leaves the file loses it, as today.

**A possible sanctions match**

- **R12.** It holds as today, and now has the same way: the link, the frame at the decision and "Next". It costs about 20 lines, because both share every piece.

### Words on the screen

These are final. New sentences write Work queue and Clearance as the menu does, without quotation marks. Older sentences stay as they are, and so does the link **Back to the work queue**.

| Where | The reader may decide | The reader may not open the other file |
|---|---|---|
| Overview, "On hold" | "This file cannot be handed off yet. Decide the clearance flag first: possibly the same insured as Quill Kitchen Inc." **Decide the flag** | "This file cannot be handed off yet. An underwriting manager decides a clearance flag first, because it is about a file you cannot open. They find it in Clearance. This file comes up in your Work queue when it is decided." Muted: "You do not have to send anything. If it is urgent, talk to them." **Back to the work queue** |
| Hand-off, in place of open items, note and button | "On hold. Decide the clearance flag first: …" and the link | "On hold. An underwriting manager decides a clearance flag first, because it is about a file you cannot open." and the link |
| Hand-off, refused at the click | "Not handed off. Decide the clearance flag first: …" and the link | "Not handed off. An underwriting manager decides …" and the link |
| Clearance, at the flag | Bar: "Decide the flag, with a reason." **Go to the flag** | "An underwriting manager decides this, because it is about a file you cannot open. They find it in Clearance." |
| Bar on Overview and hand-off | "Decide the clearance flag first." | "An underwriting manager decides a clearance flag first." |
| List, "Needs you", before red flags | "1 clearance flag to decide" · "Possibly the same insured as Quill Kitchen Inc. · holds the hand-off" | |
| List, "Waiting on others" | | "Waiting on a clearance decision" · "By an underwriting manager · since Dec 31" |
| List, new | "Clearance flag decided" · "Not the same insured · by Constance Achterberg · 3 minutes ago" | "Clearance flag decided" · only the time |
| Overview, handed off | "A clearance flag is still open: possibly the same insured as Quill Kitchen Inc. Look at it before the file is rated. **Clearance**" | "A clearance flag is still open: a possible conflict with another file. Look at it before the file is rated. **Clearance**" |

- "An underwriting manager" is the role's own title, read from its record.
- Several: "Decide the 2 clearance flags first." **Decide the flags**. A match: the sentence of today, **Decide the match**; bar "Decide the match, with a reason." **Go to the match**.
- By kind: "possibly the same insured as [name]" · "possibly a duplicate of [number]" · "[broker] has sent in the same insured" · "[broker] holds the expiring policy" · "the same retailer also came through [wholesaler]". A name that ends in a full stop gets no second one.
- Behind "Also:": "waiting on a clearance decision". In the brief the same words stand where today "no wait recorded" would stand.
- The list Clearance begins the reason of a file in review with "Holds the hand-off."
- Who decides no flags at all still reads "Awaiting a clearance decision." at the flag.
- The line "Clearance flag: … After the hand-off it can no longer be resolved." above the button goes. The other lines there stay, below the hold.

### Who can end the hold, and how they learn of it

Every kind that holds has an answer that is never refused and ends no file:

| Kind | Answers | Ends the hold for certain |
|---|---|---|
| Possibly the same insured | Same insured · Not the same insured | both. "Same insured" can raise a duplicate, which is then one more decision |
| Possibly a duplicate | Carry on · Block as a duplicate | Carry on |
| Competing broker, with or without the expiring policy | This one proceeds · The other proceeds · Carry on | Carry on. The other two can wait for a letter |
| Second wholesaler | Block this one · Carry on | Carry on |
| Too early | none | holds nothing |

The kind makes no difference to who may decide:

| Role | Everybody sees all files | People see only their own files |
|---|---|---|
| The file's underwriter | Decides every kind. "Needs you", Overview, hand-off | Decides a flag about a file they may open. Otherwise reads who decides, and learns of the decision as news in the list or on the open page |
| Another underwriter | Decides every kind. The same box and link on the file, without "Next" | Opens the file only if it is nobody's and came through them. Then as above |
| Underwriting assistant | As another underwriter; does not hand off | As another underwriter; does not hand off |
| Underwriting manager | Decides every kind | The same: a manager is never limited to some files. Learns of it from the number at Clearance, "Holds the hand-off." there, and the count "Needs them" after the quiet days |
| Who assigns but decides no flags | Does not decide | Can give the other file to the same underwriter, who may then open both and decides |
| Head of the profit centre, actuary, administrator | Do not decide. An administrator can give somebody the manager's role | The same |

**The only person at work cannot open the other file.** They see the hold on the Overview, at the hand-off and at Clearance, each with who decides it; the list puts the file under "Waiting on others" with the day, and "Next" goes on to another file. Nothing tells them about the other file. The manager sees the flag counted in the menu whenever they come. If nobody comes, the file rises to "Needs you" after the quiet days as "Nothing has moved", with "Also: waiting on a clearance decision", and earlier if its effective date is near. Tried, with pictures.

### Every way through a file ends

This goes on from the table L1 to L25 in `docs/plans/2026-12-31-1100-fix-what-a-hand-off-settles-plan.md`. L26 to L29, L31 to L34, L40, L41 and L43 were walked with "Next" alone in Chromium on the draft, and L26, L29 and L32 also in WebKit. None went in a circle. The merged change altered when the label moves, not where it stands.

| # | Situation | The way | Held by |
|---|---|---|---|
| L26 | A flag the reader may decide | Decide the flag, frame, Overview, Endorsements, hand off, queue | browser; `hold.test.tsx` |
| L27 | "Same insured" raises a duplicate | the frame goes to the second flag, then as L26 | `hold.test.tsx` "frames the first flag …"; by eye |
| L28 | Two flags | frame, frame, then as L26 | `hold.test.tsx` "leads on from two flags" |
| L29 | A match and flags | the match, the flags, then as L26 | `test_an_open_flag_holds.py`, the test of R4 in U1; `hold.test.tsx` "frames a match before a flag …" |
| L30 | Documents came in, a value to check, a wait on somebody else | these first, as today; then as L26 | `hold.test.tsx` "puts a value to check and a wait …", with a case for each of the three |
| L31 | The flag comes at the click | refused in place, Decide the flag, then as L26, with the note as typed | browser; `hold.test.tsx` "keeps its answer in place …" |
| L32 | The other file cannot be opened | Back to the work queue; the list passes over the file and leads to another one | `test_an_open_flag_holds.py`; `hold.test.tsx` |
| L33 | The same, and they open Clearance from the menu | Overview in the topic list, then as L32 | `hold.test.tsx` "frames nothing …", "leaves the label in the topic list …" |
| L34 | The same, the page stays open, a manager decides | the button is back within 30 seconds, hand off | `index.test.tsx`, the test of the 30 seconds in U3 |
| L35 | The same, the page is closed | "Clearance flag decided" in the list, Overview, Endorsements, hand off | `test_an_open_flag_holds.py` |
| L36 | One flag of their own, one they cannot decide | their own, then as L32 | `test_an_open_flag_holds.py` "two flags …" |
| L37 | Nobody decides for days | "Needs you" again, in the manager's count too; "Next" still passes over it | `test_an_open_flag_holds.py` "… it is not forgotten" |
| L38 | The answer ends this file | blocked, as today | unchanged |
| L39 | The other file changes between flag and decision | clearance asks once more, as today; then as L26 | unchanged |
| L40 | Handed off with an open flag | the line on the Overview, without "Next"; queue | `hold.test.tsx` "says after the hand-off …" |
| L41 | A correction raises a flag after the hand-off | as L3 and L40 | `test_an_open_flag_holds.py` "handed off with a flag open …" |
| L42 | Taken back into review | held, then as L26 | the same test |
| L43 | Somebody else's file | the link, no "Next" | browser; `hold.test.tsx` |
| L44 | Nobody's file | "Assign to me" where they may take it, then as L26 | `hold.test.tsx` "lets somebody take nobody's file first" |

### Scope Boundaries

Out: deciding a flag after the hand-off, how flags arise and who may decide them, a notification, older sentences with "work queue", and the note "Tax id has changed since clearance", which stays until the hand-off settles it.

**No migration.** The flag, its decision and the event `clearance_flag_resolved` are recorded today. Nothing new is stored but two values in each row of the morning brief, which is JSON: that a flag is to be decided, and since when one waits on somebody else.

## Planning Contract

### How it goes

```mermaid
stateDiagram-v2
    [*] --> Free
    Free --> Held: clearance raises a flag in review
    Held --> Held: one of several decided, or the answer raises another
    Held --> Free: last one decided
    Held --> Blocked: the answer ends this file
    Free --> HandedOff: hand off
    HandedOff --> HandedOff: a flag comes, or was open before this change
    HandedOff --> Held: taken back with the flag open
```

### Key Technical Decisions

- **KTD1. One rule, in `app/clearance/holds.py`.** `reason` stays the one question; the flag stands in it between "a possible sanctions match" and "revoked or lapsed". The hand-off asks it under its lock and refuses; the action in `app/workflow/handoff.py` asks the same. Beside the sentence the rule gives what holds (`match` or `flag`) and how many of them this reader can decide. The page needs the number, never the rule. A flag counts only in review; the match holds from wherever it does today.
- **KTD2. The sentence is made for one reader.** Whether they may know the other file is asked of `queries.counterpart`, as the Clearance page does. If not, the flag is only counted, so that nothing about it can slip into a later sentence.
- **KTD3. The nightly run has no reader of its own.** What it works out here for an underwriter it asks through a session limited to that person (`reader` in `app/auth/cases.py`). So the morning brief never counts a flag they cannot decide as their own work, and says no more about it than the list does.
- **KTD4. The news is read from the event that exists.** Only in review, only if somebody else decided. How and by whom it was decided is said only if the reader may see that entry in Activity.
- **KTD5. The other files of all flags are read at once.** A first draft asked four questions more for each flag.

  | The list asks the database | Before | After | Held by |
  |---|---|---|---|
  | one file with a red flag | 35 | 34 | `test_needs_you.py` "asking marks nothing as seen …", limit 35, unchanged |
  | one to six files, no flag | 33 | 32 | "more files ask the database no more often", limit 35, unchanged |
  | a check that works for long | 33, then 34 or 40 | 32, then 33 or 39 | "a check that works for long …", limit 34, unchanged |
  | one to six files, each with an open flag | 33 | 36 | new: "more flags ask the database no more often", limit 36 |
  | the same where people see only their own files | 36 | 39, and 40 once a flag is about a file they may not open | the same test, limit 40 |

  One question is saved because the names of the parties are read only for waits that occur.
- **KTD6. In the web app one function says what the hold means for a reader,** `onHold` in `src/lib/next-step.ts`. Overview, hand-off, Clearance and the topic list take sentence, bar and link from it.
- **KTD7. The part with the button stays where it is in the tree when the hold comes.** Otherwise React throws away the refusal and the typed note in the moment they are needed (tried). The note is kept by that part, not by the box, so the box can go and come back.
- **KTD8. Only while a hold stands the file's page asks again every 30 seconds.** That is the rhythm of the number in the menu.
- **KTD9. While a flag is open, "Tax id has changed since clearance" does not call beside it.** The flag is what that change led to. At the hand-off the line stays.
- **KTD10. After a refusal "Next" stands still by the rule of `components/next.tsx`, not by a property of its own.** The label rests while a message in `role="alert"` carries the words of the answer, or is marked `data-refused`. At a flag and at a match the message carries those words. "Not handed off." does not: it gives the sentence of the hold, while the answer can read "This file has changed since you opened it. …". So that line is marked `data-refused`.

### Where the draft follows the merged code

The merged change touched the web and the documents only. Everything under `api/` fits as it was tried.

| File | On the merged code |
|---|---|
| `web/src/pages/submission/clearance.tsx` | Does not fit at the end of `ResolveForm`. There the message of a refusal is read aloud now (`role="alert"`). That line stays as it is; only the box around it changes |
| `web/src/pages/submission/clearance-depth.tsx` | The same at the end of `SanctionsDecision`. And `Next` has no property `still` any more: the frame leaves it out (KTD10) |
| `web/src/pages/submission/handoff.tsx` | Fits. The line "Not handed off." gets `data-refused` beside `role="alert"`, and only after a refusal, never on "On hold." (KTD10) |
| `web/src/pages/submission/first-card.tsx` | Fits. `Way` has no `still` any more, and the draft never gave it one |
| `web/src/pages/submission/index.tsx`, `web/src/lib/next-step.ts`, `web/src/lib/api/clearance.ts`, `web/src/lib/api/submission.ts`, `web/src/pages/Clearance.tsx` | Fit as they are |
| `web/src/pages/submission/hold.test.tsx` | Fits, and gains what moves and what rests: `moves()` from `src/test/next.ts`, `testClock` and `later` from `src/test/clock.ts` |
| `docs/screens.md`, `docs/plan.md`, `AGENTS.md` | Changed in other sentences. Those quoted in U5 stand there as quoted |

What needs nothing from this change:

- **The topic list** has the room for the ring, and the way back to Overview is drawn by `Next`.
- **Typing** rests the movement in `next.tsx`, which hears the letter twice so that React loses none. Here the box for the reason stands inside the frame that moves, so the browser test types there letter by letter.
- **The keyboard after a decision:** "Decline" and "Withdraw" lead it to "What changed". The hand-off goes on from the first heading of the Overview as before, and a decision at Clearance has no such row.

### How long a check has to wait

| What is checked | Not before |
|---|---|
| That something moves, or that nothing does | half a second after it came |
| The same after typing | 3 seconds after the last key, or the typing explains the rest |
| The same after a row "What changed" | 1.5 seconds after the row |
| A click after one in the lower bar, or after a decision | `[data-settling]` is gone from the page |
| In the browser, when an animation began | its `ready` has come. "Is it moving" is read from `data-moving` |

### Assumptions

- On somebody else's file the reader who may decide gets the heading "On hold" and no reason about the assignment: the flag is theirs to decide, the hand-off is not.
- In an office where people see only their own files, a flag whose other file has changed since counts as one they cannot open, as on the Clearance page today. A manager decides it.
- Whoever has the file open when the manager decides has seen it. The list then brings no news.
- That the note survives the way to Clearance and back was read in the code and has not been tried: a topic once shown stays in the page, hidden, while the file is open (`useShownTopic` in `web/src/pages/submission/layout.tsx`). The browser test tries it. If the box comes back without the note, when the hold ends or when the file is asked for again, and the repair needs more than a few lines, stop and ask before building it.
- The page puts no text of its own into the note. The box starts empty, so nothing in it can be overtaken by the decision on the flag.

## Implementation Units

### U1. The rule and the refusal

**Requirements:** R1 to R6, R10, R12

**Files:** `api/app/clearance/holds.py`, `queries.py`, `wording.py`, `schemas.py` and `shapes.py` beside it, `api/app/handoff/handoff.py`, `api/app/handoff/settled.py`, `api/app/workflow/handoff.py`, `api/app/queue/shapes.py`, `api/app/schemas.py`; new `api/tests/test_an_open_flag_holds.py`, changed `api/tests/test_settled_by_a_hand_off.py`

**Approach**

- `holds.py` finds the open flags of some files, reads them for one reader, and gives the hold with its sentence. `reason` takes the reader as an optional argument: the seed and the tests of clearance ask without one and get a sentence without a name.
- `queries.counterpart` gets a form for many flags that asks once.
- The file's answer gets `hold` (what, reason, count), in review only, and `flag_open` after the hand-off. A flag about a file the reader may not open gets `elsewhere`, the sentence that says who decides it.
- `_flags` in `settled.py` goes.

**Execution note:** tests first, through the app's own routes.

**Test scenarios** (`test_an_open_flag_holds.py`)

- Held until decided: the click gets 409 with the sentence, the action and `hold` say the same. After the decision the file is handed off.
- About a file the reader may not open: the refusal, the file, its clearance, the page of the hand-off, Activity, the list and the brief hold none of the other file's name, number, broker or id.
- Two flags: both are counted; if the reader may not open the file of one, only the other is named; once that is gone, the manager is.
- A possible match and a flag (still to write): the match is named and counted first; once it is decided, the flag is.
- Too early, and a later broker's file: no hold.
- Handed off, then a flag: still handed off, no mark, `flag_open` by reader. Taken back: refused.
- Each of the five kinds: its words, and an answer that is not refused.

### U2. The list, the brief and the news

**Requirements:** R4, R5, R8, R9

**Files:** `api/app/tick/standing.py`, `api/app/tick/returned.py`, `api/app/queue/needs_you.py`, `api/app/auth/cases.py`; `api/tests/test_an_open_flag_holds.py`, `api/tests/test_needs_you.py`

**Approach**

- A flag the underwriter may decide is a mark of the row, before the red flags. One they may not decide is no mark: without another mark the row stands under "Waiting on others", and the list knows that "Next" passes over it.
- What the flag is about is worked out when the list is asked and not kept with the brief.
- The decision is a piece of news like the others in `returned.py`.

**Test scenarios**

- "1 clearance flag to decide" with what it is about; the changed value does not stand beside it; the number in the menu counts it.
- "Waiting on a clearance decision" with the day; in the brief the same words.
- After 14 days: under "Needs you", passed over by "Next", the wait named behind "Also:". Still to write: the manager's "Needs them" counts it.
- A colleague decides: the answer and the name. About a file they may not open: nothing but the title. The reader's own decision: no news. Once opened, no longer new.
- One to six files with an open flag, in both kinds of office: the same number of questions to the database.

### U3. Overview and hand-off

**Requirements:** R1, R4, R6, R7, R9 to R12

**Files:** `web/src/lib/next-step.ts`, `web/src/lib/api/submission.ts`, `web/src/pages/submission/first-card.tsx`, `handoff.tsx` and `index.tsx` beside it; new `web/src/pages/submission/hold.test.tsx`, one new case in `web/src/pages/submission/index.test.tsx`

**Approach**

- Overview: sentence, muted line and link from `onHold`, after documents, value and wait. A lapsed or revoked clearance and names not screened stay as they are, with **Clearance** and without "Next".
- Hand-off: the hold in place of open items, note and button, the warnings below it, without "Handing off settles them". After a refusal the same line begins with "Not handed off." and is read out. When the hold ends, the old refusal goes.
- On a file handed off the line about an open flag stands below what "Next" leads to.

**Test scenarios**

- The overview with a flag, two flags, a match and a flag about a file they may not open; who may decide on somebody else's file; who decides no flags; after the hand-off; nobody's file, where "Assign to me" comes first.
- Documents that came in, a value to check and a wait come before the hold, one case each. The draft has only the wait.
- The hand-off on hold in both forms, with "Next" moving at the link.
- Refused at the click, where the answer is that the file has changed: "Not handed off." with the sentence of the hold. Four seconds after the last key "Next" stands at the link without movement. The hold ends: the message is gone, the note is still there, and "Next" moves at the button.
- In `index.test.tsx`, still to write: the page asks again after 30 seconds while `hold` is there, and not without it.

### U4. Clearance

**Requirements:** R6, R7, R12

**Files:** `web/src/pages/submission/clearance.tsx`, `clearance-depth.tsx` beside it, `web/src/pages/Clearance.tsx`, `web/src/lib/api/clearance.ts`; `web/src/pages/submission/hold.test.tsx`, one new case in `web/src/pages/Clearance.test.tsx`, new `web/e2e/clearance-hold.spec.ts` ("Browser tests", below)

**Approach**

- One component holds the reason and the choices of a decision, for a flag and for a match. In the file it can carry the frame and "Next", never at one choice, so that the label does not recommend an answer. In the list Clearance it is a plain group.
- The frame stands at the first open flag the reader may decide, or at the first open match. While the answer is being saved there is no label; after a refusal the label stands without movement beside the message (KTD10).
- The topic list leads back to Overview when nothing is left for the reader here.

**Test scenarios**

- The frame at the first flag they may decide, with reason and choices together; a match before a flag, and never at one already decided; no frame about a file they may not open or on somebody else's file.
- An answer that is refused, at a flag and at a match: the message, the reason as typed, and the label at the frame without movement four seconds after the last key.
- In `Clearance.test.tsx`, one new case: the reason of a file in review begins with "Holds the hand-off.", that of a file before the review does not.

### U5. The documents

**Files:** `docs/screens.md`, `docs/contracts/depth.md`, `docs/contracts/whole-path.md`, `docs/plan.md`, `AGENTS.md`

- **`docs/screens.md`, section 2.**
  - News, after "Assigned to you": | Clearance flag decided | "Not the same insured · by Constance Achterberg · 3 minutes ago". About a file the reader may not open only the time |. Behind "Also:": "a clearance flag was decided".
  - Reasons, before "1 red flag to confirm": | 1 clearance flag to decide | "Possibly the same insured as Quill Kitchen Inc. · holds the hand-off". Of several the oldest |. Below the table: "While a flag is open, a value changed since clearance does not call beside it."
  - Where it stands: | Waiting on a clearance decision | "By an underwriting manager · since Dec 31". The flag is about a file the reader may not open, and nothing more is said about it |. Behind "Also:": "waiting on a clearance decision".
  - "So pass over a file that waits on somebody else before the day given" becomes "So pass over a file that waits on somebody else before the day given, or on somebody else's clearance decision".
- **`docs/screens.md`, section 3, "Page and state".**

  | Today | Becomes |
  |---|---|
  | Overview, in review and on hold: nowhere | On hold for a flag or a match: the row's link, and in the bar the short sentence and the link. On hold for another reason: nowhere |
  | Endorsements, … or on hold: nowhere | On hold for a flag or a match: the link in place of the button, with the same bar. Being worked out, or on hold for another reason: nowhere |
  | Any other topic …, except Clearance on hold: "Overview" | … except Clearance where the reader decides what holds the file, or on hold for another reason |
  | Clearance, in review and on hold: nowhere | The reader decides the flag or the match: the frame around the reason and the choices of the first open one, "Decide the flag, with a reason." **Go to the flag**. Somebody else decides it: "Overview" in the topic list. On hold for another reason: nowhere |

- **`docs/screens.md`, section 3, table C.** "The hand-off is held" becomes three rows: a flag or a match the reader decides, a flag about a file the reader may not open, and any other reason as today. Words as in "Words on the screen", the words by kind below the table. In the paragraph on somebody else's file, "A second underwriter sees the same clearance hold as the first, above the assignment reason" becomes "Who may decide the flag or the match gets the same box with its link, without “Next” and without the assignment reason", and "and no clearance status" becomes "; what holds the file is said to every reader of it".
- **`docs/screens.md`, the card "Ready for rating":** the line about a flag still open, in both forms, without "Next". **"The hand-off, before the click":** the sentences about "Clearance flag: …" go. New at its beginning: "On hold for a flag or a match, “On hold.” with the reason and the link stand in place of the open items, the note and the button, and the warnings below it. If the flag came after the page was opened, the click is refused there with “Not handed off.”, and what was typed stays while the file is open."
- **`docs/screens.md`, section 7:** "A flag that needs another person’s decision says "Awaiting a clearance decision" or "Awaiting a revocation decision"." becomes "A flag about a file the reader may not open says “An underwriting manager decides this, because it is about a file you cannot open. They find it in Clearance.” Who decides no flags reads “Awaiting a clearance decision.” Who may not revoke an escalated clearance reads “Awaiting a revocation decision.”" New: "The reason of a file in review begins with “Holds the hand-off.”"
- **`docs/contracts/depth.md`, section 15.** F3: "Needs you" includes an open clearance flag the underwriter may decide, "Waiting on others" one that somebody else decides. What comes back: | Somebody else decided a clearance flag on a file in review | News. How and by whom only where the reader may open the other file |. "What stays open after a hand-off": "an open clearance flag, which nobody can resolve any more," and "A flag is named in clearance's own words for the reader, who may not know the other insured. An open flag does not hold the hand-off." go. New: "**An open clearance flag holds the hand-off** of a file in review until it is decided (the owner, 1 January 2027; `app/clearance/holds.py`). “Too early” holds nothing. Of a flag about a file the reader may not open, they learn only that an underwriting manager decides it. A file handed off before, or flagged afterwards, stays handed off; its Overview says that the flag is open." Which warnings can begin after a hand-off: | A clearance flag, after a corrected value | Yes | It does not call: nobody can decide it any more. The Overview says it |.
- **`docs/contracts/whole-path.md`, A-C6:** add "In review it holds the hand-off until it is decided (1 January 2027; depth contract, section 15)."
- **`docs/plan.md`.** Section 10, "Clearance flags", at its end: "An open flag holds the hand-off of a file in review until a person has decided it." Point 85: "(a clearance flag, a confirmed sanctions match, a follow-up to copy)" loses its first item. A new point with the next free number, 86 on this base: "**An open clearance flag holds the hand-off** (decided by the owner, 1 January 2027; depth contract section 15). First the flag, then the hand-off, as with a possible sanctions match. “Carry on” is a decision. Where people see only their own files, a flag about a file they may not open is left to an underwriting manager, and nothing about that file is said. No record, permission, route or migration."
- **`AGENTS.md`, "The hand-off is a logged decision by a person":** add "What holds it at clearance is asked of `app/clearance/holds.py` alone: by the hand-off, its page, the Overview and the list. Its sentence is made for one reader and names no file they may not open; what runs at night for a person asks through `cases.reader`."

## Verification Contract

```sh
uv run pytest api/tests/test_an_open_flag_holds.py api/tests/test_needs_you.py api/tests/test_settled_by_a_hand_off.py   # while working
cd web && pnpm test src/pages/submission/hold.test.tsx src/pages/submission/index.test.tsx src/pages/Clearance.test.tsx src/lib/next-step.test.ts   # while working
bash scripts/ci/browser-tests.sh 1/2   # then 2/2, as on a pull request
make check
```

### Tests that fail today

Written, and run without and with the draft, both on the state named under "Base". `test_an_open_flag_holds.py` has 13 cases and all fail without it: eleven because the hand-off goes through or nothing is said, two ("too early", "a later broker's file") only because the answer has no `hold` yet. These two guard R2. `hold.test.tsx` has 17 cases: 13 fail without it, four guard what has to stay (a wait first, nobody's file, and twice no frame for who decides nothing here). "More flags ask the database no more often" fails on a draft that reads one flag after the other.

Still to write, each named in its unit: a match before a flag (U1), the manager's count after the quiet days (U2), documents and a value before the hold, the 30 seconds (U3), the refused answer at a flag and at a match, "Holds the hand-off." in the list Clearance (U4), what moves and what rests (U3, U4), and the browser test.

### Browser tests

One new file, `web/e2e/clearance-hold.spec.ts`, with files of its own (`fileInReview` twice for each test; the second gets the first one's tax ID). Each test makes what it needs and depends on no file that another test left behind: it goes to its files by their own address or name, counts nothing in the list but them, and of the list it asks only that it opens and that its own file is gone from "Needs you". It gets no line in `web/e2e/old-cases.txt`.

- A flag by "Next" alone: from the Overview to the decision, back, hand off, the queue. No page comes twice but the Overview. The reason is typed on the keyboard, letter by letter, while the frame moves, and every letter is in the box.
- The flag comes while the hand-off page is open. A note is typed, the click is refused in place, and "Next" stands at **Decide the flag** without movement. Then to Clearance by "Next", decide the flag, back by "Next": the button and the box are there again, the box with every letter of the note, and the file is handed off with it.
- An assistant on such a file: the link, no "Next", no button to hand off.

Browser tests run where everybody sees all files. The other kind of office is held by the API tests with the sign-in of an installed copy and by `hold.test.tsx`; it was walked by hand on the draft.

### Existing tests that change

None is loosened. Kind one only needs the flag decided first to get to what it tests: its preparation changes. Kind two expected the hand-off to go through with an open flag: there the expectation changes, because the owner decided so.

| Test | Until now | Kind | Becomes |
|---|---|---|---|
| `test_settled_by_a_hand_off.py` "what the click cannot settle stands first and stays out of the log" | Names match, flag and follow-up above the button, then hands off with the flag open | one and two | One: the flag is decided before the hand-off. Two: the line about the flag goes. What it says about match, follow-up and log stays |
| `test_settled_by_a_hand_off.py` "a flag names no file that the reader may not open" | Reads the line about the flag above the button | two | Goes with that line. What it protects moves to "about a file they cannot open it waits for a manager", which looks through seven answers instead of one |

Four cases in `test_needs_you.py` failed on a first draft and fit neither kind: they count questions to the database, and the draft asked two more. The draft was changed, the tests were not (KTD5). No existing test of the web app and none in the browser changes; `index.test.tsx` and `Clearance.test.tsx` each gain one. Both halves of the browser tests ran on the draft, and the only test that failed on both tries is one that the merged change has since rewritten. The tests that came with the merged change have not run with the draft yet. None of them gives a file a hold, and without one the web app answers as before.

### Slips to try

Put each in, see the named test fail, take it out.

| Slip | Caught by |
|---|---|
| Only the page refuses, the hand-off does not ask | "an open flag holds the hand-off until it is decided" |
| "Too early" counts; a later file counts | the two tests of R2 |
| The sentence is made without the reader | "about a file they cannot open …" |
| The brief is written without the limited session | the same test, its part on the brief |
| The news gives the answer to everybody | the same test, its last part |
| The file counts as the underwriter's own work although they cannot decide | the same test; "… it is not forgotten" |
| A flag after the hand-off calls, or takes the file back | "handed off with a flag open nothing is taken back" |
| The hold is drawn as another component than the button | "keeps its answer in place when a flag came meanwhile …" |
| "Not handed off." is not marked `data-refused` | the same test, its part on the movement |
| A flag is named before a match | the test of R4 in U1 |
| The frame stands at a flag the reader may not decide | "frames nothing …" |
| One question for each flag | "more flags ask the database no more often" |

### What a coder can get wrong

- Two tests that run at the same moment make files with nearly the same name and number, and these flag each other at intake. Keep the one worker of `playwright.config.ts`.
- `test_after_a_hand_off.py` has a fixture that asks the list in both kinds of office and wants the same answer. A test about a file the reader may not open asks through `restricted` or a real sign-in instead.
- The list Clearance has no signed-in reader in some tests: the plain group there must not ask for one.
- A test of the movement needs the clock of the test, `testClock({ runs: true })`, or the time of the last key from another test decides it.

### By eye

Light and dark, at 390, 1440 and 2,500 pixels:

1. The Overview on hold, both forms, with a long name: the sentence wraps, the link stays whole.
2. Clearance with two flags: the frame and the ring around it are whole on all four sides, and after the first decision they stand at the second.
3. The hand-off on hold with five warnings: the hold first, the warnings below.
4. The list with the three new rows at 390 pixels.

## Definition of Done

- R1 to R12 hold, each by its test, and every way L26 to L44 ends as the table says.
- The app code stays within the limit in the Goal Capsule.
- `make check` and both parts of the browser tests are green.
- Nothing reads an open flag for the hand-off outside `app/clearance/holds.py`, and `_flags` in `settled.py` is gone.
- The documents of U5 say what the program does, and none says any more that an open flag does not hold the hand-off.
- Nothing tried and dropped is left in the change.

**To undo:** revert the pull request. Files held until then can be handed off again at once; nothing stored has to be changed back.
