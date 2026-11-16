# Lane `m2e-handoff`: endorsement recommendations, the hand-off ready for rating, outcomes

| | |
|---|---|
| Branch | `m2e-handoff` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m2e`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m2c-triage` (which follows `m2b-rules`) |
| Its link gets the model key | No |
| Cut line if it must split | (1) the hand-off and outcomes; (2) endorsement rules and recommendations |

## What the owner will judge

Open a submission in review, at the Endorsements and hand-off topic. Each requested line, property included, lists its recommended endorsements, by number, each with the rule that recommended it. Remove one and add another, each with a reason. Hand the submission off: it is ready for rating, and the log says who did it and when. Record that it was quoted, then that it was bound, with the premium the rating system reported. As the CUO, load a changed endorsement rules file, submit it, approve it as the head of the profit centre, and see the next submission get the new recommendations.

## The thin slice

- **Endorsement rules.** The CUO loads the endorsement rules file through `m2b-rules`' loader as an `endorsement_rules` version, confirms, submits; approval through `m2b-rules`. A panel in the CUO view shows the current version as a grid of industry type by line. The catalogue shows each endorsement by its code, and by its title when one has been loaded.
- **Recommendations.** On entering "in review" (`STAGE_LISTENERS`): run the current endorsement version through the evaluator and write `endorsement_selection` rows, selected as recommended, each pointing at its rule result.
- **Adjusting.** Add or remove an endorsement on a line, with a reason, logged. A recommendation is advice.
- **The hand-off.** A person moves the submission from "in review" to "ready for rating" through `move_stage`; `decision_basis` is recorded for the endorsement selection and the hand-off. Nothing about rating inputs blocks it, because there are none.
- **Outcomes.** Quoted, bound, lost or withdrawn, with the date, a note, and the premium as reported if the person has it. Recording bound or lost creates the quoted outcome if none exists. A withdrawal with no quoted outcome is not a quote. Quoted leaves the submission open; the others end it. The premium is stored exactly as entered and never computed, compared or estimated.
- **After a change.** When a fact the recommendations rested on changes, the contract's code raises the attention item; a person may ask for the recommendations to be run again, which keeps their own changes and shows what differs.
- **Seed step.** Loads and approves the endorsement rules as the two seeded people, then, on the seeded submissions in review, hands some off and records outcomes for a few, all through this lane's code.

## Left for depth

Endorsement rules on more than industry type and line; endorsement titles and wording (loaded at work); an outcome import. Nothing for rating variables is planned (plan section 2).

## Files

| Owns | What for |
|---|---|
| `api/app/handoff/` | Recommendations, selections, the hand-off, outcomes |
| `api/app/workflow/handoff.py` | `adjust_endorsements`, `hand_off`, `record_outcome`; lines in `STAGE_FILES` and `STAGE_LISTENERS` |
| `api/app/routers/handoff.py` | Its routes; one line in `main.py` |
| `api/app/seed/handoff.py` | Its seed step |
| `api/tests/access/rows_handoff.py`, `api/tests/test_handoff*.py`, `api/tests/test_outcomes.py` | Its tests |
| `web/src/lib/api/handoff.ts` | Its calls |
| `web/src/pages/submission/handoff.tsx` | The Endorsements and hand-off topic and the Outcomes topic; lines in `TOPICS` |
| `web/src/pages/cuo/endorsements.tsx` | Its CUO view panel; one line in `CUO_PANELS` |

Uses, does not change: `app/rules/`, `app/approval.py`, `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations.

## Contract it relies on

`endorsement`, `endorsement_selection`, `rule` (outcome `recommend`), `rule_evaluation`, `rule_result`, `config_version`, `outcome`, `decision_basis`; `handoff:decide`, `outcome:record`, `config:read`, `config:edit`; the moves in review → ready for rating → bound, lost or withdrawn; `EndorsementOut`, `EndorsementSelectionOut`, `EndorsementChangeIn`, `OutcomeOut`, `OutcomeIn`.

## Tests it adds

- Its rows file for who may do what.
- The owner's endorsement grid: a submission in a known class and line gets exactly its three endorsements; a line not requested gets none; no SIC code gives "could not be evaluated", not an empty set.
- A change needs a reason; the hand-off is logged.
- Outcomes: each rule in the "outcomes and stages" decision of plan section 10; the premium round-trips as a string unchanged.
- A draft endorsement version changes nothing until approved.
- Browser test: adjust, hand off, record quoted then bound.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
