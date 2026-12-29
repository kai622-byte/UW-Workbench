---
title: Triage in two parts, and a hand-off that works the first time - Plan
type: feat
date: 2026-12-29
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Triage in two parts, and a hand-off that works the first time - Plan

## Goal Capsule

- **Objective:** An underwriter who opens Triage sees the result and the decision at once, each result once, and opens an explanation only when they want it. After a value is confirmed, the first click on "Hand off ready for rating" works.
- **Means:** Triage becomes one box on top and folded parts below (KTD2, KTD3). A request that only reads no longer raises a file's version (KTD1).
- **Authority:** `AGENTS.md`, then this plan. The owner tried the design and approved it on 29 December 2026. Its words are in this plan and are final. Facts were read from commit `63ed0ae57845981aa92f65cd137b17e3d8345eaf`.
- **Draft:** The coordinator hands over a patch with code and tests against that commit. It was built and run outside the checkout, and every figure and proof below comes from it. It may be applied. Then read every line against this plan; where the two differ, the plan counts. Documents, manual and pictures are not in it.
- **Stop conditions:** Stop and report when a word on screen would have to differ from this plan, when an existing test other than those under "Existing tests" fails or would have to change, when a table, stage, permission, route or library would have to change, or when the change passes 400 added lines outside tests and documents.
- **Execution profile:** One pull request, one coding session, three commits (U1, U2, U3). This is the first of four releases and stands by itself. Nothing on screen may promise a later one.

---

## Product Contract

### Summary

The top box of the Triage topic says the tier, the score, the likelihood to bind, what differs by line, what is missing, and the decision with its buttons. Below it stands "Details": five or six folded parts that explain the results without repeating them. The link "Triage" in the Overview's Score box goes. In the server, opening a page no longer costs somebody their next action.

### Problem Frame

Today Triage shows the tier, the score and the likelihood in the box and again as large headings below, on a page several screens long, so the decision is hard to find among its explanations. Separately, a value a person confirms makes the written summary out of date. The next reading of the summary marks that, the mark raises the file's version, and the person's next click on the hand-off is refused with "This file has changed since you opened it."

### Requirements

**The box**

- R1. It shows the appetite tier, the score and the likelihood to bind as today, with the thumbs, and each of the three stands on the page once as a result.
- R2. The lines under them appear only when they apply, in the words of "Words on screen".
- R3. The buttons keep today's names, order, look and rules. What is said above and below them depends on what the API lets this person do.
- R4. "Move on to review" works as today, with one click, and the person stays on Triage. The box then says since when the file is in review, to everybody.
- R5. A refusal or an error shows today's message below the buttons. A form for a reason opens below the buttons and moves none of them.

**The details**

- R6. Every piece of information that Triage has today is in the box or in exactly one part. All parts are closed, except "What is missing", which is open and there only when something is missing.
- R7. The muted words behind a title agree with what is inside.
- R8. A link with a place in its address opens the part, brings the place into view below the header and moves the focus there; for a premium, into its box. It does so once for each click: a new answer from the server never moves the focus.
- R9. An error inside a part opens that part. What was typed in a part is still there after closing and opening it. Entering a premium, dropping and restoring a line leave the part open.
- R10. A score worked out under the earlier rules, and a file without a score, look as today, without parts.

**Elsewhere**

- R11. The Score box on the Overview has no link "Triage", at any stage. Its links to one certain place stay ("Likelihood to bind", "See score components", the reasons).
- R12. After a value is confirmed, the first click on the hand-off works. A change by a colleague still refuses an action from an older page.

**For everybody**

- R13. Every title is reached with Tab, opens and closes with Enter and Space, shows its focus, and is announced as a heading that is open or closed. At 390 pixels wide, also with a name of 90 characters, the page does not scroll sideways; a wide table scrolls inside its part. Light and dark both work.
- R14. None of these words appears anywhere, also not for a screen reader: "Next" as a hint, "Next step", "Start here", "Start risk review", "Continue review", "Back to the review", "What changed", "AI check", "Preliminary", "Recalculated", "(paid)", "Show the next step". (None is in the app or the manual today.)

### Words on screen

**The box, from top to bottom**

