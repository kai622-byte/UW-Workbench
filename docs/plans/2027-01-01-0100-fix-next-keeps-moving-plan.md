---
title: '"Next" keeps moving at every next step - Plan'
type: fix
date: 2027-01-01
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# "Next" keeps moving at every next step - Plan

**Base:** `main` at `1b32629e6c54f871bcfac0f10fa5d32cf9be8937`. The whole change was drafted and tried on this commit. What is called "tried" below was run, not assumed.

## Goal Capsule

- **Objective:** Whoever works on a file sees the label "Next" move at every next step, for as long as that step is open: after any scroll, click or key, and on the hundredth file as on the first.
- **Means:** One endless rhythm in the style sheet, and one small hook that says when it runs (KTD1, KTD2). The counting of files goes.
- **Authority:** `AGENTS.md`, then this plan. The owner has decided that the label moves at every next step, every 8 seconds.
- **Stop and ask** if a requirement would need an API, a permission, a migration or a new word on the screen. None is expected.
- **Profile:** one pull request, web only, about 115 added and 110 removed lines of app code in 11 files. The coder opens it; the owner tries it before the merge.

## Product Contract

### Problem Frame

The label moves when a page opens and then stops for good. Two causes, both confirmed in the code:

1. `web/src/components/next.tsx` ends the movement with the first click, key, wheel or touch anywhere. On a trackpad the rest of the same glide that brings a button into the window ends it again at once. So the button far down the page of the hand-off never moves.
2. `web/src/lib/knows-way.ts` counts the files a person has decided on. After three nothing moves any more, after ten the labels switch themselves off.

### Requirements

**When it moves**

- **R1.** The ring and the small step stay as they are, one second each. They play twice as soon as the thing stands still in the window, then once every 8 seconds: at 0, 1, 9, 17 seconds and so on.
- **R2.** The thing stands still when it is in the window and nothing on the page has scrolled for half a second.
- **R3.** Once it moves, a scroll, a click or a key elsewhere changes nothing. It ends when the step is done, when the thing leaves the window, or with R4 to R8.
- **R4.** Typing in any field of the page rests it at once. It begins again 3 seconds after the last key, also when the first key has meanwhile handed the label on, as from the box for a reason to its button. A choice from a list, a tick box and a key outside a field are no typing.
- **R5.** While the keyboard is on the thing only the label moves, so that the focus ring stays. When the keyboard leaves, ring and label begin again together, half a second later.
- **R6.** While a request runs there is no label. After a refusal the label stands without movement for as long as the message is on the page, also after "Cancel". "Cancel" without a refusal lets it move again.
- **R7.** In the open form of Triage the box and then the button move like everything else.
- **R8.** What a click changed moves first. "Next" begins 1.5 seconds after the row "What changed" has come, as today.

**Where**

- **R9.** The bar at the lower edge, the topic list and the row under the pointer have the same rhythm. Bar and thing never move together. In the topic list the ring runs around the name and its label.
- **R10.** Every window moves for itself, also when it is not in front. A paid button never moves. With "reduce motion" on the device nothing moves, and the label is there.

**Who**

- **R11.** The counts of three and ten go, and so does "You know the way now, so the “Next” labels are off. …".
- **R12.** The switch "Show the next step on this browser" stays. Nobody can tell whether a saved "off" came from the tenth file or from the person. So every old saved value is removed once, and everybody starts with the labels on. What a person then chooses is kept as today, for each organisation and person, across windows.

**The keyboard after a decision**

- **R13.** After "Decline" or "Withdraw" the keyboard goes on from the heading "What changed", with the button or with Enter, with the labels on or off. This is the rule in `docs/screens.md` today. Today it can fail for whoever pressed Enter or has the labels off, and without the count it would fail for everybody (KTD6).

### Words on the screen

None is new and none changes. One goes: the sentence in R11.

### Acceptance

