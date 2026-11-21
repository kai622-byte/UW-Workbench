# Lane `m5a-clearance`: broker of record letters, the clearance window and expiry, wholesale chains, sanctions screening

| | |
|---|---|
| Branch | `m5a-clearance` (Conductor may prefix it with `kai622-byte/`) |
| Review link | Reviewed on the stack in this workspace (the Run button). `uw-workbench-m5a` only if the owner asks for it (the workflow run by hand on the branch); removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m5-contract`, all three parts merged |
| Its link gets the model key | No |
| Cut line if it must split | (1) clearance settings, scope per term, the 90-day window, expiry, escalation and revocation; (2) broker of record letters and wholesale chains; (3) sanctions screening |

Depth lane of the clearance stage. It owns what `m2a-clearance` owned. Read `docs/contracts/whole-path.md` section 10 (amendment 1, Part B is this lane's) and `docs/contracts/depth.md`. The rescission window is 5 business days, Monday to Friday, with no holiday calendar (the owner, 19 November 2026).

## What the owner will judge

A submission received more than 90 days before its effective date is held as "too early" and says the day its window opens; move "today" to that day and it clears. A cleared submission shows "cleared until" a date 60 days on; a reply from the broker moves the date; move "today" past it with no reply and the file says "clearance lapsed" and no longer blocks another broker. Escalate a clearance kept alive without substance, with a reason; as the CUO, revoke it. On a competing-broker flag against an incumbent, "The new broker proceeds" is offered only after a broker of record letter has been recorded, confirmed as on letterhead and signed, and its five business days have passed without a rescinding letter. The same retailer through a second wholesaler is flagged with the suggestion to block it. A submission whose named insured is close to a name on the synthetic sanctions list shows a possible match; the hand-off is not offered until a person marks it "not a match" or "confirmed match" with a reason.

## What it builds

- **Clearance settings** (B5, A-P7): the record, a panel in the CUO view to change the numbers (`config:edit`, logged, no approval), and every window in the clearance code reading it in place of its constants.
- **Scope per term** (B3, A-P8): a competing broker is a line in common and effective dates within the settings' days of each other.
- **The window and expiry** (B2): the `too_early` flag and its day; `cleared_until` set at clearance and moved by any reply (a follow-up email or a delivery on the submission, through `app.waiting.end_waiting`'s caller in intake: one line); the lapse. A lapsed or revoked submission stays open, says so, stops counting as a clash, and can be cleared again.
- **Escalation and revocation** (B2): `escalate_clearance` and `revoke_clearance` with their reasons; the escalations listed for the roles that hold `clearance:revoke`, in the clearance queue and in their brief.
- **Broker of record letters** (B1): `record_letter` from a document on the file (document type `broker_of_record_letter`), the person confirming letterhead, signer and title; `reject_letter` with the reason; `record_rescission`. `effective_on` is the received date plus the rescission business days, worked out by one function. The letter's lines limit what it displaces. The choices on a flag follow the letter's status; nothing sends an email, and a draft to copy asking for a letter is `m5d-risk`'s template list (ask for the line there if the template is wanted).
- **Wholesale chains** (B4, A-P9): `broker.kind`, `submission.retail_broker_id` read from `broker.retailer`; clearance attaches to the retailer and the insured; `second_wholesaler` flag with its suggestion; a different retailer is a competing broker.
- **Sanctions screening** (DP6): a source `sanctions` in `app/outside/` with a stand-in list at home (synthetic, and labelled so on screen). Run at clearance for the first named insured and every `named_insured` that is not removed, and again when a name changes or one is added. A possible match is an `outside_finding` (`sanctions_match`) with what matched and how closely, and a held attention item. `resolve_sanctions_match` with a reason. While one is open, `hand_off` is not offered (one check, in a function `m2e`'s workflow file calls). A confirmed match stays on the file's header; a person decides what follows. Nothing is blocked, declined or ended by the system.
- **Tick jobs** (one line each in `JOBS`): open the window for held submissions; lapse clearances past `cleared_until`; make a letter effective when its days have passed. Each writes its events and the brief items for the underwriter.
- **The clearance queue**: tabs "Too early", "Escalated" and "Sanctions" beside the existing ones, each with its count.
- **Seed step**: the generator's planted cases run through this lane's code: one too early, one lapsed, a letter pending and one effective, the two wholesale cases, one possible sanctions match.

## Left out

A holiday calendar; screening against a real list (at work, under its licence); matching across carriers.

## Files

Owns what `m2a-clearance` owned (`api/app/clearance/`, `api/app/workflow/clearance.py`, `api/app/routers/clearance.py`, `api/app/seed/clearance.py`, its tests and access rows, `web/src/lib/api/clearance.ts`, `web/src/pages/submission/clearance.tsx`, `web/src/pages/Clearance.tsx`), and adds `api/app/clearance/letters.py`, `window.py`, `wholesale.py`, `settings.py`, `business_days.py`, `api/app/outside/sanctions.py` (one line in `SOURCES`), `web/src/pages/cuo/clearance.tsx` (one line in `CUO_PANELS`).

Uses, does not change: `app/tick/` beyond its lines in `JOBS`, `app/clock.py` (every date through it), `app/waiting.py`, `app/handoff/`, the models, migrations, enums and permissions.

## Contract it relies on

`broker_of_record_letter`, `clearance_settings`, `submission.cleared_until` and the escalation and revocation fields, `broker.kind`, `submission.retail_broker_id`, `clearance_finding` kinds `too_early` and `second_wholesaler`, `named_insured` (read), `outside_data_result` (source `sanctions`), `outside_finding` (kind `sanctions_match` and its resolution); `clearance:resolve`, `clearance:revoke`, `config:edit`; the actions of depth contract section 3 for this lane; event kinds `cleared`, `clearance_lapsed`, `clearance_revoked`, `clearance_flag_opened`, `clearance_flag_resolved`, `sanctions_screened`.

## Tests it adds

- Its access rows; only the two configuration roles revoke.
- Business days: a letter received on a Thursday is effective the next Thursday; weekends are skipped.
- A letter missing letterhead or signature is rejected; a rescinding letter inside the window rescinds; "the new broker proceeds" is refused without an effective letter covering the line.
- The window opens on its day; any reply moves `cleared_until`; a lapse stops the clash and ends nothing.
- The same retailer through a second wholesaler is flagged; a different retailer is a competing broker.
- A possible sanctions match holds the hand-off until resolved; nothing is ended by the system; a changed name screens again.
- Every tick job is safe to run twice.
- Browser test: a letter recorded and made effective by moving the date; an escalation revoked; a sanctions match resolved.

## Report at the end

The local address and what to click (which development user, which submission); screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
