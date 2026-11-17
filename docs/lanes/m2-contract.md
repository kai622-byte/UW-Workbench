# The contract's code (Step 2, second half)

| | |
|---|---|
| Branch | `m2-contract` (Conductor prefixes it with `kai622-byte/`), the branch that carries `docs/contracts/whole-path.md` |
| Review link | `uw-workbench-m2`, published on each push, so the owner can see the new layout before the contract merges; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | The owner's approval of `docs/contracts/whole-path.md` and its decisions (given 16 November 2026) |
| Its link gets the model key | Not applicable |
| Cut line if it must split | (1) the shared screen pieces and what they need underneath (queue tabs and search, stage changes, saved views, the submission file), pushed first so the owner sees the layout while reviewing the decisions; (2) schema, vocabularies, permissions, shapes, the joins between lanes; (3) the synthetic world, the inputs and the seed |

This is not a lane: it is the only change that may write a migration, permissions and shared vocabularies. Read `AGENTS.md`, plan sections 2, 5, 6, 9b, 10 and 11 (Step 2), the whole of `docs/contracts/whole-path.md`, and `docs/screens.md`. Where the owner changed a proposed decision in review, the contract document says so; build what it says.

## What the owner will judge

The work queue has its tabs with counts and a search. A submission opens as a file with topics down the side; topics with nothing in them are greyed. The file shows submissions in the five lines with their SIC code, industry type, governing states, limits, vehicles and premises. The sample inbox still reads, property included. Nothing is scored yet and no action is new. `make check` passes. The owner reads the derived rules files and says they match the grids.

## What it builds

**Schema and vocabularies**
- Migrations for everything in sections 4.1 and 4.2 of the contract. As built: 0007 (the new stage, waiting on the broker, saved views), 0008 (every other record and the widened vocabularies), 0009 (one current score, evaluation and summary per submission; claim amounts that were a default zero become missing). Autogenerate, then read and edit by hand. Rows in `rated` or `quoted` become `ready_for_rating`. `loss.paid` and `loss.reserved` become nullable; a claim whose fact for the amount is absent gets an empty amount, not zero.
- The database refuses an `approval` row whose `decided_by_user_id` equals its `submitted_by_user_id`, and a second `approved` version of one kind.
- Vocabularies in `app/enums.py`. Models in `app/models/`, one file per group in section 4.2. `test_schema.py` keeps passing.

**Roles and permissions**
- The two new roles, every permission in section 2 with its grants, the seed's role titles and descriptions rewritten (they still speak of pricing and referrals), one seeded user for each new role.
- No screen or message spells out a role title. The queue labels the assignee column "Assigned to".
- Existing access rows updated for the new roles; rows for the two shared routes below.

**Stage changes and the queue**
- `app/workflow/moves.py`: `move_stage(db, submission, to, actor, reason=None)` sets the stage and records the activity event in the caller's transaction, and notes the move on the session. After that session commits, each listener in `STAGE_LISTENERS` (a tuple in `app/workflow/__init__.py`, empty to begin with; a lane adds one line) runs for the submission in a new session, as `app/intake/jobs.py` runs intake today. A listener that raises is logged and leaves an attention item on the submission; it does not undo the move. `moves.listeners_off()` is a context the seed and tests use; the seed then runs `STEPS` in the order the contract gives. Intake's move to "extracted" goes through `move_stage`.
- `OPEN_STAGES`, `ENDED_STAGES` and `STAGE_LABELS` for the new stage list; the web app's stage labels and marks.
- The queue route (`api/app/routers/submissions.py`) and its row, as contract section 7: the tabs with their counts, the search, the new columns, the priority sort and the filters, reading `score` and the current mapping. The score, tier and reasons are empty until `m2c-triage` writes them.
- When intake links a follow-up email to a submission (`api/app/intake/pipeline.py`), it clears `waiting_on_broker_since` and logs it.

