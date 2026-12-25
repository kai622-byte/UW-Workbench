---
title: "Clearance privacy, approvals and sign-in: fix - Plan"
type: fix
date: 2026-12-25
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Clearance privacy, approvals and sign-in: fix - Plan

## Goal Capsule

- **Objective:** A person limited to their own submissions never receives another submission's reference, broker, typed reason or deciding person through clearance. People approve exactly the version on their screen. A tab only sends and shows what belongs to the person signed in on it.
- **Means:** Hide the clearance text when the answer is built (KTD1 to KTD5), and bring over eight finished commits and part of a ninth for approvals and sign-in (KTD6).
- **Authority:** TL's task for item 72 and TL's rulings of 25 December 2026, then this plan, then the repository rules.
- **Stop conditions:** Stop and ask TL if main has moved past `4645840`, if a migration, permission or package is needed, if a change would alter which submission clears, is held, is blocked or gets a flag, or if a listed fault cannot be shown on main.
- **Execution profile:** One coder, one branch (`kai622-byte/clearance-privacy-approvals-72`), one pull request, units in order. The coder stops after U5 and reports to TL, who arranges review, UX and the merge.

---

## Product Contract

### Summary

This is the first of two smaller clearance releases. It hides clearance text that main sends to people who may not open the submission it comes from, and it brings over the finished approval and sign-in fixes. It changes no rule about who keeps an account.

### Problem Frame

In an installation, everyone except managers and the CUO is limited to their own submissions: those assigned to them, and unassigned ones opened from an email they uploaded. Main applies that limit to submissions, documents and log entries. The text inside a log entry, and a broker of record letter, can still name a submission the person cannot open. The local app and the review links never limit a reader, so nobody sees this there.

The approval and sign-in faults affect everyone. On main an approval can land on a version the person never saw, and a tab left open on one account can send as another.

### Key Decisions

- **Blocks read the same for every limited person** (session-settled: user-approved, chosen over hiding only when the other submission is hidden: the words themselves would then show that something is hidden). Governs R1, R5.
- **Who cleared a submission stays, the typed reason goes** (session-settled: user-directed, chosen over hiding both). Governs R2.
- **The row "A possible conflict with another file" stays** (session-settled: user-approved, chosen over removing it: it names nobody, and removing it changes counts and choices). Governs R8.
- **Only what is sent changes, never the stored log** (session-settled: user-directed, chosen over rewriting old entries). Governs R7.
- **Score replays, the feedback list and the reading of an uploaded email are left out** (session-settled: user-approved, chosen over fixing them here: none is clearance, and TL gives them items of their own).

### Requirements

**A. The privacy leak**

- R1. For a limited person, every block in Activity reads "Moved to blocked at clearance", by "Clearance", with no reason and no name.
- R2. For a limited person, a clearing shows who and when. No typed reason is sent, including the one for "Clear without the minimum".
- R3. For a limited person, a log entry about another submission is sent only if they can open every submission it names. Otherwise the entry is not sent at all. The reason typed when a renewal mark is removed is never sent, because that entry does not say which submission the mark was about.
- R4. For a limited person, a broker of record letter is sent only if they can open the submission it was recorded on. A letter on their own submission never names a replaced broker they know only from a hidden one.
- R5. The event record follows R1 and R3.
- R6. For a limited person, the raw ID of the submission a renewal renews is sent only if they can open it.
- R7. Managers and the CUO receive exactly what main sends. Reading changes no stored row.
- R8. Which submission clears, is held, is blocked or is flagged does not change, nor which choices are offered or why one waits.

**B. Approvals**

- R9. Approve and Return carry the round shown. A missing or different round is refused with 409 and records nothing.
- R10. After a refusal or a new round, the page stays in place, shows the current round and asks for a fresh choice with an empty comment.
- R11. Repeated clicks and two people deciding at once record exactly one decision.

**C. Sign-in**

- R12. A tab whose account differs from the one now signed in sends nothing.
- R13. A late answer for an earlier account is never shown, and never signs out the current one.
- R14. On a switch or lost access the tab covers the old page and clears its files, drafts and cached data. Installed sign-in otherwise works as on main.