| # | Situation | What the person sees | Held by |
|---|---|---|---|
| A1 | In a low window, glides down to "Hand off ready for rating" | The bar moves, then the button, from half a second after the glide has ended | unit, browser |
| A2 | Then scrolls a little, clicks beside it, presses Shift | It goes on moving | unit, browser |
| A3 | Types a note for the log | It rests, and moves again 3 seconds after the last key | unit |
| A4 | Removes an endorsement | The change is shown first, then the button moves again | unit |
| A5 | "Decline…" in Triage, a reason, "Cancel" | The box moves, then the button "Decline", then the frame of the decisions | unit |
| A6 | The decision is refused | The message, and the label without movement | unit, browser |
| A7 | Has ten files saved from before, or an old "off" | The labels are there and move. The next decision writes nothing into the browser | unit, browser |
| A8 | Switches the labels off and reloads | No label. Another window follows | unit |
| A9 | "Reduce motion" on the device | The label, and nothing plays | browser |
| A10 | Goes with the keyboard onto the button and away again | The focus ring, then ring and label together | unit, browser |
| A11 | Reads another topic | The name of the topic that leads back moves, and its ring is whole | browser, by eye |
| A12 | Moves the pointer over another own file in the queue, then out of the table | The label goes there and moves, then it goes back and moves | unit |
| A13 | Declines with Enter in the box | The keyboard is on "What changed" | unit |

### Scope Boundaries

Out: where the label stands and what it says, the words of the bar, the size of the ring and the step, the paid button, a limit to how long it moves. No API, record, permission, route or migration.

## Planning Contract

### How it goes

```mermaid
stateDiagram-v2
    [*] --> Waits: thing or bar is in the window
    Waits --> Waits: scroll
    Waits --> Moves: 0.5 s after the last scroll, 3 s after the last key, 1.5 s after a change
    Moves --> Waits: typing, a new change, the keyboard leaves the thing, bar gives way to the thing
    Moves --> [*]: step done, request, refusal, out of the window, labels off
```

### Key Technical Decisions

- **KTD1. The rhythm is one endless animation in `web/src/index.css`**, with the movement in the first eighth of its 8 seconds and the rest as a constant part. The element names the same keyframes twice: once for the first movement, and once more, a second later and without end. A timer in the program would let ring and label run apart, and a test could only check it by waiting. Cost, measured on the work queue: 1.5% of one processor core while the page stands open, against 0.2% without, and no new layout.
- **KTD2. "Stands still" is the absence of `scroll` events for half a second**, heard on the window in the capture phase, so that a list which scrolls by itself counts too. Not `scrollend`: older Safari versions do not have it. The inertia of a trackpad sends `scroll` events until it ends, which is what makes R1 hold.
- **KTD3. The time of the last key belongs to the window, not to one label.** The first key in the box for a reason hands the label on to the button, which would otherwise begin after half a second, in the middle of the typing.
- **KTD4. What a click changed is read from `lastChange` (`web/src/lib/what-changed.ts`)**: its `time` starts the wait anew. The rule `main:has([data-changed]) [data-moving]` in `index.css` goes. It would overwrite the delays of the endless animation for as long as the row stands.
- **KTD5. No rule of its own for "was clicked".** A click on the thing makes the step done or running, and then the label goes, as today.
- **KTD6. A decision passes on which element held the keyboard**, as `useChange` does for every other action. Found while trying this change: after a decline the row "What changed" asks once, in the next frame, whether the keyboard is free. Today the count of files happens to redraw the whole page in the same moment, so form and row change together. Without the count the row comes first, the clicked button still holds the keyboard, and the row gives up. The draft failed the existing test "stays in Triage after a decline, with the reason" in most full runs for this reason. That test stays as it is.
- **KTD7. The choice gets a new name in the browser's storage**, `uw.next-step.<organisation>.<person>`, and everything that begins with `uw.next.` is removed when the program loads. "Reduce motion" is a rule in `index.css` and has nothing to do with this value, so nobody who set it gets movement back.

### What the movement needs from a browser

The owner works in Safari. The draft ran in WebKit 26.6 (Playwright) with the same result as in Chromium, step by step: begin after a glide, going on, rest while typing, focus ring, ring in the topic list, "reduce motion".

| Needs | For | Where it is missing |
|---|---|---|
| `scroll` events, also during inertia | "stands still" | Every browser sends them. A real trackpad cannot be driven by a test: see "By eye" |
| `IntersectionObserver` (in use today) | "is in the window" | No label at all, as today |
| CSS animation with two entries, `outline-offset` | the rhythm and the ring | The label stands still |
| `translate` as a property of its own (in use today) | the label's small step | Only the ring moves |
| `:focus-visible` | R5 | The ring also plays over the focus ring, one second in eight |
| `prefers-reduced-motion` (in use today) | R10 | The switch in the menu is left to stop it |
| `WeakRef` (in use today) | R13 | In use on every other action already |
| `localStorage` allowed | R12 | The choice lasts until the page is loaded again, as today |

Tailwind 4 already asks for Safari 16.4 or newer, and every row above is older than that. The change uses nothing newer.

### Assumptions

