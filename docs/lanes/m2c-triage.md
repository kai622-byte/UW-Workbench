# Lane `m2c-triage`: reasons, tier, hit ratio, the priority score and the ranked queue

| | |
|---|---|
| Branch | `m2c-triage` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m2c`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m2b-rules` and `m2a-clearance`, both merged |
| Its link gets the model key | No |
| Cut line if it must split | (1) rule results as reasons, the tier, the score, the queue, the triage decisions; (2) the hit ratio, re-scoring, the score settings and their approval |

## What the owner will judge

The work queue's "To work" tab is ranked by priority score, each row with its tier; hover on a score and it says why. Open a submission: the overview carries the score, the tier and the reasons in two parts. Appetite and book fit: each requested line as Attractive, Note, Caution or Adverse with the rule and its passage, the commentary for its class, and its profitability tier with the table row. Likelihood to bind: a level, with the broker's record and its counts. An Adverse line shows "suggested: decline this line" and has lowered the score. Give the score a thumbs up or down. A submission whose every line is Undesirable shows "decline suggested" in place of a score; one with no SIC code shows "needs information" and what is missing. Decline one with a reason. As the CUO, change a weight, submit it, approve it as the head of the profit centre, re-score the open submissions and watch the order change.

## The thin slice

- **Triage.** On entering "cleared" (`STAGE_LISTENERS`): run the current appetite version through `m2b-rules`' evaluator, look up each line's tier, compute the hit ratio and the score exactly as contract section 6 and plan section 9b, store the `score`, record `decision_basis`, move to "triaged".
- **The three states.** Scored; needs information; decline suggested (contract sections 5 and 6, decisions P1, P2, P8). Nothing is ever declined by the system.
- **The tier.** Contract decision P22: from the rules that fired, never from the number. Stored on the score, shown beside it everywhere.
- **The Triage topic and its overview card.** The explanation in two parts (contract section 6). Per line: tier, rule in plain words, passage, whether each fact read was proposed or confirmed. The class's commentary and any notes that need a person. The likelihood to bind as a level with what helps and what hurts, and the days to the effective date beside it. Every factor with its value, weight, counts and, when left out, why. Each reason links to its evidence. "How the score is worked out" words the current settings version.
- **Feedback.** The shared feedback control on the score.
- **Hit ratio.** Per broker over 24 months from `outcome`: binds, quotes, the adjusted ratio, the book average, "not enough history" below the minimum. One function, which `m2g-portfolio` reads.
- **The queue.** The contract's code already sorts and filters by score in the queue route. This lane shows it: the score and tier column with the top reasons on hover, "needs information" and "decline suggested" in words instead of a score, priority as the default order of the "To work" tab, the filters by state, tier, line, industry type and renewal. Queue state in the address; saved views come with the shared table component.
- **Decisions.** Move on to review; decline; withdraw; send a "needs information" submission on (manager or CUO, with a reason). `enter_value` gives a person a way to supply a missing value, through the contract's `enter_value` function.
- **Re-running.** When a fact a rule read changes (`FACT_LISTENERS`), re-run under the version the submission was triaged under and store a new score. Re-score one submission or all open ones against the current versions.
- **Score settings.** A panel in the CUO view: the current numbers, a draft the CUO edits, submit; approval through `m2b-rules`. Each score names its settings version.
- **Profitability table.** A panel in the CUO view to read it and load a new one from a file; the load is logged.
- **Seed step.** Loads the synthetic profitability table, creates and approves the first score settings (decision P15) as the two seeded people, then triages the cleared book, moves part of it on to review and declines a few with a reason, all through this lane's own code, so `m2d-risk` and `m2e-handoff` have submissions in review.

## Left for depth

The triage design assistant, a drafted decline letter, assignment rules, the outcome import, hit ratio by industry type, declining one line of a submission. Added on 18 November 2026 (plan Step 5): flags from the playbook in the score and its reasons, including flags a model spotted (design decision 19); a modelled likelihood to bind, fitted at work; the SIC code as a queue column; the structure of the score, after the carrier's discussion.

## Files

| Owns | What for |
|---|---|
| `api/app/triage/` | Tier lookup, hit ratio, score, triage run, re-score |
| `api/app/workflow/triage.py` | `move_to_review`, `send_on_to_review`, `enter_value`, `decline`, `withdraw`, `rescore`; lines in `STAGE_FILES`, `STAGE_LISTENERS`, `FACT_LISTENERS` |
| `api/app/routers/triage.py` | Its routes; one line in `main.py` |
| `api/app/seed/triage.py` | Its seed step |
| `api/tests/access/rows_triage.py`, `api/tests/test_triage*.py`, `api/tests/test_score*.py` | Its tests |
| `web/src/lib/api/triage.ts` | Its calls |
| `web/src/pages/submission/triage.tsx` | The Triage topic and the score card on the overview; lines in `TOPICS` and `OVERVIEW_CARDS` |
| `web/src/pages/cuo/score.tsx`, `web/src/pages/cuo/profitability.tsx` | Its CUO view panels; lines in `CUO_PANELS` |
| `web/src/pages/WorkQueue.tsx` | Passed to this lane by the contract, which has rebuilt it on the shared table component with its tabs: this lane adds the score and tier column, the default order and the filters. The queue route itself stays the contract's |

Uses, does not change: `app/rules/`, `app/approval.py`, `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations.

## Contract it relies on

`score`, `score_settings`, `profitability_row`, `rule_evaluation`, `rule_result`, `outcome` (read), `config_version`, `decision_basis`; `triage:decide`, `triage:rescore`, `triage:send_on`, `fact:review`, `config:read`, `config:edit`; the moves cleared → triaged → in review, and to declined and withdrawn; `ScoreOut`, `ScoreFactorOut`, `ReasonOut`, `HitRatioOut`, `ScoreSettingsOut`, `ScoreSettingsIn`, `ProfitabilityRowOut`, `FeedbackIn`.

## Tests it adds

- Its rows file for who may do what.
- The score from a table of cases: each factor alone; a factor left out and its weight shared; the plan's worked hit-ratio example (23% against 18% scores 60); the cap; the lowest tier among lines; a missing governing state.
- One Undesirable line among others stays ranked, loses points once and makes the tier Adverse; every line Undesirable suggests a decline; no SIC code needs information; N/A moves nothing; a rule's own points are used in place of the default.
- The level of the likelihood to bind at each boundary; the reasons are worded by code and each links to its evidence.
- A changed fact re-runs under the triaged version; re-score moves to the current one.
- Every decision needs its reason and logs it; nothing declines without a person.
- Settings: a draft does not change scores until approved.
- Browser test: the ranked queue, a submission's reasons, a decline.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