### Table A: every way the text can leave the server

"Limited" means limited to their own submissions. "Hidden" means a submission that person cannot open. Main's behaviour below comes from reading the code; U1 runs it.

| # | Where | Main sends a limited person today | It should send | Rule |
| --- | --- | --- | --- | --- |
| 1 | Activity (`GET /submissions/{id}/activity`), blocked | "Moved to blocked: SUB-… proceeds: (typed reason)", or "a duplicate of SUB-…", or "the same retailer through another wholesaler as SUB-…"; the reason again in `details`; the name of who decided | "Moved to blocked at clearance", by "Clearance"; `details` holds only `from_stage` and `to_stage` | R1 |
| 2 | Activity, cleared | "Moved to cleared: without the minimum: (typed reason)", or "… N flags resolved by a person"; the reason in `details` | "Moved to cleared", who and when; `details` holds only the two stages | R2 |
| 3 | Activity, cleared without the minimum (also after a Carry on) | "Cleared without the minimum (no …): (typed reason)", and `details.reason` | "Cleared without the minimum (no …)", who and when; `details` holds only `missing` | R2 |
| 4 | Activity, late reply on a lapsed submission | The hidden submission's reference, its broker and its ID (`held_by`) | Nothing, if the holder is hidden | R3 |
| 5 | Activity, marked as a renewal | The earlier submission's reference and ID, and the typed reason | Nothing, if the earlier one is hidden | R3 |
| 6 | Activity, a flag raised, resolved or withdrawn, or the same insured matched or confirmed, about a hidden submission | "Clearance recorded", with the name of who acted, the action and the time | Nothing | R3 |
| 7 | Activity, a letter recorded or rescinded on their own submission | The replaced broker's name; the file name of a rescinding document that may sit on a hidden submission | "Broker of record letter recorded" or "Broker of record letter rescinded", who and when, empty `details` | R4 |
| 8 | Clearance (`GET /submissions/{id}/clearance`), letters recorded on a hidden submission | Both brokers, the signer and title, lines, the typed rejection reason, who recorded it | Nothing | R4 |
| 9 | Clearance, `from_broker` on their own submission's letter | The replaced broker's name | Null, unless they can open a submission of that insured from that broker. The screen then leaves out "in place of" | R4 |
| 10 | Clearance queue, Cleared today (`GET /clearance?tab=cleared_today`), `how` | The typed reason | Null; the screen shows "Cleared". `cleared_by` stays | R2 |
| 11 | Event record (`GET /submissions/{id}/events`), blocked | The user ID of who decided | `actor_type` system, no user ID | R5 |
| 12 | Event record, flag opened or resolved, about a hidden submission | The flag's kind and the user ID of who resolved it | Nothing | R5 |
| 13 | Activity, renewal mark removed | "Renewal mark cleared: (typed reason)", and `details.reason` | "Renewal mark cleared", who and when, empty `details` | R3 |
| 14 | The submission (`GET /submissions/{id}`, `/overview`, and every request that answers with the submission), `renewal_of_submission_id` | The hidden submission's ID | Null | R6 |

Only the pricing actuary and the configuration approver can be limited and also read the event record.

**Checked, nothing forbidden sent:** the insured's earlier submissions, `brokers` and both document lists in Clearance; the masked flag row's text; Clearance search; queue rows, tabs and filters; exports (built in the browser from the same rows, and limited people have no export permission); the Brief, its standing picture and follow-ups; refusal messages; summary, triage, hand-off, renewal and exposure answers; facts, which name who set a renewal mark on the reader's own submission, as they name who confirmed any value on it; an agent run in an installation, which reads only the run's own submission. There is no other notification channel.

**Weaker hints that name nobody, left as they are:** the row "A possible conflict with another file", its status, time and place in the tab counts, and in the raw answer its `kind` and `resolution` ("duplicate" means both came from the same broker); a renewal mark whose earlier submission is null; `allowed_actions` offering Resolve because of a hidden flag; the submission's `version` moving; two submissions changing in the same second; the words saying a choice waits for a letter; the Brief's "A broker of record letter took effect". Also, a person may still type another submission's name into a reason on the reader's own submission (escalate, revoke, reject a letter). No code can tell.