- A refusal keeps the label still for as long as its message is on the page, also after "Cancel". The existing test of this stays.
- The ring of a frame, such as the three decisions in Triage, moves also while the keyboard is on a button inside it. The ring of that button is not touched.

## Implementation Units

### U1. The rhythm and when it runs

**Requirements:** R1 to R5, R8, R10

**Files:** `web/src/components/next.tsx`, `web/src/index.css`, `web/src/components/next.test.tsx`

**Approach**

- The state `stopped`, its five listeners and the property `once` go. A hook in `next.tsx` takes two answers, whether the label may move and whether it stands at the thing or in the bar, and gives `data-moving`. It waits until the latest of three moments: 0.5 s after the last scroll, 3 s after the last key, 1.5 s after the last change.
- It hears `scroll`, `input` and `focusout` on the window, in the capture phase, only while the label may move. `input` counts for a `textarea` and for an `input` that is no tick box and no radio button. `focusout` counts when it comes from the moving thing.
- A change from "up" to "down" in the bar does not begin anew. A change between bar and thing does.
- `data-moving` is `true` or absent; the value `once` goes.
- `index.css`: the two keyframes with their rest, the double animation, no animation of the ring at `:focus-visible`. `[data-moving="once"]` and the rule of KTD4 go. The block for "reduce motion" stays as it is.

**Execution note:** tests first, with the clock of the test and no real waiting.

**Test scenarios** (in the block "the movement" of `next.test.tsx`)

- In the window for 499 ms: nothing. At 500 ms: label and thing.
- A glide of 1.6 s, `wheel` and `scroll` every 40 ms, the thing in the window from its middle on: nothing until 499 ms after the last scroll, then it moves.
- `pointerDown`, `click`, `keyDown`, `wheel`, `touchMove` and `scroll` while it moves, one test each: still moving at once and a minute later.
- A tick box: still moving. Typing: rests at once. The label then goes on to another thing: nothing until 3 s after the key.
- A new change: rests, and moves after 1.5 s.
- The fourth and the eleventh file: "a,b,c" and "off" are saved under the old name for this person. The label is there and moves.
- The keyboard on the thing: still marked. It leaves: rests, and both move after 0.5 s.
- A refusal: no movement in a minute, the label is there.

### U2. No count, one switch

**Requirements:** R11, R12

**Files:** `web/src/lib/knows-way.ts`, `web/src/components/AppShell.tsx`, `web/src/pages/submission/decide.ts`, `web/src/pages/submission/index.tsx`, `web/src/pages/WorkQueue.tsx`, `web/src/lib/knows-way.test.ts`, `web/src/components/AppShell.test.tsx`, `web/src/pages/submission/decide.test.tsx`

**Approach:** `knows-way.ts` keeps the switch and one hook that says whether the labels are shown. `decidedOn`, the counts and the sentence go, with everything that reads them. Removing the old values must not fail where the browser refuses its storage. Do U4 in the same commit: between the two the keyboard gets lost.

**Test scenarios**

- The program is loaded with three files, with ten files and with "off" under the old name, for two people: the labels are on, the old names are gone, another saved setting is still there.
- Switched off, loaded again: off. For another person and another organisation: on.
- Switched off in another window: this one follows.
- Nobody signed in: no label. The browser refuses to read, or to write: the switch works until the page is loaded again.
- A decision of each kind writes nothing into `localStorage`.

### U3. The same rhythm everywhere

**Requirements:** R6, R7, R9

**Files:** `web/src/pages/submission/layout.tsx`, `web/src/pages/submission/triage.tsx`, `web/src/pages/Review.tsx`, `web/src/pages/WorkQueue.tsx`, `web/src/design-rules.test.ts`, and their tests

**Approach**

- **Topic list:** the entry is wrapped in `Next` like every other thing. The list cuts off what stands out of it, so the ring goes around the name and its label inside the button, not around the button. The button keeps `aria-describedby`. At `:focus-visible` of the button this ring rests too. With this the label is drawn only in `next.tsx`: take the topic list out of that rule in `design-rules.test.ts`.
- **Triage and values page:** the state `cancelled` goes. `still` means only a refusal, also for the two places in the form.
- **Queue:** the guide of the table is only the id of the file that carries the label. No single ring, and no standing still after leaving the table.

**Test scenarios**

- The way back in the topic list moves after half a second, and nothing else does.
- "Decline…": the box moves. Typed: rests, then the button moves. "Cancel": the frame moves. The same for the link to the broker, and for "Correct" and "Cancel" on the values page.
- A refusal, then "Cancel": the label without movement, a second later too.
- Pointer and keyboard onto another own file: the label goes there and moves. Out of the table: back at the first file, and moves.