| When | Words |
|---|---|
| Documents not read for the playbook | Beside the score, as today: "Documents haven't been checked against the playbook." |
| Scored, several lines, at least one tier differs from the file's | "By line" and each line with its tier as one coloured mark (`LineTierWord`) |
| Newer versions | Today's sentence |
| The guide suggests declining the whole file | "The appetite guide suggests declining this submission. The reasons are under **How the tier was worked out**." The bold words are a link to `#tier` |
| It suggests declining one line, not the file | "The guide suggests declining XS." and the link "See why, or drop the line" to `#line-<line>`. Who may not drop a line gets "See why" |
| Needs information | Today's sentence, unchanged |
| Several lines count in the average and one has no expiring premium | "Prop has no expiring premium. It only affects the weight of the line." and, for who may enter it, the link "Enter it" to `#premium-<line>` |
| The guide has notes for a person | "2 notes in the appetite guide need a look." and "Read them"; for one: "1 note in the appetite guide needs a look." and "Read it". To `#guide-notes` |
| May move the file on: above the buttons | "Your decision: move this file on to review, decline it or withdraw it." |
| In review: above the buttons, also for who has none | "In review since [date and time]", from `stage_entered_at` |
| May move the file on: below the buttons, small and muted | "Moving on to review starts document checks, a summary and endorsement recommendations where available. Open items stay open. Cannot be undone." |
| May send it on without the information: below | "Sending on starts document checks, a summary and endorsement recommendations where available. Cannot be undone." |
| May decline: a line of its own below | "Decline and Withdraw ask for a reason first."; who may send on: "Send on, Decline and Withdraw ask for a reason first." |
| Another person's file, or unassigned | The API's reason in place of the line and the buttons, as today |
| The role does not decide, or the file is declined, withdrawn or handed off | Nothing, as today |

**The details.** Heading "Details", beside it muted: "The explanation behind the summary. Open what you want to check."

| Title | Muted words | Inside |
|---|---|---|
| How the tier was worked out | "3 lines", and "· 1 expiring premium missing" when the box says so | Today's "Appetite tier" without the coloured tier at its head: the sentence, how the lines are weighted, the industry type, the table by line, "Drop a line…", dropped lines, "The submission as a whole", the guide's notes. In the column "Why" a rule that gives the tier written beside it leaves the word out |
| How the score was worked out | "from 50, no flag counted"; "1 red flag counted", "1 green flag counted"; several: "3 flags counted"; "no score yet"; "decline suggested" | Today's "Score" without the large number, then the sentences of today's "How the score is worked out", then "Earlier scores" |
| How the likelihood to bind was worked out | "8 of 20 quotes bound"; "not enough history" | Today's section without the large words |
| Flags from the playbook | "not checked yet"; "no flag counted"; "1 flag, not yet confirmed"; "1 flag"; "3 flags, 2 not yet confirmed"; "no approved playbook yet" | As today, with "Read for the playbook" |
| What is missing | the number | As today |
| Versions and assignment | none | Today's sentence of the versions, who assigned the file by which rule, "Scored [date]." |

### Acceptance

| | Proven by |
|---|---|
| AC1. The parts are closed and their muted words agree (R1, R6, R7) | `triage.test.tsx`, "in two parts": "folds the explanation away, and says behind each title what waits there"; "says no more than there is: one line, no approved playbook, a likelihood with its quotes"; "once the documents are read, says how many of the flags … wait for a person" |
| AC2. The lines of the box in each state (R2 to R4) | same: "says above and below the buttons what they do, and only to who has them"; "with information missing, …" (two people); "leads from a suggested decline of the whole file to its reasons"; "says in review since when, to everybody, once the file is in review"; "leads to the … notes no rule can express" |
| AC3. Links, focus, typed text, errors (R8, R9) | same: "opens a part from its link once, with the cursor in the box, and keeps what was typed"; "opens the part an error stands in". That a part stays open after a premium, a dropped and a restored line: the existing tests of `tier-score.spec.ts` and `triage-depth.spec.ts`, which read the result there |
| AC4. Phone width, long name, keyboard, link in view, buttons that stay, one click to review (R4, R5, R8, R13) | new `web/e2e/triage-parts.spec.ts`: "on a phone, by keyboard: Triage opens as a summary, and one click moves the file on" |
| AC5. The earlier rules and no score look as today (R10) | the existing tests of `triage.test.tsx` for them |
| AC6. No "Triage" link in the Score box (R11) | one line in the existing test "draws each tier the API marked: …" |
| AC7. The first click hands off (R12) | `web/recorded-e2e/summary.spec.ts`: "a confirmed value the summary cites does not cost the hand-off its first click". It fails on today's server |
| AC8. A read leaves the version, a colleague's change still refuses (R12) | `api/tests/test_summary.py`: "test_reading_a_summary_marks_it_and_leaves_the_version_a_person_works_against"; `api/tests/test_agent_run.py`: one assertion more |
| AC9. The words of R14 are nowhere | `rg` over `web/src`, `docs/manual` and `docs/screens.md` in the checks, and the walk |

