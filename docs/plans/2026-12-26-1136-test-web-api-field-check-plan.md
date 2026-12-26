---
title: Web and API field check - Plan
type: test
date: 2026-12-26
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Web and API field check - Plan

## Goal Capsule

- **Objective:** Someone who changes a field on the API or the web app and forgets the other side learns it from the normal test run, before a screen shows an empty or wrong value.
- **Means:** One new Python test with a small reader script beside it, and one move inside the GitHub workflow file (KTD1, KTD6). No product change.
- **Authority:** `AGENTS.md`, then `docs/contracts/whole-path.md`, then this plan. Facts here were read from commit `799a87396522000bbb5a750249631b8c1d3d16ea`.
- **Stop conditions:** Stop and report if the check can only pass by changing a type, a schema, a route, a screen, a dependency or a setting. Stop if it finds a difference that was already there at that commit and that `differences.md` does not list.
- **Execution profile:** One pull request, five units in order, one coding session. Start from the saved trial in `uw54-contracts-59/trial/`, kept outside the repository beside `differences.md`.

---

## Product Contract

### Summary

Add one check to the normal Python test run. It reads the schema the API publishes and every call the web app makes, pairs them by address, and compares field names, filter names and values that may be empty. Today's 50 differences go on two lists in the test. A new difference fails, and so does a listed one that no longer exists.

### Problem Frame

The API and the web app each keep their own description of the data they exchange. Today 224 web calls bring 406 pairs of descriptions together. TypeScript checks the web app against its own types, and the API checks its answers against its own schemas. Nothing compares the two. A renamed field passes every test and appears as an empty value on a screen. A renamed filter shows an unfiltered list.

### Key Decisions

- **Tests only; today's differences are listed, not fixed.** (session-settled: user-directed — chosen over fixing them in the same change: each fix would change a type, a screen or an answer.) Governs R8, R12.
- **Names and empty values, including the names of filters.** (session-settled: user-approved — chosen over leaving filters out: a renamed filter shows an unfiltered list.) Governs R2, R3, R4.
- **Nothing is skipped quietly.** (session-settled: user-directed — chosen over ignoring what the check cannot read: a skipped call would look like one that agrees.) Governs R5, R6, R7.

### Requirements

**What is compared**

- R1. Every call the web app makes to the API is paired with the route it reaches, by method and address.
- R2. A field that only one side names fails. This covers answers, request bodies and uploaded forms, and lists, maps and shapes inside them.
- R3. A value the API may send empty fails when the web type says it is never empty.
- R4. A filter the web sends and the route does not take fails. Only the name is compared.

**Nothing is skipped quietly**

- R5. A call to an address the API does not have fails. So does a call the check cannot read. Both name the call.
- R6. A place where only one side names its fields fails, unless it is on the list of such places.
- R7. Without Node or the web app's packages the check fails and says what to install.

**The lists of today's differences**

- R8. A new difference fails, and so does a listed one that no longer exists.
- R9. An entry is one line: the kind, the field's name and a short reason.

**Messages**

- R10. Each failure names the field, the web file and line, the API class, the side that lacks it, and what to do.

**Where it runs**

- R11. `make check` and the GitHub job "API and generator" run it, with no change to GitHub's settings.

**Safety**

- R12. No product code, type, schema, route, screen, stored data, dependency, lockfile, access rule, clearance rule or seed changes.

### Acceptance criteria

| AC | Must be true | Proved by | The break that must fail it |
|---|---|---|---|
| AC1 | Today's code passes with exactly the 50 listed differences | U2 | L1, L2 |
| AC2 | A field renamed on either side is reported, in every place R2 names, also when one web type is used for two API shapes | U3 | 01, 02, 06 to 08, 16, 19, 21 to 23, 25, 26, A1, A2 |
| AC3 | A value that may be empty is reported only for what the API sends, and only when the web type leaves out `null` | U3 | 03 to 05, 24, A3 |
| AC4 | A filter the route does not take is reported | U3 | 17, 18, A7 |
| AC5 | A wrong address and an unreadable call are reported | U1, U3 | 14, 15, 20, A6, G1 to G5 |
| AC6 | A place where one side names no fields is reported unless listed | U3 | 09 to 13, 27, A5 |
| AC7 | Without Node, or without the TypeScript package, the test fails and is not skipped | U2 | N1, N2 |
| AC8 | A listed difference that has been fixed is reported | U2 | L2, A4 |
| AC9 | The GitHub job runs the check and passes, and the only change outside `api/tests` is in `.github/workflows/ci.yml` | U4, U5 | `git diff --stat` against the base |