### U4. The keyboard after a decision

**Requirements:** R13

**Files:** `web/src/pages/submission/decide.ts`, `web/src/lib/what-changed.ts` (the type of `trigger` also takes a field), `web/src/pages/submission/index.test.tsx`

**Approach:** KTD6. Take the element at the moment of the click, before the request is sent. A start and a hand-off still go on from the first heading of their page; the browser tests hold that.

**Test scenarios:** the existing test of the decline, in which the next frame comes at once (`requestAnimationFrame` replaced by a microtask). Four cases: button or Enter, labels on or off.

### U5. The documents

**Files:** `docs/screens.md`, `docs/plan.md`, `AGENTS.md`

- **`docs/screens.md`, section 1:** the paragraph "Count each file once … until reload." becomes: "“Next” moves at every step: a ring and a small step, one second each, twice as soon as its thing stands still in the window, then once every 8 seconds until that thing is clicked. The browser keeps the choice for this person and organisation, across windows and sign-ins. If storage is unavailable the choice lasts until reload." Below it this table. The row "At the top of the page, once, until the next click" goes.

  | Situation | What happens |
  |---|---|
  | Comes into the window, also by scrolling | Starts half a second after the page stands still |
  | Scroll, click or key elsewhere | Goes on |
  | Typing in a field, also in an open form | Rests, starts again 3 seconds after the last key |
  | The keyboard is on the thing | Only the label moves, so the focus ring stays visible |
  | A request runs; after a refusal | No label; label without movement while the message is there. After "Cancel" without a refusal it moves again |
  | Bar at the lower edge, topic list, row under the pointer | The same rhythm. Bar and thing never move together |
  | Two windows; paid button; reduced motion | Each window for itself, also when not in front; never; never |

- **Section 2:** "the label moves there with one ring. Leaving the table brings it back without movement." becomes "the label goes there. Leaving the table brings it back, and it goes on moving."
- **Section 3:** "behind the topic that leads back, without movement" loses its last two words.
- **`docs/plan.md`, point 81:** "It moves briefly when a page opens, stops moving after three files the person has decided on and goes after ten; a switch in their menu turns it on and off." becomes "It moves until its thing is clicked; a switch in their menu turns it on and off." The date of the change stands beside it, as at other points.
- **`AGENTS.md`, "The label "Next"":** "drawn only by `components/next.tsx` and, without movement, in the submission file's topic list" becomes "drawn only by `components/next.tsx`". "It goes for who knows the way (`src/lib/knows-way.ts`, kept in the browser)" becomes "It moves until its thing is clicked; only the person's own switch takes it away (`src/lib/knows-way.ts`, kept in the browser)". Under "Motion": "the ring and the step of "Next" when a page opens (`data-moving`; any click, key or scroll ends it)" becomes "the ring and the step of "Next", every 8 seconds while its thing waits (`data-moving`; typing rests it)".

## Verification Contract

```sh
cd web && pnpm test src/components/next.test.tsx src/lib/knows-way.test.ts   # while working
cd web && pnpm typecheck && pnpm lint && pnpm test                           # twice: see below
bash scripts/ci/browser-tests.sh 1/2   # then 2/2, as on a pull request
make check
```

Run the whole web suite twice. A keyboard lost after a decision (U4) depends on when a frame falls and can stay hidden in one run.

### Tests that fail today

Written, run on the base and on the draft: the tests of the movement in `next.test.tsx` fail there, each for its own reason, but for "goes on after a scroll" and the refusal, which hold today and have to go on holding. They pass on the draft. Of the four cases in U4 three fail on the base. The fourth, button with labels on, fails when the count goes without U4. The list in `knows-way.test.ts` needs the new hook, so on the base it only fails to start; what R12 asks is shown through the label itself, in the scenario of the fourth and the eleventh file.

### Browser tests

`web/e2e/next-step.spec.ts`, the test "the label moves until somebody does something, and goes for who knows the way" becomes "the label moves at every step until its thing is clicked". It reads the animation from the browser and waits for nothing longer than the half second:

- In a window 420 pixels high the page of the hand-off opens with the bar. A glide of small wheel steps brings the button. It moves, and after a scroll, a click and a key it still does.
- Its animations: two per element, 8,000 ms long, one from the start and one from 1,000 ms without end. Set to 9,120 ms the ring is there, set to 5,000 ms it is not.
- Ten files saved under the old name: the label moves, a decision is made, the next page moves too, and no name beginning with `uw.next.` is left.
- "Reduce motion": the label is there and nothing plays.
- The keyboard on the button: only the label plays.
- The switch and the manager's view of somebody else's file stay as they are in this test.