**Still open after this release, left out by TL's ruling:**

- **An uploaded email's reading** (`GET /intake/emails/{id}` and the Email page). When the reading is unsure, the email belongs to no submission, so whoever uploaded it can still open it. The model's reading may name the reference and broker of a hidden submission. This leak does name another broker. TL gives it its own item at P1.
- Score replays (`GET /triage/replays/{run_id}`, reference and insured) and the feedback list (`GET /feedback`, comment, author and submission ID). Both reach a limited pricing actuary or configuration approver.

### Acceptance criteria

New API tests are in `api/tests/test_limited_reader.py`. "Fails on main" is proved in U1 or U4.

| AC | What must be true | Proved by | Fails on main |
| --- | --- | --- | --- |
| AC1 (R1 to R6) | A limited person reads every address in Table A for a blocked, a lapsed and a cleared submission and receives none of the forbidden text, and no entry or event that should not be sent | `test_a_limited_person_receives_nothing_from_a_hidden_submission`, cases `blocked`, `lapsed`, `cleared` | Yes, all three |
| AC2 (R1, R5) | The block entry is identical for all four ways a block is made, and whether or not the other submission is hidden | `test_every_block_reads_the_same` | Yes |
| AC3 (R2) | Cleared, cleared without the minimum and Cleared today show who and when, and no reason, also when nothing is hidden | `test_a_clearing_says_who_and_never_why` | Yes |
| AC4 (R3) | A limited person who can open both still reads the flag, late reply and renewal entries word for word, a "too early" entry about their own submission, and a same-insured entry after an address was corrected or the flag withdrawn | `test_entries_about_submissions_they_can_open_stay` | No, a guard |
| AC5 (R7) | A manager receives every original word, and the stored rows are equal before and after all reads | `test_a_manager_reads_everything_and_the_log_is_unchanged` | No, a guard |
| AC6 (R8) | With a letter on a hidden submission, the choices, their `allowed` and `waits_for`, the masked row and the tab counts are what main gives | `test_choices_and_counts_do_not_change` | No, a guard |
| AC7 (R9) | A missing or old round is refused and records nothing | `test_decisions_require_the_displayed_round`, `test_installed_apps_configure_uses_each_submitted_round` (`api/tests/test_approval.py`) | Yes |
| AC8 (R10) | Both pages recover in place and ask again | `web/src/pages/Approvals.test.tsx`; `web/e2e/approval-recovery.spec.ts` | Yes |
| AC9 (R11) | One decision per round under a race and a double click | `test_concurrent_requests_write_one_round_or_decision`; "double click never replays" in `approval-recovery.spec.ts` | Yes |
| AC10 (R12, R13) | Nothing is sent, and no late answer is used, after another account signs in | The five new tests in `web/src/lib/api/client.test.ts` | Yes |
| AC11 (R14) | Old page covered and cleared; installed sessions otherwise as before | `web/src/lib/auth-demo.test.tsx`, `auth-installed.test.tsx`; `web/e2e/session-switch.spec.ts` | Demo yes; installed in part |

### What people will see differently (for UX to check)

**Only limited people** (rows of Table A in brackets):

- Activity on a blocked submission says "Clearance (system)" and "Moved to blocked at clearance". The reference, reason and name are gone, even when they made the block themselves [1].
- Activity on a cleared submission says "Moved to cleared" without a cause, including "nothing to flag" and a reason they typed themselves [2, 3].
- Activity on a lapsed submission no longer explains that another broker holds the insured. It simply still shows as lapsed [4].
- The line "Clearance recorded" is gone [6]. The reason for removing a renewal mark is gone [13]. Letter lines are short; the details of their own letters stay in Clearance [7].
- Clearance no longer lists letters recorded on submissions they cannot open, and may leave out "in place of" [8, 9].
- Cleared today shows "Cleared" where it showed a reason [10].
- Unchanged, but UX should look at it: a submission blocked by a decision made on the other one can have no flag of its own. Clearance then says "Nothing to flag: no other submission or insured matched" beside a block that Activity no longer explains. Main already says this. Changing it belongs to the second release.

**Everyone:**

