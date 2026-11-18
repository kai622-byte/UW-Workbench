# Lane `m2a-clearance`: match the insured, flag duplicates and competing brokers, mark renewals

| | |
|---|---|
| Branch | `m2a-clearance` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m2a`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | The contract |
| Its link gets the model key | No |
| Cut line if it must split | (1) matching, flags and their resolution; (2) earlier submissions, the renewal mark and the side-by-side values |

## What the owner will judge

Open the clearance queue: submissions waiting on a flag, each beside the submission it clashes with. Resolve one of each kind, with a reason, and see the submission move to cleared or end as blocked. Open a renewal: the file's Renewal topic sets the same insured's earlier values beside the new ones with the differences marked, and the overview says how many values changed. A submission with nothing to flag is cleared with no one touching it.

## The thin slice

- **Matching.** When a submission enters "extracted" (a listener in `STAGE_LISTENERS`), compare its insured with the insureds already known, by tax ID, name and address. An exact tax ID with a matching name is the same insured, recorded as resolved by the system; a near match is a `same_insured` finding for a person. Matching is deterministic code with its reasons in `basis`. No model.
- **Same insured.** Confirming sets `insured.same_as_insured_id`. Nothing is merged and no earlier value is confirmed by it.
- **Duplicate.** The same insured, the same broker, overlapping lines and an effective date within 60 days of an open or recent submission.
- **Competing broker.** The same insured and overlapping lines from a different broker.
- **Resolving.** Carry on; block as a duplicate; or for a competing broker choose which submission proceeds, which ends the other as blocked. Each with a reason, logged. With no flag open the submission moves to "cleared" through `move_stage`.
- **Earlier submissions.** `submission_link` rows for the same insured's submissions from the last three years.
- **Renewal.** Marked when an earlier submission of the same insured ended bound and expires within 60 days of the new effective date; a person can set or clear the mark. The Renewal topic shows each earlier value beside the new one, differences marked, each with its own source. An overview card gives the number of changes and the largest ones, and the Insured topic links to the same insured's other submissions.
- **Re-running.** Matching runs again when the insured's name, tax ID or address changes (`FACT_LISTENERS`), and records `decision_basis` when a submission is cleared.
- **Seed step.** Runs clearance on the seeded book. The generator already plants repeat insureds, a duplicate and a competing broker.

## Added by amendment 1 (contract section 10.2, approved 17 November 2026)

- **Incumbent protection.** A broker other than the incumbent (the broker on the same insured's bound policy expiring within 60 days of the new effective date) gets a competing-broker flag against that policy, shown as "Incumbent protected". A person resolves it; nothing is blocked automatically. The flag between two open submissions says which one is the incumbent's, whoever arrived first.
- **Qualifying submission.** A submission without a named insured, a mailing address, an effective date and stated lines is not cleared: it stays at extracted with the attention item `not_qualifying`, and is cleared when the values arrive. A person may clear it anyway with a reason (`clear_without_minimum`). The clearance queue gains a "Not qualifying" tab.
- **Tests:** a new broker against a bound expiring policy is flagged with the incumbent named; the incumbent arriving second is still the one protected; "Incumbent keeps the account" ends the new broker's submission as blocked; each missing value holds a submission and its arrival clears it; the override needs a reason and is logged; its row in the rows file.

## Left for depth

Sanctions screening, the missing-document check, the drafted email to the broker. From amendment 1 (contract section 10.3): the broker of record letter and its rescission window, the 90-day timing window, the 60-day expiry with escalation and revocation, scope per policy term, wholesale chains, and the clearance settings record. Added on 18 November 2026 (plan Step 5): the broker's office as a record; named insureds read into the match (each organisation under the first named insured).

## Follow-up after the merge (amendment 1, A-C6)

`resolve_clearance` is offered from extracted to in review, not only at extracted: done on branch `m2a-clearance-late-flags` (17 November 2026).

## Files

| Owns | What for |
|---|---|
| `api/app/clearance/` | Matching, findings, resolution, renewals |
| `api/app/workflow/clearance.py` | `resolve_clearance`, `set_renewal`; one line in `STAGE_FILES` and one in `STAGE_LISTENERS` |
| `api/app/routers/clearance.py` | Its routes; one line in `api/app/main.py` |
| `api/app/seed/clearance.py` | Its seed step; one line in `STEPS` |
| `api/tests/access/rows_clearance.py`, `api/tests/test_clearance*.py` | Its tests |
| `web/src/lib/api/clearance.ts` | Its calls; one line in each list of `index.ts` |
| `web/src/pages/submission/clearance.tsx` | The Clearance and Renewal topics and the renewal card on the overview; lines in `TOPICS` and `OVERVIEW_CARDS` |
| `web/src/pages/Clearance.tsx` | The clearance queue, on the shared table component; one route line in `App.tsx`, one entry in the shell's navigation |

Uses, does not change: `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations.

## Contract it relies on

`clearance_finding`, `submission_link`, `insured.same_as_insured_id`, `submission.is_renewal`, `submission.renewal_of_submission_id`, `decision_basis`; `clearance:resolve`; the moves extracted → cleared and extracted → blocked; `ClearanceFindingOut`, `ClearanceResolutionIn`, `SubmissionLinkOut`, `RenewalComparisonOut`.

## Tests it adds

- Its rows file for who may do what.
- Each kind of finding from a constructed pair; no finding for an unrelated insured; a near-miss name goes to a person and is not matched by the system.
- Each resolution and the stage it leads to; the reason is required and logged.
- A submission with no findings is cleared by the system.
- The renewal mark and the differences shown; a changed tax ID re-runs matching.
- Browser test: resolve a competing-broker flag and see both submissions change.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