### Scope Boundaries

- None of today's 50 differences is fixed.
- Kinds of values are not compared: text, numbers, dates, fixed word lists, and the values of filters.
- Routes that no web call uses are ignored. There are 8 today.
- The setup page (`web/src/setup.tsx`) talks to its own small server and is not covered.

#### Deferred to Follow-Up Work

- Whether to show that a premium has not been confirmed (`Premium.confirmed`), and to ask for the effective date and lines when an email is made a new submission. `differences.md` describes both. They are the owner's to decide.
- Mapping `web/src/lib/api/**` to this test in `.gstack/pregate.json`. Until then gstack's `/verify` does not select it for a web-only change; `make check` and GitHub do run it.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **A Python test with its reader beside it.** `api/tests/test_web_contract.py` builds the API's schema in memory, with no server and no database, and runs `api/tests/web_contract.cjs` with Node. `scripts/ci/comment-policy.py` already runs `scripts/ci/web-comments.cjs` this way. `make check` and the GitHub job already run every test in that folder.
- KTD2. **Read the schema the API publishes, `app.openapi()`.** It shows renamed, inherited and computed fields as they are sent, and the API checks its answers against it. Do not use its `required` list: a field with a default is not marked required but is always sent, and a trial that used the list gave 351 false differences.
- KTD3. **Read the web app with the installed TypeScript's own type checker**, starting at `web/src/main.tsx`. It works out inherited, picked and combined types. Searching the text by pattern was rejected because it misses those.
- KTD4. **Pair by address, not by a list.** The call's method and address name one route, and nested shapes are paired by walking both sides together. No list of pairs has to be kept, and a wrong pair cannot be written down. An earlier pairing by name got 4 pairs wrong.
- KTD5. **Two exact lists in the test.** `KNOWN` holds the 19 known differences, each with a reason. `NOT_COMPARED` holds the 31 places where the names cannot be compared. `api/tests/test_module_boundaries.py` keeps its exceptions the same way.
- KTD6. **Move the Node setup above the Test step in `.github/workflows/ci.yml`.** The way without a workflow change is a saved copy of the API's schema, which a Python test keeps current and a web test reads. That copy is 543 KB of generated text that changes with every API change and invites merge conflicts, and it needs two tests kept in step. The move is 8 changed lines, made once.

### Technical design

This shows the intended shape, not code to copy.

```mermaid
flowchart TB
  A[Schema the API publishes] --> R[Reader, run with Node]
  W[Web app from main.tsx, through TypeScript] --> R
  R --> C{Address known and call readable?}
  C -->|no| F[Reported]
  C -->|yes| N[Walk both descriptions together]
  N -->|names or empty values differ, or one side names nothing| F
  F --> L{Same as the two lists?}
  L -->|yes| P[Pass]
  L -->|new or gone| X[Fail, one line for each]
```

### Shapes that only one side has

- A shape that a call reaches on one side only is reported: as a missing field, or as a place that cannot be compared.
- A shape that no call reaches is ignored on both sides, because no data travels through it.

### Adding a pair or a known difference

- **A pair:** nothing to do. Write the call in `web/src/lib/api/` as the other calls are written, and it is compared.
- **A known difference:** copy the kind and the name from the failure into `KNOWN` and add a reason.
- **A free-form place:** copy the name into `NOT_COMPARED`.

### What a failure says

```text
server only: ReplayRow.reasons (web/src/lib/api/triage.ts:372, API ReplayRowOut). The web type leaves it out. Add it there, or list it in KNOWN with the reason.
no longer so: server only ReplayRow.reasons. Take it off the list.
```

| Kind | What to do, as the message says it |
|---|---|
| `web only` | The API does not know it. Rename or remove it on the web, or add it to the API. |
| `server only` | The web type leaves it out. Add it there, or list it in `KNOWN` with the reason. |
| `may be empty` | The API may send it empty. Add `null` to the web type and handle it on the screen. |
| `not compared` | One side names no fields here. Give it a type, or list it in `NOT_COMPARED`. |
| `no such address` | The API has no such route. |
| `cannot be read` | Write the call as the other calls are written. |

