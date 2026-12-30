# The whole-path contract

Approved by the owner on 16 November 2026 (every decision below, C1 to C16 and P2 to P31). Written on 16 November 2026 in the first half of Step 2 (plan section 11), and revised the same day after the owner's functional requirements arrived (property back in scope, the submission file, tiers, feedback, the summary; see `docs/screens.md` for the layout of each screen). It fixes the shape of every stage before any lane starts: the decisions, the roles and permissions, the stage and action table, every new record and field, the rule format and the score. After the owner's review an Opus session writes the code described in `docs/lanes/m2-contract.md`, and the lanes then build from the work orders in `docs/lanes/`.

Amendment 1 (section 10, clearance rules) was approved by the owner on 17 November 2026.

This document is the authority for records and fields. Where it and `docs/plan.md` differ on a record or a field, this document is right and the plan is corrected. A lane that finds something missing asks for an amendment here on `main`; it does not work around it.

Words used here: **CUO** is short for the configuration owner role and **head of the profit centre** for the configuration approver role. Both titles are data (section 2). **Line** means a line of business. **Industry type** means the sub-industry in the owner's appetite guide. The workbench's own words for a triage result are **Attractive**, **Caution**, **Adverse** and **Note** (section 6); the owner's grid keeps its own cell words as the text of each passage.

## 1. Decisions

Each row is a decision the lanes build on. "Confirmed" rows carry the owner's answers of 16 November 2026. The "P" rows were proposed as defaults and the owner approved all of them, as written, the same day; the alternative beside each is kept as the record of what was not chosen.

### Confirmed by the owner

| # | Decision | What it means |
|---|---|---|
| C1 | Triage runs on the appetite guide | The underwriting guideline governs referral after rating and is out of scope |
| C2 | No rating inputs | The workbench holds the fields clearance and the appetite guide read. Rating variables are keyed in the rating system from the documents. A reader for them is a later, pluggable capability |
| C3 | Two people for a change to the ranking | The CUO submits a version of the appetite rules, the endorsement rules or the score settings; the head of the profit centre approves or returns it; the person who submitted cannot approve |
| C4 | Titles are data | A role has a fixed key and a title on its record. No screen, message or export spells a title out |
| C5 | Preferred raises the score. Considered is in appetite and leaves the score alone. N/A is shown and has no effect | From the status grid of the owner's appetite guide. On screen a Preferred line is Attractive; Considered and N/A are Notes |
| C6 | Never decline automatically | An Undesirable line is Adverse: flagged with the suggestion to decline that line, and the underwriter decides. The workbench suggests; a person declines. No rule changes a status or sends anything by itself |
| C7 | The appetite guide is the grid only | It tests the SIC code (through the industry type) and the line. No criteria on excess limit, state, limits or vehicles for now |
| C8 | Endorsements are numbers for now | The 15 endorsements are shown as "Endorsement 4". Their titles are proprietary and are loaded as data after the move to work |
| C9 | The appetite guide can be uploaded again | A new upload makes a new draft version. The assistant shows what changed against the current version and walks the CUO through the changes |
| C10 | Carried over from plan section 10 | A rule that cannot be evaluated; incomplete loss history; the version kept on a re-run; clearance flags; outcomes and stages; facts changed after a decision; portfolio in counts. Unchanged, except where a row below says so |
| C11 | Rating, quote options and quote documents stay out | The workbench stops at ready for rating and never rates. The requirements document's last two stages are the long-term picture, possible after the move to work; nothing is planned for them |
| C12 | Property is a fifth line now | Locations, buildings and the statement-of-values reader stay live. The Property column of both grids applies. Property topics and hazard and crime grades are built in the first iteration (`m2i-property`) |
| C13 | The summary written by a model is in the first iteration | At the top of the submission file. Every statement cites the facts behind it, it says what is missing, it is labelled as written by AI, and it takes feedback |
| C14 | Text for the broker waits for the depth pass, and is only ever a draft to copy | Now: a "waiting on broker" status that a follow-up email clears, and a list of missing documents. Amended 17 November 2026: the workbench never sends anything to a broker, even with a person pressing send; in the depth pass it drafts text for a person to copy into their own mail (plan, design decision 17) |
| C15 | The sub-industry names are kept as the owner wrote them | Amended 26 November 2026: the owner renamed the golf type to "Golf Courses & Golf Facilities" (key `golf_courses_golf_facilities`), dropping the programme name it carried. The other names stand as written |
| C16 | Our own words | The workbench borrows what the requirements document asks for, not its wording. Tiers, levels and screen names are those of this contract and `docs/screens.md` |

### Proposed as defaults, approved by the owner (16 November 2026)

| # | Decision | Default | The alternative |
|---|---|---|---|
| P2 | When the whole submission is suggested for decline | When every requested line is Undesirable for its class; since 7 December 2026 a line that is N/A for its class is left out of "every requested line" (the owner; depth contract T11; plan section 14, point 69). With one or more other lines, the submission stays ranked, each Undesirable line lowers the score once and shows "suggested: decline this line" | Any Undesirable line suggests declining the whole submission |
| P3 | Acting on one line | In the first iteration the underwriter sees the suggestion and decides for the submission as a whole (move on, decline, withdraw) and can add a note. Removing one line from a submission waits for the depth pass | Build "drop this line, with a reason" now |
| P4 | Commentary, and no "refer" | Each sub-industry's commentary is shown as a comment on its submissions, with no effect on the score. Rules return decline, flag, prefer or comment. There is no "refer" | Keep a fifth outcome that waits for a manager |
| P5 | Industry type | The sub-industry (15 of them), with its segment (5) above it. The profitability table, endorsement rules and portfolio mix use the same key | |
| P6 | SIC code only | No SIC code, or one that is not in the mapping, means the industry type is missing: the submission shows "needs information" and a person enters or corrects the code. There is no fallback from the NAICS code | Keep a NAICS table, which would have to be invented |
| P7 | The SIC mapping belongs to the appetite guide version | The mapping sheet is part of the guide. A new upload can add a sub-industry or move a code, and that takes effect only when the version is approved | A separate table the CUO edits directly |
| P8 | How appetite moves the score | Each passage whose rules fired counts once: a prefer adds points, a flag or a decline on a line takes points off. In the owner's grid every cell is its own passage, so a submission with more Attractive lines scores higher. Points are stored as positive numbers; the outcome gives the sign. The points are the defaults in the score settings unless the rule carries its own; rules that share a passage must have the same outcome and points | Average over the requested lines, so the number of lines does not matter |
| P9 | State for a line | Each requested line has its own governing state. The profitability table uses it. A missing governing state means "no tier"; the mailing address is not used in its place | The state of the mailing address |
| P10 | Vehicle types and radius are held although no rule uses them | Commercial auto submissions carry groups of vehicles (type, truck size, radius band, count), shown on the submission and available to rules the CUO adds later. A list cannot be added by the CUO, so it is built now | Leave them out until a rule needs them |
| P11 | Fields the CUO can add | One value per submission or per line; values from a person or an outside delivery; the built-in reader does not read them | Fields fixed in code |
| P12 | Endorsement recommendations are rules | Same format, same evaluator, one rule per endorsement recommended. The owner's grid becomes 225 rules by a script | A lookup table of sets |
| P14 | The profitability table | Generated by the synthetic generator: one row per line, state and industry type, tiers 1 (best) to 4, labelled synthetic. The CUO can load another | The owner supplies one |
| P15 | First score settings | Weights 50 appetite, 30 profitability, 20 hit ratio. 10 points per Preferred line, 15 off per Undesirable line. Tier points 90, 65, 40, 15. Hit ratio k = 10, minimum 10 quotes. The CUO changes them and the head of the profit centre approves | The owner names other numbers now |
| P16 | What needs approval | Appetite rules, endorsement rules, score settings. Loads of the profitability table, portfolio targets and added fields are logged without approval | Approval for those too |
| P17 | Who drafts | Only the CUO drafts and submits. The head of the profit centre approves, returns and reads | |
| P18 | What the CUO may do on a submission | Read, assign, add a note, re-score, send a "needs information" submission on. Not the day-to-day decisions (clearance, decline, hand-off) | Everything the manager may do |
| P19 | A confirmed value that did not change | Confirming a proposed value re-runs the rules so reasons show "confirmed", and raises no attention item. Only a changed value raises "this decision may no longer hold" | An attention item on every confirmation |
| P21 | Lane order | `m2c-triage` starts after both `m2b-rules` and `m2a-clearance`; `m2d-risk`, `m2e-handoff` and `m2g-portfolio` start after `m2c-triage`; `m2i-property` after `m2d-risk`. A lane's link has nothing to show until the stage before it exists | |
| P22 | The tier | Set by the rules that fired, not by a score cut-off: Adverse if a decline rule fired on any line, else Caution if a flag fired, else Attractive if a prefer fired, else none. Each line shows its own. The score is a separate number | A tier from score bands |
| P23 | Likelihood to bind | Shown as a level (low, below average, average, above average, high) from the hit-ratio factor, with what helps and what hurts. Days to the effective date are shown beside it and can be tested by a rule, and are not part of the score | Score the days to the effective date as well |
| P24 | Queue tabs | Arriving, To work, In review, Waiting on broker, Ready for rating, Quoted, Bound, Closed, each with a live count | Stages only |
| P25 | Feedback | Thumbs up or down, with an optional comment, on a score, on the summary and on an outside finding. Stored with who and when, for the CUO to read. It changes nothing by itself | Leave for depth |
| P26 | Excluding a claim | A person may exclude a claim from the loss history with a reason, or add one by hand. Excluded claims stay visible and leave the calculated values | Correct values only |
| P27 | Points on a rule | A rule may carry its own points in place of the default for its outcome. Rules have a name and belong to a named set | Points per outcome only |
| P28 | Hazard and crime grades | A grade per location for six perils and three kinds of crime, from a second outside source that is a deterministic stand-in at home, labelled synthetic. The per-premises profile of class-specific attributes waits for real sources | Leave grades for depth |
| P29 | When the summary is written | When a submission enters review and when a person asks again. A value that changes afterwards marks the summary as written before the change; it is not rewritten silently. A sentence whose citation does not resolve is not shown | Only on request |
| P30 | Two shared routes in the contract's code | Saved views and feedback are used by several lanes, so the contract's code builds their routes once. Every other route arrives with its lane | A lane owns each |
| P31 | Total insured value | A building's total is known only when its building, contents and business income values are all given (a value of zero counts as given). Otherwise the total is unknown, and the screen shows the sum of what is given as "at least". A submission's total is unknown if any building's is, shown the same way. Never a sum that treats a missing value as zero | Sum whatever is given |