### Scope Boundaries

- Not here: a hint at what to click next, a new first row on the Overview, a new name for "Move on to review", another landing page after it, new words in the work queue, the wording of refusals, "Assign to me".
- A true refusal of the hand-off still shows today's two messages, the yellow line on top and the one at the button. **Nothing goes wrong without a change there that does not go wrong today:** tried in a browser, the list of endorsements leaves out a line dropped seconds before, because the page draws it from the file and not from the older list.
- What starts paid AI work stays as it is, "Read for the playbook" included.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **A read never raises a version, decided in one place.** `read_expected_version` in `api/app/workflow/version.py` runs before every request. It now also notes in a context variable of `api/app/activity.py` whether the request only reads. `record` writes its entry as before and leaves the version alone for such a request. The variable is set on every request, true or false, and is false by default, so scheduled and background work raises versions as before. The guard loses nothing: the change that puts a summary out of date raised the version when it was made. Rejected: the page takes over the new version after reading a summary, which does not help when a colleague's reading raised it; and an exception for one route, which the next such read would need again. All 115 GET routes were followed to `record`, the only place that raises a version. Two raise it today, `/submissions/{id}/summary` and `/submissions/{id}/agent`. None starts background work.
- KTD2. **Native `<details>` and `<summary>`, with an `h4` inside the summary.** The browser gives keyboard, open state and announcement. The content stays on the page while closed, so typed text survives. No library, no state of our own.
- KTD3. **One effect follows a link, once for each click.** It remembers `location.key`. An effect that ran on every new answer took the focus out of a box while somebody typed; the trial version did that.
- KTD4. **A missing premium is mentioned only where it changes the average:** more than one line counts, and this one counts (`left_out` empty). The box and the muted words use the same function, so they cannot disagree.
- KTD5. **No new request.** All words come from the answers the page already has.

### What the trial version cut short, and what is built instead

| Trial version | Here |
|---|---|
| Focus pulled to the followed link after every new answer | KTD3 |
| Missing premium also for lines that are N/A | KTD4 |
| Titles as plain text | Headings, so a screen reader can jump between them |
| An error in a closed part was not seen | The part opens |
| "Read for the playbook" removed, background work switched off, words marked as simulated, the strip at the top, a preliminary score | None of it; everything works as on `main` |

### Size

239 lines added and 102 removed outside tests and documents: `triage.tsx` 225/96, `flags.tsx` 1/2, server 13/4. Tests: about 340 added and 45 removed.

### Assumptions

- Three words go beyond the approved design, because it names only the case of one: several flags, "1 flag" once confirmed, and "Read it" for one note.
- Nothing depends on the day of the week or the date.

---

## Implementation Units

### U1. A read leaves the version alone

- **Requirements:** R12.
- **Files:** `api/app/activity.py`, `api/app/workflow/version.py`, `api/tests/test_summary.py`, `api/tests/test_agent_run.py`, `web/recorded-e2e/summary.spec.ts`
- **Approach:** KTD1. Write the tests first and see them fail.
- **Test scenarios:** A manager confirms a proposed SIC code. The summary is still unmarked, so only a read can mark it. A colleague, then the manager read it: marked once, one log entry, version unchanged. The colleague adds a note: the hand-off with the old version answers 409 `file_changed` and hands nothing off; with the new one it goes through. Opening the agents' topic ends a run left working and leaves the version. In the browser: confirm the SIC code of SUB-2026-00002, return to the Overview, see "A value it cites has changed since it was written", open the endorsements, one click.
- **Note:** The new browser test goes behind the existing one in its file, which stays first and unchanged. It uses up its file: seed again before a second run.
- **Verification:** AC7, AC8.