- Who approves: the round is on the card; after a refusal the card says "Your decision wasn't applied." and asks again. A tab opened before the release sends no round, so its first decision is refused and asks for a reload.
- Who switches account in one browser: the old tab is covered and opens the current account's start page.
- Managers and the CUO see no change from A. Neither does anyone in the local app or on the review links.

### Scope Boundaries

- Nothing that changes which submission clears, is held, is blocked or gets a flag: the lock changes, the rule for lapsed submissions, the changed Carry on, "Clear this submission", "Change the decision", the automatic block, reopening, "Got it" and the 90 days. PR 165, its branch and both older checkouts stay untouched.

### Deferred to Follow-Up Work

- **Item 46** (a limited person's action can remove a hidden flag): what happens does not change. One sign of it goes: the line "Clearance recorded" [6]. The removal is still in the stored log and managers still read it in full.
- **Items 47, 48, 49, 55, 56 and 70:** not made worse. B locks only an approval version, never a submission (47). A changes no web code and no waiting row; in Clearance it changes only rows 8, 9 and 10 (49, 70). C compares accounts, not submissions, so the late "Assign to me" answer (55) stays as it is. Item 56 concerns forms this release does not touch.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Hide while building the answer.** The switch is `db.info["case_restricted"]`, which `api/app/auth/cases.py` already sets. Changes stay in `clearance/queries.py`, `clearance/shapes.py`, `queue/shapes.py` and `tick/shapes.py` under `api/app/`. `engine.py`, `window.py`, `letters.py` and `api/app/workflow/` are not edited, which is how R8 is kept.
- KTD2. **Fixed words need no lookup.** Rows 1, 2, 3, 7, 10, 11 and 13 apply to every limited person whatever is hidden. A check there could fail open, and different words would themselves be a hint.
- KTD3. **One function decides whether an entry is sent.** `queries.visible_activity` answers for Activity and the event record alike, and fails closed:
  - Late reply: the submission in `held_by` can be opened.
  - Marked as a renewal: `renewal_of_submission_id` is null, or can be opened. A missing key counts as hidden.
  - Flag raised or withdrawn with `basis.other_reference`: that reference, and `basis.incumbent_policy` if present, can be opened. The flag row itself may be gone, so the entry is judged by its own basis.
  - Same-insured flag raised or withdrawn, or insured matched: a submission whose insured is `basis.other.insured_id` can be opened. Clearance rewrites an open flag's basis, so do not compare the two.
  - Flag resolved, or same insured confirmed (a person's decision): main's check, through the flag and `counterpart`. If the flag no longer exists, not sent.
  - A "too early" flag names only the reader's own submission: always sent, also when withdrawn.
  - Sent without a check, by a fixed list: `cleared_without_minimum`, `extended`, `lapsed`, `escalated`, `revoked` and the four `letter_` actions. Any other `clearance.` action is not sent, so the second release cannot leak through a new one.
- KTD4. **Filter letters in `shapes.clearance`, not in `letters.letters_for`.** `letters.waits_for` reads `letters_for`, so filtering there would change which choices are allowed. A letter whose submission no longer exists is not sent to a limited person.
- KTD5. **Ask the database, not the session's memory.** `db.get` returns a hidden record that was already loaded. The renewal is read with a select (`queries.visible_renewal`), as `counterpart` does.
- KTD6. **Bring B and C over as whole commits, C first.** B's lost-access tests rely on C's `client.ts`. Tried in a throwaway clone: all eight apply cleanly on `4645840` in the order below. Nothing was run. The commits are already in this checkout's repository.

### The listed commits

| Commit | Decision | What |
| --- | --- | --- |
| `13f186d` | Part | Not in TL's list. Only the ten-line `committed_client` fixture in `api/tests/conftest.py`, which the test in AC9 needs. Everything else in it changes locks |
| `472b18d` | Whole | Sign-in: requests and late answers bound to the tab's account |
| `0b9af06` | Whole | Approvals: round required, version locked while deciding |
| `44b055b` | Whole | Approvals: recovery in place. Its lines in `docs/screens.md` and `docs/contracts/whole-path.md` come along |
| `540e121` | Whole | Test set-up only |
| `f86b08c` | Whole | Sign-in tests |
| `9707721` | Whole | Approvals: removed cards kept, status checked |
| `fe1fba9` | Whole | Installed log-out sent before leaving |
| `b915e73` | Whole | `scripts/apps_review.py` and one test send the round |
| `d753f85` | Part | Only `api/tests/test_playbook.py`, `test_tier_score_readings.py` and `test_triage_scoring_depth.py` |
| `5b5ad96` | Part, by hand | `queries.visible_renewal`; in `visible_activity`, late reply and renewal; `shapes.renewal_out`; the null `renewal_of_submission_id` and the dropped entries in `queue/shapes.py`; the idea of the letter filter, moved by KTD4. **It applies cleanly whole; do not take it whole.** Left out: `window.protects`, `held_by_another`, the `waits_for` change, `other_files`, `Submission.active_lines`, `resolution_refusal`, `visible_flags` and the routes that use it (they remove the masked row), its web and contract words |
| `30e0e1b` | Part, by hand | Judging a withdrawn flag by its basis, widened to every kind with a reference; the null-renewal rule; the flag filter in `tick/shapes.py`. Left out: `awaiting_decision`, `window.holders`, the `clear_if_nothing_open` and minimum changes |
| `65f85b9` | Whole in effect, by hand | `hide_clearance_reason`; `how` null in Cleared today. The commit itself conflicts |
| `5fdfad1` | Left out | Only "Clear this submission", "Change the decision" and refusals. Nothing in it just hides |
| `d3a2866` | Part, by hand | Only the blocked entry's words from `_without_cause`, without its `blocks.hides_a_cause` condition. Left out: the block record, the box, the web changes |
| `3ada280` | Part, by hand | Only the masked blocked event in `tick/shapes.py` (keep `stage_from`, the reader's own) and the shortened minimum entry, for every limited person. Left out: the rest |

### Earlier review findings that still matter

| Finding | For | Where it is handled |
| --- | --- | --- |
| Report 1 #4: a second block shows the first one's cause | A | R1: no cause is ever sent |
| Report 1 #6 and report 2 #9: the reason typed for Clear without the minimum | A | Rows 2, 3, 10 |
| Report 1 #28: events name who blocked | A | Row 11 |
| Report 3 #34: one typed reason copied to several submissions | A | Rows 1 and 6; the masked row already leaves it out |
| Last review, finding 4: same-insured entries show another submission exists | A | Row 6. The masked row stays by ruling |
| Report 1 #30 and report 2 #7: version and same-second hints | A | Listed as hints |
| Report 1 #23: three tests missing the round | B | The `d753f85` part |
| Last review, round two #2: the installed package sends no round | B | `b915e73` |
| Last review, round two #14: log-out after leaving | C | `fe1fba9` |

The other findings in the three reports concern the block record, the box, reopening, locks or lapsed holders, none of which is here.

---

## Implementation Units

### U1. Show each fault on main

- **Goal:** Proof on `4645840` before any change.
- **Requirements:** R1 to R6, R9 to R14. **Dependencies:** none.
- **Files:** none in the repository. Logs go under `.context/`, which Git ignores.
- **Approach:** Make one throwaway clone at `4645840` under `/tmp` and install it. Use this workspace's `TEST_DATABASE_URL`, never at the same time as another run. For B and C, copy the test files and `api/tests/conftest.py` from `b915e73` and run them. For A, write a short scratch test there that prints each row's answer.
- **Verification:** No tests are added. A log of what main really sends for each row, and of each B and C criterion marked "Yes". If a row does not reproduce, stop and tell TL.

### U2. Bring over C and B

- **Goal:** The finished approval and sign-in fixes, unedited.
- **Requirements:** R9 to R14. **Dependencies:** U1.
- **Files:** the 38 files the commits touch and `api/tests/conftest.py`, mainly `api/app/approval.py`, `api/app/routers/config.py`, `scripts/apps_review.py`, `web/src/lib/api/client.ts`, `web/src/lib/auth.tsx`, `web/src/pages/ApprovalDecision.tsx`, `web/src/pages/Approvals.tsx`, `web/src/pages/cuo/skills.tsx`, `web/src/pages/cuo/score.tsx`.
- **Approach:** `git cherry-pick -x` the eight whole commits in the table's order. Then commit the fixture from `13f186d` and the three test files from `d753f85` together.
- **Test scenarios:** AC7 to AC11.
- **Verification:** Their tests pass, and the first two comparisons under "Nothing in B or C was lost" hold.

### U3. Hide what a limited person may not receive

- **Goal:** Table A's last column.
- **Requirements:** R1 to R8. **Dependencies:** U2.
- **Files:** `api/app/clearance/queries.py`, `api/app/clearance/shapes.py`, `api/app/queue/shapes.py`, `api/app/tick/shapes.py`, `api/tests/test_limited_reader.py`.
- **Approach:**
  - `queries.py`: extend `visible_activity` (KTD3); add `visible_renewal`.
  - `queue/shapes.py`, `activity_events`: leave out entries that are not visible, then apply the fixed words by action and `to_stage`. Copy only the allowed `details` keys; do not remove known bad ones. The follow-up mask stays as it is. The submission's `renewal_of_submission_id` comes from `visible_renewal`.
  - `clearance/shapes.py`: filter letters and `from_broker` (KTD4), where the brokers they may see are `engine.retailer_id` of the submission being read and of each one in `engine.same_insured_all` (already limited; it leaves out the submission itself); `how` null in Cleared today; `renewal_out` uses `visible_renewal`.
  - `tick/shapes.py`: mask the blocked event; leave out flag events whose `activity_event_id` is null or points to an entry that is not visible.
- **Test scenarios:** AC2 to AC6, one test each. For AC4, two old tests give the set-up: `test_hidden_holder_stays_out_of_late_reply_history` (the `legacy` case) and `test_withdrawn_competition_and_unlinked_renewal_have_separate_visibility`, both in `api/tests/test_clearance.py` at `1d34f74`. Include an unlinked renewal, a withdrawn flag whose other submission can be opened, a hidden incumbent policy, an unknown `clearance.` action, and a letter read from the submission of the broker it replaces.
- **Verification:** The new tests and the existing limited tests pass: `test_reassignment_hides_cached_match_and_its_basis`, `test_reassignment_withholds_entire_follow_up`, `api/tests/access`. `git diff 4645840 -- api/app/clearance/engine.py api/app/clearance/window.py api/app/clearance/letters.py api/app/workflow` is empty.

### U4. The one test

- **Goal:** AC1, the test that catches the next leak.
- **Requirements:** R1 to R6. **Dependencies:** U3.
- **Files:** `api/tests/test_limited_reader.py`.
- **Approach:**
  1. **Set up as other people.** Give the hidden submission a new broker with a random name. Put a random token in every typed reason, signer and hidden document name. The person who decides is a new user with a random name and the underwriting assistant role, who does nothing else on the reader's submission. Never use an underwriter: the queue's filters send every underwriter's name and ID to everyone.
     - `blocked`: another submission proceeds, by a person.
     - `lapsed`: a late reply while the hidden one holds the insured; a letter on the hidden one, rejected with a typed reason; the reader's own letter replacing the hidden broker, rescinded by a document on the hidden submission.
     - `cleared`: the assistant answers Carry on with a reason. Someone else clears without the minimum with a reason, marks a renewal of a hidden submission, removes the mark with a reason and sets it again.
  2. **Collect the forbidden text:** reference, IDs, broker, reason tokens, signer, document name, the decider's name, and their user ID in `blocked` and `cleared` (letters log no event). The person who cleared is allowed.
  3. **Read as a manager first.** Each row the case sets up must show its forbidden text at that row's own address. Text found in the work queue does not count, or the test could pass on an empty set-up.
  4. **Clear the session** with `db.expunge_all()`, so a hidden record left in memory cannot cause a false result.
  5. **Sign in as the limited person** through the gateway, with the `limit()` helper from `api/tests/test_first_broker.py` at `72af060`. Read every GET address that takes only a submission ID, listed from the app's own routes, then the work queue, its tabs and filters, every Clearance tab, the waiting count, the Brief and follow-ups.
  6. **Change that person's one role to pricing actuary** and read again, now including the event record.
  7. **Check what must be absent, not only words:** no "Clearance recorded" line, no entry for rows 4 to 6 and no event for row 12.
  8. **Collect every hit before failing**, so the message lists each address and text. Require that each address in Table A answered 200.
- **Verification:** Passes here. Copied into the U1 clone, all three cases fail, and the hits name `/activity`, `/clearance`, `/events`, Cleared today and the submission itself. Keep that log.

### U5. Words and full checks

- **Goal:** The contract says what the code does, and every check has run.
- **Requirements:** all. **Dependencies:** U4.
- **Files:** `docs/contracts/depth.md` (section 23, the paragraph on assigned cases: two or three sentences stating R1 to R6).
- **Approach:** No tests are added. Run the Verification Contract. For UX, start a second API process outside the checkout in gateway mode on 127.0.0.1 against this workspace's database, with the sign-in headers added by the browser test, because the ordinary local app never limits a reader.

---

## Verification Contract

| Check | Command | When |
| --- | --- | --- |
| New and related API tests | `cd api && uv run pytest tests/test_limited_reader.py tests/test_clearance.py tests/test_approval.py tests/test_followups.py tests/test_auth.py tests/access` | U3, U4 |
| Web tests of B and C | `cd web && pnpm vitest run src/lib src/pages/Approvals.test.tsx` | U2 |
| Everything CI runs | `make check` | U5 |
| Browser tests | `bash scripts/conductor/up.sh`, then `cd web && E2E_BASE_URL=http://localhost:<web port> pnpm test:e2e` | U5 |
| No schema change | `cd api && uv run alembic check` | U5 |

**Tests that come with the commits.** API: three new tests in `test_approval.py`, and rounds added to existing tests in nine other files. Web: five tests in `client.test.ts`, and the new files `auth-demo.test.tsx`, `auth-installed.test.tsx`, `Approvals.test.tsx`, `approval-recovery.spec.ts` (with `approval-fixture.ts`) and `session-switch.spec.ts`. No existing test is removed.

**Nothing in B or C was lost.** `F` is the list of 39 files from `git diff --name-only 4645840 HEAD` right after U2.

- `git diff b915e73 HEAD -- F` shows only the two documents and the three `d753f85` test files.
- `git diff 72af060 HEAD -- F` shows only the two documents, `api/app/schemas.py` and `web/src/lib/api/client.ts`. The last two differ only by the larger release's block record and its refusal.
- After U5, `git diff <last U2 commit> HEAD -- F` is empty.

In the throwaway clone the first two gave exactly this for the 38 files; `conftest.py` is identical on both branches.

**What cannot be checked on this Mac:** sign-in through a real gateway or Databricks Apps; the CI job that runs `scripts/apps_review.py` in the installed package; whether the browser delivers the log-out while the page closes; installed page restore; a screen reader; the recorded-summary browser test, which needs its own dated stack. Item 48's five browser tests (`key-figures:29`, `risk-depth:31`, `:130`, `:140`, `:195`) are known to fail on main; report them by name and count no other failure as known.

### Size

Changed lines without tests: **about 970**, plus about 15 lines of documents. B and C are 777 (597 added, 180 removed) in 18 code files. A is estimated at 190 (170 added, 20 removed) in 4 code files.

That is above 900. Two parts could move out: C (104 lines, leaving about 865), which would have to go first because B's lost-access tests need it, or A (about 190, leaving 777). B cannot be split, since the API's round check and both approval pages must arrive together. **Recommendation: keep the three together.** The 777 lines are finished and unedited, so the new reading is about 190 lines.

---

## Definition of Done

- AC1 to AC11 hold, and the U1 and U4 logs show the failures on `4645840`.
- Every row of Table A sends what its last column says.
- `make check` passes, and the browser tests pass apart from item 48's five. No migration, permission or package was added. `engine.py`, `window.py`, `letters.py` and `api/app/workflow/` are unchanged from main.
- No scratch test, throwaway starter, unused helper or abandoned attempt remains in the branch, and the clones under `/tmp` are deleted.
- The report to TL names what was not checked and gives UX the list of changes above.
