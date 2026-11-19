# Lane `m5h-playbook`: the playbook, its rules, and the flags a model spots

| | |
|---|---|
| Branch | `m5h-playbook` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m5h`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m5-contract`, all three parts merged. `m5c-triage` counts the flags this lane writes; either may merge first |
| Its link gets the model key | Yes: drafting from the playbook and reading submissions for its "look for" passages. The owner adds `m5h` to `REVIEW_MODEL_KEY_LINKS` |
| Cut line if it must split | (1) upload, passages, drafting, the walk-through, submit and approve; (2) reading submissions for "look for" passages, the spotted flags and their decisions |

Depth lane of the appetite guide stage. It owns what `m2b-rules` and `m2h-appetite-upload` owned. Read `docs/contracts/depth.md` whole, and plan design decision 19.

## What the owner will judge

In the CUO view, beside the appetite guide, a Playbook panel. Upload the invented playbook: its passages are listed, and the assistant drafts each as one of three things: a rule that fields or grades can decide (for example a flag on a crime grade at a premises), a "look for" that only reading can find, or a note. Walk through them as with the appetite guide, decide each, submit; the head of the profit centre approves. Open the submission whose documents hold the planted passage: the Triage topic shows the flag inside "Written by AI" with the page and the words it rests on, "not yet confirmed"; open its source and the words are highlighted. Confirm it, or dismiss it with a reason. A grade-based flag names the grade and the premises.

## What it builds

- **A playbook version** (`config_version.kind` `playbook`): upload (a PDF or an Excel workbook, as the appetite guide's upload accepts), passages, the comparison with the current version, the walk-through and the chat, all through the code `m2h-appetite-upload` built, taking the kind as an argument instead of assuming the appetite guide. A playbook rule returns `flag` or `comment` only; the loader and the form refuse the rest.
- **Drafting** (a prompt of its own, with its version): for each passage, a rule in the rule format where the catalogue's fields can decide it (grades are rule fields from the contract's Part 3), else a "look for" (`guide_note` with `origin` `look_for`) stating in one sentence what to find, else a note. The CUO decides every one; an undecided passage blocks submitting. Approval through `app.approval`; the submitter cannot approve.
- **Reading for "look for" passages** (a model task `playbook.spot`, with its version): when a submission enters review, and when a document or an outside finding arrives on one in review, the model is given the current playbook version's "look for" passages for the submission's industry type and the submission's documents and outside findings, and returns for each thing found the passage, the page and the exact words. Code checks every quote against its page exactly as `checks.py` checks a value's: a quote that is not there is kept, marked "source not found", and does not count. Each is stored as a `spotted_flag`, `recorded`. The model returns no points, no tier and no advice.
- **Deciding a spotted flag**: `confirm_flag` and `dismiss_flag` (with a reason), in the Triage topic. Either writes the event and re-runs the score through `m5c-triage`'s function (one call; until that lane merges, through `FACT_LISTENERS`).
- **A new version**: spotted flags are tied to the version they were read under and stay with it; a submission is read again under the new version only when a person asks or it is re-scored against current versions.
- **Tick job**: read again submissions in review whose documents changed since their last reading.
- **The drafting and spotting reports** in `evals/`: against the playbook's expected flags file and the planted document, from recordings.
- **Seed step**: loads, confirms, submits and approves the expected playbook as the two seeded people; reads the book in review with the answer-key stand-in's pattern only in tests, and from recordings on a link.

## Left out

A flag that changes a stage or declines (never); points a model sets (never: the flag's points come from the score settings); playbooks per underwriter.

## Files

Owns what `m2b-rules` and `m2h-appetite-upload` owned (`api/app/rules/`, `api/app/approval.py`, `api/app/guide/`, their routers, tests and access rows, `web/src/pages/cuo/rules.tsx`, `guide.tsx`, `walkthrough.tsx`, `chat.tsx`, `web/src/pages/Approvals.tsx`), and adds `api/app/guide/playbook.py`, `api/app/guide/spotting.py`, `api/app/workflow/playbook.py` (`confirm_flag`, `dismiss_flag`; one line in `STAGE_FILES`), `web/src/pages/cuo/playbook.tsx` (one line in `CUO_PANELS`), `web/src/pages/submission/flags.tsx` (a part the Triage topic shows through one line in `web/src/pages/submission/triage.tsx`, agreed with `m5c-triage`), `evals/uw_evals/playbook.py`.

Uses, does not change: `app/intake/checks.py` (its quote check, called), `app/llm.py` beyond registering its two tasks, `app/triage/`, the models, migrations, enums and permissions.

## Contract it relies on

`config_version` (kind `playbook`), `guide_document`, `guide_passage`, `rule`, `guide_note`, `config_thread`, `config_message`, `spotted_flag`, `rule_evaluation` (kind `playbook_rules`), a location's grade fields in the catalogue; `config:edit`, `config:approve`, `config:read`, `fact:review`; actions `confirm_flag`, `dismiss_flag`; event kinds `flag_spotted`, `flag_decided`, `version_submitted`, `version_approved`.

## Tests it adds

- Its access rows. A playbook rule with any outcome but flag or comment is refused. A version with an undecided passage cannot be submitted; the submitter cannot approve.
- A spotted flag whose words are on the page is recorded with its page; one whose words are not is "source not found" and counts for nothing; a tampered model answer that adds points or advice is ignored.
- Confirm and dismiss need `fact:review`; a dismissal needs its reason; both re-run the score.
- A new approved version does not rewrite earlier flags.
- Browser test (no model on the twin): the playbook uploaded and walked through by hand, a seeded spotted flag confirmed.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; the drafting and spotting reports; what Codex found and what was fixed; what was not done.