### U2. Triage in two parts

- **Requirements:** R1 to R11, R13, R14.
- **Dependencies:** none.
- **Files:** `web/src/pages/submission/triage.tsx`, `web/src/pages/submission/flags.tsx`, `web/src/pages/submission/triage.test.tsx`, `web/e2e/triage-parts.spec.ts` (new), `web/e2e/helpers.ts`, and the six browser test files under "Existing tests"
- **Approach:**
  - `Detail` draws one part: `<details id data-detail>`, the title, the muted words, the content. Ids: `tier`, `score`, `likelihood_to_bind`, `playbook-flags`, `missing`, `versions`. The existing sections return their content without a card and without the result at their head. `SpottedFlags` keeps its region's name and gives up its own heading and id.
  - `Decisions` gets the lines above and below the buttons from `can(...)` and the stage, never from a role.
  - `openPart(element)` opens the part an element stands in. The link effect and the errors of `EnterValue` and `DroppedLines` use it.
  - `RuleLine` takes the tier of the column beside it and leaves its word out when it is the same.
  - "Flag score" becomes an `h5` under the part's `h4`.
  - Colours, type roles and marks as they are; no new token.
  - In `helpers.ts`, `fileInReview` is split: `fileToWork(page, name, ...lines)` delivers a file and waits for its triage, and `fileInReview` calls it and moves the file on. The new browser test works as the underwriting manager and assigns nobody, so no follow-up to a broker comes of its file.
- **Verification:** AC1 to AC6.

### U3. Documents and manual

- **Files:** `AGENTS.md`, `docs/plan.md`, `docs/screens.md`, `docs/contracts/depth.md`, `docs/manual/`
- **`AGENTS.md`, two additions**
  - Under "Data", after the point "State changes are logged …": "A request that only reads never raises a submission's version (`app.activity.reading`, set in `app/workflow/version.py`): the change behind what a read notes raised it already."
  - In the point on signal colours, after "another place is the owner's to name." of the Score card's reasons: "The Triage topic's box draws each line and its tier the same way, after "By line" (the owner, 29 December 2026; plan section 14, point 79)."
- **`docs/plan.md`, section 14, point 79** (take the next free number if 79 is gone): "**Triage in two parts** (decided by the owner, 29 December 2026; `docs/screens.md` section 4). No record, permission, route or migration. The box on top holds the tier, the score, the likelihood to bind, each line's tier, what is missing and the decision; the explanations are folded below, and no result stands twice. The Score card's link "Triage" goes. A request that only reads no longer raises a submission's version, so a confirmed value does not cost the hand-off its first click."
- **`docs/contracts/depth.md`, DP18:** "Reading is never refused" becomes "Reading is never refused, and what a read notes does not raise the counter".
- **`docs/screens.md`:** Section 4 gets a new drawing of the box and the closed parts in place of the old one, with the words above, and one paragraph with R6, R8 and R9. In the drawing of the Score card the word "Triage" at the top right goes. In the point "A line's tier is text in the tier's colour", add "and, after "By line", the Triage topic's box". In the point before it, "the Triage topic's "Appetite tier" and its score header" becomes "the Triage topic's box".
- **Manual, texts**
  - `underwriter/slides/triage.html`, first two steps: "The top of the Triage topic gives the tier, score and likelihood to bind. Under Details, “How the tier was worked out” opens each line’s tier with its rule and passage." and "“Enter it” leads to a line’s expiring premium: type it in the box and press Enter. It only weighs the lines in the average." The picture's description: "The Triage topic with the appetite tier, score and likelihood to bind, the Move on to review, Decline and Withdraw buttons, and the closed details below".
  - `underwriting_assistant/slides/triage.html`, first two steps: "On the Triage topic, “How the tier was worked out” opens each line’s tier, with the rule and the passage of the appetite guide behind it." and "“Versions and assignment” names the versions it was scored under and, on an assigned file, the assignment rule that gave it."
  - `docs/manual/README.md`, under "How it was made": "The four pictures of the Triage topic were taken again on [date], after it was folded into two parts."
