# Lane `m5c-triage`: assignment, dropping a line, playbook flags in the score, the likelihood model, replays, the design assistant

| | |
|---|---|
| Branch | `m5c-triage` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m5c`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m5-contract`, all three parts merged. First of the depth lanes |
| Its link gets the model key | Yes, for the triage design assistant (part 3). The owner adds `m5c` to `REVIEW_MODEL_KEY_LINKS` |
| Cut line if it must split | (1) assignment rules, dropping a line, the queue's new columns, hit ratio by industry type and office; (2) playbook flags in the score, the likelihood model, replays, the weekly memo; (3) the triage design assistant, the queue's board layout and bulk assigning |

Depth lane of the triage stage. It builds on what `m2c-triage` built and owns the same files. Read `docs/contracts/depth.md` whole; where it and `whole-path.md` differ on something it names, it is right.

## What the owner will judge

As the underwriting manager, write two assignment rules; a newly triaged submission is assigned by the first that matches, and its file says which rule. Drop one line of a three-line submission with a reason: the line stays on the file, marked dropped, and the tier, the score and the missing list no longer count it; restore it. The queue shows the SIC code and the broker's office, and the hit ratio is shown by broker, by office and by industry type, each with its counts. A submission with a playbook flag shows it among its reasons, counted once for its passage, and says whether a person has confirmed it. As the CUO, load a fitted likelihood model as a draft, submit it, approve it as the head of the profit centre: the likelihood to bind names the model's version, and with none approved the adjusted ratio stands. Run a draft version of the rules over the closed history and see how the ranking would have differed, without one score changing. Discuss what triage should rest on with the assistant and get a draft of rules and settings, shown with its replay, that goes through the usual confirmation and approval.

## What it builds

- **Assignment rules** (DP7): the manager's ordered list (`assignment_rule`), a panel to keep it (`assignment:manage`), and assignment of an unassigned submission on entering triaged by the first active rule that matches, a team taken in turn. Logged with the rule. A manager reassigns as today. Assigning moves no stage.
- **Dropping a line** (DP10): `drop_line` and `restore_line`, with a reason, recorded in `submission.dropped_lines` and `decision_basis`. A dropped line leaves the tier, the score, the missing list, the endorsement recommendations and the hand-off; when every remaining line is Adverse the "decline suggested" rule applies to what remains. Never the last line: that is a decline.
- **The queue**: columns for the SIC code and the office; the filters to match. Priority order unchanged.
- **Hit ratio** by office and by industry type, each with its own counts and "not enough history" below the minimum. The score still uses the broker's (plan section 9b) until a likelihood model is approved.
- **Playbook flags in the score** (D4, contract section 6): triage runs the current playbook version's rules through the evaluator (`rule_evaluation.kind` `playbook_rules`) and reads the submission's current `spotted_flag` rows; each playbook passage with a fired rule or a recorded or confirmed spotted flag takes the flag's points once. A dismissed flag, or one whose quote was not found, moves nothing. The reasons name the passage and say "not yet confirmed" or "confirmed by". The score names the playbook version.
- **The likelihood model** (D6, DP15): load a fitted model file as a draft `bind_model` version, with what it reads, what it was fitted on and whether that was synthetic; submit and approve through `app.approval`. Scoring from the current approved version, capped as section 9b caps the hit-ratio factor; the reasons list each input and its value. Nothing fits or refits a model in the workbench; a script under `evals/` fits one on the synthetic history to prove the plumbing, and its output is labelled synthetic.
- **Replays**: `replay_run` and `replay_result` for a chosen appetite, playbook, settings or model version over the open book or the closed history; a panel showing how tiers and order would differ, each row opening its submission. A replay is never current and changes no score.
- **Tick jobs** (one line each in `JOBS`): refresh rule results and scores marked stale by a changed fact, under the version the submission was triaged under; weekly, the appetite replay of the current versions over the open book and the calibration memo (`calibration_memo`: how tiers and the likelihood level compared with recorded outcomes, every figure with its counts). The memo is written by code and changes no point and no weight. Both appear in the CUO's brief.
- **The triage design assistant** (plan Step 5): in the CUO view, a thread (`config_thread` on a draft version) where the CUO or the head of the profit centre discusses what triage should rest on and uploads supporting files; the model proposes appetite rules and score settings as a draft, shown with its replay over the closed history. The draft is decided, submitted and approved like any other. The model proposes no new factor and no structure for the score.
- **The queue's board layout and bulk assigning**: a second layout of the same tab by stage, and assigning several chosen rows at once (`submission:assign`). Bulk decline is not built: a decline is one submission and one reason.
- **Seed step**: two assignment rules, the triaged book assigned by them, one submission with a dropped line, one replay.

## Left out

The structure of the score (after the carrier's discussion); fitting a model on real outcomes (at work); conditions grouped with "any" and rules on a share (the rule format is unchanged).

## Files

Owns what `m2c-triage` owned (`api/app/triage/`, `api/app/workflow/triage.py`, `api/app/routers/triage.py`, `api/app/seed/triage.py`, its tests and access rows, `web/src/lib/api/triage.ts`, `web/src/pages/submission/triage.tsx`, `web/src/pages/cuo/score.tsx`, `web/src/pages/cuo/profitability.tsx`, `web/src/pages/WorkQueue.tsx`), and adds `api/app/triage/assignment.py`, `bind_model.py`, `replay.py`, `memo.py`, `assistant.py` with its prompt and version, `web/src/pages/cuo/assignment.tsx`, `likelihood.tsx`, `replay.tsx`, `assistant.tsx` (one line each in `CUO_PANELS`), `evals/uw_evals/fit_bind_model.py`.

Uses, does not change: `app/rules/` (the evaluator), `app/approval.py`, `app/tick/` beyond its lines in `JOBS`, `app/events.py`, the models, migrations, enums and permissions.

## Contract it relies on

`assignment_rule`, `submission.dropped_lines`, `spotted_flag` (read), `bind_model`, `quote_snapshot` (read), `replay_run`, `replay_result`, `calibration_memo`, `score.playbook_version_id`, `score.bind_model_version_id`, `broker_office`; `assignment:manage`, `triage:decide`, `config:edit`, `config:approve`, `config:read`, `submission:assign`; actions `drop_line`, `restore_line`; event kinds `assigned`, `line_dropped`, `scored`.

## Tests it adds

- Its access rows. The first matching rule assigns; a team is taken in turn; an assigned submission is left alone.
- A dropped line leaves tier, score and missing list; restoring brings it back; the last line cannot be dropped; the decision basis flags a later change.
- A playbook passage counts once however many of its rules and spotted flags there are; dismissed and "source not found" flags count for nothing; an unconfirmed flag counts and says so.
- With no approved model the score equals section 9b's; with one, the factor comes from it, capped, and names the version; a draft model changes nothing.
- A replay writes no `score`; the memo's figures equal the counts behind them.
- The assistant's draft cannot be submitted with anything undecided, and nothing it proposes applies before approval (answer-key stand-in; no live model in tests).
- Browser test: an assignment rule assigning, a line dropped and restored, a replay read.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
