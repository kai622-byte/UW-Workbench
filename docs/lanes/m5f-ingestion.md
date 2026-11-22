# Lane `m5f-ingestion`: a spreadsheet loss run's policy periods and earlier years

**Deferred (the owner, 21 November 2026). Not started.** Most loss runs arrive as PDF files, and the two PDF layouts already give the policy periods and earlier years by line; a workbook that prints its periods is too rare to be worth the lane now. A spreadsheet loss run still gives "Loss run needs to be by line of business" and a five-year rule on it is "could not be evaluated", for a person, as before. The lane is picked up only if the owner asks, for example when real workbooks at work show the need. The order below is kept as written.

| | |
|---|---|
| Branch | `m5f-ingestion` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m5f`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m5-contract`, all three parts merged. It touches no stage's files, so it may run beside the depth lanes and counts as one of the three open; never beside another change to the reader's prompts or the generator's documents |
| Its link gets the model key | Yes: reading a workbook calls the model once, to say where the headings are (task `spreadsheet.map`); code reads the cells. The owner adds `m5f` to `REVIEW_MODEL_KEY_LINKS`; never the sample inbox |
| Cut line if it must split | None needed. If time runs out, earlier years are left out and said so; policy periods are not |

A small lane on the built-in reader, which no lane has owned: the foundation wrote it and the contract steps changed it. It closes the "Not done" note of `docs/lanes/m5-contract.md` (Part 3, as built). Read plan section 9a, `docs/contracts/whole-path.md` section 4.3 and the reading of `loss_period`, and `docs/exposure-research.md` 6.3.

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes"). Estimate from actuals: a whole thin-slice lane took about one and a half hours; this is smaller. The stops are three: the owner's answer on the layouts (below) and `m5f` in `REVIEW_MODEL_KEY_LINKS`, both asked for in the first message; the recording of the new model responses, which needs the key (the "Measure extraction accuracy" workflow, started by the owner, or by the agent if the owner says so); the owner's judgement of the link.

## How it is today

- A workbook is read as single cells and one table (`prompts.sheet_groups`): for a loss run the single cells are the carrier, the insured's name and the valuation date, and the table is the claims, with the stated totals from its totals row. The model sees the top 14 rows of each sheet (`sheets.preview`) and names the heading row and the columns; `spreadsheet.py` reads every cell and cites it.
- The PDF reader fills `loss_periods[i].*` and `exposure_periods[i].*` from a loss run (prompt `loss-run-3`). Both groups are already in the loss run's part of the field schema, the writer already stores both (`apply.py`), the checks already read both, and deleting the email already takes both.
- So a spreadsheet loss run gives no policy periods. The check `loss_run_not_by_line` then says "Loss run needs to be by line of business: it gives no policy periods by line", on the reading and on the submission, and a rule that needs the five years is "could not be evaluated". That is right for a workbook that prints none, and wrong for one that prints them and is not read.
- Both synthetic workbook layouts (`xlsx_flat`, `xlsx_block`) print no periods and no earlier years. The generator has kept one loss run in three a spreadsheet without periods on purpose since 0.5.0, so that this finding is still seen.

## What the owner will judge

On the link's Intake page, upload a sample email whose loss run is a workbook that lists its policy periods (`make inbox` renders them). On the review screen each policy period is there by line, with its dates and "valued as of", and each value cites its cell (`Policies!B4`); clicking one shows the cell in the sheet. A year with no claims is a period with no claims under it, not a missing year. Where the carrier prints a year's exposure, the earlier year is there too, citing its cells. The submission no longer says the loss run needs to be by line of business. A workbook that prints no periods still says so, and nothing is guessed for it. `make eval` lists the new fields for the workbook layouts.

## What it builds

- **Several tables in one workbook.** The model's answer may name more than one table, each saying what it holds: claims, policy periods, or earlier years. They may sit on different sheets or one below another on the same sheet. A table ends at its totals row, at a run of blank rows, or where the next table's headings begin. Rows are numbered per group, so `claims[i]`, `loss_periods[i]` and `exposure_periods[i]` each count from zero. The statement of values and the two schedules read exactly as before.
- **One row, two records.** Where a carrier prints a year's exposure on the period's row, the row fills the period and its earlier year, and both cite the same cells for the line and the dates, as the PDF layouts do. An earlier year is reported only where a figure is printed; a blank amount is left out, never 0.
- **What the model is shown.** A table below the claims is past the 14 rows shown today. The preview grows so the headings of every table are in it (for example the rows that follow a blank gap), without sending the whole sheet. The model still reads no values.
- **The prompt** names the three kinds of table and their columns, from the field schema as now. Its version is raised (to the next `sheet-map-N`: `sheet-map-3` went to depth contract 14), so every workbook recording is renewed, the statement of values' and the schedules' too; their accuracy must not fall.
- **The path is the same.** The values go through `checks.check_result`, then `apply.apply`, as today. Nothing in the checks or the writer changes. A period without its line, start or end is skipped with the finding the writer already has.
- **The synthetic workbooks** (a deliberate generator version, 0.6.1; still no clock and no global random state; the same bytes on every run):
  - `xlsx_block` gains a "policies covered" table below the claims and the totals row on the same sheet, with terse headings like the rest of that layout.
  - A new layout, `xlsx_sheets`: the claims on one sheet, the policy periods on a second, with the year's exposure on the period's row for the carriers that print it (`EXPOSURE_ON_LOSS_RUN`).
  - `xlsx_flat` stays as it is, with no periods, so "Loss run needs to be by line of business" is still seen.
  - Each period carries its valuation date where the generator gives one. Every period is printed whether or not it had claims, and a workbook with no claims at all still prints its periods.
  - The labels for the new cells are added with their cell references; `synth/uw_synth/documents/model.py`'s list of paths already has them.