### Existing tests that change

None is loosened. **An assertion that nothing moves proves something only later than half a second after the thing came**, so each of these gets the clock of the test.

| Test | Today | Becomes |
|---|---|---|
| `next.test.tsx`: the block "the movement", "listens for the end of the movement only while it moves", "plays again after the switch is turned off and on" | The first event ends it; three files; one ring | The block in U1 |
| `next.test.tsx`: "holds the link itself where the step only opens a page" | Also that a press ends the movement | Without its last three lines |
| `knows-way.test.ts`: all | The counts | The list in U2. The cases without a reader, with two windows and with refused storage stay |
| `AppShell.test.tsx`: "switches the next step off and on …, and says once …" | The switch and the sentence | The switch |
| `decide.test.tsx`: every check of `counted()`, seven tests fail | Which decisions count | Nothing is written. What else these tests check stays; "counts a successful %s …" gets a new name |
| `submission/index.test.tsx`: "does not play the movement of %s again after “Cancel”" (2) | Still after "Cancel" | Moves again after "Cancel" |
| `submission/index.test.tsx`: "carries one label on the page" | Nothing moves in the topic list | The way back moves |
| `submission/index.test.tsx`: the changed file, "Send on to review" | No movement after the refusal | The same, a second later |
| `handoff.test.tsx`: the changed file | No movement after the refusal | The same, a second later |
| `triage.test.tsx`: "replaces the broker link …", "stays still after a refused re-score …" | Moves at once, still after the refusal | Moves after half a second; still, a second later |
| `triage.test.tsx`: "points at the three decisions together …" | Nothing moves in an open form | The box moves |
| `Review.test.tsx`: "does not replay the movement when a correction is cancelled" | Still | Moves again |
| `WorkQueue.test.tsx`: pointer, keyboard, "does not repeat …", "reserves no extra room …" | One ring; still after leaving; the old name | The same rhythm; the new name |
| `design-rules.test.ts`: where the label may be drawn | `next.tsx` and the topic list | Only `next.tsx` |
| `next-step.spec.ts`: a decision refused on a phone | No movement after the refusal | The same, a second later |
| `what-changed.spec.ts`: the delay "1.5s, 9s" | A style value | Nothing is marked as moving while the row's own movement plays, then it is |

Everything else in both browser files passed unchanged on the draft.

### Slips to try

Put each in, see the named test fail, take it out. All but the last two were tried on the draft.

| Slip | Caught by |
|---|---|
| A scroll while it waits is not heard; a scroll rests it once it moves | the glide; "goes on after a scroll" |
| Typing does not rest it; the last key is forgotten when the label goes on; a tick box counts | the typing |
| A change is not waited for | the change |
| The keyboard leaving is not heard | the keyboard |
| A refusal is not heard | the refusal |
| The old name is still used, or not removed | the saved values |
| `trigger` is not passed with a decision | U4, all four cases |
| The endless entry of the animation is missing | the browser test, its timings |
| The ring goes around the whole button in the topic list | by eye |

### What a coder can get wrong

- The time of the last key outlives a test. Each test with the clock of the test has to begin later than the one before, or its wait lies in the future.
- `scrollIntoView` after a click in the bar is a scroll too. That is right: the thing has to stand first.
- The listener in `next.tsx` that turns the arrow of the bar hears `scroll` too. It stays.

### By eye

Light and dark, at 390, 1440 and 2,500 pixels, once in Safari or Playwright's WebKit:

1. With a real trackpad: glide to the hand-off button, lift the fingers, wait. This is the owner's case, and no test can play it.
2. The ring around the topic that leads back is whole on all four sides, also for the first name in the list.
3. The reason form in Triage at 390 pixels: box, button, "Cancel".
4. Two windows side by side: both move.

## Definition of Done

- R1 to R13 hold, each by its test or by eye as the table of acceptance says.
- `make check` and both parts of the browser tests are green; the web suite is green twice.
- No trace of the count is left: no `decidedOn`, no `justOff`, no property `once` of the label, no state `cancelled` in Triage or on the values page, and `uw.next.` only where it is removed.
- The documents of U5 say what the program does.
- Nothing tried and dropped is left in the change.

**To undo:** revert the pull request. Then the count starts from nothing for everybody, with the labels on. The new saved value stays in the browser and is read by nobody.
