---
title: Clearance page keeps each reason with its company and never goes blank - Plan
type: fix
date: 2026-12-25
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Clearance page keeps each reason with its company and never goes blank - Plan

## Goal Capsule

- **Objective:** Someone working down the Clearance queue never finds a reason they typed for one company sitting under another, and can open "Waiting on a person" from any tab without the page going blank.
- **Means:** Each row of the table is known by the key the API already sends, not by its position (KTD1), and one cell copes with a row that has no flag (KTD3).
- **Authority:** `AGENTS.md`, then this plan. Facts here were read from commit `099323bcbf655d76d38e76b7b9f2f9f893215e2a`.
- **Stop conditions:** Stop and report if the fix needs any product file other than the two in U1, or if a test of another page has to change.
- **Execution profile:** One pull request, one unit, one coding session. TL runs the recorded check, and decides on review and merge.

---

## Product Contract

### Summary

Two faults on the Clearance page are fixed with about five lines of product code in two files. The typed reason stays with its company in all four forms on the page, and the page no longer goes blank on the way to "Waiting on a person".

### Problem Frame

- **The reason moves to another company.** Answer the first company in the queue, and the next one moves up with that reason typed in and its buttons ready to press. One more click saves a wrong reason in a submission's history for good. The report on the open faults estimates that this happens daily to anyone who works down the queue.
- **The page goes blank.** Sort or search one tab, or stay on it for over five minutes, then open "Waiting on a person". The old tab's rows stay on screen while the new list loads. They have no flag, and the cell that shows the flag fails, which takes the whole page down until a reload.

### Requirements

**The typed reason**

- R1. After a company is answered and leaves the list, the company that moves up has an empty reason and its buttons cannot be pressed. This holds in the forms on "Waiting on a person" and "Not qualifying", in "Revoke the clearance", and in the decision on a possible OFAC match.
- R2. A reason someone is still typing stays with its company when the list refreshes and that company is still in it, including when the companies above it have gone.

**The blank page**

- R3. "Waiting on a person" opens from each of the other six tabs before its own list has arrived, and shows its flags once the list arrives.

**Everything else**

- R4. Nothing else on the page changes for the reader: the words, columns, order, buttons and counts are the same, and the old rows still show while the new ones load.
- R5. Every other table in the app behaves exactly as it does today.

### Scope Boundaries