**Fields**
- `app/intake/checks.py` and `app/intake/apply.py` take the source of the values as an argument, a document and its extraction run or a delivery and its product, instead of assuming a document. A delivery's values get every check except the quote-on-page check when no evidence is given, and their facts are written with `source_type = delivery`. Behaviour for documents does not change.
- A missing claim amount stays missing: `LossOut` and its TypeScript type allow an empty `paid` and `reserved`, and the loss-run reconciliation reports "cannot be reconciled" instead of adding zero. `Building.total_insured_value` follows decision P31: unknown when no value is given, never a sum over nothing.
- `app/extraction/fields.py` as section 4.3, with synonyms for the new lines and choices. The writer stores the new groups: per-line blocks in `requested_coverage`, `vehicle_group`, `loss_period`, `insured.sic_code`, and added fields in `submission.custom_values`. A value for `coverage.excess.limit` puts the excess line on the submission.
- `app/facts.py`: `enter_value(db, submission, path, value, user)`, the one way a person supplies a value for a field that has none, and `add_record(db, submission, group, values, user)` for a record added by hand, such as a claim. Functions only; `m2c-triage` and `m2d-risk` give them routes.
- The built-in reader reads SIC code, each line's governing state and the excess request from the application, and the periods covered from the loss run. New prompt versions. The synthetic application and loss run show them.

**Rules, as declarations only**
- `app/rules/catalogue.py`: the fields of section 4.4, each with its label, type, the record it belongs to and its comparisons. No evaluation: that is `m2b-rules`.
- `app/rules/industry.py`: the industry type of a submission from the insured's SIC code and a version's mapping, answering the type, or "no SIC code", or "not in the mapping".

**Facts changed after a decision**
- `app/decisions.py`: `record_basis(...)` for a lane to call when its decision completes, and `fact_changed(db, fact, previous)` called from every place a fact is written. A changed value that a current `decision_basis` holds adds an attention item `decision_may_not_hold` naming the decision (P19). `FACT_LISTENERS` lets a lane re-run its own work on a change; one line per lane.

**Shapes**
- Section 7 in `app/schemas.py` and `web/src/lib/api/contract.ts`. The submission shape gains the fields section 7 lists.

**Shared screen pieces, built once** (layouts in `docs/screens.md`)
- **The submission file.** `web/src/pages/submission/index.tsx` becomes a frame: the header (insured, new or renewal, effective date, primary address, broker, assigned to, stage, waiting on broker), topics down the side, one topic open at a time, its key in the address. `TOPICS` replaces `PANELS`: a keyed registry in which each topic gives its key, its label, its content, its queries, whether this submission has anything for it (if not it is shown greyed and cannot be opened) and whether it needs attention (then it carries the ochre mark with words). A lane adds a topic with one line; a lane's topic with the same key as a display-only one replaces it in place (the first position is kept, the last definition wins), so `m2d-risk` and `m2i-property` take over Loss runs and Premises with one line each. The overview is a topic whose cards are listed in `OVERVIEW_CARDS`, also one line each.
- **Topics that only display what intake already reads,** moved from today's panels or new: Overview (cards: insured; requested coverages with each line's governing state and limits; values in conflict, as a count with a link to the review screen), Insured, Coverages, Vehicles, Liability classes, Premises (today's locations panel, until `m2i-property` replaces it), Loss runs (today's panel, until `m2d-risk` replaces it), Files, Activity.
- **One table component,** `web/src/components/DataTable.tsx`, from the TanStack Table v9 set-up in `WorkQueue.tsx`: search, sort and filters through the API, a column chooser, paging, export of every row that matches the current filters, and saved views. Table state lives in the address. `WorkQueue.tsx` is rebuilt on it, with the tabs.
- **The document view.** The review screen's document body (`DocumentBody` in `web/src/pages/Review.tsx`) moves to `web/src/components/DocumentView.tsx` so the review screen and `m2d-risk`'s Loss runs topic both use it.
- **Outside data sources.** `app/outside/__init__.py`: the connector interface and `SOURCES`, empty, for `m2d-risk` and `m2i-property` to add one line each.
- **Saved views.** `GET`, `POST`, `DELETE /api/views`: a person's own named views of a screen.
- **Feedback.** `PUT /api/feedback` and a read route for the CUO view; `FeedbackControl` in `web/src/components/ui`: thumbs up or down with an optional comment, in the monochrome look.
- **The label for generated text.** `WrittenByAI` in `web/src/components/ui`: the words "Written by AI", the model's name and when. Any text a model wrote for a person to read sits inside it.
- A design-rules pass: every new piece obeys `web/src/design-rules.test.ts`.