Print `no such address` lines first and say that they come first. What lies behind a wrong address is not compared, so listed entries behind it also read as "no longer so" until the address is right.

### What the check cannot see

- A change of kind, such as a number that becomes text, or a new word in a fixed list.
- Anything inside the 31 places on `NOT_COMPARED`, and the values of rows added by hand, which travel as a free map.
- A field the web sends only sometimes although the API requires it. The API refuses that call, and the person sees the refusal.
- Error answers.
- A screen that reads the right field and uses it wrongly, or that overrides a type.
- A field the API is told to leave out of one answer (`response_model_exclude`). No route does that today.

### Size

- The reader is about 220 lines and the test about 320, all in `api/tests`.
- 8 lines change outside the test folders, all in `.github/workflows/ci.yml`.
- By folder this is far below the 200-line limit. If the reader is counted as non-test code, the total is about 230 and the review needs helpers. The coordinator decides which count applies.

### Risks

- The reader uses TypeScript's programming interface, as `web-comments.cjs` does. TypeScript is held at 6.x, and a move to 7 means looking at both scripts.
- A colleague who writes a call in a new way gets a failure although the data agrees. The message says how to write it.
- In the GitHub job, a failed install of the web packages now stops the Python tests. Today it stops only the browser step after them.

### Sources

- `api/tests/test_module_boundaries.py`: exact lists of known exceptions.
- `scripts/ci/comment-policy.py` and `scripts/ci/web-comments.cjs`: Python running the installed TypeScript.
- `web/src/lib/api/client.ts`: the four functions through which every call goes.
- `docs/solutions/` holds nothing on this subject.

---

## Implementation Units

### U1. The reader

- **Goal:** One script reads every web call beside the published schema and prints what differs.
- **Requirements:** R1 to R6, KTD1 to KTD4.
- **Files:** `api/tests/web_contract.cjs` (new).
- **Approach:** Start from the trial's reader. Close these five gaps, so that each case is reported as `cannot be read`:
  - G1: the options given to `request` hold a spread (`...options`). The trial ignores it.
  - G2: `method` is not written as plain text. The trial reports a wrong address.
  - G3: a form is filled outside an arrow function. The trial stops with an error that names no call.
  - G4: a new function in `client.ts` reaches the API but its first parameter is not called `path`. The trial does not see it.
  - G5: a file other than `client.ts` calls `fetch` itself. The trial does not see it. None does today.
- **Also:** name the API class in a `may be empty` line, which the trial leaves out (R10).
- **Execution note:** Write the sample for each gap first and see it fail.
- **Verification:** On today's code the reader reports the 50 entries in `differences.md` and nothing else.

### U2. Today's test and its two lists

- **Goal:** Today's code passes, and any change to the list of differences fails.
- **Requirements:** R7 to R12, KTD5.
- **Dependencies:** U1.
- **Files:** `api/tests/test_web_contract.py` (new).
- **Approach:** Take `KNOWN` and `NOT_COMPARED` from `differences.md`. Give each entry in `KNOWN` its own reason; the trial has only a placeholder. Remove the trial's `READER` switch.
- **Test scenarios:**
  - Today's schema and `web/src/main.tsx` give exactly the two lists.
  - A made-up new difference is named in the message, with what to do.
  - A made-up listed difference that was not found is named as "no longer so".
  - With Node or `web/node_modules/typescript` missing, the test fails with "run make install".
- **Verification:** The test passes alone and in `make check`, and opens no database connection.

### U3. A sample for each rule

- **Goal:** Each rule is shown on a small made-up API and a few lines of made-up web code, so that a broken rule fails here even when today's code happens to agree.
- **Requirements:** R1 to R6.
- **Dependencies:** U1.
- **Files:** `api/tests/test_web_contract.py`.
- **Test scenarios:**
  - *Names:* a renamed field is reported on both sides, also when it is inherited, computed or published under another name.
  - *Empty:* `null` missing from the web type is reported; an optional field (`?`) does not count as `null`; a value the web sends is not reported.
  - *Nested:* a wrong field inside a list, a map and a value that may be empty is reported.
  - *One web type for two API shapes:* both are compared.
  - *Sent:* a wrong name in a JSON body and in an uploaded form is reported, and so is a body sent to a route that takes none.
  - *Filters:* a wrong filter name is reported, and so is a query written by hand.
  - *Free-form:* a place where only the web, or only the API, names fields is reported, and so is an answer that may be one of two API shapes; plain text on both sides is not.
  - *Calls:* a wrong address, a wrong method, and each form the reader cannot read are reported, with G1 to G5.
