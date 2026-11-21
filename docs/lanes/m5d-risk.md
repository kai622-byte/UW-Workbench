# Lane `m5d-risk`: exposure, named insureds, losses developed and trended, waiting on, the prepared ask and drafts to copy

| | |
|---|---|
| Branch | `m5d-risk` (Conductor may prefix it with `kai622-byte/`) |
| Review link | Reviewed on the stack in this workspace (the Run button). `uw-workbench-m5d` only if the owner asks for it (the workflow run by hand on the branch); removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m5-contract`, all three parts merged |
| Its link gets the model key | Yes: the summary, and the wording of a follow-up draft. The owner adds `m5d` to `REVIEW_MODEL_KEY_LINKS` |
| Cut line if it must split | (1) the Exposure topic, class tables, the add, correct and remove actions, the Named insureds topic; (2) the factor table and the developed and trended view; (3) waiting on, the prepared ask, drafts to copy, the refreshed summary |

Depth lane of the risk stage, and the largest. It owns what `m2d-risk` owned. Read `docs/contracts/depth.md` whole, `docs/exposure-research.md` sections 6 and 7 (the Exposure topic is its section 6.8), and `docs/screens.md` section 12.

## What the owner will judge

Open a submission in review. **Exposure**: one row per line, each measure with its total and its source; a chart by class, state, type, radius or year where the measure has parts; an earlier year says estimated or audited; "1 of 5 classes: amount unknown" where one is, and never a sum of unlike measures. Excess shows its tower: each underlying policy with its limits and its premium as reported, or "unknown". Commercial auto shows the vehicles' ages from their identification numbers and how many have none. Add an exposure row, correct one, remove one with a reason: it stays, struck through, and leaves the totals. **Named insureds**: every organisation under the first named insured with how it is related and where that was read; add, correct, remove. **Loss runs**: a second view, "Developed and trended", that names the factor load it used and sets each year against that year's exposure where the periods agree, and says "periods differ" where they do not. As the pricing actuary, load a factor table; nobody else can. **Waiting on**: say who the file waits on, for what and by when. **The ask**: the list of what is missing, a draft to copy from a template, the items ticked off as a follow-up email brings them.

## What it builds

- **The Exposure topic** (research 6.8) from `exposure`, `exposure_period`, `vehicle_group`, `vehicle`, `underlying_policy`, `location` and `building`: totals by line and measure and every worked-out figure of research 6.4, in one module that the portfolio lane also calls. A total is known only when every row has its amount, else "at least" with the count of unknowns (decision P31's way). Unlike measures are never added. The catastrophe and crime rows read the grades and add the insured value at each grade. A premium is shown with its source and used in no figure.
- **Class tables**: load one from a file (`config:edit`, logged, no approval), our own at home; a class code shows its description, what the class is measured by and its groups from the current table for its line and state. A code not in the table, or a measure that differs from the table's, is the contract's check finding, shown on the row.
- **Add, correct, remove** (DP12): `add_row`, `remove_row`, `restore_row` for an exposure row, an earlier year, an underlying policy, a vehicle and a named insured, through `app.facts.add_record` and the removal mark, each with its fact naming the person. Removed rows leave every total, rule and check. Premises and buildings are `m5i-property`'s.
- **The Named insureds topic** (`docs/screens.md` section 12): the tree under the first named insured, each with relation, operations and source. "Not supplied" when there is none, and then the missing-document check asks for the list.
- **The Renewal topic** gains each measure compared with the earlier term, by line, class, state and measure (one part this lane supplies to `m5a-clearance`'s topic file through a function; one line there).
- **The factor table** (DP13): `factor_load` and `factor_row` from a file, `factors:load`; a panel that shows the current load and earlier ones.
- **Developed and trended** (research 6.7, decisions E7 and E8): for each line and policy year, incurred times the development factor for the year's age at the loss period's valuation date, times the loss trend to the effective date; set against the year's exposure, itself trended for a money measure, only when an `exposure_period` of the line starts and ends within 31 days of the `loss_period`. No proration. A year with no loss run, no valuation date or no factor says which is missing. The first view stays as reported and says "undeveloped, untrended". Nothing here is a premium, and no rule or score reads it.
- **Waiting on**: `set_waiting_on` with party, thing and date, replacing the two buttons while keeping "Waiting on broker" as the queue tab for party `broker`; the file's header says it in one line.
- **The prepared ask**: the missing list (fields the rules need, governing states, loss run years, a loss run not by line of business, missing documents, the list of named insureds) written as `ask_item` rows when a draft is made; an item is ticked off when what it names arrives by email, delivery or a person.
- **Drafts to copy** (`draft`): templates `missing_information`, `missing_loss_runs`, `missing_named_insureds`, `follow_up` and `decline`, written by code from the ask items and the logged reason; a follow-up may be worded by a model (task `draft.follow_up`, with its version) and then sits inside "Written by AI". One working action, copy, which records `copied_at`. The attachment switch is drawn disabled and says "Not available yet". No send button, no way to send (design decision 17). The `indication` template is `m5e-handoff`'s.
- **Tick jobs** (one line each in `JOBS`): a follow-up draft and a brief item when an ask is older than `follow_up_days`; summaries marked stale by a changed fact written again, marked as rewritten, never silently.
- **The summary** cites exposure rows, named insureds and spotted flags as sources (prompt version raised; recordings renewed).
- **Seed step**: nothing by hand: the generator's exposure, named insureds and underlying policies arrive through intake; this step loads the class tables and the synthetic factor table as the seeded people, sets one waiting-on, and makes one draft.

## Left out

An earlier year by class or state; proration; a loss ratio; outside sources beyond those built; sending.

## Files

Owns what `m2d-risk` owned (`api/app/risk/`, `api/app/outside/workplace_safety.py`, `api/app/workflow/risk.py`, `api/app/routers/risk.py`, `api/app/seed/risk.py`, its tests and access rows, `web/src/lib/api/risk.ts`, `web/src/pages/submission/risk/`, `summary.tsx`), and adds `api/app/risk/exposure.py`, `class_tables.py`, `named_insureds.py`, `developed.py`, `ask.py`, `drafts.py`, `web/src/pages/submission/exposure.tsx`, `named-insureds.tsx`, `drafts.tsx` (lines in `TOPICS`), `web/src/pages/cuo/class-tables.tsx`, `web/src/pages/Factors.tsx` (one route line, one menu line with its permission).

Uses, does not change: `app/facts.py`, `app/waiting.py`, `app/tick/` beyond its lines, `app/intake/` (the reader and the checks land the values), `app/property/`, the models, migrations, enums and permissions.

## Contract it relies on

The exposure records of `docs/exposure-research.md` 6.1 and 6.2, `named_insured`, `factor_load`, `factor_row`, `loss_period.valuation_date`, `waiting_on`, `ask_item`, `draft`, the removal mark; `fact:review`, `config:edit`, `factors:load`, `submission:note`, `summary:write`; actions `add_row`, `remove_row`, `restore_row`, `set_waiting_on`, `copy_draft`; event kinds `waiting_started`, `waiting_ended`, `draft_copied`, `ask_item_received`, `summary_written`, `table_loaded`.

## Found by `m5i-property` (21 November 2026)

- `app.risk.summary.gather` and its subject labels still cite facts of a premises or building a person removed. Leave removed rows out. A grades fetch calls `summary.mark_if_changed`; a row added, removed or restored reaches the summary's fact listener through the shared rows.
- The Exposure topic's catastrophe and crime rows call `app.property.grades.insured_value_by_grade`.

## Tests it adds

- Its access rows; only the pricing actuary loads factors.
- Totals: one measure on one line; an unknown amount makes "at least"; general liability payroll and workers compensation payroll are never added; a removed row leaves the total.
- A vehicle's age from a well-formed number; a failed check digit is a finding and the row is kept.
- Developed and trended from a table of cases: the factor for the year's age; periods 31 days apart give a rate and 32 do not; a missing valuation date, factor or exposure each says so; the first view is unchanged.
- An ask item is ticked off by a follow-up email that brings it and by a person; a draft names only open items; a decline draft states only the logged reason; nothing has a sent time.
- The summary drops a sentence whose citation does not resolve, as before.
- Browser test: the Exposure topic with a row removed and restored; a named insured added; the developed view; a draft copied.

## Report at the end

The local address and what to click (which development user, which submission); screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