- The server, wording, layout and nearby code are not touched.
- A reason typed for a company that has left the list, or typed on a tab the person then leaves, is dropped. It is not saved for later.
- Two related points from the same report (the wrong details after "Assign to me", and "Not saved" on the wrong file) are on other pages and are not included.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **A row is identified by `row.key` from the API, through an optional setting on `useDataTable`.** (session-settled: user-approved — chosen over the trial fix's key on each form: those keys lose a half-typed reason when its row moves up.) The shared table names each row by its position, so React hands the first row's form, with its text, to whichever company is first. `row.key` already exists for this and is unused. Governs R1 and R2.
- KTD2. **The trial fix's three form keys are not needed and are left out.** Once the row has an identity, a different company is a different row with a new form. The scratch run below passes without them.
- KTD3. **The blank-page guard is the trial fix's.** `WaitingWhy` shows nothing in that cell when the row has no flag, which can only be the short time before the new list arrives. Governs R3.
- KTD4. **The setting is optional, and leaving it out keeps today's behaviour.** The table library (`table_getRowId`, version 9.3.1) uses the row's position when no identity is given. None of the 15 other `useDataTable` calls in the product passes the setting. Governs R5.

### `row.key` is unique and steady in every tab

Read in `api/app/clearance/shapes.py`, `queries.py`, `engine.py` and `sanctions.py`. Reading the list writes nothing, so a refresh alone cannot change a key.

| Tab | Key | Unique | Steady when clearance or screening runs again |
|---|---|---|---|
| Waiting on a person, Too early, Resolved | The flag's id | One row per flag, so a submission with two flags has two keys | An open flag that still applies is updated in place. One that no longer applies is deleted and leaves the list |
| Not qualifying, Escalated | The submission's id | One row per submission, joined only to its own insured | The id never changes |
| Possible match | The match's id | One row per match | An open match is updated in place. Only a new match gets a new id |
| Cleared today | The log entry's id | One row per entry | The log is append-only. This tab has no form |

The submission's id would not do as the key for every tab: two flags on one submission would share it.

### What was tried

The page is unchanged since the trial fix was written: `web/src/pages/Clearance.tsx` is the same file at `15e1917` and `099323b`, and #175 added only tests under `api/`, their recorded data and a plan. The three versions below were run in a scratch copy outside the checkout.

| Case | Today | Trial fix | This plan |
|---|---|---|---|
| Next company starts empty, three forms | 3 fail | Pass | Pass |
| Next company starts empty, possible match | Fails | Fails | Passes |
| Half-typed reason stays when the row above goes, three forms | 3 fail | 3 fail | Pass |
| "Waiting on a person" from the other six tabs | 4 fail | Pass | Pass |

"Too early" and "Resolved" do not go blank today, because their rows carry a flag. Their two cases pass before and after, and guard R3.

### The scheduled click-through test (Bombadil)

The latest run on `main` failed only on this blank page. Run 51776565490 (25 December 2026, commit `4645840`, same page file) opened "Cleared today", sorted by "Received", pressed "Waiting on a person", and stopped after 42 seconds with `Cannot read properties of null (reading 'why')` in `WaitingWhy`.

The test stops at its first failure, so that run says nothing about the rest of its ten minutes. The five nightly runs before it, 20 to 24 December, passed in full. The failure before those, on 19 December, was a different React message on opening a submission; its log gives no cause, and it is outside this plan. The clicks are random, so a pass after the fix supports it but does not prove it. The tests in U1 are the proof.

### Open Questions

- Not blocking: `AGENTS.md` asks for a user-facing change to be checked in a real browser, and the brief's checks do not list one. TL decides whether the coder adds a short look at the workspace stack.

---

## Implementation Units

### U1. Give each Clearance row its own identity and guard the flag cell

- **Goal:** Both faults are gone, with a test for each.
- **Requirements:** R1, R2, R3, R4, R5 (KTD1, KTD2, KTD3, KTD4).
- **Dependencies:** None.
- **Files:**
  - `web/src/components/DataTable.tsx`: the optional setting on `useDataTable`, passed to the library as its row identity (2 lines).
  - `web/src/pages/Clearance.tsx`: pass `row.key` (1 line), and the guard in `WaitingWhy` (1 line changed, 1 added).
  - `web/src/pages/Clearance.test.tsx`: new.
  - `web/src/components/DataTable.test.tsx`: one test added.
- **Approach:** Take only the guard from the trial fix (`items-70-71-trial-fix.patch`, which TL holds). Leave the three forms and `SanctionsMatchView` as they are.
- **Execution note:** Write the tests first and record that they fail on the unfixed page as the "Fails before" column says.
- **Patterns to follow:** The page set-up and stubbed `fetch` in `web/src/pages/WorkQueue.test.tsx`; the fixtures in the trial's `Realism.test.tsx`, which TL holds, with each row given its `key`.
- **Test scenarios:**

| Test | Steps | Expected | Fails before |
|---|---|---|---|
| T1, once for each of the four forms | Three companies are listed. Type a reason for the first and press its button. The list comes back without it | The second company's reason is empty, its button cannot be pressed, and one request was sent | All four |
| T2, once each for the "Waiting on a person", "Not qualifying" and "Revoke the clearance" forms | Type a reason for the second of three companies. Refresh the list unchanged, then refresh it without the first company | After each refresh the second company still has the reason, and the third company's is empty | All three, at the second refresh |
| T3, once from each of the other six tabs | Open the tab, hold back the "Waiting on a person" list, and press "Waiting on a person". Then let the list arrive | The page heading and the old row are still there while it loads, then the flag shows | Four: "Not qualifying", "Escalated", "Possible match" and "Cleared today" |
| T4, in `DataTable.test.tsx` | Build a table without the setting, and one with it | Without it, rows are known by position, as today. With it, rows are known by the key given | The second half only |

- **Verification:** T1 to T4 pass, and no existing test is edited.

---

## Verification Contract

| Check | Command | Who | Proves |
|---|---|---|---|
| The page's tests | `cd web && pnpm exec vitest run src/pages/Clearance.test.tsx src/components/DataTable.test.tsx src/pages/submission/clearance.test.tsx` | Coder, before and after the fix | R1, R2, R3, and the submission file's use of the same forms |
| No other table uses the setting | Search `web/src` for the setting's name: only `DataTable.tsx`, its test and `Clearance.tsx` | Coder | R5 |
| Everything | `make -j3 check`, once | Coder; TL runs the recorded one | R4, R5, lint and types |

Bombadil is not started for this change. Its next nightly run on `main` after the merge is read, not waited for.

---

## Definition of Done

- T1 to T4 were seen to fail as listed before the fix, and pass after it.
- `make -j3 check` passes with no existing test changed.
- The product change is limited to the two files in U1, about five lines, with none of the trial fix's form keys.
- No scratch file, log line or abandoned attempt is left in the diff.