- **Verification:** Every break in the table below fails at least one of these tests.

### U4. Run it on GitHub

- **Goal:** The GitHub job has Node and the web packages before it runs the Python tests.
- **Requirements:** R11, KTD6.
- **Dependencies:** U2.
- **Files:** `.github/workflows/ci.yml`, job `api`.
- **Approach:** Put `Test` after `actions/setup-node`. Take the line `pnpm install --frozen-lockfile` out of "Verify a recorded summary in Chromium" and give it a step of its own before `Test`, with `working-directory: web`. Nothing else in the file changes. The only new text is that step's name and folder.
- **Rejected:** Moving `Test` below the browser step. It saves the new step, but a failed browser run would then hide the Python results.
- **Test expectation:** none, because this is configuration. The pull request's own run is the proof.
- **Verification:** 5 lines added and 3 removed. In the run, "API and generator" passes and its log shows the new tests as passed, not skipped.

### U5. Prove each rule, then clean up

- **Goal:** Every rule is seen to fail when it is broken, before the first review.
- **Requirements:** All.
- **Dependencies:** U1 to U4.
- **Approach:** Make each break in a throwaway copy, one at a time, and check that the edit really happened before counting the result. `trial/tools/breaks.py` and `trial/tools/real.py` do this when given the path of the copy; add G1 to G5 to the first one. A break that stops the script from starting proves nothing. If the reader is changed after that, run all breaks again.
- **Verification:** The evidence below is complete, and the copy is deleted.

---

## Verification Contract

### Proven in the trial, and still to prove

| | In the trial, a copy of the commit above | Still to prove in the checkout |
|---|---|---|
| Today's 50 differences | Found exactly, in about 1 second | Again, on the final reader |
| Breaks 01 to 27 in the reader | Each failed at least one sample test | Again, because U1 changes the reader |
| Breaks L1 and L2 in the two lists | Each failed `test_lists` | Again |
| Breaks A1 to A7 in the app's code | Each reported, with the right field | Again |
| No Node, no TypeScript package (N1, N2) | Each failed with "run make install" | Again |
| Gaps G1 to G5 | Each tried; none is reported as `cannot be read` yet | All five closed, each with a sample and a break |
| Lint, type check, `make check`, the GitHub job | The trial's test still breaks some lint rules; the rest was not run | All |

### Deliberate breaks, in a throwaway copy only

`trial/BREAKS.md` gives the exact edit for each one and the test that caught it.

| Break | What is broken | Must fail |
|---|---|---|
| 01 to 27 | One rule of the reader each | The sample test named in `BREAKS.md` |
| G1 to G5 | The line that closes the gap is taken out again | Its sample in *Calls* |
| L1 | New differences are left out of the message | The made-up new difference in U2 |
| L2 | Listed differences that are gone are left out | The made-up listed difference in U2 |
| N1, N2 | No Node; no TypeScript package | Today's test, with "run make install" |
| A1 to A7 | The app's own code: a field renamed on each side, a value that may now be empty, a known difference fixed, a free-form place given a type, a route renamed, a filter renamed | Today's test, naming the field or call |

### Commands

```sh
uv run pytest -n 4 api/tests/test_web_contract.py
uv run ruff check . && uv run ruff format --check . && uv run mypy
make check
git diff --stat 799a87396522000bbb5a750249631b8c1d3d16ea
```

Expected and accepted by the owner: `test_followups.py::test_reassignment_withholds_entire_follow_up` fails at weekends, in both its cases. It is not part of this change.

### Evidence to return

- The result line of each command, and the link to the GitHub run.
- For each break: the edit, the test that failed and its message.
- The list of changed files, with the lines outside `api/tests`.

---

## Definition of Done

- AC1 to AC9 hold, each with its evidence.
- The pull request changes three files: `api/tests/test_web_contract.py`, `api/tests/web_contract.cjs` and `.github/workflows/ci.yml`.
- `make check` passes, apart from the weekend failures named above.
- The pull request says what the check cannot see.

### How to undo it

Revert the pull request. Nothing else uses the three files, and no data, product code or setting is involved.