## 2. Roles and permissions

Titles are held on the role record (`role.name`) and may change. Keys are fixed.

| Key | Title at home | Short |
|---|---|---|
| `underwriter` | Underwriter | UW |
| `underwriting_assistant` | Underwriting assistant | UA |
| `underwriting_manager` | Underwriting manager | MGR |
| `pricing_actuary` | Pricing actuary | ACT |
| `administrator` | Administrator | ADM |
| `configuration_owner` (new) | Chief underwriting officer | CUO |
| `configuration_approver` (new) | Head of the profit centre | HPC |

Authority limits (`authority_limit`) stay as built and are unused.

Permissions, declared in `app/auth/permissions.py` by the contract's code. A lane uses them and adds none.

| Permission | Allows | UW | UA | MGR | ACT | ADM | CUO | HPC |
|---|---|---|---|---|---|---|---|---|
| `submission:read` | Read the queue and any submission | yes | yes | yes | yes | yes | yes | yes |
| `submission:assign` | Assign to any underwriter | | | yes | | | yes | |
| `submission:claim` | Assign to yourself | yes | | | | | | |
| `submission:note` | Add a note | yes | yes | yes | | | yes | |
| `user:read` | The user list | | | yes | | yes | yes | |
| `intake:manage` | Upload emails, resolve the intake queue, re-read documents, add a broker with its office to the list (plan section 14, point 58) | yes | yes | yes | | | | |
| `fact:review` | Confirm, correct or enter a value | yes | yes | yes | | | | |
| `intake:delete_any` | Delete any received email | | | yes | | | | |
| `broker:remove` (added 27 November 2026 on the owner's ruling; plan section 14, point 61) | Remove a broker that nothing refers to (no submission, open or closed, broker of record letter, follow-up or assignment rule names it, its offices or its contacts) from the list of brokers, with its offices and contacts; logged with a reason | | | | | | yes | yes |
| `clearance:resolve` (new) | Resolve a clearance flag; set or clear the renewal mark | yes | yes | yes | | | | |
| `triage:decide` (new) | Start risk review (move on to review), decline, withdraw | yes | | yes | | | | |
| `triage:rescore` (new) | Re-score one submission or all open ones | | | yes | | | yes | |
| `triage:send_on` (new) | Send a "needs information" submission on, with a reason | | | yes | | | yes | |
| `outside_data:request` (new) | Ask an outside data source; refresh; hide or show a finding | yes | yes | yes | | | | |
| `summary:write` (new) | Have the summary written again | yes | yes | yes | | | | |
| `feedback:give` (new) | Thumbs up or down on a score, a summary or a finding | yes | yes | yes | | | yes | |
| `handoff:decide` (new) | Adjust endorsements; hand off ready for rating | yes | | yes | | | | |
| `outcome:record` (new) | Record quoted, bound, lost or withdrawn | yes | yes | yes | | | | |
| `config:read` (new) | Read the CUO view: rules, versions, settings, tables | | | yes | yes | | yes | yes |
| `config:edit` (new) | Draft, upload, decide rules, add fields, load tables, set targets, submit | | | | | | yes | |
| `config:approve` (new) | Approve or return a submitted version | | | | | | | yes |
| `ingestion:manage` (new) | Senders and their keys | | | | | yes | | |
| `portfolio:read` (new) | The portfolio view | | | yes | yes | | yes | yes |

The delivery route (`POST /api/ingestion/deliveries`) takes no session. It is signed with the sender's key. Saved views belong to the person who made them and need only a session.

## 3. Stages and the stage and action table

Stages after the contract: received, extracted, cleared, triaged, in review, ready for rating; endings blocked, declined, withdrawn, lost, bound. "Rated" and "quoted" are retired; the migration turns any row in either into "ready for rating".

Every stage change goes through one function the contract's code adds, `app.workflow.moves.move_stage`, which sets the stage and logs it in the caller's transaction. Once that transaction has committed, each lane listed in `STAGE_LISTENERS` (one line per lane) is run for the submission in its own session, the way intake's background work runs today. A listener must be safe to run again and do only what is missing, like `process_email`; one that fails leaves the submission where it was, with an attention item saying what failed. The seed switches listeners off and runs each stage's own step instead, in a fixed order of `STEPS`: intake, history (the closed history, the contract's own), rules, ingestion, clearance, triage, risk, property, hand-off, portfolio. Each step does all of its stage's work on the seeded book, as its listener would have (the risk step writes summaries, the hand-off step recommends endorsements). That is how one stage starts the next without a lane editing another lane's file.

A person's confirmed or corrected value is scored in the request itself, in a savepoint. A successful score removes that review’s queued scoring work. If scoring fails, the listener tries once more after the commit.

Each row is one action or move, who may do it and the lane that builds it. Actions in the first table appear in a submission's `allowed_actions`. Nothing appears until its lane has merged.

| Action | Label | While | Moves to | Permission | Needs a person | Lane |
|---|---|---|---|---|---|---|
| (system) | Run clearance | entering extracted | cleared, when no flag is open | | no | `m2a-clearance` |
| `resolve_clearance` | Resolve clearance flag | extracted to in review, with an open flag (amendment 1, A-C6: a flag found after clearance is resolved where the submission stands) | from extracted, cleared when the last flag is resolved "carry on" or "this one proceeds"; from any of these stages, blocked for "duplicate" or "the other proceeds" | `clearance:resolve` | yes | `m2a-clearance` |
| `set_renewal` | Mark or unmark as a renewal | extracted to in review | | `clearance:resolve` | yes | `m2a-clearance` |
| (system) | Triage: rules, tier, hit ratio, score | entering cleared | triaged | | no | `m2c-triage` |
| `move_to_review` | Start risk review (move on to review) | triaged, scored or decline suggested | in review | `triage:decide` | yes | `m2c-triage` |
| `send_on_to_review` | Send on to review without the missing information | triaged, needs information | in review | `triage:send_on` | yes | `m2c-triage` |
| `enter_value` | Enter a missing value | triaged, in review | | `fact:review` | yes | `m2c-triage` |
| `decline` | Decline | triaged, in review | declined | `triage:decide` | yes | `m2c-triage` |
| `withdraw` | Withdraw | received to in review | withdrawn | `triage:decide` | yes | `m2c-triage` |
| `rescore` | Re-score against the current versions | triaged, in review | | `triage:rescore` | no | `m2c-triage` |
| `request_outside_data` | Look up workplace safety history; refresh it | in review | | `outside_data:request` | yes | `m2d-risk` |
| `hide_finding` | Hide or show an outside finding, with a reason | in review | | `outside_data:request` | yes | `m2d-risk` |
| `mark_waiting`, `mark_replied` | Mark as waiting on the broker; mark as replied | extracted to ready for rating | | `submission:note` | yes; a follow-up email also marks it replied | `m2d-risk` |
| `exclude_claim` | Exclude a claim from the loss history, or include it again, with a reason | extracted to in review | | `fact:review` | yes | `m2d-risk` |
| `add_claim` | Add a claim by hand | extracted to in review | | `fact:review` | yes | `m2d-risk` |
| (system) | Write the summary | entering in review | | | no | `m2d-risk` |
| `write_summary` | Write the summary again | in review | | `summary:write` | yes | `m2d-risk` |
| `request_location_grades` | Look up hazard and crime grades for the locations; refresh them | in review | | `outside_data:request` | yes | `m2i-property` |
| (system) | Recommend endorsements | entering in review | | | no | `m2e-handoff` |
| `adjust_endorsements` | Add or remove an endorsement, with a reason | in review | | `handoff:decide` | yes | `m2e-handoff` |
| `hand_off` | Hand off ready for rating | in review | ready for rating | `handoff:decide` | yes | `m2e-handoff` |
| `record_outcome` | Record quoted, bound, lost or withdrawn | ready for rating | bound, lost or withdrawn; quoted stays | `outcome:record` | yes | `m2e-handoff` |

Decline, withdraw, send on, adjust and resolve all take a reason, which is logged.

Actions that are not on a submission (routes with a permission, each with a row in the lane's access file):

| Action | Permission | Lane |
|---|---|---|
| Read versions, rules, results of a load | `config:read` | `m2b-rules` |
| Load a rules file as a draft version (appetite or endorsement); discard a draft | `config:edit` | `m2b-rules` |
| Submit a draft version for approval | `config:edit` | `m2b-rules` |
| Approve or return a submitted version; the list of what waits | `config:approve` | `m2b-rules` |
| Add, change or retire an added field | `config:edit` | `m2b-rules` |
| Add, edit or remove a rule by hand in a draft | `config:edit` | `m2b-rules` |
| Draft a rule from a plain instruction in the chat | `config:edit` | `m2h-appetite-upload` |
| Give feedback; read it | `feedback:give`; `config:read` | The contract's code (P30); the Feedback panel of the CUO view is `m2b-rules`' |
| Save, list and delete your own views of a table | signed in | The contract's code (P30) |
| Upload an appetite guide; draft; decide each rule, note and passage; the walk-through; the chat | `config:edit` | `m2h-appetite-upload` |
| Edit a draft of the score settings; load the profitability table | `config:edit` | `m2c-triage` |
| Re-score all open submissions | `triage:rescore` | `m2c-triage` |
| Load the endorsement rules file | `config:edit` | `m2e-handoff` (through `m2b-rules`' loader) |
| Create a sender, issue or revoke its key, list deliveries | `ingestion:manage` | `m2f-ingestion` |
| Deliver a submission | the sender's key | `m2f-ingestion` |
| Read the portfolio view | `portfolio:read` | `m2g-portfolio` |
| Set portfolio targets | `config:edit` | `m2g-portfolio` |

## 4. Data dictionary

Conventions, as built: every table has `id`, a non-null `organisation_id` and timestamps; fixed vocabularies are text with a CHECK constraint; money is `Numeric(16, 2)`; JSON columns are `JSONB`. Every value a person or a source supplies has a fact beside it. "→" marks a foreign key.

### 4.1 Changes to records that exist

| Record | Change |
|---|---|
| `Line` vocabulary | Adds `commercial_auto`, `workers_compensation`, `excess`. `property` stays and is in scope: five lines |
| `Stage` vocabulary | Adds `ready_for_rating`. Removes `rated` and `quoted` |
| `RoleKey` vocabulary | Adds `configuration_owner`, `configuration_approver` |
| `FactSource` vocabulary | Adds `delivery`: a value an outside product delivered |
| `insured` | `sic_code` (text, 4): the code as given. `same_as_insured_id` → insured: set at clearance when this record is found to be an insured the workbench already knows; empty on the first record of an insured |
| `submission` | `is_renewal` (yes/no, default no). `renewal_of_submission_id` → submission. `custom_values` (JSON): current values of the fields the CUO added. `waiting_on_broker_since` (a time, empty when not waiting) and `waiting_reason`. `requested_coverage` gains a block per new line and a governing state for every line (4.3) |
| `fact` | `delivery_id` → ingestion_delivery. The "source is complete" rule gains: a delivery fact names its delivery and the product |
| `document` | `delivery_id` → ingestion_delivery, for a file a delivery carried |
| `loss` | `paid` and `reserved` may be empty, with no default: an amount the loss run did not give is missing, not zero. `line` takes the new lines. `excluded` (yes/no, default no), `excluded_reason`, `excluded_by_user_id` →, `excluded_at`: a claim a person has taken out of the loss history; it stays on screen, marked, and leaves the calculated values. Excluding or including a claim writes a fact for `excluded` naming the person, so it goes through `fact_changed` and its listeners like any other changed value: rules re-run, decisions are flagged, summaries are marked stale |
| `location`, `building` | No change to their columns. They are records a rule can test (4.4), and `location` gains grades from outside data (`location_grade`, 4.2) |
| `role` | No change: `name` is already the title. The seed gives the two new roles their titles and one user each |

### 4.2 New records

**Industry**

| Record | Fields | Notes |
|---|---|---|
| `industry_type` | `version_id` → config_version; `key` (text, from the name); `name`; `segment` | One row per sub-industry in an appetite version. Other records refer to an industry type by `key`, so a row in the profitability table still matches after a new version |
| `sic_mapping` | `version_id` → config_version; `sic_code` (text, 4); `description`; `industry_type_key` | One row per code. A submission's industry type is found from the insured's SIC code through the mapping of the appetite version it is triaged under |

**Triage fields of the commercial auto line**

| Record | Fields | Notes |
|---|---|---|
| `vehicle_group` | `submission_id` →; `vehicle_type`; `truck_size` (trucks only); `radius`; `count` | One row per kind of vehicle on the submission. `vehicle_type`: `trucks_tractors_trailers`, `private_passenger`, `public`, `special`, `dealers_garages`. `truck_size`: `light`, `medium`, `heavy`, `extra_heavy`. `radius`: `local`, `intermediate`, `long_distance`. Labels only: no bureau codes, weights or distances |

**Loss history**

| Record | Fields | Notes |
|---|---|---|
| `loss_period` | `submission_id` →; `line`; `period_start`; `period_end`; `carrier` | A policy period a loss run covers, whether or not it had claims. It is what lets the workbench tell "no claims that year" from "no loss run for that year" |

**Versions and approval** (used by the appetite rules, the endorsement rules and the score settings)

| Record | Fields | Notes |
|---|---|---|
| `config_version` | `kind` (`appetite_rules`, `endorsement_rules`, `score_settings`); `number` (1, 2, … per kind); `status` (`draft`, `submitted`, `approved`, `superseded`, `discarded`); `origin` (`upload`, `rules_file`, `manual`, `seed`); `based_on_version_id` →; `created_by_user_id` →; `approved_at` | At most one `approved` version per kind: it is the current one. Approving a version supersedes the one before. A returned version goes back to `draft` |
| `approval` | `version_id` →; `round`; `submitted_by_user_id` →; `submitted_at`; `submitter_note`; `decision` (`pending`, `approved`, `returned`); `decided_by_user_id` →; `decided_at`; `comment` | One row each time a version is submitted. Submit, Approve and Return lock the version first. Approve and Return send the displayed round. If it is missing or no longer pending, the API returns 409 and asks the person to reload without recording a decision. The database refuses a row where the person deciding is the person who submitted. What waits for approval is the rows still `pending` |

**The appetite guide and its rules**

| Record | Fields | Notes |
|---|---|---|
| `guide_document` | `version_id` →; `filename`; `content_type`; `storage_key`; `size_bytes`; `sha256`; `page_count`; `uploaded_by_user_id` → | The uploaded file, stored once and never changed. An Excel file's "pages" are its sheets |
| `guide_passage` | `version_id` →; `document_id` →; `ordinal`; `kind` (`sentence`, `list_item`, `table_cell`, `heading`); `page`; `locator` (for a cell: `Sheet!E6`); `text`; `context` (the row and column headings of a cell); `disposition` (`undecided`, `no_rule_needed`); `disposition_by_user_id` →; `disposition_at` | Each statement in the guide. In the owner's grid each status cell and each commentary cell is a passage. A passage is covered by a rule, covered by a note, or not covered; a passage that is not covered must be marked "no rule needed" by the CUO before the version can be submitted |
| `rule` | `version_id` →; `passage_id` → (empty for a rule loaded without a document); `ordinal`; `applies_to` (`submission`, `line`, `vehicle_group`, `liability_exposure`, `location`, `building`, `claim`); `line` (for a rule on a line: which line it is about, or empty for every requested line); `conditions` (JSON list, section 5); `outcome` (`decline`, `flag`, `prefer`, `comment`, `recommend`); `message`; `name`; `rule_set` (the named set it is listed under, for example "Appetite grid"); `points` (may be empty: this rule's own points in place of the default for its outcome); `endorsement_id` → (for `recommend`); `origin` (`drafted`, `clarified`, `loaded`, `manual`, `carried`); `carried_from_rule_id` →; `source_message_id` →; `drafting` (JSON: model and prompt version); `decision` (`undecided`, `confirmed`, `rejected`); `edited` (yes/no); `decided_by_user_id` →; `decided_at` | An appetite version holds decline, flag, prefer and comment rules; an endorsement version holds recommend rules. A rule in a loaded rules file arrives `undecided` like a drafted one. `carried` marks a rule unchanged from the current version, already confirmed there |
| `guide_note` | `version_id` →; `passage_id` →; `text`; `origin`; `source_message_id` →; `decision`; `decided_by_user_id` →; `decided_at` | A statement no rule can express. Shown on every submission as "Needs review" |
| `config_thread` | `version_id` → (one per version) | The conversation on a draft. Kept with the version it led to |
| `config_message` | `thread_id` →; `ordinal`; `author` (`model`, `user`); `user_id` →; `body`; `passage_ids` (JSON); `proposed` (JSON: the rules, notes and fields this message created or changed); `model`; `prompt_version` | A thread belongs to a version of any kind, so the later triage design assistant can use the same records |
| `custom_field` | `key`; `label`; `type` (`text`, `number`, `money`, `yes_no`, `date`, `choice`); `choices` (JSON); `scope` (`submission`, `line`); `line` (when the field belongs to one line only); `status` (`proposed`, `active`, `retired`); `origin` (`manual`, `model`); `proposed_in_version_id` →; `source_message_id` →; `created_by_user_id` → | A field the CUO added, or one the model proposed in a draft and the CUO has yet to confirm. A draft's rules are checked and worded against the catalogue plus that draft's proposed fields; only active fields are ever evaluated; a version cannot be submitted while one of its rules tests a field that is not active. Its value on a submission is held in `submission.custom_values` with a fact beside it, as for any other field |

**Endorsements**

| Record | Fields | Notes |
|---|---|---|
| `endorsement` | `code` (text: "1" to "15" at home); `title` (may be empty); `description` (may be empty) | The catalogue. With no title it is shown as "Endorsement 4". Titles are loaded at work |
| `endorsement_selection` | `submission_id` →; `line`; `endorsement_id` →; `recommended` (yes/no); `rule_result_id` →; `selected` (yes/no); `change_reason`; `changed_by_user_id` →; `changed_at` | One row per endorsement recommended for or added to a line of a submission. It starts with `selected` equal to `recommended`. A change needs a reason |

**Rule results**

| Record | Fields | Notes |
|---|---|---|
| `rule_evaluation` | `submission_id` →; `version_id` →; `kind` (`appetite_rules`, `endorsement_rules`); `trigger` (`triage`, `fact_changed`, `rescore`, `review_started`); `triggered_by_user_id` →; `ran_at`; `is_current` | One run of a version's rules on a submission. Earlier runs are kept |
| `rule_result` | `evaluation_id` →; `rule_id` →; `result` (`fired`, `did_not_fire`, `could_not_evaluate`, `not_applicable`); `subjects` (JSON: every record it fired on, each with its kind, id, label such as "General liability", and line); `missing_fields` (JSON); `facts_read` (JSON: each fact read and whether it was proposed or confirmed) | One row per rule per run |

**Triage**

| Record | Fields | Notes |
|---|---|---|
| `profitability_load` | `filename`; `loaded_by_user_id` → (empty for the seed); `synthetic` (yes/no); `row_count`; `is_current` | One load of the table. The current load's rows are the table; the screen says whether it is synthetic |
| `profitability_row` | `load_id` →; `line`; `state`; `industry_type_key`; `tier` (text); `note` | A lookup: a tier label and a note. Never a premium |
| `score_settings` | `version_id` → (one per version); `weight_appetite`; `weight_profitability`; `weight_hit_ratio`; `points_prefer`; `points_flag`; `tier_points` (JSON: tier → points); `hit_ratio_k`; `hit_ratio_min_quotes` | The numbers the CUO sets (section 6) |
| `score` | `submission_id` →; `evaluation_id` →; `settings_version_id` →; `state` (`scored`, `needs_information`, `decline_suggested`); `value` (0 to 100, empty unless scored); `tier` (`attractive`, `caution`, `adverse`, `none`); `factors` (JSON, section 6); `computed_at`; `is_current` | Every score names the appetite version (through its evaluation) and the settings version it used. Earlier scores are kept |

**Clearance**

| Record | Fields | Notes |
|---|---|---|
| `clearance_finding` | `submission_id` →; `kind` (`same_insured`, `duplicate`, `competing_broker`); `other_submission_id` →; `other_insured_id` →; `basis` (JSON: what matched and how closely); `status` (`open`, `resolved`); `resolution` (`same_insured`, `not_the_same`, `carry_on`, `blocked_as_duplicate`, `this_one_proceeds`, `the_other_proceeds`); `reason`; `resolved_by_user_id` → (empty when the system resolved it); `resolved_at` | What clearance found and how it was resolved |
| `submission_link` | `submission_id` →; `earlier_submission_id` →; `relation` (`same_insured`) | The same insured's submissions from the last three years. The renewal mark itself is on the submission |

**Hand-off, outcomes, outside data, the summary**

| Record | Fields | Notes |
|---|---|---|
| `outcome` | `submission_id` →; `kind` (`quoted`, `bound`, `lost`, `withdrawn`); `occurred_on`; `premium` (may be empty); `source` (`person`, `import`, `synthetic_history`); `recorded_by_user_id` →; `note` | At most one quoted outcome and one ending per submission. A premium is stored only here, exactly as reported. The hand-off itself is a stage change in the activity log and needs no record |
| `outside_data_result` | `submission_id` →; `insured_id` →; `source` (`workplace_safety`); `connector`; `connector_version`; `requested_by_user_id` →; `requested_at`; `status` (`returned`, `no_match`, `failed`); `payload` (JSON: the answer as received); `synthetic` (yes/no) | One answer from an outside source, with when it was fetched. `source` is `workplace_safety` or `location_grades`, both in the vocabulary from the contract's migration. Sources are registered in `app/outside/__init__.py`, written by the contract's code with a `SOURCES` list a lane adds to with one line; `m2d-risk` and `m2i-property` each own their source's module under `app/outside/`. At home each source is a stand-in and every result is marked synthetic |
| `outside_finding` | `result_id` →; `kind` (for workplace safety: `inspection`); `occurred_on`; `summary`; `details` (JSON: for an inspection, its kind, violations and penalties); `source_reference`; `matched_name`; `matched_is_insured` (yes/no); `hidden` (yes/no); `hidden_reason`; `hidden_by_user_id` → | One thing an outside source reported, with where it came from and which name it was matched to. A person can hide one that is not about this insured |
| `location_grade` | `location_id` →; `result_id` →; `kind` (`hazard`, `crime`); `subject` (hazard: `flood`, `hail`, `lightning`, `tornado`, `storm_surge`, `earthquake`; crime: `burglary`, `theft`, `vandalism`); `grade` (`very_low`, `low`, `moderate`, `high`, `very_high`) | A grade for one location from the `location_grades` source. Synthetic at home |
| `submission_summary` | `submission_id` →; `sections` (JSON: an opening, then exposure, financials, claims and flags for each line; each sentence with the facts, rule results, claims or findings it cites; and what is missing); `model`; `prompt_version`; `written_at`; `requested_by_user_id` → (empty when the system asked); `is_current`; `stale_since` (set when a cited value changes) | The summary written by a model. A sentence with no citation that resolves is not stored. Earlier summaries are kept |

**Ingestion**

| Record | Fields | Notes |
|---|---|---|
| `ingestion_sender` | `name`; `product`; `key_prefix`; `key_hash`; `active`; `created_by_user_id` →; `last_delivery_at` | Who may deliver. The key is shown once and stored only as a hash |
| `ingestion_delivery` | `sender_id` →; `external_id` (the sender's own reference; a repeat is not taken in twice); `product`; `product_version`; `received_at`; `storage_key`; `sha256`; `status` (`received`, `processed`, `rejected`, `failed`); `findings` (JSON); `error`; `value_count`; `submission_id` → | Each delivery as received, stored unchanged |

**Portfolio**

| Record | Fields | Notes |
|---|---|---|
| `portfolio_target` | `year`; `dimension` (`line`, `industry_type`, `state`); `key`; `measure` (`submissions`, `bound`); `target` (a count) | Targets in counts |

**Shared by several screens**

| Record | Fields | Notes |
|---|---|---|
| `feedback` | `user_id` →; `subject_type` (`score`, `summary`, `finding`); `subject_id`; `submission_id` →; `verdict` (`up`, `down`); `comment` | One per person and subject; giving it again replaces it. Read by the CUO. It changes no score and no rule |
| `saved_view` | `user_id` →; `screen` (for example `queue`, `portfolio`); `name`; `state` (JSON: the filters, sort and columns, as the screen's address carries them) | A person's named view of a table |

**Decisions and the facts they rested on**

| Record | Fields | Notes |
|---|---|---|
| `decision_basis` | `submission_id` →; `decision` (`clearance`, `triage`, `endorsement_selection`, `hand_off`); `decided_at`; `decided_by_user_id` →; `facts` (JSON: each field read and its value then); `current` (yes/no) | Written by a lane when its decision completes. When one of those values later changes, the contract's code adds an attention item to the submission naming the decision. Nothing is reversed |

### 4.3 The field schema

Additions to `app/extraction/fields.py`, the one list the reader, deliveries, checks, facts and the review screen share. Paths are as a provider or a delivery names them.

| Path | Type | Label | Arrives |
|---|---|---|---|
| `insured.sic_code` | text | SIC code | Built-in reader (application); delivery; a person |
| `submission.lines` | lines | Lines requested | Now also commercial auto, workers compensation, excess |
| `coverage.general_liability.governing_state` | text | Governing state | Built-in reader; delivery; a person |
| `coverage.commercial_auto.governing_state` | text | Governing state | Delivery; a person |
| `coverage.commercial_auto.liability_limit` | money | Liability limit requested | Delivery; a person |
| `coverage.workers_compensation.governing_state` | text | Governing state | Delivery; a person |
| `coverage.workers_compensation.employers_liability_limit` | money | Employers liability limit requested | Delivery; a person |
| `coverage.excess.governing_state` | text | Governing state | Built-in reader; delivery; a person |
| `coverage.property.governing_state` | text | Governing state | Built-in reader; delivery; a person |
| `coverage.excess.limit` | money | Excess limit requested | Built-in reader; delivery; a person. A value puts the excess line on the submission |
| `vehicles[i].vehicle_type`, `.truck_size`, `.radius`, `.count` | choice, choice, choice, integer | Vehicles | Delivery; a person |
| `loss_periods[i].line`, `.period_start`, `.period_end`, `.carrier` | choice, date, date, text | Policy period covered | Built-in reader (loss run); delivery |
| `custom.<key>` and `custom.<line>.<key>` | as the field says | The field's label | Delivery; a person |

The built-in reader's prompts change for the application (SIC code, governing state, excess) and the loss run (periods covered), each with a new prompt version. The synthetic application and loss run show the new values.

### 4.4 The fields a rule can test

One catalogue, `app/rules/catalogue.py`, written by the contract's code as declarations only. The evaluator, the rules-file loader, the drafting prompt and the plain wording of a rule all read it. Active added fields join it at run time.

| Rule applies to | Fields |
|---|---|
| The submission | `industry_type`, `industry_segment`, `sic_code`, `insured_state` (mailing address), `year_established`, `years_in_business`, `annual_revenue`, `annual_payroll`, `employees`, `is_renewal`, `broker`, `producer`, `days_to_effective_date`, `total_insured_value`, `claims_5y_count`, `incurred_5y_total`, and added fields on the submission |
| A requested line | `governing_state`, `limit_requested` (general liability: each occurrence; commercial auto: liability limit; workers compensation: employers liability limit; excess: the excess limit), `general_aggregate` (general liability), `claims_5y_count` and `incurred_5y_total` for that line, and added fields on a line |
| A vehicle group | `vehicle_type`, `truck_size`, `radius`, `count` |
| A liability exposure | `class_code`, `exposure_basis`, `exposure_amount` |
| A location | `state`, `city`, `county` |
| A building | `construction_type`, `occupancy`, `year_built`, `stories`, `square_feet`, `protection_class`, `sprinklered`, `building_value`, `contents_value`, `business_income_value`, `total_insured_value` |
| A claim | `line`, `status`, `date_of_loss`, `paid`, `reserved`, `incurred` |

A field of a requested line exists only for the lines named beside it: `limit_requested` for general liability, commercial auto, workers compensation and excess; `general_aggregate` for general liability; `governing_state` and the two claim values for every line. A rule naming a line may test only that line's fields, and the loader refuses any other combination. A rule on every requested line may test only fields every line has.

A rule on a line, a vehicle group, an exposure or a claim can also test the submission's fields. That is how one cell of the grid is written: it applies to the general liability line, and its condition is "industry type equals HVAC". Which line a rule is about is part of the rule, not a condition, so the evaluator can tell "this line is not requested" (not applicable) from "the condition is false" (did not fire). A rule on a vehicle group belongs to the commercial auto line, one on a liability exposure to the general liability line, and one on a location or a building to the property line, in the same way. A rule on a building names the building it fired on, so the reasons can say where on the schedule a condition was met. Grades from outside data are not rule fields in the first iteration.

## 5. The rule format

**Amended by depth contract section 20** (the owner, 26 November 2026). An appetite rule returns `prefer`, `consider`, `na`, `decline` or `comment`, and no points; `flag` is a playbook rule's alone. The grid's Considered is `consider` and its N/A is `na`, not two comments told apart by their message, and on screen the four are Preferred, Considered, N/A and Undesirable. What follows stands where section 20 does not say otherwise.

A rule is data: no code and no expressions.

- **Conditions.** A list; all must hold, on the same record. Each is a field from the catalogue, a comparison and a value: `{"field": "industry_type", "is": "equals", "value": "hvac"}`. Comparisons: `equals`, `is_not`, `is_one_of`, `is_not_one_of`, `greater_than`, `less_than`, `is_missing`. Text and choices take the first four and `is_missing`; numbers, money and dates take `equals`, `is_not`, `greater_than`, `less_than` and `is_missing`. There is no "or": that is two rules sharing a passage.
- **Outcome.** `decline`, `flag`, `prefer` or `comment` for an appetite rule, each with a message; `recommend` with an endorsement and a reason for an endorsement rule.
- **Results.** Each condition is true, false or unknown (its field should be there and is not). On one record: any condition false, the rule did not fire; all true, it fired; otherwise it could not be evaluated, and it lists the missing fields. Over repeating records: fired if it fired on any record, and the reason names that record; otherwise could not be evaluated if it could not be on any; otherwise did not fire. A rule about a line the submission does not request is not applicable; so is a rule on a vehicle group without commercial auto, one on a liability exposure without general liability, and one on a location or building without property. When the line is requested and its records should be there and are not (commercial auto with no vehicles given), the rule could not be evaluated. A rule on a line with no line named runs on every requested line and lists each one it fired on. `is_missing` is true when the field is missing and is never unknown.
- **Plain words.** Code writes a rule out from its own data and the catalogue's labels, for example "On general liability, when the industry type is HVAC: suggest declining this line." A model never words a rule that a person confirms.
- **The rules file.** An Excel workbook, so the CUO can read and write it. Sheet `Rules`: one row per rule, with its passage, what it applies to, the line it is about, up to four conditions (field, comparison, value), the outcome, the endorsement for a recommendation, and the message. Sheet `Industry types` (appetite only): SIC code, description, industry type, segment. Sheet `Notes` (appetite only): passage and text. Loading a file makes a draft version whose rules are undecided; the CUO confirms them, submits, and the head of the profit centre approves.

**The owner's grid as rules.** A script in the repository turns the grid into the expected rules file, which the owner checks. It is the answer key the model's drafting is measured against.

| In the grid | Rule |
|---|---|
| Preferred | A rule on that line with the condition "industry type equals" that sub-industry: `prefer`, message "Preferred" |
| Considered | `comment`, message "Considered" |
| Undesirable | `decline` on that line, message "Undesirable" |
| N/A | `comment`, message "N/A for this class" |
| Commentary | On the submission, for that industry type: `comment` with the commentary as written |

On screen these are Attractive, Note, Adverse, Note and Note. Each grid rule is named for its cell ("HVAC: general liability") and listed under the set "Appetite grid"; the commentary rules under "Class commentary". That gives 90 appetite rules (19 prefer, 14 decline on a line, 57 comments) and 40 mapping rows. The endorsement grid gives 225 `recommend` rules and a catalogue of 15 endorsements.

**A decline rule on a line.** It suggests declining that line and never declines anything. On the score it counts as a flag. When decline rules fire on every requested line, leaving out a line whose tier is N/A (depth contract T11), or a decline rule on the submission itself fires, the workbench suggests declining the submission and shows that in place of a score (P2).

**Calculated values.** A rule cannot define one. The contract names five. The first two exist for the whole submission and for one line:

| Value | Definition |
|---|---|
| `claims_5y_count` | The number of claims with a date of loss in the five policy years before the submission's effective date |
| `incurred_5y_total` | Paid plus reserved over the same claims |
| `years_in_business` | Whole years from the year established to the effective date |
| `days_to_effective_date` | Days from the day the submission was received to its effective date |
| `total_insured_value` | For a building, the sum of its building, contents and business income values; for the submission, the sum over its buildings (P31) |

Either is "could not be evaluated" unless `loss_period` rows cover all five years for every requested line it spans, and the total also when any of those claims lacks a paid or a reserved amount. `incurred` on a claim is paid plus reserved, unknown if either is missing. Excluded claims are left out of both. The other three are unknown when a value they need is missing.

## 6. The score

**Replaced by depth contract section 20** (the owner, 26 November 2026) for every score worked out from then on: the appetite tier, the score and the likelihood to bind are three readings worked out apart. What follows is structure 1, the structure of the scores kept from before, which are shown as worked out and never worked out again.

As plan section 9b, with the grid's statuses. Every score lists its factors, weights, counts and what was left out.

- **Needs information.** If a decline rule could not be evaluated, the submission is not ranked and shows what is missing. For the owner's grid that is a missing or unmapped SIC code. A manager or the CUO can send it on to review with a reason.
- **Decline suggested.** As in section 5. Shown in place of a score.
- **Tier** (P22): Adverse if a decline rule fired on any line; otherwise Caution if a flag rule fired; otherwise Attractive if a prefer rule fired; otherwise none. Each line carries its own in the same way, and a comment shows as a Note. The tier is not derived from the number.
- **Appetite fit** (0 to 100): 50, plus points for each prefer rule that fired, minus points for each flag rule and each decline rule on a line that fired, counted once per passage, held between 0 and 100. The points are the rule's own if it has them, otherwise `points_prefer` or `points_flag`. Comments do not move it. If no appetite rule could be evaluated, the factor is left out.
- **Profitability** (0 to 100): each requested line's tier is looked up by line, the line's governing state and the industry type. The factor is the points of the lowest tier among the lines that have one. A line with no row shows "no tier"; a line with no governing state shows "governing state missing". With no tier at all the factor is left out.
- **Hit ratio** (0 to 100): as plan section 9b. Left out, and shown as "not enough history", below the minimum number of quotes. It is shown as the **likelihood to bind**, a level read from the factor: low (under 35), below average (35 to under 45), average (45 to 55), above average (over 55 to 65), high (over 65).
- **The score** is the weighted average of the factors present, with the weights of those left out shared among the rest.

`score.factors` holds, per factor: its value, weight, the weight actually used, why it was left out if it was, and its evidence (the rule results counted, each marked as helping or hurting; the table row for each line; the broker's binds, quotes, ratio, the book average and the level).

**How a score is explained.** In two parts wherever it is shown. Appetite and book fit: each rule that fired, whether it helped or hurt, its passage, and each line's profitability tier with its row. Likelihood to bind: the level, the broker's record against the book average, and the days to the effective date as context. Each reason links to its evidence. "How the score is worked out" shows the current settings version in words.

## 7. What the API sends and receives

The contract's code adds the shapes below to `app/schemas.py` and the matching types to `web/src/lib/api/` in a new file `contract.ts`. Lanes add routes that use them; a lane that needs another shape asks for an amendment.

| Shape | Carries |
|---|---|
| `VersionOut`, `ApprovalOut` | A version with its kind, number, status, origin, who and when; its approval rounds |
| `RuleOut`, `RuleIn`, `ConditionOut` | A rule with its name, set, what it applies to, its line, conditions, outcome, message, points, endorsement, passage, origin, decision and its plain wording |
| `PassageOut`, `NoteOut`, `GuideDocumentOut` | A passage with how it is covered; a note; the uploaded file |
| `ThreadOut`, `MessageOut`, `MessageIn` | The conversation on a draft |
| `CustomFieldOut`, `CustomFieldIn` | An added field |
| `IndustryTypeOut`, `SicMappingOut` | The mapping of a version |
| `EndorsementOut`, `EndorsementSelectionOut`, `EndorsementChangeIn` | The catalogue; a submission's recommendations and selections |
| `RuleResultOut`, `EvaluationOut` | Results with their subject, missing fields and the status of each fact read |
| `ScoreOut`, `ScoreFactorOut`, `ScoreSettingsOut`, `ScoreSettingsIn` | A score with its factors; the settings of a version |
| `ProfitabilityRowOut` | A row of the table |
| `ClearanceFindingOut`, `ClearanceResolutionIn`, `SubmissionLinkOut` | Findings, resolutions, earlier submissions |
| `OutcomeOut`, `OutcomeIn` | An outcome; premium as a string |
| `OutsideDataResultOut` | What the connector returned, with its synthetic mark |
| `SenderOut`, `SenderIn`, `DeliveryOut`, `DeliveryIn` | Senders; the published shape of a delivery |
| `PortfolioTargetOut`, `PortfolioTargetIn` | Targets |
| `VehicleGroupOut`, `LossPeriodOut` | The new records on a submission |
| `RenewalComparisonOut` | For a renewal: each field with the earlier value and the new one, the source of each, and whether they differ |
| `LossGridOut`, `MissingItemOut` | The risk screen's grid of line by policy year (count, paid, reserved, incurred, each a value, "unknown" or "no loss run") and its list of what is missing |
| `HitRatioOut` | A broker's binds, quotes, ratio, adjusted ratio, the book average, the level, and whether there is enough history |
| `OutsideFindingOut`, `LocationGradeOut` | An outside finding; a location's grades |
| `SummaryOut` | The summary's sections, each sentence with its citations, what is missing, the model, when it was written and whether a value has changed since |
| `FeedbackOut`, `FeedbackIn`, `SavedViewOut`, `SavedViewIn` | Feedback; a saved view |
| `ReasonOut` | One reason behind a score, worded by code: what it is, whether it helps or hurts, and what it links to |
| `FunnelOut`, `MixRowOut` | The portfolio view's counts by stage, and by line, industry type or state beside the target |

Additions to shapes that exist: the submission carries `is_renewal`, `sic_code`, `industry_type` (key, name and segment, or which of "no SIC code" and "SIC code not in the mapping" applies), its lines' governing states and limits, its vehicle groups and loss periods, its total insured value (a figure or "unknown"), whether it is waiting on the broker and why, the count of values in conflict, and its added fields. A claim's `paid` and `reserved` may be empty in every shape, in Python and TypeScript, and the loss-run check that adds claims up reports "cannot be reconciled" when an amount is missing instead of counting it as zero.

The queue. The contract's code extends the existing queue route and its row: `is_renewal`, `industry_type`, `waiting_on_broker_since`, `score`, `score_state`, `tier` and the top `reasons`, with a search by insured name, sorting by priority (scored submissions by score, then "needs information", then "decline suggested"), filters by score state, tier, line, industry type and renewal, and the tabs of P24 with a count for each: Arriving (received, extracted, cleared), To work (triaged), In review, Waiting on broker (any open stage with the mark), Ready for rating (no quoted outcome yet), Quoted, Bound, Closed (declined, lost, withdrawn, blocked). The score values are empty until `m2c-triage` writes scores, and the work queue screen shows none of it until that lane adds the columns.

A lane may define, in its own package and its own file under `web/src/lib/api/`, the shape of a response that only its own routes return, built from the shapes here. Anything a second lane reads is contracted.

**The published shape of a delivery** (`DeliveryIn`): `external_id`, the sender's reference; `product` and `product_version`; `broker` (name and email); `documents`, optional, each with a `name`, a content type and its content in base64; and `values`, each with a `path` from the field schema, a `value`, and optionally `evidence`: the `document` by name, a `page` or a `cell`, and the `quote`. A value with no evidence is stored as a fact marked unevidenced; one with evidence is checked against the document as the built-in reader's values are.

**One writer, two sources.** The contract's code makes the checks and the writer take where a value came from as an argument: a document and its reading, or a delivery and its product. Today both are written for documents only. `m2f-ingestion` calls them and does not change them.

## 8. Synthetic inputs

Written by the contract's code; nothing here comes from the owner's employer.

| Input | Where | From |
|---|---|---|
| The appetite guide (Excel) | `synth/uw_synth/inputs/appetite-guide.xlsx` | The owner's file as written, without its empty hidden sheet |
| The appetite guide (PDF) | `synth/uw_synth/inputs/appetite-guide.pdf` | Rendered from the Excel file by code |
| The expected appetite rules | `synth/uw_synth/inputs/appetite-rules.xlsx` | Derived from the grid by a script (section 5); checked by the owner |
| The endorsement recommendations | `synth/uw_synth/inputs/endorsement-recommendations.xlsx` | The owner's file |
| The endorsement rules | `synth/uw_synth/inputs/endorsement-rules.xlsx` | Derived by the same script |
| The profitability table | `synth/uw_synth/inputs/profitability-table.csv` | Generated, deterministic, labelled synthetic (P14) |
| The synthetic world | `synth/uw_synth/` | The owner's 15 sub-industries and 40 codes replace the 14 kinds of business. Submissions in the five lines with their triage fields; vehicle groups on commercial auto; locations and buildings on property, as today; loss periods |
| The closed history | the seed | About 600 closed submissions over 36 months across 8 brokers of uneven size, with outcomes, so that 3 or 4 brokers pass ten quotes in 24 months. Labelled synthetic; the counts are checked by a test |
| The sample inbox | `synth/uw_synth/` | General liability, some with excess, some with property |

The seeded open book stops at "extracted". Each lane's seed step runs its own stage code on it.

## 9. Not in the contract

Routes, workflow actions and screens: each arrives with its lane. No action appears in `allowed_actions` and nothing appears on screen until the lane that builds it has merged. The two exceptions are the shared routes of P30 (saved views and feedback) and the frame of the submission file with the topics that only display what intake already reads (`docs/screens.md`).

Left for the depth pass and named here so no lane builds them early: declining one line of a submission; the triage design assistant; a screen to rename a role; test runs of a version against past submissions; a reader for added fields; approval for the profitability table; marking large losses against a threshold the CUO sets; text for the broker drafted from the submission, with templates, for a person to copy (nothing is sent); a board layout and bulk actions on the queue; conditions grouped with "any"; an expiry date, a priority and a team on a rule; more outside sources (news, legal filings, licences, recalls and the like); the per-premises profile of class-specific attributes; a map; premium totals and a forecast in the portfolio; splitting paid and reserved into loss and expense, a loss type and a recovery amount on a claim; a column of the reader's own on the premises table.

Not planned at all: rating, quote options, forms and quote documents, binding (C11), and anything for rating variables. No fields, records or readers for them (plan section 2). Plan section 12 lists them only as something possible after the move to work. Also not planned: rules that decline, change a status or send an email by themselves, and referral at triage.

## 10. Amendment 1: clearance rules (approved by the owner on 17 November 2026)

Drafted after lane `m2a-clearance` was built (PR #11), from the owner's list of how carriers clear a submission: a qualifying submission, incumbent protection, the broker of record letter, the timing window, scope, and wholesale chains. The lane built matching, duplicates, competing brokers and the renewal mark; it built none of these rules. This amendment adds them in two parts. Part A needs no new record, vocabulary or permission and is built in `m2a-clearance` now. Part B needs a migration and waits for the depth contract step (plan section 11, Step 5).

Where this section and sections 1 to 9 differ on clearance, this section is right.

### 10.1 Decisions

Confirmed by the owner on 17 November 2026:

| # | Decision | What it means |
|---|---|---|
| A-C1 | The timing window is 90 days | A submission is not cleared more than 90 days before its effective date (Part B, B2) |
| A-C2 | The incumbent is protected by a person, not by the system | The workbench shows "Incumbent protected" on the flag and a person resolves it. Nothing is blocked automatically (as C6: the workbench suggests, a person acts) |
| A-C3 | Incumbent protection and the qualifying submission are built in `m2a-clearance` now | Part A. The rest waits for the depth contract step |
| A-C4 | A clearance lasts 60 days without follow-through | Confirmed 17 November 2026 (second round). `cleared_until` is the day of clearance plus 60 days; each follow-through moves it to that day plus 60 (B2) |
| A-C5 | Any reply from the broker is follow-through, and a hold kept alive without substance can be revoked | Confirmed 17 November 2026 (second round). A follow-up email or a delivery on the submission keeps the clearance. When the replies have been nothing substantial, a person escalates the case, and the CUO or the head of the profit centre may revoke the clearance, with a reason (B2) |
| A-C6 | A flag found after clearance can be resolved until the hand-off | Confirmed 17 November 2026 (second round). `resolve_clearance` is offered from extracted to in review; not once the submission is ready for rating. Section 3's row is changed to match |

Proposed as defaults and approved by the owner, as written, on 17 November 2026; the alternative beside each is kept as the record of what was not chosen:

| # | Decision | Default | The alternative |
|---|---|---|---|
| A-P1 | What makes a submission qualify | Four values: a named insured (a legal name that was read, not intake's placeholder), a mailing address (street, city, state and ZIP code), an effective date, and lines the broker stated (not the line intake assumed when the email named none) | Also require an application and loss runs among the documents. Not the default now: the seeded book carries values without files, and the missing-document check is a depth item |
| A-P2 | A submission that does not qualify | Matching, earlier submissions, flags and the renewal mark still run, so a clash is seen early. It is not cleared: it stays at extracted with an attention item naming what is missing, and is cleared by the system once the values arrive and no flag is open | Clear it and only show the attention item |
| A-P3 | Clearing without the minimum | A person with `clearance:resolve` may clear it anyway, with a reason, logged. Needed because a missing value cannot be entered by hand until triage (`enter_value` belongs to `m2c-triage`) | No override: wait for the broker |
| A-P4 | Who the incumbent is | The broker on the same insured's earlier submission that ended bound, shares a line with the new one, and expires within 60 days of the new effective date: the same test as the renewal mark | The broker on the most recent bound submission, whatever its dates |
| A-P5 | Displacing the incumbent before letters are recorded | Until Part B, "this one proceeds" against an incumbent takes a reason in words, and the screen says a broker of record letter is what displaces an incumbent | Refuse it until Part B |
| A-P6 | The rescission window | 5 business days from the day the letter is received, set by the CUO. Monday to Friday; no holiday calendar in the first iteration | 10 business days; a holiday calendar |
| A-P7 | Clearance settings | The numbers of clearance (the 90 days, the rescission days, the 60-day renewal and duplicate windows, the expiry) are one record the CUO changes, logged without approval, like the profitability table (P16) | Approval by the head of the profit centre |
| A-P8 | Scope of a competing broker | Per line and per policy term: a line in common and effective dates within 60 days of each other. Today's code compares against any open submission whatever its term | Any open submission |
| A-P9 | Wholesale chains | A broker is a retailer or a wholesaler, and a submission from a wholesaler names its retailer. Clearance attaches to the retailer and the insured. The same retailer through a second wholesaler is flagged with the suggestion to block it; a different retailer is a competing broker and needs a broker of record letter | Leave wholesale out until the move to work |

### 10.2 Part A: built in `m2a-clearance` now

No migration, no new vocabulary value, no permission. `clearance_finding.basis` and the submission's `attention` are JSON and carry what is new.

**Incumbent protection (A-C2, A-P4, A-P5).**

- A submission whose broker is not the incumbent gets a `competing_broker` flag against the incumbent's bound submission, although that submission has ended. Its basis carries `incumbent: "other"`, the incumbent broker and the expiry date.
- When the incumbent and another broker both have open submissions, the flag between them (on whichever arrived later) carries `incumbent: "this"` or `"other"`. Who submitted first does not change who is protected.
- In words, written by code: "Incumbent protected: Aldergate holds the expiring policy HIS-2025-00123 (expires 01 Jan 2027). Displacing an incumbent needs a broker of record letter."
- The choices are the existing three, labelled for this case: "Incumbent keeps the account" (`the_other_proceeds` when the incumbent is the other, `this_one_proceeds` when it is this one), "The new broker proceeds" (the other choice), and "Carry on". Ending a submission as blocked follows the existing rules; the bound policy itself is never changed. "Incumbent keeps the account" is allowed against a bound submission, where "the other proceeds" is otherwise refused once the other has ended.
- The renewal mark is unchanged: a new broker's submission for an expiring policy is still a renewal of it.

**Qualifying submission (A-P1 to A-P3).**

- Clearance works out whether the submission qualifies from its current values, each time it runs.
- Not qualifying: everything runs except the move to cleared. The submission carries the attention item `not_qualifying` ("Not a qualifying submission: no effective date; the lines were assumed"), kept when intake rewrites its own items (one line in `decisions.KEPT_ATTENTION`).
- Clearance runs again when the effective date, the lines or the address change, as it already does for the name and the tax ID.
- New action, in the stage and action table:

| Action | Label | While | Moves to | Permission | Needs a person | Lane |
|---|---|---|---|---|---|---|
| `clear_without_minimum` | Clear without the minimum, with a reason | extracted, not qualifying, no flag open | cleared | `clearance:resolve` | yes | `m2a-clearance` |

- The clearance queue gains a tab "Not qualifying" with its count. A lane-local shape carries what is missing; no contracted shape changes.
- The decision basis recorded at clearance includes the values that were missing, so a value that arrives later raises "this decision may no longer hold" as for any other change.

### 10.3 Part B: the depth contract step

Each item needs the migration and is built by the clearance depth lane.

| # | Item | Records and vocabulary | Behaviour |
|---|---|---|---|
| B1 | Broker of record letter | `broker_of_record_letter`: `insured_id` →; `submission_id` →; `from_broker_id` →; `to_broker_id` →; `lines` (the lines it covers); `document_id` → (the letter as received); `on_letterhead` (yes/no); `signed_by`; `signer_title`; `letter_date`; `received_at`; `effective_on` (received plus the rescission days); `status` (`pending`, `effective`, `rescinded`, `rejected`); `rescinding_document_id` →; `recorded_by_user_id` → | The only way to displace the cleared or incumbent broker. A person records the letter and confirms letterhead and signature; a letter missing either is `rejected` with the reason. The existing broker has until `effective_on` to bring a rescinding letter, which makes it `rescinded`. "The new broker proceeds" is offered only with an `effective` letter. Nothing here sends an email |
| B2 | Timing window, expiry and revocation | `ClearanceKind` gains `too_early`. `submission.cleared_until` (a date, empty when not cleared). `submission.clearance_escalated_at`, `clearance_escalated_by_user_id` →, `clearance_escalation_reason`. `submission.clearance_revoked_at`, `clearance_revoked_by_user_id` →, `clearance_revocation_reason`. New permission `clearance:revoke`, granted to the configuration owner and the configuration approver; this is the one clearance decision those roles take (an exception to P18). New actions: `escalate_clearance` (`clearance:resolve`, with a reason, on a cleared submission before the hand-off) and `revoke_clearance` (`clearance:revoke`, with a reason, on an escalated submission) | A submission received more than 90 days before its effective date is not cleared: it is held with a `too_early` flag saying the day the window opens, and a daily job clears it then if nothing else is open. A clearance lasts 60 days (A-C4). Any reply from the broker (a follow-up email or a delivery on the submission) moves `cleared_until` to 60 days from that reply (A-C5). On `cleared_until` with no reply, the clearance lapses: the submission no longer holds the insured, says so, and needs clearing again. When the replies have been nothing substantial, a person with `clearance:resolve` escalates with a reason; the escalation is listed for the roles that hold `clearance:revoke`, who revoke the clearance with a reason or leave it. Whether a reply is substantial is a person's judgement, never the system's. Approved by the owner on 17 November 2026: escalating is open to the roles that hold `clearance:resolve`, and revoking to the configuration owner and the configuration approver; a revoked or lapsed submission stays open and visible, marked "clearance revoked" or "clearance lapsed", and stops counting as a clash for other brokers' submissions; it is not ended as blocked unless a person ends it |
| B3 | Scope per term | None | A-P8. No schema: it may be pulled into Part A if the owner prefers |
| B4 | Wholesale chains | `broker.kind` (`retailer`, `wholesaler`); `submission.retail_broker_id` → broker (empty when the broker is the retailer); `ClearanceKind` gains `second_wholesaler`; the field schema gains the retailer's name on a wholesaler's submission | A-P9. The generator plants a second wholesaler for the same retailer and one for a different retailer |
| B5 | Clearance settings | `clearance_settings`: `window_days` (90); `rescission_business_days` (5); `renewal_days` (60); `duplicate_days` (60); `expiry_days`; `changed_by_user_id` → | A-P7. Part A's code reads its two 60-day numbers from constants until this record exists |

Across the carrier's underwriting units: the workbench has one organisation and no branches, and matching already runs across all of it. No change.

### 10.4 What changes in the documents

- Plan section 10, the "Clearance flags" row: adds incumbent protection, the qualifying submission and the override.
- `docs/lanes/m2a-clearance.md`: the thin slice gains the two Part A items and their tests.
- Plan section 11, Step 5: the depth contract step names B1 to B5.
- `docs/screens.md` section 7: the "Not qualifying" tab and the "Incumbent protected" wording.

### 10.5 Questions for the owner

Answered on 17 November 2026 (second round):

- **Expiry:** 60 days (A-C4). **Follow-through:** any reply from the broker; a hold kept alive without substance can be escalated and revoked by the CUO or the head of the profit centre (A-C5).
- **A flag found after clearance:** resolved where the submission stands, from extracted to in review (A-C6).
- **Escalation and revocation:** escalated by the roles that hold `clearance:resolve`; revoked by the configuration owner or the configuration approver. **After a revocation or a lapse:** the submission stays open, marked, and stops counting as a clash; a person may end it (B2).

Still open; the default stands until the owner answers otherwise:

1. **The rescission window.** 5 business days is approved as the default (A-P6); carriers use 5 to 10.
2. **Documents in the minimum.** Answered by the owner on 18 November 2026: none. The four values of A-P1 are the minimum; no application or loss run is required to qualify.
3. **A holiday calendar** for business days, or Monday to Friday only (A-P6)?
