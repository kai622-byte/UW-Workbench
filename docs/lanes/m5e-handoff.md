# Lane `m5e-handoff`: the indication, the outcome import, premiums by line, what was known at the quote

| | |
|---|---|
| Branch | `m5e-handoff` (Conductor may prefix it with `kai622-byte/`) |
| Review link | Reviewed on the stack in this workspace (the Run button). `uw-workbench-m5e` only if the owner asks for it (the workflow run by hand on the branch); removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m5-contract`, all three parts merged. The indication draft uses `m5d-risk`'s drafts panel: after that lane, or with the panel's one line agreed |
| Its link gets the model key | No |
| Cut line if it must split | (1) the indication, premiums by line, the snapshot at the quote; (2) the outcome import |

Depth lane of the hand-off and outcomes. It owns what `m2e-handoff` owned. Read `docs/contracts/depth.md` (DP2, DP3, DP8, DP9, DP14, sections 4 and 10) and plan design decisions 6 and 17 as amended on 19 November 2026.

## What the owner will judge

On a submission that is ready for rating, choose the template "Indication" in the drafts panel, type the figure you got from the rating system, copy the text into your own mail, and record "Indicated" with its date: the file shows it, the queue's tab counts still treat only a quoted outcome as a quote, and nothing was sent. Record quoted with a premium for each line; a line without one says "unknown", and the lines are neither summed into the submission's premium nor split from it. As the manager, load an outcome file: its rows land as outcomes with their source "import"; the rows that match no submission, or more than one, are listed for a person to settle, and nothing is guessed. A later figure from the system of record takes a line premium's place and the log keeps both. After 90 days with no ending, a quoted submission appears in its underwriter's brief as "quoted, no outcome".

## What it builds

- **Indicated** (DP2, way B): `record_outcome` takes the kind `indicated` with its date, an optional time and the figure as the underwriter typed it; at most one per submission, before or without a quoted outcome; the submission stays open. It is not a quote in the funnel or the hit ratio, and its figure is read by no rule and no score. The `indication` template in the drafts panel is written by code around the typed figure and the submission's lines and insured; the workbench puts no figure of its own into it. Copy, then record. There is no send button.
- **Premiums by line** (research 6.2, E15): `outcome_line_premium` entered with a quoted or bound outcome, each with its source; the system of record's figure replaces a person's or an import's, logged with both. Shown "as reported" with the count of lines unknown. Never calculated, summed or split.
- **A time on an outcome** (DP3): `occurred_at` where the person or the file gives one; the date alone otherwise.
- **The snapshot at the quote** (DP14): when a quoted outcome is recorded, `quote_snapshot` holds what was known: broker, office, lines, industry type, tier, score and factors, days to the effective date, counts of claims, the versions in force. For an imported or historic outcome it is written from the file as it stands and marked reconstructed.
- **The outcome import** (DP8): the published layout written as `docs/contracts/outcome-import.md` (one row per outcome: the submission's reference, or the insured's name with the effective date; kind; date and optional time; premium; a premium per line; source system). Load (`outcome:import`), stored once unchanged; rows checked and landed through the same function a person's outcome uses, so every rule of outcomes holds (an ending not before its quote; bound or lost creates the quote). Unmatched and ambiguous rows are kept on the import for a person to settle one by one or dismiss with a reason. Loading the same file twice lands nothing twice.
- **The seed's history** arrives through this import (generator 0.6.0 writes the file); the hand-built history step is retired.
- **Tick job** (one line in `JOBS`): a quoted submission with no ending after `quote_no_outcome_days` is listed in its underwriter's brief (DP9). The tick ends nothing.
- **Hand-off checks**: `hand_off` is not offered while a sanctions match is open (a function of `m5a-clearance`'s, called here) and ignores dropped lines' endorsements.

## Left out

Sending an indication from the workbench (way C: the carrier's and IT's decision, then an amendment); any figure the workbench works out; a connection to the system of record (a file for now).

## Files

Owns what `m2e-handoff` owned (`api/app/handoff/`, `api/app/workflow/handoff.py`, `api/app/routers/handoff.py`, `api/app/seed/handoff.py`, its tests and access rows, `web/src/lib/api/handoff.ts`, `web/src/pages/submission/handoff.tsx`, `web/src/pages/cuo/endorsements.tsx`), and adds `api/app/handoff/imports.py`, `snapshot.py`, `indication.py`, `web/src/pages/OutcomeImports.tsx` (one route line, one menu line with its permission), `docs/contracts/outcome-import.md`. It takes over `api/app/seed/history.py`.

Uses, does not change: `app/risk/drafts.py` beyond registering its template, `app/tick/` beyond its line, `app/triage/` (the hit ratio reads outcomes as before), the models, migrations, enums and permissions.

## Contract it relies on

`outcome` (kind `indicated`, `occurred_at`, `import_id`), `outcome_line_premium`, `outcome_import`, `quote_snapshot`, `draft` (template `indication`), `tick_settings`; `outcome:record`, `outcome:import`, `handoff:decide`; event kinds `completed`, `indicated`, `quoted`, `bound`, `lost`.

## Tests it adds

- Its access rows. An indication leaves the submission open, is not counted as a quote by the funnel or the hit ratio, and is read by no rule or score (a test that fails if the catalogue or the score names it).
- A line premium is stored as entered; a system-of-record figure replaces it and the log holds both; no total is formed.
- The snapshot holds the versions in force and is not rewritten when values change later; an imported one is marked reconstructed.
- The import: a matched row lands; an unmatched and an ambiguous row wait for a person; the same file twice lands once; a bad row is reported with its line and changes nothing.
- The tick lists a quote with no outcome and ends nothing.
- Browser test: an indication drafted, copied and recorded; an import with one row to settle.

## Report at the end

The local address and what to click (which development user, which submission); screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