- **Manual, four pictures**, each 2160 × 1350 in 256 colours (window 1440 × 900 at 1.5), made-up data, the same person and, where the book still has it, the same file: `underwriter/screens/triage.png`; `underwriting_assistant/screens/triage.png` with the tier's part open; `underwriting_manager/screens/triage.png` and `configuration_owner/screens/queue.png` with "Send on to review…" open. Then `uv run python scripts/manual/build-pages.py`.
- **Left alone:** `docs/manual/reports/` and `docs/lanes/`, which are records. The five pictures of an Overview still show the small link; no text mentions it, and a later release takes them again. The published copies of the manual are the owner's to update.
- **Verification:** `build-pages.py --check`; every sentence checked against the running app.

---

## Existing tests

No picture-comparing tests exist. "Move on to review" keeps its name, so `ingestion.spec.ts` and the API's tests stay as they are.

**Browser tests: eight open a part before they read or click.** Each passes on a fresh book after the change. Nothing they check is taken out except headings that no longer exist, for which the part's title is used.

| Test | What changes | What it still proves |
|---|---|---|
| `triage.spec.ts` "a submission's Triage topic shows the three readings apart" | opens the three parts by their titles | three readings, each with its own explanation; the versions; "Flag score" among the components; the explaining sentences |
| `triage-depth.spec.ts` "a line is dropped with a reason, leaves the score, and is restored" | opens the tier's part | dropping needs a reason, the line leaves the score, restoring brings it back |
| `tier-score.spec.ts` "the Triage topic's tier table shows each line as its mark, its governing state under it" | opens the tier's part | mark, colour, governing state and word, equal to the header's |
| `tier-score.spec.ts` "the key to a line's colour stands at the foot of the main menu, the same in both themes" | opens two parts, so that the page is long again | the key stays in view at the foot of a long page, in both themes |
| `tier-score.spec.ts` "a file with two lines shows the three readings apart, and takes an estimated premium" | opens the three parts | averages, components, the broker's record, no profitability, the premium with "estimated" |
| `submission-file.spec.ts` "the names stay where they are; a chosen topic's boxes sit beside its name" | opens Triage's parts, goes to another topic and back | a topic too tall for the window starts at its top; all other topics as before |
| `property.spec.ts` "a rule on a premises' grade fires on the premises with that grade" | opens the tier's part before "Re-score" | the rule's own message appears after the re-score, and on the grades |
| `playbook.spec.ts` "the Triage topic offers to read the planted submission for the playbook" | opens the flags' part | the offer, the click and the refusal without a model |

**Unit tests, `triage.test.tsx`: three change.**

| Test | What changes | What it still proves |
|---|---|---|
| "shows the three readings apart: …" | the titles; the tier, the score and the likelihood's words are looked for on the page, not in the part; a line's tier once in its row, not twice | every value, mark, colour, source and component as before, and now also that a result stands once |
| "shows only the decisions the API allows, and a decline needs a reason" | waits for the heading "Details" | unchanged |
| "says nothing about decisions the role does not take" | waits for the heading "Details" | unchanged |

Two more change in what they look for: "shows a score kept from the earlier structure as kept: …" now makes sure that there is no "Details" and no title of a part, and "draws each tier the API marked: …" gains the line of AC6. `test_reading_the_topic_fails_a_run_left_working` gains one assertion. `web/e2e/old-cases.txt` stays as it is.

---

## Verification Contract

Run in this order, on a stack, a database and ports of your own, with made-up data and no model key.