**The synthetic world and the inputs** (section 8)
- `synth/uw_synth/inputs/`: the owner's two workbooks, copied as written from `.context/attachments/` in this workspace (the appetite workbook without its empty hidden sheet); `derive.py`, which writes `appetite-rules.xlsx` and `endorsement-rules.xlsx` from them, and a test that the committed files are what it writes; the PDF of the guide; the generated profitability table, property rows included.
- The generator: the 15 sub-industries and their codes in place of the 14 profiles, each with what it needs to make premises and liability classes; the five lines; triage fields; vehicle groups; loss periods; repeat insureds, a duplicate and a competing broker for clearance; the closed history of about 600 submissions with outcomes over 36 months and 8 brokers, with a test of the counts. `generate(seed, as_of, count)` stays deterministic.
- Property stays as built: its records, reader and tests keep running on generated submissions. The sample inbox carries general liability, some with excess, some with property.
- The seed: the open book stops at "extracted". The closed history is loaded with its outcomes (`source = synthetic_history`), standing in for an outcome import. The answer-key stand-in and the accuracy set follow the new fields.

## Not in it

Stage routes, actions, evaluation, scoring, matching, the topics that need them: the lanes. An unused permission shows nothing. The queue shows no score column until `m2c-triage`.

## Tests it adds

- The migration up and down; `alembic check`; one head.
- Permissions: every grant in section 2, for all seven roles.
- `move_stage` logs and calls listeners after commit; a failing listener leaves the move and an attention item; `fact_changed` raises the attention item only on a changed value.
- The writer for each new group, including the excess rule and an empty claim amount; the writer and the checks given a delivery as the source.
- The queue: each tab's count, the search, priority order with all three score states, each filter. A follow-up email clears "waiting on broker".
- Saved views are private to their owner; feedback replaces a person's earlier feedback on the same subject.
- The derived rules files match the grids: 90 appetite rules (19 prefer, 14 decline, 57 comment), 40 mapping rows, 225 recommendations.
- The generator's counts for the closed history; determinism.
- Web: the file's topics (greyed when empty, marked when they need attention); the table component's column chooser, export and saved views.
- Browser test: the queue's tabs; a commercial auto submission's vehicles and a property submission's premises in the file.

## Report at the end

Test results; screenshots of the queue and the submission file under `.context/`; what Codex found and what was fixed; anything in the contract document that turned out wrong, corrected in the same branch.

## As built (16 November 2026)

All three parts are on the branch `kai622-byte/m2-contract` (pull request #9).

Part 3, where it differs from or adds to the list above:
- The generator (0.3.0) draws from the owner's 15 sub-industries and 40 codes (`vocab.SUB_INDUSTRIES`, each borrowing the physical make-up of an earlier profile), keyed by `industry_key(name)`. One insured of the open book has no SIC code and one a code the guide does not map (`9999`), so some submissions need information.
- Planted for clearance, for any seed: two renewals of bound history submissions (made from the two oldest declined ones), one duplicate (same insured, broker and lines, effective within 20 days) and one competing broker (the same, from another broker), marked `planted` in the ground truth.
- The closed history: 600 submissions, 8 brokers weighted 30:22:15:10:8:7:5:3. Quotes in the last 24 months follow a quota per broker (24, 18, 13, 8, 6, 5, 3, 2), so three or four brokers pass ten for any seed (tested on several). No premium is generated.
- A statement of values comes only with property. The sample inbox carries only submissions whose lines the built-in reader reads (general liability, excess, property); of the forty after the seeded book it takes the first three with property and fills up to eight with the first of the rest.
- The loss run's table layout says which lines each policy period covers; the detail and workbook layouts do not yet, so periods are read only from that layout.
- `synth/uw_synth/inputs/derive.py` writes the rules files, the guide's PDF and the profitability table; tests check the committed files are what it writes.
- The seed: the open book stops at "extracted" with every value proposed and nobody assigned; the step `history` loads the closed history with outcomes marked `synthetic_history`.
- The queue opens on To work when it has anything, otherwise on the first tab that does.