- **The answer-key stand-in** learns the new headings, so tests read the new layouts with no model.
- **The accuracy report**: recordings renewed for every document that no longer matches (a new layout moves the rotation, so some PDF loss runs change submission); `evals/out` written again. Accuracy per field for `loss_periods[]` and `exposure_periods[]` on each workbook layout is in the report at the end.

## Left out

- Anything about rating, premiums, or the loss development and trend factors. A period's valuation date is read and stored; nothing is developed, trended or calculated here.
- A new check, a new field or a new record. If one is wanted, that is a contract amendment on `main`.
- Guessing periods from the claims' own dates when a workbook prints no periods. It stays "not by line", for a person.
- Workbooks with merged headings, several carriers in one file, or a table per sheet per year: accuracy work on real documents, at work.
- The carrier of a period where the workbook prints it once at the top: it is read as the loss run's carrier, as now.

## Files

The lane takes these from the contract step and owns them while it is open. Index files take one-line additions only.

| Owns | What for |
|---|---|
| `api/app/extraction/builtin/spreadsheet.py` | Reading several tables; rows numbered per group |
| `api/app/extraction/builtin/prompts.py`, the workbook part only (`SHEET_PROMPT_VERSION`, `MAPPING_SCHEMA`, `TOTAL_COLUMNS`, `sheet_groups`, `sheet_system`) | The mapping's shape and wording. The PDF prompts and their versions are not touched |
| `api/app/extraction/sheets.py`, `preview` only | What the model is shown. `cell_text`, `read_cell`, `grid` and `sheet_text` stay as they are: the evidence check and the review screen's grid read through them |
| `synth/uw_synth/documents/loss_run.py`, and the loss run layouts in `model.py` and `package.py` | The new tables, the new layout, the rotation |
| `synth/uw_synth/generator.py`, the version and its note only | 0.6.1 |
| `evals/uw_evals/answer_key_model.py`, the heading map and `_map` only | The stand-in reads the new layouts |
| `evals/recordings/`, `evals/out/` | Renewed recordings and the report |
| `api/tests/test_spreadsheet_loss_run.py` (new); the lines of `api/tests/test_checks.py` and `evals/tests/test_scoring.py` that name a workbook layout | Its tests |

Uses, does not change: `app/extraction/fields.py`, `app/intake/checks.py`, `app/intake/apply.py`, `app/intake/deletion.py`, `app/intake/extraction_runs.py`, `app/extraction/builtin/pdf.py` and `loss_runs.py`, `app/ingestion/`, `docs/contracts/delivery.md`, the review screen (`web/src/pages/Review.tsx` already shows any value with its cell), the seed (it writes the seeded book from the generator's world, not from documents), the models, migrations, enums and permissions.

No migration and no permission change: `loss_period` with its valuation date and `exposure_period` exist (migrations to 0018), and their paths are in the field schema for a loss run.

## Contract it relies on

`loss_period` (`line`, `period_start`, `period_end`, `carrier`, `valuation_date`), `exposure_period`; the paths `loss_periods[i].line`, `.period_start`, `.period_end`, `.carrier`, `.valuation_date` and `exposure_periods[i].line`, `.measure`, `.period_start`, `.period_end`, `.amount`, `.kind`; the check `loss_run_not_by_line` and the overlap check on earlier years; the reading of the five years in section 5 of `whole-path.md`; `fact:review` for the review screen. No new permission, route or action, so no access rows.

## Tests it adds

- Each workbook layout read with the answer-key stand-in gives every labelled value, each with its cell verified; `xlsx_block` and `xlsx_sheets` no longer give `loss_run_not_by_line`; `xlsx_flat` still does.
- A period with no claims is stored as a `loss_period` with no claim under it; a year the workbook leaves out is no record. The two stay apart all the way to a rule: the first lets the five years be covered, the second leaves the rule "could not be evaluated".
- A workbook with no claims and its periods printed stores the periods and no claim; the note "No claims reported" is not a row.
- An earlier year with a blank amount is left out, not stored as 0; the period on the same row is still stored.
- A periods table the model points at wrongly (a heading row that is not one, a sheet that does not exist) stores nothing from it and drops no claim.
- Running `process_email` again on the same email writes no new record or fact and calls the model no more.
- Deleting the email removes the periods and earlier years read from the workbook, with their facts.
- A delivery with `loss_periods` lands exactly as before.
- The statement of values and the two schedules read the same values as before the change.
- No browser test on the twin: it has no model key, and reading a workbook calls the model. The agent checks the review screen in a browser against its own stack, and says how.

## Report at the end

The review link and which sample email to upload; screenshots under `.context/` of the review screen with a period's cell shown; test results; accuracy per field for the new paths on each workbook layout, and that nothing else fell; what Codex found and what was fixed; what was not done.