1. `cd web && pnpm exec tsc --noEmit && pnpm exec eslint src e2e recorded-e2e && pnpm exec vitest run` (986 tests in the draft)
2. `uv run pytest api/tests/test_summary.py api/tests/test_agent_run.py api/tests/test_triage.py api/tests/test_depth_machinery.py api/tests/test_submissions.py`
3. The recorded summary: a new database, `uv run python -m app.seed --as-of 2026-11-16` in `api/`, `MODEL_MODE=replay`, then `cd web && pnpm test:recorded-summary`. The new test once without U1's two server files: it must fail at the stage "Ready for rating".
4. On a freshly seeded book the browser test files `triage-parts`, `triage`, `triage-depth`, `tier-score`, `submission-file`, `property`, `playbook`, `agent`, `key-figures`; then `brief`, whose follow-ups the new test must not add to. A second run on the same book says nothing: `tier-score` and `triage-depth` change it.
5. `rg -n "Next step|Start here|Start risk review|Continue review|Back to the review|What changed|AI check|Preliminary|Recalculated|\(paid\)|Show the next step" web/src docs/manual docs/screens.md` finds nothing.
6. `uv run python scripts/manual/build-pages.py --check`
7. `make check`, then `bash scripts/ci/browser-tests.sh`. The coordinator says where whole runs go. The runs as of other days and with requests sent again come with the pull request.

Not run with the draft: the whole Python run, the browser test files that step 4 does not name, the runs as of other days.

### Slips to try

Make each one, see the named test fail, take it back. All were caught in the draft.

| Slip | Caught by |
|---|---|
| `record` raises the version for a reading request too | AC7, both tests of AC8 |
| Every request is treated as a read | the new test of AC8; `test_a_stale_action_is_refused_and_changes_nothing`; `test_overview_matches_the_individual_readers_and_guards_changes` |
| A part is open from the start; "What is missing" is closed | AC1; AC2, "with information missing, …" |
| The link's effect runs again with each new answer; it does not open the part | AC3, "opens a part from its link once, …" |
| An error leaves its part closed | AC3, "opens the part an error stands in" |
| A closed part takes its content away | AC3 and five more tests |
| A premium is asked for with one line; unread documents read "no flag counted" | AC1 |
| Everybody is told about sending on; "In review since" only with buttons | AC2 |
| The rule repeats the tier beside it | "shows the three readings apart: …" |
| The link "Triage" is back | AC6 |
| The place is not scrolled into view; the form opens above the buttons; a title leaves the Tab order | AC4 |

### What only a person in a browser can judge

At 1440 × 900, 2500 × 1300 and 390 × 844, light and dark:

1. Three lines (Ironvale Builders Group) and one line (Vesperhill Construction): is the decision seen at first glance, does anything stand twice?
2. Today's Triage beside the new one, from top to bottom: is every piece of information still there?
3. Needs information as underwriter and as manager (Juniper Fork Links), a decline suggested for the whole file (Pinecastle Signal Co), another person's file, an unassigned one, an assistant, a file in review, handed off, declined, without a score.
4. A real screen reader: are the titles read as headings, with open or closed?
5. Confirm a value, read the endorsements for half a minute, hand off with one click.
6. A stack without a model key: the same, with nothing broken.

---

## For the owner before the merge

- **New on screen:** the box and the folded details on Triage; "In review since …" on Triage for everybody who opens a file in review. Gone: the link "Triage" in the Score box, and the second showing of tier, score and likelihood.
- **Beyond the approved design:** "3 flags, 2 not yet confirmed", "1 flag" once confirmed, and "Read it" for a single note. A missing premium is mentioned only for lines that count in the average.
- **Same as today:** "Move on to review" keeps its name and leaves the person on Triage.
- **Tests:** the eight browser tests, the unit tests and the server test named under "Existing tests". The browser tests open a folded part first, because a person now does too.
- **`AGENTS.md`:** two additions: a read never raises a file's version, and "By line" as a further place for a line with its tier in colour. In the light theme these coloured words have the low contrast the owner accepted for them on 8 December; here they get one more place.
- **Manual:** two pages with new sentences, one line in its README, four new pictures. The published copies of the manual do not change by themselves.
- **GitHub:** about 5 seconds more in all, spread over the jobs. No existing browser test moves to the other half.

---

## Definition of Done

- AC1 to AC9 hold, and every slip was seen to fail its named check.
- Only the existing tests named above changed, in the way described.
- All checks of the Verification Contract pass; what was not run is named in the report.
- The documents, the manual and `AGENTS.md` say what the app does.
- No code of attempts that were given up is left, and no file of the draft that is not named here.
- **Undo:** revert the pull request. No data, record or setting changes; versions go on counting from where they are.
