# Lane `m2b-rules`: the rule format, the evaluator, versions and approval

| | |
|---|---|
| Branch | `m2b-rules` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m2b`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | The contract |
| Its link gets the model key | No |
| Cut line if it must split | (1) the rules file, the evaluator and its results; (2) versions, submitting, approval, the rules table and editing a rule by hand, fields the CUO adds. It is expected to split |

This lane is the only owner of rule evaluation and of approval. Every other lane calls it.

## What the owner will judge

Sign in as the CUO and open the CUO view. Load the expected appetite rules file: a draft version appears with its 90 rules in plain words, in their named sets, and its 40 mapping rows. Search the rules table, and see beside each rule how many submissions it fired on. Add a rule of your own by hand ("on property, when a building was built before 1950: Caution"), give it a name, a set and its own points. Confirm them, submit. Sign in as the head of the profit centre: the version waits under Approvals; return it with a comment, see it come back as a draft; submit again and approve it, and it becomes the current version. The CUO cannot approve their own submission. Add a field of your own and see it offered to rules.

## The thin slice

- **The rules file loader** for the workbook format in contract section 5, for both kinds of version. A row that names an unknown field, a comparison the field's type does not take, or a value of the wrong type is refused with the row and the reason; nothing is half-loaded.
- **The evaluator.** `evaluate(db, submission, version, trigger)` writes one `rule_evaluation` and its `rule_result` rows, following contract section 5 exactly: three-valued conditions, the four results, the line a rule is about, repeating records (vehicle groups, liability exposures, locations, buildings, claims) with every record it fired on, "not applicable" for a line the submission does not request, calculated values and their completeness, and for each fact read whether it was proposed or confirmed. It reads values only through the catalogue.
- **Plain wording.** One function words any rule from its data and the catalogue's labels, with the workbench's own words for outcomes (Attractive, Caution, Adverse, Note, Decline suggested). Used wherever a rule is shown.
- **The rules table.** On the shared table component: every rule of a version with its name, set, line, wording, outcome and points; search; filter by set, outcome and line; and for the current version the number of submissions each rule fired on in their current evaluation.
- **A rule by hand.** In a draft, add, edit or remove a rule with a form: name, set, what it applies to, the line, conditions one per row (field, comparison, value, each offered from the catalogue), outcome, message, points. The same validation as the loader. A rule made this way is `manual` and undecided until confirmed, like any other.
- **Versions.** Draft, submitted, approved, superseded, discarded. A draft's rules are decided one at a time or all at once; submitting is refused while any rule, note or uncovered passage is undecided.
- **Approval.** Submit, approve, return with a comment, one `approval` row per round, the list of what waits. The same three functions serve `score_settings` versions (`m2c-triage`) and endorsement versions (`m2e-handoff`).
- **The CUO view shell.** The page, its heading taken from the configuration owner role's title, and a list `CUO_PANELS` that later lanes add to with one line. This lane's panels: appetite rule versions with their rules; added fields; feedback (what people said about scores, summaries and findings, read-only). And the Approvals page.
- **Added fields.** Add, change the label or choices, retire. A field in use by a rule of the current version cannot be retired.
- **Seed step.** Loads the expected appetite rules file as the CUO, submits it, and approves it as the head of the profit centre, through this lane's own functions.

## Left for depth

Counts by outcome over time, test runs against past submissions, comparing two versions side by side, conditions grouped with "any", an expiry date, a priority and a team on a rule, switching a rule off outside a version. Added on 18 November 2026 (plan Step 5): playbook versions and their rule-format flags, run by the same evaluator and approved the same way; hazard and crime grades as fields a rule can test.

## Files

| Owns | What for |
|---|---|
| `api/app/rules/` except `catalogue.py` and `industry.py` | Loader, evaluator, readers of each catalogue field, plain wording, versions |
| `api/app/approval.py` | Submit, approve, return |
| `api/app/routers/config.py` | Versions, rules, approval, added fields; one line in `main.py` |
| `api/app/seed/rules.py` | Its seed step; one line in `STEPS` |
| `api/tests/access/rows_config.py`, `api/tests/test_rules*.py`, `api/tests/test_approval.py` | Its tests |
| `web/src/lib/api/config.ts` | Its calls |
| `web/src/pages/cuo/index.tsx`, `web/src/pages/cuo/rules.tsx`, `web/src/pages/cuo/fields.tsx` | The CUO view shell and this lane's panels |
| `web/src/pages/Approvals.tsx` | What waits for approval |

Uses, does not change: `app/rules/catalogue.py`, `app/rules/industry.py`, `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations.

## Contract it relies on

`config_version`, `approval`, `rule`, `guide_note`, `guide_passage`, `industry_type`, `sic_mapping`, `custom_field`, `rule_evaluation`, `rule_result`, `loss_period`, `vehicle_group`; `config:read`, `config:edit`, `config:approve`; sections 4.4 and 5; `VersionOut`, `ApprovalOut`, `RuleOut`, `RuleIn`, `RuleResultOut`, `EvaluationOut`, `CustomFieldOut`, `CustomFieldIn`.

## Tests it adds

- Its rows file for who may do what.
- A table of rule cases: each comparison on each type; true, false and unknown conditions in every combination; a repeating record; a rule on a line the submission does not request; `is_missing`; a calculated value with incomplete loss history; a claim with no reserved amount.
- The expected appetite rules file run against constructed submissions: a Preferred line, an Undesirable line, N/A, no SIC code, a code not in the mapping.
- The loader refuses each kind of bad row and loads nothing.
- Approval: the submitter cannot approve; a returned version is a draft again; approving supersedes; submitting with an undecided rule is refused.
- Plain wording for each outcome and comparison.
- A rule made by hand is validated like a loaded one; a rule on a building names the building it fired on; a rule's own points are kept.
- The count of submissions a rule fired on.
- Browser test: load, confirm, submit as the CUO; approve as the head of the profit centre.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
