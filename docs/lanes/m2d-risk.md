# Lane `m2d-risk`: loss runs, findings, outside data, and the summary

| | |
|---|---|
| Branch | `m2d-risk` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m2d`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m2c-triage` |
| Its link gets the model key | Yes, for its second half: it calls the model to write the summary. The owner adds `m2d` to the `REVIEW_MODEL_KEY_LINKS` repository variable; never the sample inbox |
| Cut line if it must split | (1) loss runs, findings, what is missing, waiting on the broker, outside data; (2) the summary. It is expected to split |

## What the owner will judge

Open a submission in review. **Loss runs:** the claims as a table beside the loss run they were read from; pick a row and the source shows where it came from; exclude a claim with a reason, add one by hand, export the table. Above it, the five policy years by line, saying "no loss run" where none covers a year and "unknown" where an amount is missing, never zero. **Findings:** what the appetite rules found, the notes that need a person, what is missing and which documents are missing. Mark the submission as waiting on the broker; upload the broker's reply on the Intake page and see it come back. **Workplace safety:** each inspection with its source and the name it was matched to, labelled synthetic, with when it was fetched; refresh it; hide one that is not this insured. In the second half: the summary at the top of the overview, each sentence leading to the values behind it, saying what is missing, labelled "Written by AI".

## The thin slice

**First half**

- **The Loss runs topic.** The claims table on the shared table component (search, columns, export), with each claim's source file. Selecting a row shows its place in the source, using the shared document view (`web/src/components/DocumentView.tsx`) and `web/src/lib/locate.ts`. View and edit: correct a value (the existing review of facts), `exclude_claim` or include again with a reason, written as a fact so rules, decisions and the summary follow, `add_claim` by hand through the contract's `add_record`. An excluded claim stays in the table, marked, and leaves every total. Long descriptions are cut short with a way to read the whole.
- **The loss grid.** Line by policy year for the five years before the effective date: claim count, paid, reserved, incurred. A year no loss run covers says "no loss run"; a total that includes a claim without an amount says "unknown".
- **The Findings topic.** The current appetite results that fired or could not be evaluated, the class's commentary and the guide's notes, read from `m2b-rules` and `m2c-triage`; this lane evaluates nothing itself. What is missing: fields the rules needed and did not find, lines with no governing state, years with no loss run, values still proposed. Missing documents: for each requested line, the documents a submission normally carries (an application; loss runs; for property a statement of values) that have not arrived. The list of expected documents is a constant in this lane, by line.
- **Waiting on the broker.** `mark_waiting` with a reason and `mark_replied`. The contract's code already clears the mark when a follow-up email arrives and counts the tab.
- **Outside data.** The first source in the contract's registry (`app/outside/__init__.py`, one line), workplace safety inspection history. At home a deterministic stand-in answers from the synthetic world and every result is stored and shown as synthetic. `request_outside_data` fetches and stores a result and its findings; the topic shows each finding with its date, what was found, its source reference and the name it matched, the time of the last fetch, and a refresh. `hide_finding` with a reason. The shared feedback control on each finding. The topic is greyed until something has been fetched.
- **Seed step.** Requests outside data for the seeded submissions in review, writes their summaries from recorded responses (or none without a model), and marks one as waiting on the broker, through this lane's own code.

**Second half: the summary**

- **What it is.** A short opening (who the insured is, what is requested, the strongest signal for or against), then for each requested line: exposure, financials, claims history and flags. It says plainly where data is missing.
- **How it is written.** One model task with its prompt version beside it, through `app/llm.py` only. The model is given the submission's facts, rule results, loss grid and findings, each with an identifier, and must return sentences that each cite the identifiers they rest on. Code keeps a sentence only if every citation resolves and every figure in it equals a cited value; anything else is dropped and counted. The model decides nothing and is never asked for a recommendation.
- **When.** On entering "in review" (`STAGE_LISTENERS`) and when a person asks (`write_summary`). When a cited value changes (`FACT_LISTENERS`) the summary is marked as written before the change; it is not rewritten by itself.
- **On screen.** A card at the top of the overview inside the "Written by AI" label, with the model and the time. Each sentence opens its citations. The shared feedback control. With no model configured it says so and shows nothing else.
- **Measured.** No test calls a live model: tests replay recorded responses and constructed ones (a sentence with a wrong figure, a citation that does not resolve).

## Left for depth

Text for the broker drafted from the submission, with templates, for a person to copy (the workbench sends nothing); marking large losses against a threshold the CUO sets; splitting paid and reserved into loss and expense; more outside sources (news, legal filings, licences and the like); a question panel. Added on 18 November 2026 (plan Step 5): the exposure topic, after the research on exposure measures; the named insureds topic; the loss grid developed and trended with the pricing actuary's factors and set against exposure; reading the documents for what a playbook passage describes; named templates for the drafts to copy (missing loss runs, missing list of named insureds), with the attachment switch and the two indication controls drawn as not available yet.

## Files

| Owns | What for |
|---|---|
| `api/app/risk/` | The loss grid, claims actions, what is missing, missing documents, waiting on the broker |
| `api/app/outside/workplace_safety.py` | The workplace safety source and its stand-in; one line in `SOURCES` |
| `api/app/risk/summary.py`, `api/app/risk/prompts.py` | The summary, its checks and its prompt with its version |
| `api/app/workflow/risk.py` | `request_outside_data`, `hide_finding`, `mark_waiting`, `mark_replied`, `exclude_claim`, `add_claim`, `write_summary`; lines in `STAGE_FILES`, `STAGE_LISTENERS`, `FACT_LISTENERS` |
| `api/app/routers/risk.py` | Its routes; one line in `main.py` |
| `api/app/seed/risk.py` | Its seed step |
| `api/tests/access/rows_risk.py`, `api/tests/test_risk*.py`, `api/tests/test_summary.py` | Its tests |
| `web/src/lib/api/risk.ts` | Its calls |
| `web/src/pages/submission/risk.tsx` | The Loss runs, Findings and Workplace safety topics; lines in `TOPICS` (Loss runs replaces the contract's display-only topic) |
| `web/src/pages/submission/summary.tsx` | The summary card; one line in `OVERVIEW_CARDS` |

Uses, does not change: `app/llm.py`, `app/rules/`, `app/triage/`, `app/facts.py`, the review screen, the shared table, feedback and label components, `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations.

## Contract it relies on

`loss` (with `excluded`), `loss_period`, `rule_evaluation`, `rule_result`, `guide_note`, `outside_data_result`, `outside_finding`, `submission_summary`, `feedback`, `submission.waiting_on_broker_since`; `submission:read`, `submission:note`, `fact:review`, `outside_data:request`, `summary:write`, `feedback:give`; `OutsideDataResultOut`, `OutsideFindingOut`, `LossPeriodOut`, `LossGridOut`, `MissingItemOut`, `RuleResultOut`, `SummaryOut`.

## Tests it adds

- Its rows file for who may do what.
- The loss grid: a year with a loss run and no claims is zero; a year with no loss run is "no loss run"; a claim with no reserved amount makes the total unknown; an excluded claim leaves the totals and the calculated values and stays listed.
- A claim added by hand has a fact naming the person.
- What is missing and the missing documents, for each line.
- Marking as waiting needs a reason; a follow-up email clears it.
- The stand-in is deterministic; every stored result is marked synthetic; a hidden finding stays stored.
- The summary: a sentence with a citation that does not resolve is dropped; a figure that differs from its cited value is dropped; a changed value marks it stale; no model configured gives no summary and no error.
- Browser test, against the twin with no model key: the Loss runs topic, excluding a claim, the Findings topic.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
