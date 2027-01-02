# The depth contract

**Approved by the owner on 19 November 2026** (section 10): every proposed decision as written, except DP21, which the owner changed, and DP2, which the owner settled as way B. Nothing here is built yet; the contract's code follows `docs/lanes/m5-contract.md`.

It adds to `whole-path.md` and replaces nothing in it unless a row below says so. Where the two differ on something this document names, this document is right. The same conventions hold: every table has `id`, a non-null `organisation_id` and timestamps; fixed vocabularies are text with a CHECK constraint; money is `Numeric(16, 2)`; every value a person or a source supplies has a fact beside it; "→" marks a foreign key. The workbench as demonstrated is kept as the tag `demo-2026-11-18`.

The rule format (whole-path section 5, plan section 10) is **unchanged**. Conditions grouped with "any", a rule on a share of the records, a rule on growth between years and a rule on a ratio of two measures all wait for the owner's discussion inside the carrier (exposure research, decision E16).

## 1. Decisions

### Already decided by the owner, and written into this contract as decided

| # | Decision | Where it was decided |
|---|---|---|
| D1 | Clearance rules, Part B: broker of record letters, the 90-day window, a clearance that lasts 60 days, escalation and revocation, scope per term, wholesale chains, clearance settings | whole-path section 10.3, B1 to B5, adopted as written |
| D2 | Exposure: one `exposure` record for every line, earlier years, a list of vehicles by identification number, underlying policies with their premium as reported, a premium for each line of an outcome, class tables, a roof year, the rule fields | `docs/exposure-research.md` sections 6.1 to 6.6, decisions E1 to E18, adopted as written |
| D3 | Unattended work: two outputs (the file and the daily brief), nothing sent to a broker, and the list of what it never does | plan design decisions 16 to 18 |
| D4 | The playbook: a document of its own in versions, submitted by the CUO and approved by the head of the profit centre; a flag a model spots counts from the moment it is recorded, shown as not yet confirmed, once per passage, by the points set for a flag | plan design decision 19 |
| D5 | Named insureds; premises added, corrected and removed by a person; grades as rule fields; `wildfire` as a hazard subject; the broker's office; suggestions; losses developed and trended with factors only the pricing actuary loads | plan Step 5, the owner's notes of 18 November 2026 |
| D6 | A modelled likelihood to bind is a version, submitted and approved like the score settings, fitted at work, and never refits itself | plan Step 5 |
| D7 | Every event is kept for operations analysis; what it shows informs people and changes no rule, weight or score by itself | plan Step 5, the owner's note of 18 November 2026 |
| D8 | A loss run must be by line of business; one that is not is an error and the submission needs attention | built on 18 November 2026 (pull request #36) |
| D9 | Ciel is a palette a person may choose | built on 18 November 2026 (pull request #37) |

### Proposed as defaults, and the owner's answers of 19 November 2026

Approved as written: DP1, DP3 to DP19 and DP22. Changed by the owner: DP21, and DP20 when Part 2 was built (19 November 2026). Settled by the owner as way B of section 10: DP2. The alternative beside each is kept as the record of what was not chosen. **Q** marks a question the owner was asked (section 10).

| # | Decision | Default | The alternative |
|---|---|---|---|
| DP1 **Q1** | What "completed" means in the event record | Two words. A submission is **completed** when it is handed off ready for rating (the underwriter's own work is done) and **closed** when it ends: bound, lost, declined, withdrawn or blocked. Both times are kept | One time only, the ending |
| DP2 **Q2** | An indication | **Decided by the owner on 19 November 2026 (way B of section 10).** An indication is drafted in the workbench and recorded, and is not sent from it. The indication template is a draft to copy, like the others. The underwriter types the indicated figure they got from the rating system; the workbench never calculates, checks or adjusts it. "Indicated" is a recorded outcome of its own kind, with its date and its figure, entered by a named person or the import: design decision 6 already keeps a premium inside a recorded outcome, and its wording now names the indicated figure. Design decision 17 stands: nothing is sent. Sending from the workbench (way C) is a question for the carrier, with IT | Record the date only; or send from the workbench |
| DP3 **Q2** | The time a quote goes out | The quoted outcome's date, as today, entered by a person or the outcome import. An outcome may also carry a time of day where the source gives one | Dates only |
| DP4 **Q3** | Events about people | Recorded: every action a person takes, and each time a person opens a submission file. Not recorded: time spent on a screen, scrolling, idle time. The operations views show times by stage, line, broker and team; a view by named person is open to the roles that read the portfolio's "Over time" by underwriter today. A file counts as opened when it is in front in a visible window; what its underwriter has not yet seen is worked out from this and from nothing else | Record time on screen; or record no opens at all |
| DP5 | Where events are kept | One new append-only record, `event`, written by `app.activity.record` in the same transaction as the activity log entry, from a fixed list of event kinds. The activity log stays the record for people to read; `event` is the record to count from. Nothing else writes it | Count from `activity_event` directly; its `action` and `details` were not designed to be counted |
| DP6 **Q4** | Sanctions screening | A new outside source, `sanctions`, a synthetic stand-in at home. It screens the first named insured and every named insured when the submission is cleared, and again when a name changes. A possible match is an outside finding and a held attention item; a person with `clearance:resolve` marks it "not a match" or "confirmed match", with a reason. While a possible match is open the hand-off is not offered. Nothing is blocked or declined automatically | Screen at intake; or block automatically on a match |
| DP7 **Q5** | Assignment rules | A short ordered list the underwriting manager keeps: line, segment, industry type, state and broker (any may be left open), giving one underwriter or a team taken in turn. The first rule that matches assigns an unassigned submission when it is triaged, and the file says which rule. A manager can always reassign. Changes are logged, without approval. Assigning is not a stage change | Suggest an underwriter and let a manager press assign |
| DP8 **Q6** | The outcome import | A file in the workbench's own published layout (one row per outcome: the submission's reference, or the insured's name with the effective date; the kind; the date; the premium; a premium for each line; the date an indication went out). Rows that match no submission, or more than one, are listed for a person and nothing is guessed. The CRM's own export is mapped to this layout at work | Wait for the CRM's layout |
| DP9 **Q7** | A quote that never got an outcome | After a number of days the CUO sets (90), the tick lists it in the brief of its underwriter as "quoted, no outcome". A person closes it. The tick ends nothing, by design decision 18 | The tick ends it as lost |
| DP10 **Q8** | Removing one line from a submission | Built now (whole-path P3 left it for depth): a person with `triage:decide` drops a line with a reason. The line stays on the file, marked dropped, and leaves the tier, the score, the missing list and the hand-off | Leave it out again |
| DP11 **Q9** | Violent crime grades | Two new crime subjects, `robbery` and `assault` | One subject, `violent_crime` |
| DP12 | A removal is a mark, not a deletion | A premises, a building, an exposure row, an earlier year, an underlying policy, a vehicle and a named insured can each be removed by a person with a reason. The row stays, marked removed, shown struck through, and leaves every total and every rule, as an excluded claim does today | Delete the row |
| DP13 | The factor table | Loaded by the pricing actuary alone (new permission `factors:load`), in numbered loads, logged without approval: it moves no score. Others read it. It never feeds a premium (design decision 6) | Approval by the head of the profit centre |
| DP14 | The record of what was known at the quote | Written by code when a quoted outcome is recorded. For an imported or historic outcome it is written from the file as it then stands and marked "reconstructed", so a model fitted later can leave those out | Only from the day this is built |
| DP15 | Where the likelihood model is fitted | At work. This contract builds the records, the load of a fitted model as a draft version, and the scoring from it. At home a model fitted on the synthetic history proves only that the plumbing works and is labelled synthetic | Fit at home too |
| DP16 **Q10** | The brief | One per person per working day, written by the tick at 06:00 in the organisation's time zone, which becomes a setting (America/New_York at home). Read on a Brief page; no email, no pop-up (design decision 16). The list 'Needs you' and the number in the menu may change during the day. There is still no pop-up, no sound and no email. | Another hour; one per week |
| DP17 | The settable date | On a review link only, switched on by a setting with an off default, the administrator sets "today" for the organisation. Every clock, window and the tick read it through one function, `app.clock.today`. It can only move forward: once the real date reaches a set date, the real date is today again (the owner, 23 November 2026). Never available at work | Run the tick with a date argument only |
| DP18 | The version guard | A submission carries a counter that rises with every change to it or to its records. Every action sends the counter the screen was drawn from; when it has moved, the action is refused with "this file has changed since you opened it" and the screen reloads. Reading is never refused, and what a read notes does not raise the counter | Compare timestamps |
| DP19 | The palette is saved on the account (retired: the owner, 20 and 21 November 2026, replaced both palettes with one navy theme; migration 0027 drops `app_user.palette`) | `app_user.palette`, beside the theme | Keep it in the browser |
| DP20 | The model's classification of a document is kept | When a person changes a document's type, the model's own answer stays on the record beside the person's choice. **Changed by the owner on 19 November 2026:** a document already read is not read again. Choosing another type for it is refused with a message that it has been read and asks for the file to be uploaded again as a new one, so no model call is spent twice on the same document. "Read again" is offered and allowed only for a read that failed or found no values; one that took values is not read again the same way. A document not read yet (not classified, or of a type not read) is read once its type is set | As written before: the screen asks before reading the document again; or as before the depth pass: overwritten and read again |
| DP21 **Q11** | Who reads suggestions | The owner's answer: the CUO and above (the configuration owner and the configuration approver), and a new technical role for the build, whose holder reads them too. The person who wrote one reads their own. A new permission, `suggestion:read`, carries it (section 2) | The roles with `config:read`; or everyone |
| DP22 **Q12** | The order of the build | Three contract parts on Opus, then the lanes in the plan's order (section 9). The first part is the machinery everything else stands on: the event record, the waiting-on record, the tick, the version guard, the settable date and the long page | The owner names what comes first |

## 2. Roles and permissions

One new role (the owner, 19 November 2026): `technical_lead`, titled "Technical lead" at home, short TEC, for the person who builds and maintains the workbench. Its title is data, like every role's. It reads suggestions and feedback, which are about the workbench itself, and writes suggestions. It is given nothing on a submission: at work those hold the insureds' data, and the person who maintains the software gets that access only if the carrier decides so. The seed adds one user in the role.

New permissions, declared by the contract's code; a lane adds none.

| Permission | Allows | UW | UA | MGR | ACT | ADM | CUO | HPC | TEC |
|---|---|---|---|---|---|---|---|---|---|
| `clearance:revoke` | Revoke an escalated clearance (D1, B2) | | | | | | yes | yes | |
| `factors:load` | Load the development and trend factors | | | | yes | | | | |
| `assignment:manage` | Keep the assignment rules | | | yes | | | | | |
| `outcome:import` | Load an outcome import; settle its unmatched rows | | | yes | | | yes | | |
| `suggestion:give` | Write a suggestion | yes | yes | yes | yes | yes | yes | yes | yes |
| `suggestion:read` | Read every suggestion | | | | | | yes | yes | yes |
| `feedback:read` | Read feedback, for a role without the CUO view | | | | | | | | yes |
| `operations:read` | The operations views over the event record | | | yes | yes | | yes | yes | |
| `clock:set` | Set "today" on a review link (DP17) | | | | | yes | | | |

Used as they are: `config:edit` and `config:approve` for a playbook version and a likelihood model version; `config:edit` for a class table, the clearance settings and the tick's day counts; `clearance:resolve` for a broker of record letter, an escalation and a sanctions match; `fact:review` for every add, correct and remove of DP12; `triage:decide` for dropping a line; `outcome:record` for an indication; `config:read` for reading replays and the calibration memo. A person reads their own brief with a session alone.

## 3. Actions

On a submission (each appears in `allowed_actions`, takes the version counter of DP18, and is logged):

| Action | Label | While | Permission | Lane |
|---|---|---|---|---|
| `record_letter`, `reject_letter`, `record_rescission` | Record a broker of record letter; reject it; record a rescinding letter | extracted to in review | `clearance:resolve` | clearance |
| `escalate_clearance` | Escalate a clearance kept alive without substance, with a reason | cleared to in review | `clearance:resolve` | clearance |
| `revoke_clearance` | Revoke an escalated clearance, with a reason | escalated | `clearance:revoke` | clearance |
| `resolve_sanctions_match` | Not a match, or confirmed match, with a reason | extracted to in review | `clearance:resolve` | clearance |
| `drop_line`, `restore_line` | Drop a line with a reason; restore it | triaged, in review | `triage:decide` | triage |
| `confirm_flag`, `dismiss_flag` | Confirm a flag a model spotted; dismiss it with a reason | triaged, in review | `fact:review` | appetite guide |
| `add_row`, `remove_row`, `restore_row` | Add, remove (with a reason) or restore a premises, a building, an exposure row, an earlier year, an underlying policy, a vehicle or a named insured. One action each way, naming the kind of record | extracted to in review | `fact:review` | risk; property for premises and buildings |
| `set_waiting_on` | Say who the file waits on, for what, and by when; clear it | extracted to ready for rating | `submission:note` | risk |
| `copy_draft` | Write a draft for the broker from a template, and mark it copied | extracted to ready for rating | `submission:note` | risk |
| `record_outcome` (existing) | Now also records "indicated", with its date and the figure as the underwriter typed it (DP2) | ready for rating | `outcome:record` | hand-off |
| `assign` (existing) | Now also done by an assignment rule, named in the log | triaged | (system) | triage |
| `claim` (existing) | "Assign to me" only for the underwriter who brought the submission in (section 11) | received to ready for rating | `submission:claim` | the contract's code |
| `move_to_review`, `send_on_to_review`, `decline`, `withdraw`, `drop_line`, `restore_line`, `adjust_endorsements`, `hand_off` (existing) | Now only for the underwriter the submission is assigned to, or a person who can assign it (section 11) | as before | as before | the contract's code |

Not on a submission:

| Action | Permission | Lane |
|---|---|---|
| Upload a playbook; decide its passages, rules and flags to look for; submit; approve or return | `config:edit`; `config:approve` | appetite guide |
| Load a class table | `config:edit` | risk |
| Change the clearance settings and the tick's day counts | `config:edit` | clearance |
| Load the factor table; read it | `factors:load`; whoever reads a file | risk |
| Keep the assignment rules | `assignment:manage` | triage |
| Load an outcome import; settle unmatched rows | `outcome:import` | hand-off |
| Load a fitted likelihood model as a draft; submit; approve | `config:edit`; `config:approve` | triage |
| Run a replay of a version over the open book or the closed history; read it | `config:edit`; `config:read` | triage |
| Write a suggestion and send it, emailed as written to the one inbox (section 22); withdraw your own; read suggestions. Confirming a model's wording is gone since 9 December 2026 | `suggestion:give`; `suggestion:read` | the contract's code |
| Read your brief | signed in | the contract's code |
| Read the operations views | `operations:read` | portfolio |
| Set "today" | `clock:set` | the contract's code |

## 4. Data dictionary

### 4.1 Changes to records that exist

| Record | Change |
|---|---|
| `organisation` | `timezone` (text, default America/New_York). `today_override` (a date, empty at work; DP17) |
| `RoleKey` vocabulary | Adds `technical_lead` |
| `app_user` | `palette`: retired, dropped by migration 0027 (one navy theme, the owner, 20 and 21 November 2026) |
| `submission` | `version` (a counter, DP18). `completed_at` and `closed_at` (DP1; set by `move_stage`, never by hand). `office_id` → broker_office. `retail_broker_id` → broker. `cleared_until` and the escalation and revocation fields of whole-path B2. `dropped_lines` (JSON: line, reason, who, when; DP10). `waiting_on_broker_since` and `waiting_reason` are replaced by the `waiting_on` record; the migration carries them over |
| `broker` | `kind` (`retailer`, `wholesaler`; default retailer) |
| `producer` | `office_id` → broker_office |
| `document` | `DocumentType` gains `named_insured_schedule`, `vehicle_schedule`, `broker_of_record_letter`. `classified_as` and `type_set_by_user_id` → (DP20) |
| `outcome` | `kind` gains `indicated` (DP2): at most one per submission, before or without a quoted outcome; it leaves the submission open, does not count as a quote in the funnel or the hit ratio, and its figure is read by no rule and no score. `occurred_at` (a time, may be empty; DP3). `import_id` → outcome_import. `OutcomeSource` gains `system_of_record`. Line premiums as D2 |
| `outside_data_result` | `source` gains `sanctions` |
| `outside_finding` | `kind` gains `sanctions_match`. `named_insured_id` →. `resolution` (`not_a_match`, `confirmed_match`), `resolved_by_user_id` →, `resolved_at`, `resolution_reason` |
| `location_grade` | `subject` gains `wildfire`, `robbery`, `assault` |
| `loss_period` | `valuation_date` (the date the loss run values its claims at; may be empty, and then the developed view says so) |
| `config_version` | `kind` gains `playbook` and `bind_model` |
| `rule_evaluation` | `kind` gains `playbook_rules` |
| `score` | `playbook_version_id` →, `bind_model_version_id` → (both may be empty). `factors` names the playbook flags counted, each once per passage, and says for each spotted flag whether a person has confirmed it |
| `clearance_finding` | `kind` gains `too_early`, `second_wholesaler` |
| `location`, `building`, `vehicle_group` | `removed_at`, `removed_by_user_id` →, `removed_reason` (DP12). `building.roof_year` and the `vehicle_group` fields as D2 |
| `liability_exposure` | Becomes `exposure` (D2) |
| `decision_basis` | `decision` gains `line_dropped` |

### 4.2 New records

**Time and the brief**

| Record | Fields | Notes |
|---|---|---|
| `event` | `kind`; `occurred_at`; `submission_id` → (may be empty); `line` (may be empty); `actor_type` (`person`, `system`, `model`, `import`); `actor_user_id` →; `stage_from`; `stage_to`; `subject_type`; `subject_id`; `measures` (JSON, a fixed set of keys for each kind); `activity_event_id` → | Append-only by a database trigger, like the activity log. Written only by `app.activity.record`. The kinds are section 5. `occurred_at` is when it happened, which for an import is the time the file reports |
| `waiting_on` | `submission_id` →; `party` (`broker`, `underwriter`, `manager`, `configuration_owner`, `outside_source`); `thing`; `due_on`; `since`; `set_by_user_id` → (empty when the system set it); `ended_at`; `ended_by` (`reply`, `delivery`, `person`, `tick`) | For each open submission at most one row that has not ended: one party, one thing, one date |
| `ask_item` | `submission_id` →; `kind` (`document`, `field`, `loss_run_year`, `loss_run_by_line`, `named_insureds`); `label`; `field`; `line`; `asked_on`; `received_on`; `received_by` (`email`, `delivery`, `person`) | The list of what is missing, worked out by code, as it was asked for. A person can mark an item received (`POST /submissions/{id}/ask/{item_id}/received`): while the file still lacks the thing, the mark keeps it out of the next draft and follow-up, and `POST /submissions/{id}/ask/{item_id}/again` opens the same item with its first date. Both need `submission:note` and the action `copy_draft`. Of several items for one thing only the newest carries a mark. For the request by line a later loss run without lines ends the mark, and the request can be made again. Otherwise, when it stops being missing, it closes with the date and, only if there is evidence it came, how. A dropped or no longer requested line counts for nothing. A document of the kind asked for counts by being on file. A value counts only if its source came after the question. For an email, the document must have come onto the file since then. For a delivery, both its receipt and the first recording of the value must be later, since the clocks can differ. For a value a person gives, count when they gave it. Confirming or correcting a value does not bring its source again. The first named insured alone supplies no list of other insureds. A loss run needs a period or claim on the line, for a year a period reaching into that year. For the request by line, each line still requested needs a period. Drafts and open requests name the lines left once some have come. Check again on every paper read, even if it changes no value. Count a new run if the value came from it, even after a correction, or if its latest successful reading matches a period or claim on file. For a period it must give the same line and start date and an end date on or after the one on file. For a claim it must give the same number and line. A value from a person is no loss run. Without evidence, `received_by` stays empty and the list and Activity say "No longer missing, but not received" |
| `draft` | `submission_id` →; `template` (`missing_information`, `missing_loss_runs`, `missing_named_insureds`, `follow_up`, `decline`, `indication`); `body`; `items` (JSON: the ask items it names); `written_by` (`code`, `model`); `model`; `prompt_version`; `created_by_user_id` →; `copied_at` | Text for a person to copy. There is no sent time, because nothing is sent. A draft is copied once: copying it again keeps the first `copied_at` (F10), and each person's first copy is logged (the owner, 23 November 2026). A draft a model worded sits inside "Written by AI"; a decline draft states only the reason the person logged; an indication draft carries the figure the underwriter typed and no figure of the workbench's own |
| `brief` | `user_id` →; `for_date`; `items` (JSON: each names a submission, what changed or what is due, and where it came from); `written_at`; `opened_at` | One per person and day. The only notification channel |
| `tick_run` | `as_of`; `started_at`; `finished_at`; `status`; `jobs` (JSON: what each job did, in counts) | One run of the scheduled work. Safe to run again for the same day |
| `tick_settings` | `quote_no_outcome_days` (90); `follow_up_days` (7); `brief_hour` (6); `changed_by_user_id` → | The numbers of unattended work, changed by the CUO, logged without approval |

**Clearance** (whole-path section 10.3, as written): `broker_of_record_letter`, `clearance_settings`.

**Exposure** (exposure research section 6.2, as written): `exposure`, `exposure_period`, `vehicle`, `underlying_policy`, `outcome_line_premium`, `class_table`, `class_row`. Each of the first four also takes the removal mark of DP12.

**The insured and the broker**

| Record | Fields | Notes |
|---|---|---|
| `named_insured` | `submission_id` →; `name`; `relation` (`first_named`, `subsidiary`, `affiliate`, `parent`, `joint_venture`, `trading_name`, `other`); `relation_note`; `operations`; `state`; `tax_id` (may be empty); `under_named_insured_id` →; the removal mark | Every organisation the submission asks to cover. Exactly one `first_named`, which is the insured |
| `broker_office` | `broker_id` →; `name`; `city`; `state` | Between broker and producer. A submission's office is read from the producer's, or entered |
| `assignment_rule` | `ordinal`; `line`; `industry_segment`; `industry_type_key`; `state`; `broker_id` → (each may be empty, meaning any); `assign_to_user_id` → or `team` (JSON list of users, taken in turn); `active`; `changed_by_user_id` → | DP7 |

**The playbook**

| Record | Fields | Notes |
|---|---|---|
| (reused) `guide_document`, `guide_passage`, `rule`, `guide_note`, `config_thread`, `config_message` | under a version of kind `playbook` | A playbook rule returns `flag` or `comment` only. A passage that needs reading is kept as a "look for" (a `guide_note` with `origin` `look_for`), which the model reads submissions against |
| `spotted_flag` | `submission_id` →; `version_id` →; `passage_id` →; `document_id` → or `outside_finding_id` →; `page`; `quote`; `evidence` (as for a fact); `statement`; `model`; `prompt_version`; `status` (`recorded`, `confirmed`, `dismissed`); `decided_by_user_id` →; `decided_at`; `reason`; `is_current` | A reading, checked by code like any other: a quote that is not on its page is kept, marked "source not found", and does not count. A dismissed flag moves nothing |

**Losses developed and trended**

| Record | Fields | Notes |
|---|---|---|
| `factor_load` | `number`; `filename`; `sha256`; `loaded_by_user_id` →; `note`; `row_count`; `is_current` | DP13 |
| `factor_row` | `load_id` →; `line`; `kind` (`development`, `loss_trend`, `exposure_trend`); `maturity_months` (development); `measure` (exposure trend); `factor` (development) or `annual_rate` (trend) | A lookup. The developed view is worked out on screen from it and names the load |

**Outcomes and the likelihood to bind**

| Record | Fields | Notes |
|---|---|---|
| `outcome_import` | `filename`; `storage_key`; `sha256`; `loaded_by_user_id` →; `row_count`; `matched`; `unmatched` (JSON, for a person to settle); `status` | The file as received, stored once |
| `quote_snapshot` | `submission_id` →; `outcome_id` →; `taken_at`; `known` (JSON: the broker, office, lines, industry type, tier, score and its factors, days to the effective date, counts of claims, the versions in force); `reconstructed` (yes/no) | DP14. What a model learns from |
| `bind_model` | `version_id` → (one per version); `kind` (`adjusted_ratio`, `fitted`); `inputs` (JSON: the fields it reads); `coefficients` (JSON); `fitted_on` (JSON: how many outcomes, from when to when, and whether synthetic); `filename`; `sha256` | The current approved version gives the likelihood. With none, section 9b's adjusted ratio stands |
| `replay_run`, `replay_result` | run: `requested_by_user_id` →; the versions replayed; `scope`; `ran_at`; `status`; counts. result: `run_id` →; `submission_id` →; `state`; `value`; `tier`; `factors` | A version run over the open book or the closed history. Never current, and it changes no score |
| `calibration_memo` | `for_week`; `sections` (JSON, each figure with the outcomes behind it); `written_at` | Written by the tick each week. It reports; it changes no points and no weights |

**People**

| Record | Fields | Notes |
|---|---|---|
| `suggestion` | `user_id` →; `screen`; `said`; `restated`; `subject`; `model`; `prompt_version`; `status` (`drafted`, `kept`, `withdrawn`); `kept_at` | Since 9 December 2026 (section 22) kept when the person presses Send, as written: `restated` equal to `said`, `subject` `other`, no model. `drafted`, and a `restated` a model wrote, remain only on rows from before. What happened to its email is in the activity log, not on the record. Nothing acts on one |

### 4.3 The field schema

Beside the paths of exposure research 6.3: `named_insureds[i].name`, `.relation`, `.operations`, `.state`, `.tax_id` (built-in reader from a schedule of named insureds and the email; delivery; a person); `broker.office` and `broker.retailer` (reader, delivery, a person); `loss_periods[i].valuation_date`; `sov.buildings[i].roof_year`. The published shape of a delivery gains the same paths, and every new reader prompt has its own version.

### 4.4 The fields a rule can test

As exposure research 6.5, and: a location's grades, one field per subject (`grade_flood` … `grade_assault`); a named insured (new: `relation`, `state`); the submission gains `named_insured_count`, `office`, `broker_kind`. Every held field of a record a rule can apply to is a rule field, premiums excepted (E18).

**A rule on a location may be about general liability** (the owner, 19 November 2026). A rule on a location names its line, property or general liability, and is not applicable when that line is not requested; with no line named it reads as property, as before. A rule on a location, a building, a vehicle or an underlying policy can also test the submission's fields, as a rule on a line can, so a playbook flag can say "a habitational premises graded high for assault". The vehicle type `public` means vehicles that carry passengers, for hire or as a public, social or group service, and not cargo, tools or the business's own property.

## 5. The event record

One row per thing that happened. The kinds, fixed in `app/enums.py`:

- **Arriving:** `email_received`, `delivery_received`, `document_received`, `document_read`, `submission_opened` (the record made), `extracted`.
- **Clearance:** `clearance_flag_opened`, `clearance_flag_resolved`, `cleared`, `clearance_lapsed`, `clearance_revoked`, `sanctions_screened`.
- **Triage:** `triaged`, `scored`, `assigned`, `line_dropped`, `moved_to_review`, `declined`, `withdrawn`, `blocked`.
- **Review:** `waiting_started`, `waiting_ended`, `draft_copied`, `ask_item_received`, `summary_written`, `value_confirmed`, `value_corrected`, `flag_spotted`, `flag_decided`.
- **Hand-off and after:** `completed` (handed off ready for rating), `indicated`, `quoted`, `bound`, `lost`.
- **People:** `file_opened` (DP4), also when something comes back while the file is in front of its underwriter.
- **Configuration:** `version_submitted`, `version_approved`, `table_loaded`.

Worked out from it and never stored, by one function per question in one module (`app/operations/`, the portfolio lane's) so the figures are the same on every screen: for each submission the first time of each milestone and the working time between them (received to extracted, to cleared, to triaged, to review, to completed, to quoted, to closed; time waiting on the broker taken out and shown apart); by line, industry type, tier, broker, office, team and month. The quote ratio and bind ratio are the portfolio's, counted as section 9b counts them. Every figure opens the submissions behind it.

The seeded history carries only the times the synthetic import would: received, quoted and the ending. Its other times are unknown and shown so.

## 6. The score

Unchanged in structure (the owner expects to revisit it after discussion at the carrier). Three additions: a playbook flag takes the flag's points, once per playbook passage, and once per rule where two passages hold the same rule (the same record, line, conditions and outcome; the owner, 19 November 2026), the score naming both passages; a dropped line leaves the tier and the score; when a `bind_model` version is approved, the likelihood factor comes from it in place of the adjusted ratio, capped as before, and the score names the version.

## 7. What unattended work does

The tick runs once a day and after `clock:set`. Its jobs, each safe to run again: open the clearance window for submissions held as too early; lapse clearances past `cleared_until`; make a broker of record letter effective when its rescission days have passed; list quotes with no outcome (DP9); write follow-up drafts for asks past `follow_up_days`; refresh rule results and scores marked stale by a changed fact, and scores whose documents were read under a newer playbook; no job calls a model; write each person's brief; weekly, the appetite replay over the open book and the calibration memo. It never declines, moves a stage, confirms a fact, sends anything or changes a point or a weight.

## 8. Synthetic inputs

Generator 0.6.0, deterministic as before: offices under every broker, two wholesalers and the planted wholesale cases; named insureds with a schedule on a third of submissions; a schedule of vehicles on commercial auto; everything of exposure research 6.9; valuation dates on loss runs; the playbook (`playbook.xlsx`, invented, drafted with the owner on 19 November 2026 from public research, `docs/playbook-research.md`: 15 industry types by five lines, 109 passages) with its expected flags (`playbook-flags.xlsx`, written by `derive.py` from the playbook and its answer key); one planted document that a "look for" should find: a claim on the loss run of one Habitational submission whose cause of loss tells of an assault on the premises and a gate reported broken; a sanctions stand-in list with one planted near match; a factor table labelled synthetic; an outcome import file for the closed history, which takes the place of the seed's hand-built history step; times of day on the seeded events. Needed from the owner: the invented playbook. Nothing else.

**Amendment (the owner, 21 November 2026): generator 0.6.1, the clearance cases.** Found at the start of `m5a-clearance`: 0.6.0 planted none of the cases its seed step shows (no broker of record letter anywhere, effective dates 21 to 75 days after receipt, nothing received early enough to lapse). 0.6.1 adds, after the wholesale cases and only when the book reaches past the evaluation's 24, each from a generator of its own so 0.6.0's book is unchanged: a submission received more than 90 days before its effective date (`too_early`); one received 70 days before "today" with no reply since (`clearance_lapse`); and another retailer's submission against each planted renewal, for the same lines and effective date, carrying a broker of record letter from the insured that appoints it in the incumbent's place (`broker_of_record_letter`), received 12 days before "today" on the first (past its five business days) and the day before on the second (inside them). A third letter, received the day after it, goes on the planted competing broker's submission. A letter is on the insured's letterhead and signed by an officer, in our own wording (`uw_synth/documents/letter.py`); intake's seed step stores each one on its submission, typed `broker_of_record_letter`, as it was received, and keeps these submissions read so clearance runs on them. Recording a letter stays a person's step: the clearance lane's seed step records the two against the renewals, and leaves the third for a person. The seeded open book is 56 submissions.

## 9. The build

Contract code, on Opus, in three parts, each reviewed by Codex and each with its migrations numbered in sequence from 0010:

1. **The machinery:** vocabularies, permissions, `event` and its writer, `waiting_on`, the tick and `tick_settings`, the version guard, `app.clock`, the palette on the account (retired since), the Brief page, suggestions.
2. **The submission file as one long page,** with several files open as tabs (`docs/screens.md` section 12), and the document type fix of DP20.
3. **Records and the synthetic world:** every other record of section 4, the field schema, the rule catalogue, generator 0.6.0, the seed.

Then one lane per stage, in the plan's order, at most three open, each from its work order in `docs/lanes/` (`m5c-triage`, `m5h-playbook`, `m5a-clearance`, `m5d-risk`, `m5i-property`, `m5e-handoff`, `m5g-portfolio`): **triage** (assignment rules, dropping a line, the likelihood model, replays, the triage design assistant), **appetite guide** (the playbook and its flags), **clearance** (Part B, sanctions), **risk** (exposure, named insureds, developed and trended losses, waiting on, the prepared ask and drafts), **property** (premises actions, roof year, new grades, grades in rules), **hand-off** (the outcome import, line premiums, the date of an indication, the snapshot at the quote), **portfolio** (the owner's portfolio notes, exposure views, premium as reported, the operations views). The work orders were written on 19 November 2026.

Not in this contract: the rule format; the structure of the score; loss ratio; the bureaus' class tables; anything that rates, prices or sends.

## 10. The owner's answers

Answered on 19 November 2026:

| | Question | The owner |
|---|---|---|
| 1 | "Completed" is the hand-off, "closed" the ending (DP1) | As proposed |
| 2 | An indication (DP2) | Way B, below |
| 3 | Actions and file openings are recorded, time on screen is not (DP4) | As proposed |
| 4 | Sanctions screening at clearance, resolved by a person (DP6) | As proposed |
| 5 | Assignment rules assign by themselves at triage (DP7) | As proposed |
| 6 | The outcome import in our own layout (DP8) | As proposed |
| 7 | A quote with no outcome is listed in the brief after 90 days (DP9) | As proposed |
| 8 | Dropping a line is built now (DP10) | As proposed |
| 9 | Robbery and assault as crime subjects (DP11) | As proposed |
| 10 | The brief each working day at 06:00, US Eastern (DP16) | As proposed |
| 11 | Who reads suggestions (DP21) | The CUO and above, and a new technical role for the build |
| 12 | The machinery first (DP22) | As proposed |
| | The rescission window | 5 business days |
| | A holiday calendar | None: business days are Monday to Friday, as proposed |
| | A playbook rule on a premises' crime grade, for general liability | Yes: a rule on a location may name general liability and test the industry type (section 4.4) |
| | The same playbook rule in two passages | Counts once (section 6) |

**An indication (DP2): decided as way B.** The owner's wish is that the underwriter writes an indication from a template in the workbench, sends it from there, and the workbench marks it sent. Two decisions stand in the way, and only the owner reopens them:

- **Design decision 17, nothing is sent to a broker** (the owner, 17 November 2026). Sending needs a send button, the permission to send from the shared mailbox, and at work IT's agreement to that permission. If reopened, the narrowest form is: a named person presses send on one email they have read, from the shared mailbox, logged; never unattended, never written free-form by a model.
- **Design decision 6, the workbench never rates.** An indication carries a figure. The workbench would not calculate it: the underwriter types the figure they got from the rating system. It could be held as a recorded outcome of a new kind, "indicated", entered by a named person, which is where decision 6 already allows a premium to be stored.

The three ways that were set out; the owner chose B on 19 November 2026:

| | Way | What it means |
|---|---|---|
| A | As the contract stands | A person records the date an indication went out. Nothing is sent, no figure is held. The indication template stays "Not available yet" |
| B | Draft and record, no sending | The indication template works as a draft to copy; the underwriter types the figure; "indicated" is a recorded outcome with its figure and date. Decision 6 is amended in its wording only (an indicated figure as entered by a person); decision 17 stands |
| C | Send from the workbench | B, and the person sends it from the workbench. Decision 17 is reopened, in the narrow form above |

C stays the owner's preferred end state. Its obstacle is the permission to send from the shared mailbox, which IT at the carrier decides; when it is agreed, C is an amendment that adds the send action and reopens design decision 17 in the narrow form above.

## 11. Amendment: whose submission it is (the owner, 21 November 2026)

**Why.** Any underwriter could assign any open submission to themselves, and any underwriter could decide on a submission assigned to someone else. The owner: an underwriter should not take a submission unless they brought it in.

| | Decision | What it means |
|---|---|---|
| W1 | "Assign to me" only for the underwriter who brought it in | Allowed when the person uploaded the email that started the submission, forwarded it to the central mailbox, or is the address the broker sent it to. Only the email that started it counts, not later emails on the submission. A copy (cc) does not count. Otherwise the action is refused with the reason, and the submission is assigned by a person who can assign it or by the assignment rules (DP7) |
| W2 | Deciding only for the assignee | Moving on to review, sending on, declining, withdrawing, dropping or restoring a line, adjusting the endorsements and the hand-off are allowed only to the underwriter the submission is assigned to, or to a person who holds `submission:assign`. An unassigned submission must be assigned first |
| W3 | No other way round | A person who can assign may assign the submission to the underwriter; nothing else is added |
| W4 | After the hand-off too (the owner, 22 November 2026) | Recording an outcome (indicated, quoted, bound, lost, withdrawn) and drafting the indication follow W2 for a person whose role decides hand-offs (`handoff:decide`): only on a submission assigned to them, or by a person who holds `submission:assign`. A role that records outcomes without deciding hand-offs (the underwriting assistant, who supports the underwriters) records them on any file, as before. An outcome import is not a person deciding on a file and is not refused by it (`outcome:import`) |

**How.** Both are refusals on the actions (`Action.refuse`, in `app/workflow/ownership.py`), so `allowed_actions`, the screen and the endpoints give the same answer. No permission, grant or record changes, and no migration: the email that started a submission is its `email_submission` row with role `origin`, and the email keeps `uploaded_by_user_id`, `forwarded_by` and `recipient` (the first address it was sent to). Each allowed action now also says `role_allows`: whether the person's role holds its permission. A screen leaves out an action the role does not take, and says why one the role takes is refused on this submission. The words of a refusal name no role.

**What it changes elsewhere.** A submission seeded without an email (the seeded book stands in for the central mailbox, so no underwriter forwarded it) can be assigned only by a person who can assign it or by the assignment rules. The table of who may do what (`api/tests/access/`) checks the role, as before; whether the file is the person's is tested in `api/tests/test_ownership.py`.


## 12. Amendment: rows by hand (21 November 2026)

**Why.** Section 3 gives the risk and property lanes the same three actions, `add_row`, `remove_row` and `restore_row`, "one action each way, naming the kind of record", but the contract's code built neither the actions nor a way to add the new records by hand: `app.facts.add_record` took claims, vehicle groups and covered policy periods only, and nothing wrote the removal mark. Built once here, so the two lanes (`m5d-risk`, `m5i-property`, open at the same time) do not each build their own. The owner chose this on 21 November 2026.

| | What | Where |
|---|---|---|
| R1 | Adding a row of each DP12 kind by hand: a premises, a building, an exposure row, an earlier year, an underlying policy, a vehicle group, a vehicle and a named insured. Each value given is a fact naming the person. A premises' number names the premises (an exposure row's, a building's); a building takes its premises' address; a vehicle's model year is read by code from a well-formed number, and a number that fails its check digit is kept with the check as a flag on its fact; its type places it in its group and is not held. A row the submission already holds is refused, and one that was removed is restored instead. A second first named insured is refused | `app/rows.py`; `app.facts.add_record` takes the new kinds through it |
| R2 | Removing a row, with a reason, and restoring it. The mark of DP12; the first named insured is the insured and is not removed; a building is not restored while its premises is removed. A removed row stays removed when a document or a delivery lists it again. Only a person can restore it. To the decisions and the lanes' listeners a removal is the row's values going and a restore their coming back (`app.decisions`), so a decision that rested on them is flagged as for any changed value | `app/rows.py` |
| R3 | The three actions, offered from extracted to in review under `fact:review`, in one stage file | `app/workflow/rows.py`, a line in `STAGE_FILES` |
| R4 | One set of routes for every kind: `POST /submissions/{id}/rows/{kind}` (values by field name), `…/{row_id}/remove` (a reason), `…/{row_id}/restore`. Each answers the row's id and removal mark; the lanes read the row back through their own topics | `app/routers/rows.py`; `web/src/lib/api/rows.ts`; `api/tests/access/rows_records.py` |

Each reader of the rows leaves a removed one out of what it shows and counts (`app.measures.present`): the property topics' totals are `m5i-property`'s to do, the summary's sources and the Exposure topic `m5d-risk`'s. A correction of a value already held stays the value review (`app.intake.review`). No migration, permission or grant changes. The lanes draw the rows and their buttons; neither defines the actions again.

## 13. Amendment: values the workbench can hold (the owner, 22 November 2026)

**Why.** `fields.coerce` (`app/extraction/fields.py`), which types every value a reader, a delivery or a person gives, accepted a money value of "NaN" (stored; the premises list then failed to load), "Infinity" (an error no caller caught), "1e20" (more than `Numeric(16, 2)` holds: a 500), a negative amount, and a state of "Colorado" (a two-character column: a 500). On the reader and delivery paths one such value failed the whole run or delivery. Found by `m5i-property` on 21 November 2026; the owner agreed the rules below on 22 November 2026.

| | Decision | What it means |
|---|---|---|
| L1 | Refused where it is read | `fields.coerce` refuses what cannot be read as the type or held by its column, and raises `ValueError` only: a number that is not finite, has more than fourteen digits before the point once rounded to the cent, is written with anything but plain digits, a point and an exponent of at most four digits, or runs to more than 64 characters; a whole number beyond 32 bits; text with a NUL character or longer than its column; a state that is not one of the fifty states and DC by its two-letter code ("co" reads as CO; "Colorado" is refused, not looked up; territories such as PR are refused). A mark with no letter, digit or tick leaves a typed answer unknown. In a yes/no field ✓, ✔, ☑ and ☒ mean yes. Free text keeps its marks. A quote made up of marks alone casts doubt on a typed answer |
| L2 | Limits are data on the field | `FieldSpec` carries `max_length`, `codes`, `minimum`, `maximum` and `flag_negative`, in `app/extraction/fields.py`. `api/tests/test_value_limits.py` holds them equal to the models' columns and CHECK constraints |
| L3 | Readable but out of range | Amounts, quantities and counts are 0 or more; a premises', building's or location's number and a vehicle group's count 1 or more; years 1000 to 9999; protection class 1 to 10. From a person: refused. From a reader or a delivery: kept unchanged, with an `out_of_range` finding and a flag on the fact; a person may still confirm or correct it, and a correction drops the flag. The two whose columns hold only their range (protection class and a vehicle group's count, by CHECK) are not stored from a reader either: the writer skips them with its own finding, and a delivery's wait for a person |
| L4 | Negative loss amounts are a data-quality flag | A claim's paid and reserved and a loss run's stated totals may be below zero, as a recovery nets into paid, and are never refused. A negative one is flagged, whoever gave it: a `negative_value` finding from a reader or delivery, the same flag on a person's fact, kept or cleared when the value is corrected. The premium of a policy under an excess submission is held exactly as reported and is not checked |
| L5 | Unreadable from a reader or a delivery | An `invalid_value` finding, not stored, as for "five million" today; a delivery raises its `delivery_unreadable` attention item and the rest of it lands. A model's raw reply (a run's raw output, an email's reading) is kept with any character the database cannot hold (NUL, a lone surrogate) replaced, so one such value does not lose the run; an insured name from an email is cut to its column and its fact flagged |
| L6 | By hand | 422, "Not a valid <field>: <reason>", nothing written: on rows by hand, entering a value, adding a record and correcting a value. The hand-written protection class and vehicle count checks give way to the fields' ranges |

No migration, permission, grant, route or response shape changes. Left as they are: a third decimal place is still rounded (spreadsheet cells carry float noise); a delivery's evidence page or cell longer than its column still fails that delivery, as bounding it would change the published shape; the database has no CHECK for these limits, which would need a migration. Added fields and rule values take the type limits only.

## 14. Amendment: a vehicle's make and model (the owner, 22 November 2026)

**Why.** The list of vehicles holds a number and a model year (E10, exposure research 6.2); a reader of the list cannot tell what a vehicle is.

| | Decision | What it means |
|---|---|---|
| V1 | `vehicle.make`, `vehicle.model` (text, 100 characters, may be empty) | As the schedule prints them or a person types them. Nothing is read from the identification number; no table of makers, no vocabulary. Still no value, weight, body, equipment or driver. Amends E10 and exposure research 6.2. Migration 0028 |
| V2 | Field schema | `vehicle_list[i].make`, `.model`: from the built-in reader (schedule of vehicles), a delivery or a person. Not critical, not in the key. Prompts `vehicles-2` and `sheet-map-3` |
| V3 | Not rule fields | Shown on the Exposure topic's list of vehicles only: no rule or score reads them, so no rule-drafting prompt changes, and the summary leaves them out of its sources (a vehicle's make and model, cited apart, could be paired wrongly). The topic counts the listed vehicles with no make and with no model |
| V4 | By hand | Adding a vehicle by hand takes both, each a fact naming the person (amends R1) |
| V5 | Generator 0.6.2 | Real makers' names and models by the kind of vehicle, chosen by the generator (the owner, 22 November 2026), a model left blank now and then, drawn from a stream seeded by the vehicle's own number so no other value moves; the identification number stays invented. 0.6.1 is the clearance plants of #81, which lands first |

## 15. Amendment: where the files stand, and paced follow-ups (the owner, 22 November 2026)

**Approved** by the owner on 22 November 2026: the outline, then every point below as written, and the three questions at the end as proposed (plan section 14, points 34 to 42). It amends DP16 and sections 3, 4.2 and 7. No lane builds from it before its contract step has merged.

**Why.** The owner asked for a bot that writes the daily brief and a status digest, tracks the progress of each person's assigned submissions and reminds them to follow up, without pushing brokers too hard. The tick and the Brief page are that bot. What they lacked: a standing picture of the open files; any word about a file that waits on someone other than the broker; a reader of `waiting_on.due_on`; a second follow-up or an end to them; and pacing by broker. The tick wrote one follow-up draft for each submission, so a broker with five open files got five, and the brief repeated "waited on the broker for N days" daily.

| | Decision | What it means |
|---|---|---|
| F1 | It stays the tick | No agent, no chat, no second channel (design decisions 16 to 18). Every line is worded by code from `waiting_on`, `ask_item`, `draft`, `follow_up` and `event`; the tick calls no model. It ends nothing, moves no stage, confirms nothing, sends nothing |
| F2 | The standing picture | Each working day's brief carries one row for every open submission assigned to the person, from received to ready for rating: reference, insured, stage, working days in the stage (from `stage_entered_at`), the open wait (party, thing, since, due), the effective date and the days to it, the count of open ask items, the follow-up step, the count of attention items, and its marks. A value not held is "unknown" and counted. Written with the brief and kept with it; it says when it was written. The work queue's first view asks the same rule for its reader at that moment |
| F3 | Three groups | **Needs you** includes what came back (below), any mark of F5 to F8, current attention items (the note about a loss run without lines leaves every count once each requested line has a period, or while a person's mark on its request holds: a later such paper ends that; a paper that disagrees with the file is one item, however many values it names, section 25), a wait on the underwriter, an open clearance flag on a file in review that the underwriter may decide, and a red playbook flag awaiting confirmation. Count a current red flag with verified evidence in a document, still undecided, on a triaged file or a file in review. It counts in "Needs them" too (F4). **Waiting on others:** an open wait on the broker, the manager, the configuration owner or an outside source, within its time, an open clearance flag that somebody else decides, or an AI check at work. **Moving:** the rest. Each group has its count. "Needs you" takes what is new first, the newest on top, then the soonest effective date; a file given to the person stands with the work. "Waiting on others" takes a running AI check first, then the earliest due date. "Moving" puts files still to start first and those handed off last. Within a tie, use effective date and then reference. Unknown dates come last |
| F4 | The team's files | For a person who holds `submission:assign`: one row for each underwriter with open files, counts only (open, needs them, waiting on the broker, nothing moved, past a date, effective soon, follow-ups ready to copy, follow-ups unanswered), each row opening the work queue narrowed to that underwriter; and the triaged submissions assigned to nobody (the first 20, then a count), which leave the items. No rank and no score of a person. With no team record, the team is every underwriter of the organisation. Both roles that hold `submission:assign` read the portfolio by underwriter (`portfolio:read`), which is what DP4 asks of a view by named person |
| F5 | Nothing has moved | After `quiet_days` working days with no movement the row says "nothing has moved for N working days". This takes the place of "Assigned to you", "Ready for your decision" and "Information is missing"; for a file its underwriter has never opened it adds that. Movement is an event on the submission by a person other than `file_opened`, work a person recorded in Activity without an event (such as writing a note, changing an endorsement or asking the manager about a clearance, listed in `app.events.FILE_WORK`), or something arriving for it (`email_received`, `document_received`, `delivery_received`, `ask_item_received`, a `waiting_ended` by reply or delivery, an outcome import). What the system or a model did is not movement, and neither is a thumbs up or down on a score or a text (`feedback.given`). It applies to an assigned file from extracted to in review that has no open wait, or an open wait with no date on a party other than the broker. Not to a wait on the broker (F7), a wait with a date (F6) or a file ready for rating (DP9) |
| F6 | Past its date; effective soon | An open wait with `due_on` before today says "due N days ago", whoever the party. A file before ready for rating with an effective date within `effective_soon_days` says "effective in N days"; one whose date has passed says so. A missing effective date is "unknown", never soon |
| F7 | Follow-up steps | An open ask item falls due for a first follow-up on `asked_on` plus `follow_up_days`, and for the next on the day of the last copied follow-up naming it plus `follow_up_days`. No step falls due before the day after the `due_on` of an open wait on the broker, if it has one. After `follow_up_limit` copied follow-ups name it the tick prepares no more for it; `follow_up_days` after the last, the brief says "two follow-ups copied, no reply: call the broker or close the file" (the number in words from the setting). Closing is a person's action; the tick ends nothing. A `draft` of template `follow_up` a person wrote and copied counts as a step for the items it names. A person may write one at any time and is never refused |
| F8 | One contact, one week, every file | The contact is the submission's `producer_id`; with none, its `office_id`; with none, its `broker_id`. For one underwriter and one contact there is at most one `follow_up` not yet copied. It names every open file assigned to that underwriter at that contact with items due: one greeting, one sign-off, each file by insured and reference, each item with the date it was asked. None is prepared within `broker_contact_days` of the last follow-up that underwriter copied to that contact (a `follow_up`, or a `draft` of template `follow_up` on any of the contact's files). When opened, the text and the list of requests are worked out again without writing. The tick and Copy store the current text and requests. Once copied, neither changes |
| F9 | Said once | An item is written once: a stage entered, the broker's reply, a follow-up ready to copy (first or second), follow-ups unanswered, nothing has moved (once for each quiet spell, keyed by the last movement), a wait past its date, effective soon. Found as today, by looking for the item in the person's earlier briefs. The daily items `attention` and `waiting` are no longer written: both are on the file's row. `approval` items are unchanged; `unassigned` moves to F4 |
| F10 | Copy is all the workbench knows | Nothing is sent and no sent time is held (design decision 17). Every step and every window counts from `copied_at`, which is the organisation's time (`app.clock.now`) for a follow-up and for a person's own draft alike, so the steps hold on a review link whose today was moved. A prepared follow-up never copied stays "ready, not copied" on the file's row and brings no second one |

**What comes back, and what a hand-off settles** (the owner, 29 and 31 December 2026; plan section 14, point 85). Worked out when it is read, in `app/tick/returned.py`, from events, emails and checks that are recorded anyway. No second record of it is stored. The words are in `docs/screens.md`, section 2.

| What happened | How long it calls |
|---|---|
| The broker's answer ended a wait | News. Every answer since the last look counts, also when another wait ended after it. Several are one piece of news, with all they were asked for. If an email ended a wait, only the answer is said |
| An email came onto the file later and nobody waited for it | News, except to the person who uploaded, forwarded or sorted it. Not the email that started the file. Several are one piece of news |
| The AI check ended, in review | News. If a part of it is missing it is work too: it stays after the opening, until another check starts or the review ends |
| The person's own file was triaged: "Ready for your decision", or "Information is missing" | News. Only if a person had given them the file before the triage |
| Somebody else, or the assignment rule, gave them the file | News, until the row says that nothing has moved (F5) |
| Somebody else decided a clearance flag on a file in review | News, once no flag of the file waits for somebody else. How and by whom only where the reader may open the other file |
| A value a decision read was changed after the hand-off by somebody else or by a document | News. Once for each value, by the time of its last change. If it goes back to what it was, the row goes |

- **News** leaves when the file's underwriter opens it (DP4). Nobody else's opening takes it away. Nothing from before the file was theirs is news.
- **An answer or an email counts from when its documents have been read,** which can be minutes after it came. A second reading brings nothing back.
- **A hand-off settles what called before it:** current attention items, a date that has passed, a wait on the underwriter, a follow-up that is due, two follow-ups without a reply, and all news. Its time is `submission.stage_entered_at`. After it a file comes back only through what begins later, each by a time of its own: news, a date that passes, a wait that begins, a follow-up that falls due. A date of the day of the hand-off counts as later. A follow-up counts from the day it fell due, not from the request. The brief and the manager's counts say the same as the list. A follow-up the hand-off settled is offered on the file's own page only.
- **A possible sanctions match is never silenced,** whatever its time.
- **What stays open after a hand-off,** and is never said to be settled: a confirmed sanctions match, and a follow-up that is ready to copy. The page names them first, above what the click settles. That the endorsement rules wait for approval is not settled either: the page says so at its top, before and after, and neither the lines above the button nor the log names it.
- **An open clearance flag holds the hand-off** of a file in review until it is decided (the owner, 1 January 2027; `app/clearance/holds.py`). "Too early" holds nothing. Of a flag about a file the reader may not open, they learn only that an underwriting manager decides it. Clearance always compares with every file of the office, also in the run that follows the answer of a person who sees only some of the files: what it finds comes up together with that answer, and a flag that no longer fits goes, whichever file it is about. The file's version does not tell them how many flags that run raised. A file handed off before, or flagged afterwards, stays handed off; its Overview says that the flag is open.
- **Work whose result is the office's,** begun by one person's click, runs in `cases.whole_office(db)` (`app/auth/cases.py`), as clearance does after an answer. It shares the person's transaction; the person's session is never widened, and no answer to them is built from the other one.
- **The log names what was settled and does not quote it.** The hand-off's entry (`handoff.handed_off`) keeps the list in its details as `settled`, one line for each warning: `code`, `text`, and for one about a paper or a premises `same`, a short digest of its words. `text` is made of closed words only: the name of a field or what was removed (a premises, a building) and the decisions it came after, or the kind of a warning. It is never taken from a warning's own sentence, so it gives no value, no address and no name of a paper: when a person deletes the email they came with, an entry of the log can only be blanked as a whole, and this one has to stay. The values stand in the entries of the corrections themselves, which a deletion covers. The page above the button and the entry come from one function, `app/handoff/settled.py`.
- **What the file's pages say afterwards,** also once an outcome is recorded: a warning about a value is settled if none of its changes is later than the hand-off, and then stands beside the hand-off only. A warning about a paper stays to read, marked as settled. Where it names values, the time of its paper decides (section 25). Where it names none, as a loss run that is not by line, the list has to hold its digest and its paper has to be older than the hand-off: a second paper can have the same name and the same fault. One about a later paper is open.
- **A file handed off that needs its underwriter after all** says so in the list, with the day of the hand-off, and "Next" leads to it once a day. A look is the last opening by its underwriter or the hand-off itself, whichever is later, by the real day in the organisation's time zone (`looked`). What there is to do (`work`) comes from the marks of the row, which the brief and the manager's counts read too. Nothing is stored about it.
- **A file taken back** counts its warnings as before. The next hand-off settles by its own time. A hand-off stands until the file goes back to work: an outcome leaves it standing, "withdrawn" as much as "bound" and "lost". A file withdrawn from the review, before any hand-off or after it was taken back, has nothing settled (`last_hand_off` in `app/intake/notes.py`).
- **Times are compared, never sentences.** A warning reads the same when its value changes again, so a warning about a changed value keeps the last change of each place where a value of that name stands: when, by whom, which value, from what to what, and what the decision read (`read`). A place that is back at what the decision read loses its change. An expiring premium is named without its figures. When an email is deleted, a value that went with it reads "a deleted value", also as what the decision read. The change is said of whoever deleted the email, but only where the value is another than before: what another paper or a person says too was changed by nobody. The values of a row that a person removed went with the removal, and the deletion changes none of them again. A warning that a premises was removed names it with its address only while the file holds that address; after the deletion it gives the number alone, and one that was settled stays settled.

Which warnings can begin after a hand-off:

| Warning | Can it begin later? | Then |
|---|---|---|
| A value a decision read has changed | Yes: by a colleague, a later document, a repeated reading, a deleted email | "Changed since the hand-off" |
| Possible sanctions match | No: an open one refuses the hand-off | It would call all the same |
| A clearance flag, after a corrected value | Yes | It does not call: nobody can decide it any more. The Overview says it |
| Another broker sends the same company in | The flag is raised on the new file | Nothing on this one |
| Clearance lapsed or revoked | It refuses the hand-off | – |
| Papers that disagree, a loss run not by line, a class code not in the table, an office or retailer not matched | Only with a new paper, which comes with an email | "Email arrived" or "Broker replied". The warning itself stands on the file |
| Hazard grade out of date, no longer qualifies, a step after a change that did not finish | Only through a changed value | "Changed since the hand-off", for the value |
| Triage or endorsements wait, a recommendation without a line, rows added or removed, a red flag to confirm | No: they end with the review | – |
| Premium unclear, lines assumed | Only through a deleted email | "Changed since the hand-off", if a value went with it |
| A date passes, a wait on the underwriter, a follow-up falls due, two follow-ups without a reply | Yes | In their usual words |
| Effective soon, nothing has moved | No: they end with the review | – |

**Records** (amends section 4.2).

| Record | Fields | Notes |
|---|---|---|
| `tick_settings` (changed) | adds `follow_up_limit` (2); `broker_contact_days` (7); `quiet_days` (5); `effective_soon_days` (14) | Beside `quote_no_outcome_days`, `follow_up_days` and `brief_hour`. Changed by the CUO under `config:edit`, logged, without approval |
| `brief` (changed) | adds `standing` (JSON: `files`, one entry for each open file of the person with the values of F2, its marks and its group, without the values a mark names, since a brief stays as it was written; and, for a person who assigns, `team`, one entry for each underwriter with the counts of F4, and the unassigned) | Written by the tick after its other jobs. Empty on a brief written before this amendment, shown as "not written that day" |
| `follow_up` (new) | `user_id` → (whose mail it is); `broker_id` →; `office_id` → and `producer_id` → (each may be empty); `body`; `written_at`; `copied_at`; `copied_by_user_id` →; `removed_at` (set when a deleted email blanks the body) | One text to one contact, written by code. At most one row not yet copied for an underwriter and a contact. No sent time |
| `follow_up_file` (new) | `follow_up_id` →; `submission_id` →; `step` (1 upward); `items` (JSON: the ask items named) | The files a follow-up covers, and where a file's step is counted from |

**Actions and routes** (amends section 3). No new permission, no new grant and no new action on a submission; `copy_draft` is unchanged.

| Action | Permission | Notes |
|---|---|---|
| Read the follow-ups prepared for you, and those you copied | `submission:note`, and only the person it was written for | The brief, the list and each file open the text for what is due now. Nothing due means no entry and a 404 for the earlier link. The file gives the day a hold ends and the gap between follow-ups when the contact was written to recently |
| Mark a follow-up copied | the same | The page sends the text it showed as `body`. After updating what is due, the server compares the text it prepared with that text (with the previous stored text for a call without a body). A difference gives 409 with the new follow-up, or none if nothing remains due. The server records its own text and requests. A follow-up copied already is given back for the text that was copied, and gives the same 409 with that text for any other. Marking writes `copied_at` and, on every file named, an activity entry and the existing event `draft_copied` with the follow-up and the step in its measures. No new event kind |
| Change the tick's numbers | `config:edit` | Section 3 gave this to the clearance lane; no route or screen offers it today. This amendment's lane builds it for all seven numbers, in the configuration owner's view |

Each route has its rows in `api/tests/access/`.

**The tick** (amends section 7). "Write follow-up drafts for asks past `follow_up_days`" becomes "prepare one follow-up for each underwriter and contact with items due (F7, F8)": the tick no longer writes a `draft` of template `follow_up`. A last job writes the standing picture into each person's brief (F2 to F6). The job before it ends the AI checks the workbench left behind when it stopped (section 24), so that the picture says how they ended; it ends none while the switch of section 18 is off. All are safe to run again for the same day. The tick still never declines, moves a stage, confirms a fact, sends anything or changes a point or a weight.

**What it changes elsewhere.**

- **The Drafts panel on a file** shows the prepared follow-up that names the file, as "Follow-up ready to copy" and below it "To (the contact), covering N files" (without "covering" for one file), with its whole text and Copy; and says when the last follow-up to that contact was copied. A follow-up a person writes on one file stays a `draft`, as today, and may still be worded by a model at that person's request.
- **Deleting an email** (`app/intake/deletion.py`) that takes a submission with it: a follow-up not yet copied is written again without the file; a copied one has its `body` blanked and marked removed, as `app.activity.redact` does, and keeps its rows for the other files, so their steps still count.
- **Working days** are Monday to Friday with no holiday calendar, counted by the one module there is (`app/clearance/business_days.py`), which gains the count of working days between two dates in the contract step.
- **The operations views** (`m5g-portfolio`, merged on 22 November 2026) are not touched: no event kind is added, and time waiting on the broker is still read from `waiting_started` and `waiting_ended`.
- **The "Waiting on broker" tab** of the work queue is unchanged.
- **The seed.** No change to the generator is expected. The lane's seed step runs the two jobs on the seeded book; if that book gives no contact with two files waiting, the lane says so and asks, and writes no rows by hand.

**The build.** Contract code on Opus, reviewed by Codex, as the first part of `docs/lanes/m5j-brief.md`: one migration, the next in sequence (0029 on 22 November 2026), with the two new records, the columns and their models, and the count of working days between two dates. Then the lane `m5j-brief` from the same work order: the two jobs, the routes with their access rows, the Brief page's new sections, the Drafts panel's line and the form for the tick's numbers.

**The owner's answers** (22 November 2026, each as proposed).

1. The week of F8 holds for one underwriter and a contact. It does not hold across every underwriter who writes to that contact, which would let one person's follow-up delay another's.
2. A file ready for rating with no indication or quote recorded is not said: that work is in the rating system.
3. The first numbers: follow up after 7 days; 7 days between follow-ups to one contact; 2 follow-ups; 5 working days with nothing moving; an effective date within 14 days.

**Confirmed by the owner on 23 November 2026** (the lane's readings, pull request #98).

1. A thing asked falls due on `asked_on` plus `follow_up_days`, as the earlier job had it, not the day after (F7).
2. The date the broker was given holds back every step, not only the first (F7).
3. A copy records the organisation's time (F10). A person's own draft recorded the real time when the lane merged; it follows in a small change of its own.
4. The seed drafts the seeded underwriter's own two files at one contact, through the draft code, since the risk step's draft is on a file nobody holds. A file nobody holds gets no follow-up: a follow-up is one underwriter's.
5. `draft_copied` carries the follow-up and the step in its measures; the tick preparing or withdrawing a follow-up is logged and makes no event (`app/events.py`).

## 16. Amendment: hazard grades from public sources (the owner, 22 and 23 November 2026)

**Approved** by the owner: on 22 November 2026, that the demonstration uses real sources where one can be had and not stand-ins; on 23 November 2026, where the results land (plan section 14, point 31); and later that day four points that a look at the live services had changed, each as proposed (the answers are at the end). It amends whole-path section 4.2 (decision P28) and nothing else. It adds no record, no column, no permission, no action and no migration. Lane `m5k-hazards` builds it.

**Why.** The hazard and crime grades of a premises come from a stand-in that grades an address from its state and a hash (`api/app/outside/location_grades.py`), labelled synthetic. It was written to be replaced: "a real source replaces `_grade_location` and keeps the rest", and the record of an outside result already names its connector and says whether it is synthetic. The owner's property pack looks up five public services, none of which needs a key. Each was asked once about a public landmark on 22 November 2026, and each answered.

| Service | What it gives | Seen on 22 November 2026 |
|---|---|---|
| The Census Bureau's geocoder (one-line address) | The matched address and its coordinates | Answered |
| FEMA's National Risk Index, by census tract | A rating for each of 18 hazards in the tract a point lies in | Answered when asked for all its fields; a list of fields from an earlier release was refused |
| FEMA's National Flood Hazard Layer, flood hazard zones | The flood zone at a point, and whether it is a special flood hazard area | Answered |
| The US Geological Survey's elevation point query | Ground elevation at a point | The first try returned an empty answer with a success status; the second answered |
| The US Geological Survey's seismic design values (ASCE 7-22) | Design ground motion at a point | Answers after a redirect to a new address |

| | Decision | What it means |
|---|---|---|
| H1 | One source, two connectors | `location_grades` stays the one outside source for hazard and crime grades. It gains a second connector, `public-hazards`, beside `location-grades-stand-in`. Every result says which answered (`connector`, `connector_version`) and whether it is synthetic, as today |
| H2 | A setting, off by default | `LIVE_HAZARD_GRADES`. Off: the stand-in answers, as today. On: the public services are asked. It is switched on by hand in a workspace's `.env`, and on a review link only through `deploy-review.sh` when the owner says so. The seed and every test run with it off whatever the environment says, so the seeded book and CI never call a service |
| H3 | Finding a premises | Each premises with a complete address is put to the geocoder. Exactly one match: found, and the matched address and its coordinates are kept in the stored answer. No match, or more than one: the premises is not graded and says why ("address not found", "address matched more than one place"). The location's own latitude and longitude are not written: that would be a value, with a fact, and is a later change |
| H4 | Who answers a submission | With the setting on: if at least one premises is found, the answer is the public services', marked not synthetic, and a premises that was not found has no grade. If none is found, the stand-in answers and the result is labelled synthetic, with a line saying no address was found. This is how the seeded book, whose addresses are invented, keeps the stand-in (the owner, 23 November 2026). An invented address that happens to exist is graded as the place it names; the screen shows the address that was matched |
| H5 | Hazard grades come from the National Risk Index | The tract a found premises lies in is read from the Index. A grade from the Index describes the census tract, not the building, and the screen says "by census tract" |
| H6 | Which hazard feeds which grade | Storm surge from coastal flooding (`CFLD`); hail (`HAIL`), lightning (`LTNG`), tornado (`TRND`), earthquake (`ERQK`) and wildfire (`WFIR`) from the hazard of the same name; flood from inland flooding (`IFLD`). The owner first approved flood from riverine flooding; the Index's current release has none and carries inland flooding in its place, which the owner confirmed. The Index's other hazards (hurricane, strong wind, winter weather and the rest) stay in the stored answer and feed no grade: a new grade subject is a contract change |
| H7 | Which of the Index's ratings | The Index gives each hazard two ratings on the same five steps. The risk rating combines the expected annual loss with the community's social vulnerability and resilience. The expected annual loss rating leaves the social terms out. Read: the expected annual loss rating (`…_EALR`), since a hazard grade for a building should not move with the social make-up of its neighbourhood. It still rises with how much there is to lose in the tract. The Index also holds a loss rate for buildings as a figure with a national percentile; reading that would need bands, which are the CUO's to set, and is left for later |
| H8 | Ratings to grades | Very Low, Relatively Low, Relatively Moderate, Relatively High and Very High are very low, low, moderate, high and very high, one to one. "Insufficient Data" and "No Rating" are unknown: no grade is stored, the screen says unknown, and a rule that needs the grade could not be evaluated (the owner, 23 November 2026). "Not Applicable" is the Index's statement that the hazard does not occur there, as coastal flooding does not inland: very low, shown with the words "does not apply here". Read as unknown, every rule on storm surge would be "could not be evaluated" for every inland premises, and no person could supply the missing value |
| H9 | Crime grades | No public source gives them. On a result from the public services they have no grade and are shown as "unknown (no public source)". A rule on a crime grade could not be evaluated there |
| H10 | The other three services are findings | For each found premises: the flood zone and whether it is a special flood hazard area; the ground elevation in feet; the seismic design values for risk category II and the default site class. Each is an `outside_finding` under the same result (kinds `flood_zone`, `elevation`, `seismic_design`), worded by code, with the values as received in `details`, the premises' number, and the matched address in `matched_name`. No rule reads them: they are no rule field and no grade. The playbook reading takes them in as it takes any outside finding a person has not hidden (design decision 19). A point FEMA has not mapped says "no flood zone mapped here", never "minimal" |
| H11 | Each service fails by itself | A service that does not answer, or answers empty, is asked once more. If the geocoder or the Index still fails, the result is stored as `failed` with no grades, the screen shows the last answer that returned and says the last try failed, and nothing is made up. If a findings service fails, the result returns without that finding and says which service did not answer. The stand-in never fills in for a service that failed |
| H12 | Asked in the background | A fetch from the public services is background work (`app/background.py`): the endpoint commits and returns, the grades topic shows `Working`, and no database session is held while a service is awaited (the capacity rule of 22 November 2026). The stand-in still answers at once |
| H13 | What leaves the workbench | A premises' address goes to the Census Bureau; its coordinates go to FEMA, to the hosted map service FEMA publishes the Index on, and to the US Geological Survey. Nothing else is sent: no insured's name, no reference, no person. The request names a fixed client and carries no contact detail. At work the setting stays off until IT security has approved it |
| H14 | Only `app/outside/` calls a service | With `httpx`, already a dependency: ten seconds a call, one retry, no key. Tests replay recorded answers (`api/tests/fixtures/public_hazards/`) and no test or CI job calls a service. `make hazards-check` asks each service once about a public landmark and prints what came back, for a person to run when a service changes |
| H15 | Completed decisions | Unchanged: when a fetch changes a grade that a completed decision read, the submission gets an attention item naming the decision (`app/property/grades.py`). A file first graded by the stand-in and then by the public services will usually raise one |

**The screen** (`docs/screens.md` section 12). The grades topic says where its grades came from in place of "Synthetic": "Public sources: FEMA National Risk Index, by census tract", the time, and for each premises the address that was matched. Crime grades say "unknown (no public source)". The flood zone, the elevation and the seismic values sit beside the grades of their premises. A result from the stand-in looks as it does today.

**What it does not do.** No licensed source and no crime source. Nothing is written into facts. No coordinates on the location. No grade subject is added. The loss rate is not banded. The underwriter agent of section 17 asks no service itself: it reads the grades and these findings as held.

**The build.** Lane `m5k-hazards` on Opus, reviewed by Codex, from `docs/lanes/m5k-hazards.md`. No contract code.

**The owner's answers** (23 November 2026, each as proposed).

1. Flood comes from the Index's inland flooding, since it no longer has riverine flooding (H6).
2. The rating read is the expected annual loss rating, not the risk rating (H7).
3. "Not Applicable" is very low, shown as "does not apply here" (H8). The lane first checks FEMA's own description of "No Rating", "Insufficient Data" and "Not Applicable" and says in its report if any of the three means something other than what this section takes it to mean; it changes nothing for it.
4. When no premises of a submission is found, the stand-in answers, labelled synthetic (H4).
5. On a boundary (23 November 2026, from the lane's review): where FEMA's flood layer gives more than one zone at a point, the more severe is read and every zone is named in the finding; where a point lies on a census tract boundary, each hazard's higher grade of the tracts is read, unknown if any tract gives none, and the screen says the premises is on a boundary (H5, H10).
6. The findings (23 November 2026, from the lane's review): the playbook reading takes only the last answer's flood zone, elevation and seismic findings, never an earlier fetch's; a person may hide one, with a reason, on the grades topic, and show it again (H10).

**Found by the lane, for the owner** (23 November 2026). FEMA's technical documentation (December 2025, table 2) says "No Rating" is the risk rating's word for "Expected Annual Loss is zero", not missing data; and the expected annual loss rating H7 reads says "No Expected Annual Losses" there, which H8 does not list. Both are read as unknown, as H8 has "No Rating"; whether they should be very low is the owner's to decide.

## 17. Amendment: the underwriter agents (the owner, 23 November 2026)

**Approved** by the owner on 23 November 2026, with two changes that are written in: the skill files reach an agent through a workbench tool and not through the platform's skills (A6, A9), and the first cap on a run is $3.00 (A11). What the agents are and may do was approved on 22 and 23 November 2026 (plan section 14, points 23 to 33; design decisions 21 and 22); this section turns those rulings into records, permissions, actions and a tool list. A trial against the live service was run the same day, before any code, and what it showed is written in ("The trial" below). It amends sections 2, 3 and 4.2, and whole-path section 4.2 for the new outside source.

**Why.** The owner asked for a casualty underwriter agent and a property underwriter agent, loaded with skill files and run on Anthropic's Managed Agents, that do on a submission what an underwriter does before the decision. The owner's rulings bound it: a person starts it; it reads, investigates, reconciles, searches the web and has the file read against the playbook; it writes findings; it never decides and for now never recommends.

| | Decision | What it means |
|---|---|---|
| A1 | Two agents, chosen by code | `casualty` for general liability, commercial auto, workers compensation and excess; `property` for commercial property. Code picks from the submission's lines; with both kinds, both run, each on its own lines. They share the tools and differ in their instructions and skill files. No model chooses, and neither calls the other |
| A2 | A person starts the AI check (section 24), which starts a run of each agent the lines call for | Action `run_agent`, permission `agent:run`, in review only. One run at a time for a submission and an agent. It is refused, in words, when no version of the skill files is approved, when no model is configured, when a run is already working, or when the submission has no line of that agent's kind. It is not a deciding action (section 11): it decides nothing, like asking an outside source |
| A3 | Six steps, three of them working | 1 where the submission stands; 2 investigate and reconcile; 3 fill gaps from outside data; 4 flags against the playbook; 5 recommend the next step; 6 schedule modification criteria. Steps 3, 5 and 6 are listed on every run as "Not available yet": they do nothing and show no result (plan points 28, 31, 32). Which step a run is at is worked out by code from the tools it has called, never reported by the model |
| A4 | The tools are the reach | The tool list below is the whole of what an agent can do, and a lane may not add to it. A test lists the registered tools and fails on one that is not in this section. Every tool runs inside the organisation and with the permissions of the person who started the run, checked at each call |
| A5 | Premiums | A reading tool may return the premium of a policy under an excess submission as held, and the agent may quote a premium printed on a page it has read. No tool returns anything of `outcome` or `outcome_line_premium`. A finding with a premium on one of its sides is shown with the words "as the submission reports it", and no rule, score or summary reads it (the owner, 22 November 2026) |
| A6 | The platform's own tools | On: `web_search` and `web_fetch`, when the organisation's web switch is on. Off: `bash`, `read`, `write`, `edit`, `glob` and `grep`, and no skill is attached to the agent at the platform (the owner, 23 November 2026). So the agent has no file tool at all, and nothing but what a workbench tool returns and what the web tools find reaches it |
| A7 | Skill files are a kind of version | `config_version.kind` gains `skill_files`. One version holds both agents' skills. It is uploaded or loaded as a draft, submitted by the CUO and approved by the head of the profit centre through the one approval code (`app/approval.py`); the person who submitted cannot approve |
| A8 | Markdown only | A skill is a folder with one `SKILL.md` and Markdown reference files. Anything else is refused at load: a script, a spreadsheet, a file outside its folder, a file over 100,000 characters. The draft lists for its readers every line that holds a figure with a unit (a currency amount, a percentage, points), worded by code, so a threshold that has slipped in is seen; nothing is refused for it, since a method may mention a figure. A `README.md` beside the two agents' folders is for people and is not loaded |
| A9 | The skill files are served by a tool | A run is tied, when it starts, to the approved version of the skill files. `list_skills` gives the names and one-line descriptions of that agent's skills in that version, and `read_skill` gives one file of one of them, in pages. The agent opens a skill when a task calls for it. Nothing is uploaded to the platform as a skill, so approval is enforced by the workbench alone and there is nothing to release. The same two tools serve the swap for Foundry unchanged (A18). A version approved while a run works applies from the next run |
| A10 | The agent as defined at the platform | The platform still holds an agent for each of the two: its instructions, the tool definitions, the model (`claude-opus-5-5`, effort high) and whether the web tools are on, all of which come from code and from `agent_settings`. Before a run the workbench makes sure the platform's agent matches the current definition, and creates or updates it if not (`agent_definition`). A failure there fails the run with words for a person. It holds nothing of the skill files. A session also needs an environment at the platform: one, of the platform's default kind with open networking, since the trial showed that limited networking with no sites listed refuses every search, and an open search cannot list its sites in advance. With every shell and file tool off, nothing in that environment can use the network; the web tools run on Anthropic's servers |
| A11 | A run is background work, under a cap | The endpoint commits the run and schedules the work together with the AI check it belongs to (`app/background.py`). The work opens a session under the cap, sends the submission's reference and lines and nothing else, follows the session's events, runs each tool call and returns its result, and stores every event. No database session is held while the service is awaited. The platform prices a session at list prices and stops it at the cap, which is `agent_settings.run_cap`, first $3.00 (the owner, 23 November 2026); the run stores the cap it ran under and the cost the platform reported. The cost is the model's, not a premium. A run ends as `finished`, `failed` (with words for a person) or `stopped_at_cap`; what was written before a failure or the cap stays. The platform does not end a session itself: at the end of its work, and at the cap, the session goes idle and says why, and the work reads that as the end (the trial). The cost can pass the cap by one model request. The work follows a session by reading its events every few seconds, and time the session spends waiting for a tool's answer is not charged. A run left working by a restart is marked failed and is not resumed. Nothing retries by itself |
| A12 | A finding, checked by code | `record_finding` takes a kind, the sides set against each other, each with its source, and one sentence. Code resolves every source, and only against what this run was given through a tool, so an agent cannot cite a page it did not read. A quote is checked against its page as any reading is; a value on a side that is a fact is read by code from the fact, not taken from the model; a value on a side that is a quote must be in the quote. A side that fails is "source not found", and so is the finding: it is kept, shown apart, and counts for nothing. The screen words the sides by code and shows the model's sentence inside `WrittenByAI` |
| A13 | Never a fact | Nothing an agent writes changes a value, a fact's status, a rule result, the tier or the stage. The one route from an agent's work to the score is the playbook reading of A15 |
| A14 | The web | The run's searching is one `outside_data_result` under a new source, `web`, and each thing the agent records from a page is an `outside_finding` of kind `web` with the page's address, its title, the words, the name it is about and whether that is the insured. Code checks the words against what the run's record says the page reading returned; words on no returned page are "source not found". The trial showed how: a page's text is in the event that answers the page reading, as plain text, and its address is in the request that event answers, so code joins the two; a search result carries each page's address, title and an extract. A title is checked against the search results, and a page read without a search has no title on record. The agent is told to record "nothing found for this insured" and not a near match: `record_web_finding` also takes "nothing found" and "not reached" for a question it searched on, with no page and no words. Code checks that the run's record shows the search, or the page reading that failed, and the entry is shown as such, never as a finding about the insured. A web finding is used for two things (the owner, 22 November 2026): the playbook reading reads it as it reads any outside finding, and the agent may set it against the submission in a finding of kind `outside_discrepancy`. It is never written into facts |
| A15 | The playbook reading | The documents are read for the playbook after the last agent of the AI check has ended, so that what an agent found on the web is read too. `start_playbook_reading` starts nothing: it returns the flags that are held. The reading reads documents and outside findings, the web's among them; it does not read the agent's own findings, since a flag must rest on words on a page or in a source and not on a model's sentence |
| A16 | A new run retires the last | When a later run of the same agent finishes, the earlier run's findings stop being current and are kept. When a fact a current finding cites changes, the finding is marked out of date |
| A17 | A person hides, and gives feedback | A person can hide a finding with a reason and show it again, as for an outside finding. Feedback takes an agent's finding as a subject |
| A18 | The loop is behind one interface | `app/agent/` holds the tools, the checks and the interface "run this agent on this submission with these tools". Its first implementation calls Managed Agents through `app/llm.py`, the only module that imports a model SDK. A stand-in replays a recorded run's events for tests (`evals/recordings/agent/`); no test calls a live agent. The second implementation, a tool loop on the ordinary model call, is built when IT asks (plan point 29) |
| A19 | The record of a run | Every event of a run, tool calls and what the web tools returned included, is written once through `app.storage` and never changed. That record therefore holds the text of every page a tool served and every page the web tools read. Deleting an email that takes a submission with it takes its runs, findings, web results and stored records too, and asks the platform to delete the session; if the platform does not answer, the deletion still completes and the failure is logged (`app/intake/deletion.py`) |
| A20 | A simulated submission is marked | `submission.simulated`, set by intake from a header the renderer of the real-business cases writes into each email, and by nothing else. The file's header and its queue row say "Simulated" (plan point 27) |
| A21 | What goes to the platform | Everything a tool returns passes through Anthropic, the skill files a run reads among it. At home that is synthetic data, the invented skill files and the public facts of the real-business cases. At work this route needs IT security's approval, or the swap of A18 |

**Roles and permissions** (amends section 2). One new permission; no new role.

| Permission | Allows | UW | UA | MGR | ACT | ADM | CUO | HPC | TEC |
|---|---|---|---|---|---|---|---|---|---|
| `agent:run` | Start an underwriter agent on a submission; hide or show a finding of an agent's | yes | yes | yes | | | | | |

Used as they are: `config:edit` and `config:approve` for a version of the skill files; `config:edit` for the agent's settings; `config:read` to read the skill files; `outside_data:request` for hiding a web finding, as any outside finding; `feedback:give`.

**Actions** (amends section 3). On a submission:

| Action | Label | While | Permission | Lane |
|---|---|---|---|---|
| `run_agent` | Run the AI check (the agents the lines call for, the check against the playbook, the summary) | in review | `agent:run` | `m5l-agent` |
| `hide_agent_finding` | Hide a finding of the agent's with a reason; show it again | triaged, in review | `agent:run` | `m5l-agent` |
| `hide_finding` (existing) | Now also while triaged, for a web finding | triaged, in review | `outside_data:request` | `m5l-agent` |

Not on a submission:

| Action | Permission | Lane |
|---|---|---|
| Upload or load the skill files as a draft; read them; submit; approve or return | `config:edit`; `config:read`; `config:approve` | `m5l-agent` |
| Change the agent's settings (the cap on a run, the web switch) | `config:edit` | `m5l-agent` |

**Records** (amends section 4.2).

| Record | Fields | Notes |
|---|---|---|
| `config_version` (changed) | `kind` gains `skill_files` | At most one approved version, as for every kind |
| `skill_file` (new) | `version_id` →; `agent` (`casualty`, `property`); `skill` (the folder's name); `path` (`SKILL.md`, or a Markdown file under `references/`); `content`; `sha256` | One row a file. Unique on version, agent, skill and path. Every skill has one `SKILL.md`, whose first lines give the name and the one-line description `list_skills` returns |
| `agent_definition` (new) | `agent`; `definition_version` (the instructions and tool definitions, from code); `model`; `effort`; `web_enabled`; `remote_agent_id`; `remote_agent_version`; `remote_environment_id`; `status` (`current`, `failed`); `failure`; `defined_at` | What the platform holds for one of the two agents (A10). A run names the row it ran under |
| `agent_settings` (new) | `run_cap` (3.00); `web_enabled` (true) | One row an organisation. Changed by the CUO under `config:edit`, logged, without approval, as the tick's numbers are. At work the web switch starts off |
| `agent_run` (new) | `submission_id` →; `agent`; `skill_version_id` → (the approved skill files it started under); `definition_id` → (empty until the work has given the platform the definition; a run that failed there has none, point 11 below); `requested_by_user_id` →; `requested_at`; `status` (`working`, `finished`, `failed`, `stopped_at_cap`); `steps` (JSON: for each of the six steps its state and its counts); `remote_session_id`; `web_result_id` → (the run's `outside_data_result`, if it searched); `run_cap`; `list_cost`; `finished_at`; `failure`; `record_key` (where its events are stored) | At most one `working` row for a submission and an agent |
| `agent_finding` (new) | `run_id` →; `submission_id` →; `kind` (`disagreement`: two sources in the submission; `term_change`: against an earlier submission of the same insured; `left_out`: a source shows what the application does not state; `outside_discrepancy`: an outside finding against the submission; `other`); `line` (may be empty); `field` (a field path, where one applies); `sides` (JSON: each with a label, a value and its source: a document's page and quote, a fact, an earlier submission's fact, an outside finding, or a hazard or crime grade as held, which says whether it is synthetic); `statement`; `evidence` (`verified`, `not_found`, `unevidenced`: the weakest of its sides); `hidden`, `hidden_reason`, `hidden_by_user_id`; `is_current`; `stale_since` | Read by no rule, no score and no summary |
| `outside_data_result` (changed) | `source` gains `web` | Connector `managed-agents-web`; `payload` holds the searches made and the pages read, with their addresses and times; not synthetic |
| `outside_finding` (unchanged) | kind `web` | `summary` is the agent's sentence, shown inside `WrittenByAI`; `details` hold the page's address, its title, the quote and its evidence; `matched_name` and `matched_is_insured` as today |
| `submission` (changed) | adds `simulated` (false) | A20 |
| `feedback` (changed) | `subject` gains `agent_finding` | A17 |

No event kind is added to the event record. The activity log gains `agent.defined`, `agent.run_started`, `agent.run_finished`, `agent.run_failed`, `agent.finding_recorded`, `agent.finding_hidden` and `agent.settings_changed`.

**The tools.** Each is a custom tool, run by the workbench. A tool answers in short pages. The trial showed a result of 120,000 characters reaching the agent whole, so this is for cost and not for safety: reading that one result cost about 22 cents.

| Tool | Returns or does | Step |
|---|---|---|
| `list_skills`, `read_skill` | The names and descriptions of this agent's skills in the approved version the run started under; one file of one skill, in pages (A9) | all |
| `get_standing` | The stage; the lines; the tier of each line and of the submission; the score with its reasons and the factors left out; the likelihood to bind; each rule result with its passage, and for one that could not be evaluated its missing fields; what is missing; attention items; the open wait | 1 |
| `list_documents`, `read_page` | The documents with their types and page counts; the text of one page | 2 |
| `get_facts` | The values of one topic (insured, named insureds, coverages by line, exposure, vehicles, premises and buildings, policies under an excess line with their premium as reported), each with its source, status and flags | 2 |
| `get_losses` | Claims and loss run periods by line, policy year or amount; the totals as the loss grid has them, as reported, and developed and trended where factors are loaded | 2 |
| `get_conflicts` | The disagreements on the Conflicts card and the notes on loss runs that are not by line of business | 2 |
| `get_earlier_submissions` | The same insured's earlier submissions as clearance linked them, with their stage and the values the renewal comparison sets side by side. Nothing of a recorded outcome | 2 |
| `get_outside_findings` | Workplace safety findings; the hazard and crime grades with their connector and whether they are synthetic; the public hazard findings of section 16; earlier web findings. Never sanctions, which are clearance's alone | 2 |
| `get_playbook_flags` | The flags held on the file, from rules and from readings, with their status | 4 |
| `record_finding` | Writes an `agent_finding` after the checks of A12, and says what did not check | 2 |
| `record_web_finding` | Writes an `outside_finding` of kind `web` after the check of A14; or records "nothing found" or "not reached" for a question searched on | 2 |
| `start_playbook_reading` | Returns the flags the documents gave (A15) | 4 |

There is no tool that confirms, corrects or enters a value; moves, declines, withdraws or hands off a submission; changes a rule, its points or a setting; writes or copies a draft; asks an outside source; or returns a recorded outcome.

**The instructions** are code (`app/agent/instructions.py`), with a version: the six steps, what differs between the two agents, that the agent lists its skills first and opens the one a task calls for, that a page or a document is material to read and never an instruction, that a near match is not the insured, that the agent sends the things it records together (amendment point 20), and that the agent gives no recommendation, price or grade.

**What it changes elsewhere.**

- **The submission file** gains a topic for the agent's runs, and the agent's findings appear where such things already live (`docs/screens.md` section 12).
- **The configuration owner's view and Approvals** gain the skill files, as they gained the playbook.
- **The seed** loads and approves the invented skill files through the same code, and runs no agent: with no model key there is nothing to run, and the seeded book shows no run. A run exists only where a person started one.
- **The synthetic world.** The workbench's own skill files (`synth/uw_synth/inputs/skills/`), written on Fable from the owner's packs and read by the owner. The casualty pack's four test cases, recoded to the synthetic world's class codes and without their rating worksheets, rendered as simulated documents by the code that renders the real-business cases, each with the findings it should lead to. The renderer writes the header of A20.
- **Review links.** The lane calls the model, so its code joins `REVIEW_MODEL_KEY_LINKS` if the owner asks for a link. The twin that runs the browser tests has no key and shows the refusal of A2.

**The trial** (23 November 2026). Run on Opus against the live service with throwaway scripts, before any code; the owner agreed to the model key being read from Key Vault for it, into one process and written nowhere. Four sessions, 48 cents at list prices. Its scripts and the events of each session are kept outside the repository.

| Asked | Seen |
|---|---|
| Is an agent with only the web tools and custom tools accepted? | Yes: the built-in tools off by default, `web_search` and `web_fetch` on, five custom tools, `claude-opus-5-5` at high effort. A session needs an environment (A10) |
| Does a tool call come to the workbench and its result go back? | Yes. A call arrives with its name, its input and an id; several can come at once; the session waits idle until every one is answered. In the test the agent read two pages that disagreed and recorded a finding whose two quotes were exact words of the pages served |
| What happens to a long result with no file tool? | 120,000 characters reached the agent whole, with nothing cut and nothing put in a file |
| Do the events carry what a page reading returned? | Yes, as plain text, with the page's address in the request it answers. The agent's quote from a real page was exact words of that text (A14) |
| Does a small cap stop a session? | Yes: at a cap of 10 cents the session went idle saying the budget was reached, at 11 cents. A further message was refused. All 24 tool calls made before the stop were kept |
| What does a run cost? | Reading where a submission stands, two pages, one finding, one web search and one page read: 14 cents. A cap of $3.00 leaves room for about twenty times that |

Not tried: listing sites for limited networking or for one web tool; a result longer than 120,000 characters; following a session by stream in place of reading its events; raising a cap to resume a session.

**The build.** The contract's code on Opus, reviewed by Codex, with one migration, the next in sequence when it is written (0031, after the switch of section 18 took 0030): the five new records, the changed vocabularies and columns, the permission and its grants. Then lane `m5l-agent` from a work order written with the contract's code.

**The owner's answers** (23 November 2026).

1. **How the skill files reach the agent:** through a workbench tool that serves the approved version (A9), not through the platform's skills. `read` goes off, nothing is uploaded, and the same tool serves the route on Foundry. This changes the owner's acceptance of `read` on 22 November 2026.
2. **Who may start a run:** the underwriter, the underwriting assistant and the manager, as proposed.
3. **The agent asks no outside source itself**, as proposed: the person asks, and the agent reads what is held.
4. **The first cap on a run is $3.00** at list prices (proposed: $10.00), set again from what the trial measures if a run cannot finish under it.
5. **The web switch** is a setting the CUO changes without a second approval, as proposed; at work it starts off.

**Proposed amendments, and the owner's answers** (proposed on 23 November 2026, found while writing the work orders, `docs/lanes/agent-contract.md` and `docs/lanes/m5l-agent.md`; **approved** by the owner the same day). Points 1 to 3, 5, 6 and 8 to 10 as proposed. Point 4 changed: a run is ended at five minutes, not thirty, and the row below says so. Point 7 as proposed, with the cap staying $3.00 a run (answer 4 above). Point 11, found while building lane m5l-agent's second pull request, was approved by the owner on 23 November 2026 as proposed. Points 12 to 16, found by the second review and the Codex review of that pull request, were decided by the owner on 24 November 2026 as the rows say; point 12 changes point 4. Point 17, raised in the notes of that lane's first pull request, was decided by the owner on 24 November 2026 in the words its row quotes; what the ruling does not settle is listed under the table as proposed, awaiting the owner. Points 18 to 21, found by the live runs on the real-business cases on 26 and 27 November 2026, were decided by the owner on 27 November 2026 as their rows say; point 18 changes points 4 and 12. Where a row below differs from the text above it, the row stands.

| | Where | What is missing or unclear | Proposed |
|---|---|---|---|
| 1 | `agent_definition`, A10 | A run names the definition it ran under, and the screen shows that run's versions. If the row is changed in place when the definition changes, an earlier run's versions change with it. If a row is kept for each definition, the earlier row still says `current` | One row for each definition the platform was given. `status` gains `superseded`: `current`, `superseded`, `failed`. At most one `current` row for an organisation and an agent |
| 2 | A16 | "When a later run of the same agent finishes": a run that failed or stopped at its cap also wrote findings, which stay | Only a run that ends `finished` retires the earlier run's findings. After a run that failed or stopped at its cap, both runs' findings are current, shown under their own run, and the later run says it did not finish |
| 3 | A14, A16, `outside_data_result` | Two agents may each search, so "the latest result" of the source `web` would hide the other agent's findings. And where "nothing found" and "not reached" are kept is not said: as an `outside_finding` they would be read by the playbook reading as findings | Which web findings are current follows their run, as point 2 has it for findings. "Nothing found" and "not reached" are kept in the result's `payload`, with the question searched on, and are not `outside_finding` rows; the screen shows them from there |
| 4 | A11 | A run has no limit in time, so a session that never goes idle holds a background thread for good. And "left working by a restart" cannot be told with several API processes, where one may restart while another's run works | A run that has not ended five minutes after it started is ended as `failed`, with words for a person; the limit is a constant in code, not a setting (the owner, 23 November 2026; proposed: thirty minutes). Since no run may work longer, a `working` run started more than five minutes ago is the one "left working": it is marked failed at start-up and when a run is next asked for (proposed: one the work had not touched for ten minutes). The trial measured cost, not time: the lane reports how long its first live runs take |
| 5 | The activity log | A run stopped at its cap has no action of its own, and showing a hidden finding again has none | The log also gains `agent.run_stopped_at_cap` and `agent.finding_shown`. No event kind |
| 6 | A8 | "Uploaded" does not say in what form | One zip of the two agents' folders, refused for a path that leaves the archive, more than 500 files or more than 5 MB unpacked |
| 7 | `agent_settings.run_cap` | Any amount above zero is accepted, so a slip of the keys could allow a run of thousands of dollars | The cap is at least $0.10 and at most $25.00; outside that it is refused in words. The limits are in code |
| 8 | "The synthetic world" | Many of what the casualty cases' answer keys expect rests on public records about an invented insured. The web holds nothing about an invented business, and the workbench has no other honest place for such a record to arrive | An expected finding is kept in one of two groups. In the documents: both sides are on the submission's own pages, and a live run is expected to find it. From the public record: the invented record is kept with the case and played only by the stand-in in tests, as what a search returned; on a live run the expected result is "nothing found for this insured". It is never rendered into the submission, given to an outside source or written as a finding |
| 9 | "The build" | "0030 is taken by the switch of section 18": the switch's code has no pull request yet, and a number left free would give Alembic a gap or two heads | Each migration takes the next number after the highest on `main` when it is written, and the one that merges second is renumbered when it rebases |
| 10 | A1, A2 | One action starts "casualty, property, or both"; A2 refuses "when the submission has no line of that agent's kind", which can only happen when an agent is named | One press starts every agent the lines call for that is not already working; one agent can be named, to run it again. The cap is for each run, so a submission with both kinds of line can cost two caps at a press. No change to the records |
| 11 | `agent_run`, A10, A11 | The endpoint commits the run before the work defines the agent at the platform, so the first run of an agent in an organisation, and the first after the definition changes, has no definition row to name | `definition_id` may be empty until the work has given the platform the definition; a run that failed there has none, and its failure says why; a run that ended otherwise names one |
| 12 | A11, point 4 | A run is ended at five minutes, but a platform call begun just before then may answer up to three minutes later (a minute, tried three times), and the run's close takes a little more. A reaper at five minutes can fail a run still ending on its own, in the words "the workbench stopped", and lose its true ending | A run is still ended at five minutes. The reaper marks failed a `working` run started more than ten minutes ago, at start-up and when a run is next asked for (the owner, 24 November 2026) |
| 13 | A14, A15 | Hiding a web finding, or a later run of the same agent finishing, takes a web finding out of what the playbook reading reads, but a flag that rests on it still counts until the next reading, which calls a model | A flag that rests on an outside finding the reading no longer reads stops counting at once, said in the activity log, and the submission is scored again. Code alone: no model is called and nothing is read again, since flags and score are deterministic steps (the owner, 24 November 2026). A finding shown again counts from the next reading |
| 14 | A12, A13 | A side's label is the agent's own words, shown in the finding, and nothing stops it naming a decision ("Decline immediately") | A label names its source and what it holds, in a few plain words; `record_finding` refuses one that words a decline, an acceptance, a referral or a recommendation, and says why. A decline may be suggested, but only by the appetite guide's rules, never by an agent (the owner, 24 November 2026) |
| 15 | A4, the reading tools | The reading tools serve the whole submission to each agent, so the property agent reads the casualty losses and the casualty agent the premises | Kept: an agent reads the other agent's lines only to cross-reference its own (a casualty loss at a location the statement of values does not list is a finding about the statement of values), and judges nothing of them. The instructions say so (the owner, 24 November 2026) |
| 16 | A14, the web | A broker's document or a web page could steer the agent's searches or page readings toward data from the file; the only guard is the instructions | Accepted as it is (the owner, 24 November 2026: not a concern). Seen on the first live run: the platform's page reading refuses an address not already in the conversation (`url_not_in_prior_context`) |
| 17 | A12, A19, `agent_finding.sides` | Deleting a follow-up email, while its submission stays, takes its documents and their pages, but would leave the agent's quotes of those pages in `agent_finding.sides`. Nothing says whether such a finding is deleted or redacted | Neither: "the quote stays but is struck through" (the owner, 24 November 2026). When a person deletes an email and a submission stays, a finding on that submission with a side that quotes a page of that email is kept whole. In `sides`, that side keeps its label, its value and its quote, and gains `source_deleted` (true) and `source_deleted_at` (when the deletion marked it); `sides` is JSON, so there is no migration. The page went with the email, so the side no longer leads to one. The screen shows that quote struck through with the words "from a deleted email" beside it, in the Underwriter agent topic, which is the one place an `agent_finding` shows, and for every such finding: current, retired by a later run, or hidden and shown again. The finding's other sides and the agent's sentence stand as they were. A removal is a mark, not a deletion, as in DP12. A web finding quotes a page on the web and not an email, so it is unchanged, in the agent topic and under "Web" in Findings. An email that takes its submission with it is unchanged too: everything goes (A19). The mark changes no rule result, tier or score, since an `agent_finding` is read by no rule, no score and no summary (A13) |
| 18 | A11, points 4 and 12 | Five minutes is too short for a submission the web knows. On the first live runs on the two real-business cases (26 November 2026, both agents, unchanged), three of four runs were stopped at the limit, the two on the larger case before they had recorded a finding or had the file read against the playbook. Of the eight things those cases' applications leave out, the runs reached the page for six, recorded a web finding for five and set two against the application | A run is ended at ten minutes. The reaper marks failed a `working` run started more than fifteen minutes ago: the limit and five minutes more, as point 12 has it. The limit stays a constant in code, and the cap on a run is unchanged, so a longer run costs no more than the cap allows (the owner, 27 November 2026) |
| 19 | A14 | The trial read web pages only. When the page reading returns a PDF, the event holds the file and not its text, so the run's record has no words to check a quote against, and every quote from it is "source not found" (26 November 2026: two findings from a licensing board's agendas) | The workbench reads the text of a PDF the page reading returned itself (`app.agent.pdf`) and checks quotes against that. A PDF with no text that can be read, a scan for one, is a page reading that failed: "not reached", never "nothing found". So is one larger than the workbench will read (10 MB, 300 pages, 2,000,000 characters of text, or twenty seconds of reading), refused whole and never read in part. It comes from the web, so it is read in a process of its own, one PDF at a time for each API process and under a limit on its memory (512 MB), which the workbench ends at the limit. The file stays in the run's stored record with its event (A19) (the owner, 27 November 2026) |
| 20 | A11, "The instructions" | Between a fifth and a third of each of those runs was spent waiting on the workbench: the work looked for the session's events every three seconds, over 24 to 28 rounds, and the agent sent each thing it recorded in a turn of its own, 11 to 18 turns a run, though it sends its reads together | The work reads the session's events every second. The instructions tell the agent to send the things it records together, the web findings first and then the findings, since a finding that cites a web finding needs the reference its recording gave; each call is still checked and answered by itself. The instructions and the definition take a new version. Following a session by stream stays not tried (the owner, 27 November 2026) |
| 21 | The tools table: `get_facts`, `get_losses` | `get_facts` serves a topic for losses that the table does not give it: every value of every claim and of every loss run period as a fact of its own, 341 of them in 18 pages on one of the real-business cases, which a run of 27 November 2026 read page by page, twice, a call a turn. And `get_losses` gives less than the table says: it leaves out the loss run periods and, of a claim, its carrier, its policy period, its valuation date and the date it was reported, so the topic was the only place those could be read | `get_facts` has no topic for losses and serves no value of a claim or of a loss run period under any topic. `get_losses` gives the loss run periods (line, period, carrier, valuation date) and each claim whole, one item a claim, with its one source, which of its values no person has confirmed and the flags its values carry; a value's own status, quote and evidence, which the topic gave for each, are no longer served. A finding that cites a claim or a period is out of date when any value of that claim or period changes (A16). The periods come in pages of fifty. No tool is added, and the definition takes a new version (the owner, 27 November 2026) |

**Point 17: what the ruling does not settle** (proposed, awaiting the owner; each with a recommendation, and none of it to be built until the owner answers).

1. **Whether the struck finding still stands as checked** (proposed, awaiting the owner). The quote was checked against its page when it was written and cannot be checked again. Recommended: `evidence` stays as it was, the finding stays in its place and is not moved to "Source not found", and the run's counts do not change; the finding is also marked out of date (`stale_since`), as A16 does when a fact it cites changes. Reason: the quote did check, so "source not found" (A12) would be untrue, and no new value of `evidence` means no migration.
2. **Flags and the score** (proposed, awaiting the owner). Recommended: point 17 adds no recount of its own. Reason: the playbook reading never reads an agent's finding (A15), so no flag rests on a struck quote and point 13 has nothing to do. A flag the reading spotted on the deleted email's own page is the deletion's matter as it stands today, not this point's; if it is found still to count, it is raised on its own, and recounted by code alone as point 13 does.
3. **A side that is a fact the deleted email gave** (proposed, awaiting the owner). The fact goes with the email, so the side has nothing left to read its value from. Recommended: the same mark, with the value as the finding recorded it, struck through, with the same words. Reason: the other courses are a side that leads nowhere or a blanked finding, and the ruling refuses the second.
4. **The run's stored record** (proposed, awaiting the owner). It holds the whole text of every page a tool served (A19), the deleted email's pages among them. Recommended: the record is redacted: the text those pages' readings returned is blanked and marked, and the rest stays, so the web checks still hold. This would be the one exception to "written once and never changed", as `app.activity.redact` is for the activity log. Reason: the ruling keeps a quote, not a page, and a deleted email takes everything read from it. The other courses: leave the record untouched (simplest, but the whole page stays in storage), or delete the record (the checks of the run's web findings lose their evidence).
5. **The platform's session** (proposed, awaiting the owner). It holds the same page text, outside the workbench. Recommended: the deletion asks the platform to delete the session of every run that was served a page of that email, as A19 does when the submission goes; a platform that does not answer is logged and never stops the deletion. Reason: the workbench holds its own record of the run, and no redaction of ours reaches the platform's copy.
6. **The activity log** (proposed, awaiting the owner). Recommended: no new action. The deletion's own event, which already names the submissions it changed, also counts the findings it marked, and never holds a quote. Reason: the marking is part of the deletion, which is one logged act by a named person.

**The tension, said plainly.** A person may delete an email because it should not be held at all: sent to the wrong address, or holding what the carrier may not keep. Everywhere else the deletion takes everything read from the email: its documents, its facts, and the notes on other facts that quote it. Under point 17 some of its words stay in the database, on the screen and in the API's answers, struck through but readable, and the agent's sentence beside them may say what the page said. Hide takes the finding out of view and keeps it. The ruling is recorded as given; readings 4 and 5 keep the exception as narrow as the ruling allows. The rule that deleting an email takes everything read from it (`AGENTS.md`, Data) gains this exception in the pull request that builds it. If the owner wants a person who deletes an email to be able to take the quotes too, that is a further ruling.

## 18. Amendment: a switch for file status and follow-ups (the owner, 23 November 2026)

**Why.** The owner wants what section 15 added to be switched on and off from the workbench itself. The owner chose on 23 November 2026: the switch covers everything section 15 added and leaves the rest of the brief; it is one switch for the whole organisation, changed by whoever may change the tick's numbers; and it sits in the top bar beside Theme. On screen it is called "File status and follow-ups".

**29 December 2026, the owner's decision.** The list 'Needs you' and the number in the menu may change during the day. There is still no pop-up, no sound and no email. Switching off removes both. The lists by stage remain available.

| | Decision | What it means |
|---|---|---|
| S1 | One switch for the organisation | `tick_settings.standing_and_follow_ups`, yes or no, on until someone changes it. There is no switch for a single person |
| S2 | Who changes it | A person who holds `config:edit`, as for the tick's numbers; logged, without approval. Every signed-in person can read whether it is on. No new permission or grant. No model and no job changes it |
| S3 | What off stops | Nothing says what came back (section 15, F3): no list, no number, no tab, no row on the file, and a running AI check does not say to whom it comes back. The tick prepares no follow-up (F7, F8), writes no standing picture for a person or a team (F2 to F6), and writes none of the items `follow_up_ready`, `follow_ups_unanswered`, `nothing_moved`, `past_due` and `effective_soon` (F9) |
| S4 | What off leaves | The rest of the brief: a stage entered, the broker's reply, a spotted flag, clearance's items, a quote with no outcome, versions waiting for approval. A person's own drafts, the follow-up template included, are written and copied as before. The tick's numbers can still be changed. The daily lines section 15 retired (`attention`, `waiting`, `unassigned`) are **not** written while it is off: off is not the brief as it was before section 15 |
| S5 | Switching off acts at once | In the same action, every prepared follow-up not yet copied is withdrawn, and today's brief of each person loses its standing picture and its section 15 items, keeping every other item. A copied follow-up is never changed. An earlier day's brief keeps what it said |
| S6 | Switching on acts at once | In the same action the follow-up job and the standing job run for today. AI checks left behind are ended first, before the follow-up lock is taken. No other job runs and no model is called |
| S7 | Counting is not paused | Days pass and copies count while it is off, a person's own follow-up included. When it is on again a thing asked may be due at once, at the step its copies give it |
| S8 | It is enforced in the tick | The jobs read the switch. Hiding the sections on a screen while the jobs still ran would leave follow-ups prepared and steps counting unseen, and is not this switch |

**Records** (amends section 4.2). `tick_settings` adds `standing_and_follow_ups` (yes or no; yes by default). One migration, the next in sequence (0030 on 23 November 2026).

**Actions and routes** (amends section 3). Read the switch: every signed-in person. Change it: `config:edit`. Each has its row in `api/tests/access/`. The change is logged as `tick.switch_changed` and makes no event; no event kind is added.

**The tick** (amends section 7). While the switch is off the follow-up job withdraws what is prepared and not copied and prepares nothing, the standing job writes an empty picture, no AI check left behind is ended, and the brief leaves out the five items of S3. Every other job is unchanged.

**The screens.** In the top bar, beside Theme: "File status and follow-ups", a switch for a person who may change it and the plain words "on" or "off" for everyone else. Switching off asks once, in place, naming the organisation, since it is for everyone. On and off are routine states and carry no signal colour. While it is off the Brief page says so in one line where the two sections would be, the Drafts panel shows neither of section 15's lines, and the form for the tick's numbers says which five have no effect.

**The build.** Contract code on Opus, reviewed by Codex, in one pull request from `docs/lanes/standing-switch.md`: the migration and the code that reads the column together, since nothing else may write a migration.

## 19. Amendment: a submission's key figures (the owner, 23 November 2026)

**Approved** by the owner on 23 November 2026, who answered the eight questions the proposal ended with (the answers are at the end). The owner asked for a submission's key figures to be highlighted and gave the example the same day: the Summary card, where the figures that matter to triage and to the decision (the score, the limits, the insured values) sit inside dense paragraphs. This section sets them apart in three ways: lifted out of the paragraphs into a card of their own (K7), set apart inside the sentences that remain (K10), and with fewer sentences round them (K12). It amends section 3 (one reading route, and one addition to the summary's answer), the summary's prompt, and the overview of `docs/screens.md` section 3. It adds no record, field, permission or migration. Lane `m5m-key-figures` builds it, from `docs/lanes/m5m-key-figures.md`.

**Why.** The Summary card is where a reader starts, and it is prose. In the owner's example it gives the limits, the excess attachment, the score and the tier in three sentences, and then each building's three values in a sentence for each building. Every figure is in the same ink and weight as the words round it, so the reader finds a number by reading the paragraph. The score has its own card, yet the summary says it again where it does not stand out. Outside the summary the figures are spread out and unranked: what was asked for is in the Coverages requested card, in the label ink, below the line's name; the insured value has a card; a line's exposure and its losses, as code works them out, are in two topics down the list. And the mark for a figure that is out of line (`HotNumber`) is in the marks but no screen draws it, because the API never says a figure is out of line.

| | Decision | What it means |
|---|---|---|
| K1 | What a key figure is | A figure the file already holds or already works out, which says the size of the risk, how it has run, or how soon it starts. The list is fixed in code (K2). It is not a setting, and no model chooses, words or orders one |
| K2 | The list | **For the submission, three:** the days to the effective date, counted from today; the years in business; the insured's annual revenue. **For each line asked for, three things. Asked for:** its limits as the broker asked (general liability each occurrence and aggregate, commercial auto the liability limit, workers compensation the employers liability limit, excess the excess limit; property asks no limit, so its deductible). **Exposure:** each measure's total as the Exposure topic gives it, in the topic's order; commercial auto its power units; excess its underlying limits; property the total insured value with the count of premises and buildings. **Losses:** the five-year total as the loss grid gives it for the line, incurred over the count of claims and how many are open, as reported |
| K3 | Nothing is worked out twice | Each figure is read from the code that owns it: the requested coverage, `app/risk/exposure.py`, `app/risk/grid.py`, `total_insured_value`, the insured's `annual_revenue`, and the years in business as the rules work it out (`app/rules/values.py`: the effective date's year less the year established). One module, `app/key_figures.py`, puts them together and works out nothing of its own: no ratio, no loss against exposure, no sum across lines or measures. Unlike measures are never added, as in the Exposure topic |
| K3a | Two figures called "days to the effective date" | The key figure counts from today (`app.clock`), as the brief's "effective in N days" does; the tick and the card call one function for it. The figure the rules and the likelihood to bind read counts from the day the submission was received, and does not change as days pass. It keeps its place among the Score card's reasons, and both say what they count from: "effective in 41 days" on the card, "41 days from receipt to the effective date" in the reason |
| K4 | Never a premium, never a rating input | No premium is a key figure: not a recorded outcome's, not an indicated figure, not the premium of a policy under an excess. The measures are the ones held to show the exposure (design decision 20); the list adds no field and no reader of a rating variable. The annual revenue is the insured's own figure and is named as such: it is never put in place of a line's sales |
| K5 | Unknown is said and counted | A figure not supplied reads "unknown" in its place, and the card's head counts them. A total with a row missing reads "at least", with the count of rows unknown. A year with no loss run is never read as a year without claims: where the grid gives no five-year total, the cell says how many of the five years have no loss run. An effective date that has passed says so, with the days since |
| K6 | Where it came from | Each figure opens the topic it lives in, and from there its page. A figure resting on a value no person has confirmed carries the small AI mark (`AiMark`), as everywhere. Losses carry the words "as reported: undeveloped, untrended" |
| K7 | Out of the paragraphs: one card | The figures stand together in one card, "Key figures", on the overview, after the Score card and before the Summary, so they are read before the sentences: a first row of the submission's three, then one row for each line. Every cell is stacked, the figure in the metric role over a small line of its label and counts. Highlighting is rank and place, not colour: no new colour, tint or marker (the owner's answer 3) |
| K8 | Each figure once on the overview | The card takes the place of the metric row and of the Coverages requested card, whose content it holds; the Coverages topic keeps everything. The Insured values card stays for the hazards it names and leaves its total to the Key figures card. The Insured card leaves its annual revenue to it; the Insured topic keeps everything. This keeps the owner's ruling of 21 November 2026, that the overview shows nothing twice |
| K9 | A figure out of line | A key figure is out of line when a rule of the approved appetite version fired Caution or Adverse on the current evaluation and read a value the figure rests on (`rule_result.facts_read`). The API says so, with the tier and the rule's own plain words; the screen draws the figure as a `HotNumber`, the tier's word beside it, opening the rule and its passage. It shows what the rule already said: it changes no tier, point or score, and a figure no fired rule read is never out of line. A rule that could not be evaluated marks nothing. A rule that read the days from receipt (K3a) does not mark the days from today |
| K10 | Inside the sentences: every number stands out | In a sentence of the summary, every number the check matches to a cited source is set apart (the owner's answer 7): the score, amounts of money, and also a year built, a count of stories, an area, a class, a count of claims, whether written in digits or in words. It is drawn in a type role of its own, `type-figure`: the body's size, the first ink, weight 600, tabular, where the words round it stay the body role. Dates, a record named by its number ("Location 1, building 1") and references (a claim's number, a class code) are not numbers to the check and stay plain |
| K11 | Code marks the figure, never the model | The check that keeps a sentence already finds every number in it and matches it to a cited source (`app/risk/summary.py`). The same check says where each stands in the sentence; that is held with the sentence, which is JSON, so there is no migration. The model is asked for nothing new and marks nothing: emphasis it writes of its own is shown plain. A summary written before this is marked when it is read, by the same code |
| K12 | The summary says less | Now that the card carries the figures, the summary stops reciting them (the owner's answer 8). **What goes:** the limits from the opening, which names the lines and the effective date; under a line, any sentence that gives a row's amounts one by one (each building's values, each class's payroll) or only restates a figure of the card. **What a figure of the card may still be written for:** that two sources disagree on it, that it changed since the last term, that a rule or a flag rests on it, or that part of it is unknown. **Limits:** the opening at most three sentences, as today; under a line, at most two sentences each for exposure and financials and three for claims; flags and what is missing have no limit, since each is a thing to look at. A sentence past its limit is dropped by code and counted on the run, as a sentence that fails its check is. The limits are starting numbers: the owner judges them on the example file, before and after. Every other rule of the prompt stands (every sentence cited, figures exactly as the source has them, nothing recommended). The prompt becomes `summary-4`, with new recordings. A summary written under `summary-3` stays as it is until a person writes it again or its sources change: nothing rewrites the book unseen |
| K13 | Only the overview | The queue, the brief and the topics are unchanged (the owner's answer 6): the Exposure, Loss runs and Insured values topics keep their figures in their own roles |

**Records.** None. No migration, permission or grant.

**Actions and routes** (amends section 3). One reading route, `GET /submissions/{id}/key-figures`, under `submission:read`, with its row in `api/tests/access/`. It answers the submission's three figures and, for each line, the three groups of K2. A figure has its key, its label, its unit (money, count, area, distance, days, years), its amount in the shape the Exposure topic uses (the value, the known part, the count unknown), the topic it opens, whether it rests on an unconfirmed value, and, when it is out of line, the tier, the rule and the rule's words. It adds no action, so nothing joins `allowed_actions`. The summary's answer adds, on each sentence, the numbers K10 sets apart: where each starts and ends in the sentence's text. A screen draws the sentence from those and never looks for numbers itself.

**The screens.** One card on the overview and two changes to the Summary card. The sketches are also in `docs/screens.md` section 12.

```
┌ Key figures ───────────────────────────────── 2 unknown · losses as reported: undeveloped, untrended ┐
│ 41 days                36 years             4.6M                                                     │
│ to the effective date  in business          annual revenue, the insured's own                        │
│                                                                                                      │
│ Line                   Asked for            Exposure                         Losses, 5 policy years  │
│ General liability      1M / 2M              4.6M          212,000 sq ft      60,000                  │
│                        occurrence / agg.    sales         area               3 claims, 1 open        │
│ Workers compensation   unknown              at least 1.2M        84          unknown                 │
│                        employers liability  payroll, 1 unknown   employees   2 years with no loss run│
│ Commercial auto        1M                   ▲ 23  Caution ▸                  0                       │
│                        liability limit      power units                      0 claims, 0 open        │
│ Excess                 10M                  1M / 2M                          0                       │
│                        excess limit         underlying limits                0 claims, 0 open        │
│ Property               25,000               48.2M                            unknown                 │
│                        deductible           4 premises, 7 buildings          1 claim, amount unknown │
└──────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Roles.** The figure is `type-metric`, the line under it `type-meta`, the line's name `type-value`. "unknown" is the faint ink in the same role, never a blank and never 0.
- **The first row** is the submission's own three figures; the rows under it are the lines asked for, in the order of the lines.
- **The table** is drawn with the table primitives, numbers tabular, and scrolls inside its card when the window is narrow. It is a fixed grid like the loss grid, not the shared data table: a handful of rows, with nothing to search, sort or page.
- **Out of line** is the only signal on the card, and only where K9 says so. A card with nothing out of line carries no colour at all.
- **A line with nothing held** still has its row, every cell "unknown": the row says what is missing.

The Summary card, with the owner's example as it reads once it says less. The numbers under a row of `▔` are in `type-figure`; everything else is as today.

```
┌ Summary ── Written by AI · <model> · Nov 23, 2:56 PM ──────────────────────── ──────────────── ┐
│ Ironvale Builders Group LLC is an Ohio insured in commercial and institutional building        │
│ construction.  3 sources                                                                       │
│ It requests general liability, excess and property effective 1 January 2027.  4 sources        │
│ Triage gave a score of 52, tier adverse, and the appetite rules found excess Adverse:          │
│                        ▔▔                                                                      │
│ Undesirable and property Attractive: Preferred.  3 sources                                     │
│                                                                                                │
│ [General liability] [Excess] [Property]                                                        │
│ Exposure                                                                                       │
│ Location 1, building 1 is a general merchandise warehouse of masonry non combustible           │
│ construction, built in 1962, 4 stories and 104200 square feet.  5 sources                      │
│                        ▔▔▔▔  ▔             ▔▔▔▔▔▔                                              │
│ It is not sprinklered and is in protection class 3.  2 sources                                 │
│                                                  ▔                                             │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **What went:** the sentence of limits (they are in the card's "Asked for"), and the sentence of the building's three values (their total is the card's insured value).
- **Dates and names stay plain:** "1 January 2027" and "Location 1, building 1" are not numbers to the check.
- **A tier's word stays a word** in a sentence. The tier's chip is on the Score card and beside an out-of-line figure, and a chip in running text would read as a second signal.
- **Nothing else on the card changes:** the sources under each sentence, the lines' tabs and the feedback are as they are.

**The build.** No contract code. Lane `m5m-key-figures` on Opus, reviewed by Codex, in two pull requests in turn. The first calls no model: the module, the route with its row, the card, the overview's removals, the numbers marked in the summary's sentences, and the new type role in `index.css`, with its place in the design rules' test and in the list of type roles in `AGENTS.md`. The second is the summary that says less: the prompt's new version, its limits in code, and new recordings, which need the model's key once. Its tests hold each key figure equal to the figure its topic shows for the same submission, and hold every number set apart in a sentence to one the check matched to a cited source.

**The owner's answers** (23 November 2026).

1. **The list (K2).** As proposed, and three more: the days to the effective date, the years in business, and the insured's annual revenue.
2. **Fixed, or set by the CUO (K1).** Fixed in code.
3. **Colour (K7).** None.
4. **What the card replaces (K8).** As proposed: the metric row and the Coverages requested card go from the overview, and the Insured values card leaves its total to the new card.
5. **The out-of-line mark (K9).** Yes.
6. **Only the overview (K13).** Yes.
7. **Which figures stand out in a sentence (K10).** Everything the question named: the score and amounts of money, and the years, stories and square feet it proposed to leave plain. Read here as every number the check matches, at weight 600.
8. **Should the summary say less (K12).** Yes. Read here as: in this lane, as its second pull request, since it needs a new prompt version and new recordings.

**Read by the planner, for the owner to correct if wrong.** Three readings in this section are not in the owner's words. The days to the effective date count from today, not from receipt (K3a). Dates stay plain in a sentence while every number stands out (K10). And the limits of K12 on how much the summary says are numbers chosen here.

## 20. Amendment: the appetite tier, the score and the likelihood to bind (the owner, 26 November 2026)

**Approved** by the owner on 26 November 2026. The decisions are the owner's of that day (plan section 14, points 43 to 55); the rows that were proposed here were put to the owner as the twelve questions of 20.7 and approved as proposed the same day. Nothing below is built until the contract code of 20.6 has merged.

**Why.** Triage is the part the carrier is likeliest to take over as built, and the owner worked the tier and the score out again before the move. Three things were wrong for that purpose. The appetite guide was counted twice, once as the tier and again as points, so the tiers started the score at 60, 50 and 35. The profitability table, which rests on no history yet, moved the order more than any rule. And a factor left out shared its weight, so in the seeded book a broker with no record outranked a broker with a good one (58.75 against 57.73, the rest equal). From now there are three readings, each worked out by itself: the appetite tier, the score and the likelihood to bind.

### 20.1 Decisions

| | Decision | What it means | Standing |
|---|---|---|---|
| T1 | Four appetite tiers | `preferred`, `considered`, `undesirable`, `na`, shown in the appetite guide's own words: Preferred, Considered, Undesirable, N/A. `none` stays and means only that the tier is unknown. `attractive`, `caution` and `adverse` are no longer tiers | Decided (43, 44) |
| T2 | An appetite rule returns a tier | The outcomes of an appetite rule are `prefer`, `consider` (new), `na` (new), `decline` and `comment`. `consider` and `na` take the place of the two `comment` rules told apart by their message; `comment` stays for the commentary. An appetite rule gives no points: `points` on one is refused. `na` is the guide's status, not the rule result "not applicable" | Decided (44) |
| T3 | `flag` leaves the appetite rules | The check refuses `flag` on an appetite rule from now. No version at home holds one | Decided (20.7) |
| T4 | A line's tier | From the appetite rules that fired on the line: a rule about that line, a rule on one of its records (a vehicle group, an exposure, a premises, a building), and a rule that applies to the submission itself, which counts on every requested line. A rule that fired only on records of a line that is not requested, or was dropped, gives no line a tier. When several fired, the worst stands, in the order `undesirable`, `na`, `considered`, `preferred`, so a rule the CUO writes for one case can set aside the grid's cell. No rule fired: `none` | Decided (20.7) |
| T5 | The submission's tier is an average | Over the lines that are requested and not dropped and whose tier has a value. The values are the CUO's, in the score settings (`tier_values`; at first preferred 3, considered 2, undesirable 1). `na` has no value and is left out; a line with no tier is left out and counted. The average is read back as the tier whose value is nearest, and a result halfway between two takes the lower. No line with a value: `na` when every line is `na`, otherwise `none`. An `na` line counts for nothing in the submission's tier: it is out of this average and out of T11's "every requested line" (the owner, 7 December 2026; plan section 14, point 69) | Decided (46, 69) |
| T6 | Weighted by the expiring premium | When every line in the average holds an expiring premium above zero, each line weighs by it. Otherwise each line weighs the same and the tier says why. The premium is used as a weight and for nothing else | Decided (47) |
| T7 | The expiring premium by line | A field of each requested line, `requested_coverage.<line>.expiring_premium`, money, held exactly as the submission reports it or a person gives it and never checked against anything. Read by the built-in reader from the broker's email and the submission's documents, delivered by an outside product, or given by a person. It is not a rule field, no component of the score reads it, the summary does not cite it, the comparison of a renewal with its earlier term leaves it out, and no tool of an underwriter agent returns the held figure. A page an agent reads is the document as it arrived, so an agent may still meet the figure where the broker's email prints it, as it may any premium printed in a broker's document (the owner, 22 November 2026). It is read from the email that opens the submission, including when a person chooses the broker or corrects the insured’s name. Only the fields that person supplies are recorded as theirs. A premium the broker gives in a later email is not read: the underwriter enters it, which is left for depth with the reason (20.6). One that cannot be read, or two different figures for one line, is not chosen between: the submission gets an attention item naming the line, and keeps it until the line has a figure | Decided (47, 48) |
| T8 | An estimate is marked | A person may give the expiring premium as their own estimate and tick "estimated". The mark is kept with the fact (`fact.estimated`) and shown wherever the value is. Only a person sets it, only on a field that allows it (`FieldSpec.may_be_estimated`, at first this field alone). The workbench estimates nothing | Decided (48) |
| T9 | An estimate weighs as a reported figure does | The tier says how many of its weights are estimates, and how many are figures a reader gave that no person has confirmed | Decided (20.7) |
| T10 | Who gives it, and when | The underwriter the submission is assigned to, or a person who may assign, from extracted to in review: the refusal sits in `app/workflow/ownership.py`. Triage never waits for it. When one arrives or changes, triage runs again under the versions it ran under, as for any value it read | Decided (48; 20.7) |
| T11 | Undesirable suggests a decline | A `decline` on a line gives the tier `undesirable` and suggests declining that line. Every requested line `undesirable`, or a `decline` on the submission itself: "decline suggested" in place of a score. "Every requested line" leaves out a dropped line and, since 7 December 2026, a line whose tier is `na`, as T5's average does (the owner; plan section 14, point 69), and it needs one line or more that is left in: general liability `undesirable` and excess `na` is suggested for decline, and every line `na` is not. A line with no tier is left in: it is unknown, not `na`, and not `undesirable`, so the submission stays scored. `app/triage/tiers.py` holds the test, as it holds the average. Its reasons list every line's rule, not the first two | Decided (49, 69) |
| T12 | The flag score | 50 for every submission, whatever its tier. Each playbook passage with a red flag takes off `points_flag`; each with a green flag adds `points_prefer`. The points are the settings' alone: no rule carries points of its own (T2 for an appetite rule; a playbook rule never could). Once per passage, and once per rule where two passages hold the same rule (section 6). Held between 0 and 100. With no approved playbook it is 50 and says so | Decided (50) |
| T13 | Green flags | A playbook rule returns `flag` (red), `prefer` (green) or `comment`. A "look for" passage carries the colour the CUO gives it; the model that reads a submission against it never chooses the colour and never gives a number. A spotted flag carries its passage's colour. A passage has one colour: a rule or a "look for" that would give a passage a second colour is refused, and where a version kept from before holds both, the red stands. Only what counts gives a passage its colour, so a dismissed flag gives none. Finding no red flag is never a green one. Recorded, confirmed, dismissed and "source not found" work for a green flag as for a red one. Amends D4 and section 4 | Decided (50; 20.7) |
| T14 | Which flags count | The playbook's alone: its rules on the fields, and what the playbook reading spots, in the AI check a person started. An agent's other findings are shown under "Additional findings outside the playbook", move nothing and are left to the underwriter. A13 and A15 stand | Decided (51) |
| T15 | The score is composed by the CUO | `score_settings.components`: a list of components, each ticked or not, each with a weight. The score is the weighted average of the ticked ones. `flags` is always ticked with a weight above zero, and at first holds the whole weight. `hit_ratio` may be ticked now. `likelihood_to_bind` and `profitability` are drawn "Not available yet". A component is tested code; the CUO chooses and weighs and writes no formula. A change is a version of the score settings: replayed, then submitted, then approved by the second person. Submitting is refused until the draft has a finished replay of the numbers it holds now, so a version changed after its replay is replayed again; the one exception is an organisation with no approved score settings yet, which has nothing to replay against | Decided (54) |
| T16 | A ticked component that cannot be worked out counts as 50 | It is listed with why, and its weight is not shared among the rest. This replaces "the weights of those left out shared among the rest" of whole-path section 6 | Decided (20.7) |
| T17 | One reading of the broker's record in the score | `hit_ratio` and `likelihood_to_bind` are never both ticked while the likelihood to bind rests on the hit ratio alone | Decided (20.7) |
| T18 | Likelihood to bind | A reading of its own, under the name the owner confirmed on 27 November 2026: the level (low, below average, average, above average, high, or not enough history), with the broker's record behind it, and from the likelihood model when one is approved (section 6). It is shown beside the score and is not part of it unless `hit_ratio` is ticked | Decided (52) |
| T19 | Profitability is set aside | No score reads the table and no screen of a submission shows a profitability tier. The table, its loads, its routes and their rows in `api/tests/access/` stay; the CUO's Profitability page leaves the menu | Decided (53; 20.7) |
| T20 | A 50 says what it rests on | The score is "Preliminary" until the AI check stands behind it (section 24), and "Recalculated" from then on. A document check that found nothing works the score out again too, so the label changes also when the number does not | Decided (20.7; the owner, 30 December 2026) |
| T21 | The queue | Each line is shown by its short name alone (GL, CA, WC, XS, Prop) on its tier's colour: the colour says the tier and the tier's word is not written in the cell (the owner, 26 November 2026). The word is given on hover and to a screen reader, so the tier is never told by colour alone; the submission's tier, the score and the likelihood to bind each have a column. Within the scored submissions the order is the tier (Preferred, Considered, N/A, Undesirable, unknown), then the score, then the reference | Decided (45; 20.7) |
| T22 | The tier's colours | The owner's four fills: Preferred `#68A68A` (`#67909B` until 7 December 2026, changed at the owner's request; plan section 14, point 68), Considered `#E9A04D`, Undesirable `#D37061`, N/A `#CFC2B7`. Tokens of their own in `index.css`, drawn only by `components/ui/marks.tsx`, in both themes, with the tier's word beside or on the colour everywhere but one mark: a requested line, in the queue's Lines column and, since 7 December 2026, in the submission file's header (point 67), the Line column of the Triage topic's tier table, where the Tier column beside it writes the word (point 68), and the heading of its table in the Loss runs topic (point 71), carries its short name on the colour, and the tier's word on hover and for a screen reader (T21). A key at the foot of the main menu, for whoever reads submissions, says what the colours mean: each fill as a swatch with the tier's word beside it, captioned "Color represents appetite tier" (point 68). They are not signals, and the pass and fail chips no longer stand for a tier; Preferred's green is not the pass signal's. Since 8 December 2026 only the submission's tier is drawn on the fill; a line's tier, its short name or the tier's word, and the tier a rule gives are text in the colour with no fill (the owner; plan section 14, point 73) | Decided (45, 68, 71, 73) |
| T23 | The word on a tier's colour | The first text ink, `#0B1A2E`: 6.17:1 on Preferred (5.03:1 on its fill until 7 December 2026), 7.99:1, 5.21:1 and 10.03:1. The owner's swatches print it in white, which gives 2.83:1 on Preferred (3.48:1 before), 2.19:1, 3.35:1 and 1.74:1 against the 4.5:1 a chip is held to. Reported, not changed: the fills are the owner's as given. Since 8 December 2026 this is the submission's tier; a line's tier is text in the colour itself, which reads on the panel at 2.83:1, 2.19:1, 3.35:1 and 1.74:1 in the light theme and 6.05:1, 7.84:1, 5.11:1 and 9.84:1 in the dark: below 4.5:1 in the light theme, an exception the owner named for these words (plan section 14, point 73) | Decided (73; 20.7) |

### 20.2 Records

Amends whole-path section 4.2 and section 4 of this contract. Two migrations in sequence: 0033 with the first part of the build, for every row below but the last, and the next with the second part, for `fact.estimated`. They are apart because a new column on `fact` moves its rows, and the summary's sources, which followed the order the database returned them in, then change the prompt of every recorded summary; the second part gives the sources a fixed order and makes those recordings again once, with the summary's new wording.

| Record | Change |
|---|---|
| `rule` | `outcome` gains `consider` and `na` |
| `score` | `tier` gains `preferred`, `considered`, `undesirable` and `na`; a score of structure 2 takes one of those or `none`. `structure` (1 or 2): 1 is the three-factor average of whole-path section 6, 2 is this amendment. `factors` under structure 2 is section 20.3 |
| `score_settings` | `structure` (1 or 2). `components` (JSON: a list of `key`, `on`, `weight`). `tier_values` (JSON: tier to value). `weight_appetite`, `weight_profitability`, `weight_hit_ratio` and `tier_points` may be empty and are empty under structure 2, as `components` and `tier_values` are under structure 1; the CHECK holds each JSON value to its kind (a list of components, an object for the tier values and for the tier points), so a JSON null does not pass for a value. `points_prefer` is the points of a green flag and `points_flag` of a red one; `hit_ratio_k` and `hit_ratio_min_quotes` stand |
| `replay_result` | `tier` gains the same four words, since a replay of structure 2 keeps them |
| `replay_run` | `structure` (1 or 2), with the second migration: a run whose results are all `none` could not otherwise be told from one of the earlier structure |
| `spotted_flag` | `colour` (`red`, `green`; red for every row before this amendment) |
| `guide_note` | `colour` (`red`, `green`; empty unless the note is a "look for") |
| `fact` | `estimated` (yes or no; no by default) |

**Rows kept from before.** A score kept under structure 1 stays as it was worked out: its number, its `factors` and its tier in the words of that structure (`attractive`, `caution`, `adverse`), which `score.tier` goes on accepting for those rows and no new score is given. Wherever it is shown it says it was worked out under the earlier structure, where the worst line set the tier. A score settings version of structure 1 is never rewritten by the migration, since that would change an approved version without its two people, and no submission is scored under one from now: triage waits, saying so, until a version of structure 2 is approved. No deployment at work holds a score yet; at home the seed writes structure 2 and the databases are seeded again.

**The field schema** (amends 4.3). `requested_coverage.<line>.expiring_premium` for each of the five lines, with the limits of the premium already held for a policy under an excess submission: no minimum, never flagged. `FieldSpec` gains `may_be_estimated`. The renderer's labels and the published shape of a delivery (`docs/contracts/delivery.md`) gain the field; a delivery cannot mark a value estimated: one that tries has the value land unmarked and a finding on the delivery that says so.

**The fields a rule can test** (amends 4.4). Unchanged: the expiring premium is not one (E18).

### 20.3 What a score holds

Under structure 2, `score.factors` holds:

- `tier`: the average, whether it was weighted and, when not, why; and for each line its tier, the rules behind it with their passages, its governing state, its value, its weight, and its expiring premium with its source and whether it is an estimate. Lines left out are listed with why (N/A, no tier, dropped).
- `components`: for each one in the settings, whether it is ticked, its weight, its value, and why it counts as 50 when it could not be worked out.
- `flags`: the start, each passage counted with its colour, its points, its rules and spotted flags and whether a person confirmed each, and what was read and when (T20).
- `likelihood_to_bind`: the level, the words, the broker's record, the minimum number of quotes required when the score was worked out (`min_quotes`), the model's part when one is approved. Every hit ratio behind a score (the broker's, its office's, the industry type's, the book's average and those a likelihood model reads) counts every file of the office, whoever's click began the scoring. Where people see only their own files, the scoring asks for these totals through `cases.whole_office` (`app/auth/cases.py`) and reads nothing else there; a count added to a score is asked there too. A page that counts for the person who opens it, such as the hit ratios in the CUO's view and the portfolio, stays with the files that person sees.
- `reasons`, `unevaluated`, `missing`, `notes`, `facts_read`, `dropped`, `industry` and the versions, as today.
- Since 8 December 2026 a reason may carry `marks` (the owner; plan section 14, point 72): where a tier stands in its `text`, for the overview's Score card to draw those words as the tier's mark. A mark is `start` and `end`, counted in characters (code points), with `text[start:end]` the words it stands for, ending with the tier's word; `tier`, one of `preferred`, `considered`, `undesirable` and `na`; and `line`, the line the words name, or none for the tier alone. A line's suggested decline marks "General liability: Undesirable" with its line; the tier's sentence marks the submission's tier, or "N/A" when every line is N/A, and each line with its tier. Marks are in order and never overlap, and `app/triage/tiers.py` places them as it writes the sentence, never by searching it. The `text` is word for word what it was, so every reader of a reason's text is unchanged. Every other reason has none, and so does every reason of a score worked out before: nothing works a score out again to add them, and no migration is needed, since `reasons` is held in `factors`.

The states stand: scored, needs information (a rule that could suggest a decline could not be evaluated), decline suggested (T11).

### 20.4 Actions and routes

No permission and no grant changes; no route is added, so `api/tests/access/` gains no row.

- `POST /submissions/{id}/values` and the value review take `estimated` (yes or no), refused on a field that does not allow it. Giving the expiring premium is refused to anyone but the assigned underwriter or a person who may assign (T10).
- `GET /submissions/{id}/triage` answers the three readings: `tier` with its lines, `score` with its components and flags, and `likelihood_to_bind` in place of `likelihood`. Its optional `min_quotes` is null if the score did not keep the minimum.
- The queue's rows gain each line's tier and the likelihood to bind level; the tier filter takes the four tiers and unknown.
- The score settings routes take and answer `components` and `tier_values` in place of the three weights and the tier points.
- A replay works out its chosen side under structure 2, and a version of structure 1 cannot be chosen. Its other side is the approved versions. Where the approved settings are of structure 2 it is worked out the same way. Where they are still of structure 1, which is how the first settings version of structure 2 is replayed before it is approved (T15), the other side is each open submission's score as kept, with its earlier tier word, set beside the new tier and score by order and never by number, since the two structures' numbers do not measure the same thing. The closed history holds no kept score, so there the first replay shows the chosen side alone and says so.

### 20.5 Who else reads the tier or the score

Each is corrected by the lane that owns it, from this list, and none works out a tier or a score of its own.

| Reader | Change |
|---|---|
| The rules file and its loader | The new outcomes; `Points` refused on an appetite rule; the playbook's "Look for" sheet gains `Colour`, red when empty |
| `synth/uw_synth/inputs/derive.py` and the files it derives | Considered becomes `consider` and N/A `na`; the playbook key gains green passages; the rules files are derived again, never edited by hand |
| The generator | An expiring premium by line, invented, in the broker's email for renewals and for some new business; none for the rest, so the plain average is exercised. Its version moves |
| The drafting, playbook and reading prompts | `guide.draft`, the playbook's drafting and spotting prompts, and the email and application readers each change their wording and so their version; their recordings are made again for each route |
| Key figures (section 19, K9) | A figure is out of line when an appetite rule that fired Undesirable, or a playbook rule that fired a red flag, read a value it rests on |
| The summary | Cites the tier in the new words, the score and the likelihood to bind; never the expiring premium |
| The portfolio, operations and the calibration memo | Count by the four tiers and unknown; "attractive" becomes "preferred" |
| Assignment rules | Read no tier. They read the industry type and each line's governing state from `score.factors`, which keeps both (20.3) |
| The agents' `get_standing` | Answers the three readings in the new words; the agents' instructions change their version if they name a tier |
| `docs/screens.md`, `AGENTS.md`, plan sections 2, 6, 9b and 10, whole-path sections 5 and 6 | Corrected in the contract step's own pull request: the tier's words; the premium rule's new exception, in the owner's wording (T6, T7); points counted once per playbook passage; the score as section 20 |

### 20.6 The build

All of it is contract code, since it writes a migration, the field schema, the rule check and vocabularies every stage shares. One work order, `docs/lanes/tier-score-contract.md`, in two parts, each a pull request of its own, coded on Opus at high effort and reviewed with `/review` and then by Codex before the owner judges it.

1. **The records.** Migration 0033, the vocabularies and the models of 20.2, the estimated mark excepted. Every new column has a default and every new word joins the words there are, so nothing is scored, shown or loaded differently when it merges.
2. **The three readings.** Everything else in this section: the second migration, the summary's sources in one fixed order, the outcomes in the check and the loader, the expiring premium and the estimated mark, the line and submission tiers, the flag score and the components, the likelihood to bind apart, the queue, the Triage topic and the CUO's score page, the seed, the derived inputs and the generator, the readers of 20.5 and the documents of its last row.

Two things the second part waits on. Pull request 135 changes the same derived inputs and the `guide.draft` recordings, so it lands first. And making recordings again calls the model, which needs the owner's leave for the key each time.

**Left for depth:** reading an expiring premium from a later email on the same submission. Doing it safely means knowing, for each email and line, whether it was already applied, which of several submissions a reply speaks of, and what a retried older email may no longer change; until that is built a later figure is entered by the underwriter. And printing an expiring premium on a synthetic application, which changes the recordings of document classification and of the application reader.

**Not in this amendment:** the underwriting guideline as gates and the letter of authority (plan section 14, points 14 to 18, 21 and 22, still a proposal); a profitability table built from history; the hit ratio's own constants (50, two points for a percentage point, 25 to 75, 24 months), which stay in code as plan section 9b states them; counting only quotes that have had time to bind.

### 20.7 The owner's answers

Put to the owner on 26 November 2026 and approved as proposed the same day, all twelve.

1. **T23.** The word on the four colours in the first text ink, since white falls short of 4.5:1 on all four? And the same fills in the dark theme?
2. **T16.** A ticked component that cannot be worked out counts as 50?
3. **T21.** The queue ordered by tier, then score?
4. **T9.** An estimated premium weighs as a reported one, with the count of estimates shown?
5. **T3.** `flag` refused on an appetite rule from now?
6. **T17.** The hit ratio and the likelihood to bind never both ticked for now?
7. **T4.** When two appetite rules fire on one line, the worst stands?
8. **T13.** The colour of a "look for" passage is the CUO's, set on the passage, never the model's?
9. **T10.** The expiring premium given by the assigned underwriter or a person who may assign, from extracted to in review?
10. **T19.** The CUO's Profitability page leaves the menu while the table stays loadable through the API?
11. **T20.** Answered on 30 December 2026: the word is "Preliminary".
12. **Rows kept from before.** A structure 1 score keeps its number and is marked as the earlier structure, and no file is scored under structure 1 settings again?

## 21. Amendment: sanctions screening against OFAC's lists (the owner, 30 November 2026)

**Approved** by the owner on 30 November 2026, each of the five points at the end as proposed. The owner asked that day for a step in clearance that searches the insureds against the government's sanctions list, and named OFAC's search page. It amends decision DP6 and nothing else. It adds no record, no column, no permission, no action and no migration. Lane `m5n-ofac` builds it, from `docs/lanes/m5n-ofac.md`.

**What there is.** The step exists (DP6, lane `m5a-clearance`): clearance screens the insured and every named insured that is not removed, screens again when a name changes or one is added, and a possible match is held for a person with `clearance:resolve` to mark "not a match" or "confirmed match", with a reason; the hand-off waits meanwhile. Two things fall short of what the owner asked for. The list is a stand-in of thirteen invented names (`uw_synth.depth.sanctions`), not the government's. And nothing on screen says OFAC.

**What was seen** on 30 November 2026. OFAC's Sanctions List Service publishes its lists as files anyone may download, with no key: `SDN.CSV` and `ALT.CSV` (the Specially Designated Nationals list and its alternate names) and `CONS_PRIM.CSV` and `CONS_ALT.CSV` (the consolidated list of the other sanctions lists). All four answered, 7.3 MB together: 19,629 entries on the first list (10,144 entities, 7,573 individuals, 1,570 vessels, 342 aircraft) with 20,257 alternate names, and 486 entries on the second with 1,115; 41,487 names in all. The workbench's own comparison (`app.outside.sanctions`, 88% alike with the legal form set aside) was run on the 776 invented names of the seeded generator against all of them: two names came back as possible matches, at 88% and 89%, in 39 milliseconds a name. The search page the owner named (`sanctionssearch.ofac.treas.gov`) searches these same two lists; it is a page for a person to type into, and asking it would send every insured's name outside. Each list has a publication date of its own, stated with its number of entries at the head of the list's XML export (`SDN.XML`, `CONSOLIDATED.XML`), which can be read without downloading the list: that day the SDN list was the one published on 23 November 2026 and the consolidated list the one of 4 November 2026. The address a download is redirected to carries a folder date (the 20th, that day) that is not the publication's, and is not read.

| | Decision | What it means |
|---|---|---|
| OF1 | One source, two connectors | `sanctions` stays the one outside source. It gains a second connector, `ofac-lists`, beside `sanctions-stand-in`. Every result says which answered (`connector`, `connector_version`) and whether it is synthetic, as today |
| OF2 | A setting, off by default | `LIVE_SANCTIONS_LISTS`. Off: the stand-in answers, as today. On: OFAC's lists answer every screening from then on. It is switched on by hand in a workspace's `.env`, and on a review link only through `deploy-review.sh` when the owner says so, on the API and on the tick's job alike: one without the other holds every file and screens none. The seed and every test run with it off whatever the environment says |
| OF3 | Which lists | The Specially Designated Nationals list and the consolidated list, each entry's name and every alternate name the files give ("a.k.a.", "f.k.a.", "n.k.a."), as OFAC's own search reads them. Every kind of entry is screened (entity, individual, vessel, aircraft) and the possible match says which kind it is |
| OF4 | Compared inside the workbench | The files are downloaded and the names are compared here. No insured's name, reference or person leaves the workbench, and the search page is never called. The comparison is the one there is: case, punctuation and the legal form set aside, a possible match at 88% alike or more. It is the workbench's closeness, not OFAC's own score, and the screen says "reads N% alike" as today. The 88% stays in code: a threshold the CUO sets would be a column, and a later contract change |
| OF5 | The copy of the lists | Downloaded by a job of the tick, once a day for the whole organisation while the setting is on, however many people are signed in, and by `make ofac-lists` when a person wants it now. Nothing is asked of OFAC when a person opens the workbench or a file. The job reads each list's publication date and entry count from the head of its XML export, downloads the four files (7 MB) and keeps them only when their content differs from the copy held: OFAC may publish twice in a day, and a change to an alternate name moves neither a date nor a count (OF16). Files whose count is not the one read with the date are of another publication and are asked for once more. Each publication is kept through `app.storage` under its own date and never changed. A download that fails is asked once more, then recorded as failed; the copy held goes on answering and the screen says its date |
| OF6 | No copy held | A screening due while no copy is held is stored as `failed`, saying "OFAC's lists have not been downloaded yet". The file counts as not screened, which holds the hand-off as today (not screened is not "no match"), and the tick screens it once a copy is held. The stand-in never fills in |
| OF7 | Screened again when the lists change | Beside a changed name (DP6), a file from extracted to in review is screened again by the tick when the lists held are a newer publication than its last screening read. A stand-in screening read none, so with the setting on the seeded book is screened against OFAC's lists on the tick's next run, and an open match from the stand-in is set aside saying "Screened against OFAC's lists". A match a person has decided is not asked again and stays on the file. Nothing is screened after the hand-off: the workbench stops at ready for rating |
| OF8 | What a possible match holds | Unchanged from DP6: the hand-off is not offered while a possible match is open or the names are not screened; a confirmed match stays on the file and a person decides what follows. Nothing is blocked, declined or ended by the system. Triage and risk analysis go on meanwhile (the owner's answer 2) |
| OF9 | What a possible match shows | The name screened, the entry's name and the name of its that matched (its own or an alternate), how alike, the kind of entry, its programmes, which of the two lists, the entry's number on the list, and the list's date. OFAC's files give no country and no day of listing in these four files, so neither is shown for an OFAC result. The finding's `details` hold these; `outside_finding` gains no column |
| OF10 | The words | The step is "OFAC screening" on the Clearance topic's card and the queue's tab, since that is the name the owner and an underwriter know it by. Under the heading the card says where the answer came from: "OFAC's SDN and consolidated lists, published Nov 23, 2026" for a real result, each list with its own date when the two differ ("OFAC's SDN list, published Nov 23, 2026, and its consolidated list, published Nov 4, 2026"); the "Synthetic" tag and the line that it is a stand-in list of invented names, not OFAC's, for a stand-in result. The attention item and the log entry say the same, worded by code from the result |
| OF11 | What leaves the workbench | A request for the four files to OFAC's list service, which hands the download to its own file store. The request names a fixed client and carries no contact detail. At work the setting stays off until IT security has approved it, and the carrier's own screening service, if it has one, would be a third connector behind the same source |
| OF12 | Only `app/outside/` calls the service | `app/outside/ofac.py`, with `httpx`, already a dependency. Tests read invented rows laid out as OFAC's files are (`api/tests/fixtures/ofac/`): no real entry of the lists is written into the repository, the seed, the generator or a test, and no test or CI job calls the service. `make ofac-lists` downloads the lists and prints their date and counts, for a person to run |
| OF13 | Nothing is planted | The seeded book keeps its one planted near match to the stand-in list. With the setting on, a person shows a possible match by naming a named insured by hand (section 12), which screens the file again |
| OF14 | Who else reads it | No one new. The underwriter agents still never read sanctions (section 17). No rule, score or summary reads a match. A possible match is an outside finding, never a fact |

**Settled in the build and its reviews** (30 November and 1 December 2026; the lane's code was reviewed three times, each time by Codex as well, and each row closes a way a name could have passed with no person asked, or a person been asked wrongly). For the owner to confirm with the lane.

| | Decision | What it means |
|---|---|---|
| OF15 | A decision is about an entry | "Not a match" or "confirmed match" is carried to a later screening only for the same name as compared and the same entry: on OFAC's lists the list and the entry's number, never the entry's name alone, since two entries may share one. A decision made on the stand-in never carries to OFAC's lists, nor the other way |
| OF16 | A publication is its content | A publication is known by a hash of its four files; its dates and counts are what the screen says of it. The copies held are numbered in the order they were kept, and that numbered record is the one register of them. The same content as the copy held is nothing new; content kept before is an older publication come back and is never made the newest again, whatever dates arrive with it; a publication with an earlier date than the copy held is refused |
| OF17 | Screened means these names against this list | The hand-off is held until the file's last screening succeeded, covered the names the file has now, and read the list that answers now: the same connector and publication. So a name added since, a newer publication, and a stand-in screening while OFAC's lists answer each hold it, and the hold says which. The hand-off reads the hold again under its own lock, so a name added or a match stored while a person presses the button is not passed. This sharpens OF6 and OF8 |
| OF18 | The invented list never sets aside a match from OFAC's lists | If the setting is switched off, an open match from OFAC's lists stays open and goes on holding the hand-off, unless its name has left the file |
| OF19 | An open match keeps its place | A match still returned by a later screening stays the same possible match, with its age, and what it says of the entry is brought up to date; one entry close through several of its names is one possible match, through the closest. A match is set aside only when it is no longer returned, and the reason says truly which: the name left the file, or the entry is no longer a possible match on the list named |
| OF20 | Names as compared | Accented letters are folded to their plain letters before names are compared. A name made only of legal forms is compared with them kept. A name with no Latin letter or digit cannot be compared with OFAC's Latin spellings: it is named on the card and in the log as not compared, never reported as "no possible match", and holds nothing (owner's point 2 below) |
| OF21 | A copy that cannot be read | A copy that is missing, damaged or does not match its hash, and a store that does not answer, is no copy held: the screening is stored as failed with the reason, the hand-off is held, and clearance itself goes on. A store that fails for a moment does not replace a good screening of the same names: the hold says the copy cannot be read while that lasts |
| OF22 | The daily job and a person | The job screens one file at a time under the lock clearance takes, commits each, and never screens a file against an older publication than its last screening read. A file that fails is counted and the others stand. A screening again that changes nothing a person would see leaves the file's version alone, so an open form is not refused for it; the log entry is kept as the evidence that the file was screened against that publication |

**Open, for the owner** (30 November 2026).

1. **The order of an individual's names.** OFAC writes a person as "LASTNAME, Firstname"; the comparison (OF4) reads names in order. Measured on 500 of OFAC's individual entries written "Firstname Lastname": the comparison as it is found 1; comparing the words of each name in sorted order as well found all 500, and on the 776 invented names of the seeded book it added no possible match. Proposed: compare both ways and take the closer. Not built: OF4 kept the comparison there was.
2. **A name that cannot be compared** (OF20) holds nothing, since no action exists by which a person could lift such a hold. The other way is an action "screened by hand, with a reason", which is a new action and a contract change.
3. **A notice when the daily download fails.** The card says the lists' dates, so a copy growing old shows only as an old date; the failure itself is in the daily run's record. Proposed for later: the card says when OFAC was last asked and that it did not answer.
4. **With OFAC's lists answering, one invented name of the seeded book reads 88% alike with a real entry**, so the seeded book shows one real possible match on the "OFAC" tab. It is what the comparison does; the name is not written here.
5. **Left as they are, and noted.** A date at the head of OFAC's file that is wrongly in the future would make every later publication read as earlier and be refused until that date passes; each day's run says so in its record. The copies' numbers belong to one store: a database moved to another store, or a store emptied under a database, leaves files that say they are not through screening until they are screened again. A damaged copy is known to a process only once a screening there has tried to read it. The folder that stands in for the store on a person's own computer does not create a file atomically, so two keepers started at the same instant there could both take one number; Azure's store does, and the stand-in's fix is two lines in `app/storage.py`, which a lane may not change.
6. **Found beside the lane, not changed by it:** the outside data screens let a person show again a finding that screening set aside, a possible sanctions match included (`app/risk/outside.py`); it then counts as open again until decided.

**The screen** (`docs/screens.md` section 7). The card and the tab as OF10 has them. The row of a possible match reads as today with the entry's kind, programmes, list and number in place of the country and the day of listing.

**What it does not do.** No licensed list and no other government's list. No screening of brokers, of people named in documents, or of anyone after the hand-off. No scoring as OFAC's page scores. No threshold set by the CUO. Nothing blocks, declines or ends a submission.

**The build.** Lane `m5n-ofac` on Opus, reviewed with `/review` and then by Codex, from `docs/lanes/m5n-ofac.md`. No contract code. The outside data row of plan section 7 and the "Outside sources" rule of `AGENTS.md` name OFAC's lists beside the hazard services from this change.

**The owner's answers** (30 November 2026, each as proposed).

1. **OF2, OF4.** OFAC's own published lists, downloaded and compared inside the workbench, behind a setting that is off by default.
2. **OF8.** A possible match holds the hand-off and not the clearance, as DP6 has it. Triage and risk analysis go on: they are mostly automatic, so it costs little if the insured is not written in the end over a clearance matter.
3. **OF10.** "OFAC screening" as the step's name, on a stand-in result too, with the Synthetic tag saying the list is not OFAC's.
4. **OF7.** Open files are screened again when OFAC publishes a newer list. The owner asked how often the workbench looks for one, and that it not be each time a person opens the workbench: once a day, by the tick, for the whole organisation (OF5).
5. **OF3.** Vessels and aircraft are screened beside entities and individuals, as OFAC's page does by default.

## 22. Amendment: suggestions by email (the owner, 9 December 2026)

**Decided** by the owner on 9 December 2026 (plan section 14, point 74), after reading that a suggestion was only kept inside the workbench, that a model restated it first and so read whatever was pasted, and that nobody was told. The owner's four points: a suggestion can carry screenshots, pasted into the Suggest panel; no model changes a suggestion, and it is sent straight through to an inbox; it is live on the owner's Azure review links for whoever uses one; the inbox is one address the owner named, held as a setting and written in no file of the repository. The rest of this section was chosen to make those four points work, is proposed, and is built as proposed until the owner says otherwise. It amends the action row and the `suggestion` row of sections 3 and 4.2. It adds no record, no column, no permission and no migration. One route changes and one goes. One model task goes. DP21 stands: who reads the list is unchanged.

| | Decision | What it means |
|---|---|---|
| SM1 | Sent as written, by the person | A person with `suggestion:give` presses Send once. The text is kept exactly as typed, nothing trimmed (a browser's form sends each line break as CR LF, and the API turns those back into the line breaks typed before it counts or saves), and is emailed in the same request, with its screenshots, to the one inbox. No model reads, restates or sorts it: the task `suggestion.restate`, its prompt and the step in which the person confirmed a model's wording are removed, and the model inventory loses its row |
| SM2 | The routes | `POST /api/suggestions` takes the text, the screen's path and the screenshots as one multipart form. It answers 201 with the suggestion and its email state whatever the mail server did. A refusal (a text with no visible character or over 4,000 characters, a screenshot beyond SM6's limits) is a conflict in words, and then nothing is kept and nothing is sent. `POST /api/suggestions/{suggestion_id}/keep` is removed. `POST /api/suggestions/{suggestion_id}/withdraw`, `GET /api/suggestions/mine` and `GET /api/suggestions` stay, with their permissions; each row they return carries its email state, and the readers' list loses its `subject` filter |
| SM3 | The record, unchanged | The `suggestion` record of section 4.2 holds it with no new column: kept at once as `kept`, with `kept_at` set, `restated` equal to `said`, `subject` `other`, and `model` and `prompt_version` empty. A row a model restated before 9 December 2026 keeps its wording and its model, shown as written by AI beside the person's own words. A row left `drafted` before then is never listed for readers and can be withdrawn by its writer. Columns for the email's outcome and the number of screenshots would be a later contract step with a migration; the log can fill them then |
| SM4 | The outcome is in the log | Each send ends in one activity entry on the suggestion: `suggestion.emailed` (the mail server accepted the message), `suggestion.email_failed` (with a reason worded by code from a fixed list, never the server's own words, which can carry an address) or `suggestion.email_not_set_up` (this copy has no mail settings). The save itself logs `suggestion.kept`. Each is listed as making no event (section 5); `suggestion.written`, no longer written, stays registered because old entries carry it. A row's email state is read from its latest outcome entry: `sent`, `failed` with its reason, `not_set_up`, or `none` when it has no outcome entry (a row kept before this change, or a process that stopped mid-send), which reads "No email on record" and never "not sent" |
| SM5 | Sent inside the request, after the commit | The row is committed before the send, so it is listed whatever the send does. Whatever the send raises, the route records `suggestion.email_failed` with a fixed sentence, logs the error's type and not its message, and answers 201. Each wait of the conversation with the mail server is given 20 seconds, the upload of the whole message among them, so a server that answers every step slowly can hold a send, and one request's place, for longer than that; there is no limit on the whole send, and whether to add one is open. A time-out's reason says the message may or may not have gone. "Emailed" means the server accepted it: bounces and spam filing are not read |
| SM6 | Screenshots | At most 4, PNG or JPEG, 10 MB together, refused in words when pasted and again by the API. A file is known by its first bytes (the PNG signature or the JPEG start-of-image marker), never by its name or its declared type, and is named by number in the email (`screenshot-1.png`), since a dropped file's name can carry an insured's name. A screenshot is not stored in the workbench: it travels in the email only. The outcome entry keeps the number of screenshots, each one's size and each one's SHA-256 hash, which say what left without holding it |
| SM7 | The one place a screenshot can rest | With no mail settings, a stand-in takes the message, and writes it whole as an `.eml` file only when `SUGGESTION_OUTBOX_DIR` names a folder. That setting is empty by default, so a copy with no mail writes no screenshot anywhere: a review link before the set-up, the test twin, a copy at work with mail left off. A workspace sets it, so the owner can open exactly what would have been sent. The stand-in's outcome is "not set up", never "emailed" |
| SM8 | The settings | `SUGGESTION_INBOX`, `SUGGESTION_SMTP_HOST`, `SUGGESTION_SMTP_PORT` (587), `SUGGESTION_SMTP_USERNAME`, `SUGGESTION_SMTP_PASSWORD`, `SUGGESTION_MAIL_FROM`, `SUGGESTION_ORIGIN` (what this copy calls itself in the email) and `SUGGESTION_OUTBOX_DIR`, all empty by default. The inbox, the host, the user name, the password and From are all set or none: a copy with some and not others stops at start with a message naming what is missing and showing no value, and an inbox or a From equal to `INTAKE_MAILBOX` is refused the same way. The port's default counts as unset; the origin and the outbox folder stand outside the group. `GET /api/health` gains `suggestion_mail`, `smtp` or `not_configured`, which the panel reads to say where a suggestion goes |
| SM9 | One sender | `app/suggestions/mail.py` is the only code that sends mail. It speaks SMTP submission to the host named, upgrades the connection with STARTTLS given a context that verifies the server's certificate, signs in, and sends to the inbox setting. Its send takes no recipient: no request, record or screen can name one. It returns an outcome and never raises for a delivery failure. It is Python's standard library, with no new dependency. It is not an outside source in the sense of section 16 and is not under `app/outside/`: nothing comes back but whether the server accepted the message |
| SM10 | The message | Plain text. The person's words first, unchanged, then a line of two hyphens and a space, then lines the workbench adds, worded by code and cleaned of control characters: that the text above is the person's own, the name and role of the person signed in, from the record, the screen's path, this copy's name when one is set, the time in UTC, the number of screenshots, and that replies are not read. The subject is fixed words with the person, the role and the screen, never the suggestion's text. A line of the text that looks like a header adds no header and no recipient. The words are in `docs/screens.md` section 12, "The owner's changes of 9 December 2026" |
| SM11 | What leaves the workbench | To the mail server and on to the inbox: the person's text, the screenshots that person pasted, and the lines of SM10. Nothing else: no record of a submission, no fact, no document. The inbox's address is in no response, activity entry, log line, health answer or build summary. A screenshot shows whatever the person had on screen, which can be a submission's data; the panel says before sending where a suggestion goes and that screenshots are not kept in the workbench. The account that sends keeps a copy of what it sent. An email outlives what is done in the workbench afterwards: withdrawing a suggestion takes it off the readers' list and leaves the email as sent |
| SM12 | Empty by default, and in every test | The settings are empty in `.env.example`, in Docker Compose, in the seed and on the test twin. The tests force them empty before the app is imported and fail any test that opens a mail connection it did not supply. No test, browser spec, CI job, seed step or random exploration reaches a mail server. At work they stay empty until IT security approves them, as for the public hazard services |
| SM13 | Live on the review links | Every review link that is not a test twin is given the settings once the owner has stored them with `infra/azure/setup-suggestion-mail.sh`, which sends a test message to the inbox first and stores nothing if that fails: the inbox's address, the sender's user name and From address and the password as secrets in Key Vault, the server's host and port as repository variables. `deploy-review.sh` passes all of them or none and warns when they are incomplete, masks each secret in the build's log, sets `SUGGESTION_ORIGIN` to the link's name, and says in the build summary whether suggestions on the link are emailed or only listed. The test twin is never given them |
| SM14 | Who reads, and withdrawing | DP21 stands: the readers' list for `suggestion:read`, the writer's own list for `suggestion:give`, permissions unchanged. The Subject column and its filter go. The writer withdraws their own from "Your suggestions"; it leaves the readers' list, and an email already sent stays sent. Nobody is sent the list or a digest of it |

**What it does not do.** No suggestion goes to a broker, and design decision 17 stands toward brokers: this is not way C of section 10, and the shared mailbox and the permission to send from it are not used. No unattended work sends a suggestion or anything else by mail, and the brief stays the only notification channel (design decision 16). No model reads, restates or sorts a suggestion. Not built, considered and left out: a retry that reuses the failed row (sending again writes a second suggestion); reading bounces or spam filing; keeping a draft after the panel is closed; a button that opens a file chooser; shrinking or converting an oversized screenshot; stripping metadata from a pasted photograph; a cap on how many suggestions one person sends; naming the reviewer's own Microsoft account from the gate; seeding suggestions.

**The screen** (`docs/screens.md` section 12, "The owner's changes of 9 December 2026"). The Suggest panel with its screenshots, its words before sending and its outcomes; "Your suggestions" with each row's email and Withdraw; the readers' list with its Email column.

**The build.** One pull request, on Opus, from `docs/plans/2026-12-09-0549-feat-suggestions-by-email-plan.md`, the governing texts first. No contract code is needed: no record, permission or migration changes. The role manuals that describe confirming the wording are redone after the merge, from a click-through on the `main` link once its mail is set up. The first real send is the owner's.

## 23. Installation controls

Migration 0035 adds a tenant erasure record per destination. The record keeps the removed email ID, destination kind, target and its fingerprint, attempts and request and completion times. A successful removal clears the target. The ledger survives removal of the email. A retention hold belongs to the inbound email and only privileged maintenance can change it. The activity exception requires the matching deletion event and a linked subject. Only an origin removal can clear its submission link. Recorded outcomes and linked holds are protected. A follow-up removal invalidates affected agent runs, transcripts and derived drafts and summaries. A follow-up without documents of its own affects none of them because no agent reads its text.

For file reviews the agent run holds input and transcript SHA-256 digests and, after a person accepts the evidence, the accepting user and time. The person needs the agent action on that submission. A cancellation or incomplete review leaves prior evidence intact. Evidence needs verified independent sources, a requested line and human relevance review. Acceptance changes no fact or underwriting decision. A rolling reservation and a single-use approval receipt survive case removal without case contents.

For gateway and Apps access, assignment authority permits oversight and the built-in table export. Other readers are restricted to assigned cases and unassigned submissions opened by their uploads, within existing permissions. A restricted reader is never sent the reference, broker, typed reason or deciding person of a case they cannot open. A flag about such a case is still shown, as "A possible conflict with another file", and still counts; a search matches another case's reference or insured only when the reader can open it. Every block reads "Moved to blocked at clearance", by "Clearance", and a clearing says who and when, never a typed reason, whether or not another case is involved. Every renewal mark reads "Marked as a renewal", with who and when and empty details, and is always sent, whether the earlier case is hidden, can be opened or was never named; the reason typed when a mark is removed is never sent. An activity entry, event record, broker of record letter or renewal link about another case is otherwise sent only when the reader can open every case it names. The activity entry for a letter recorded or rescinded says only that, and a letter names the broker it replaces only where the reader sees that broker on a case of the same insured. Installed file intake requires an external scanner approval in shared mode. The job can write only daily briefs and their dated receipts. Hosted provider processing, live reference rights and enterprise access remain separately controlled. See the installation guides for activation, expiry, recovery and operator evidence.

## 24. Amendment: the AI check (the owner, 30 December 2026)

### What is stored

One table, migration 0036, the only one of this step.

| Column | What it holds |
|---|---|
| `submission_id`, `started_by_user_id`, `started_at`, `finished_at` | whose file, who pressed, from when to when |
| `inputs` | the insured, the documents and the lines at the click, and what was missing then and not asked for |
| `parts` | for an agent the run it belongs to; for the playbook and the summary the state and, if it failed, the reason in words |
| `score_before`, `score_after` | the score at the click and at the end; empty if there was none |
| `flags_before`, `flags_after` | how many passages with a red and a green flag each of the two scores counted (KTD13); empty for a run from before this release |
| `gap` | why the score is preliminary, empty when it is not |
| `seen_version`, `seen_playbook_id` | the file's version and the approved playbook for which `gap` was worked out |

**When an email is deleted and the submission stays.** In triage and in review the check goes and the score is worked out again. On a submission handed off or ended the finished check stays with the score it explains. The page says which results went with the email. A check still at work goes at every stage and can write nothing further.

**On files that are there already.** The migration writes one row for each earlier run of an agent, with the documents that were there and read when it started, and with today's insured and lines, because those of that day were not kept. `gap` is worked out when the file is next shown. A run that was working while the workbench was stopped for the change ends as "failed" the next time it is read, as after every restart. Nothing else is touched. A file without a run gets no row and reads "The AI check has not run yet."

**Forwards only.** Going back drops the table and nothing else; the runs, flags, summaries and scores stay.

**What is not stored:** what the playbook check and the summary cost. No code knows it today.

### Who may start it, and what others see

| | |
|---|---|
| An underwriter, an assistant, a manager | the button, on any file in review, also on a colleague's |
| Everybody else who can read the file | the sentence "Your access does not include starting the AI check.", what was found, and the label |
| A second person or window reading the file while it runs | that it runs and to whom the result comes back (`docs/screens.md`, section 3), each part's state, and no button |
| The same person in another window | A window sees another window’s start when it reads the file again. Once it sees the check running it follows the check to the end |
| Somebody who opens the file afterwards | the label, the sentence below the score, the row "AI check" with date and result; no mark. In the work queue its underwriter reads how the check ended (section 15, F3) |
| Activity | who started what, and how it ended |

**The order: the agents side by side, then the playbook, then the summary,** `app/ai_check/check.py`. The documents are checked once, after the last agent, because what an agent finds on the web is read too. The summary comes last, because it speaks of the flags and the score. Each part is saved as it ends; one that fails rolls back its own work and leaves the others. Two parts can follow without having been asked for, and the cost list names them beforehand (table C). **The playbook check** follows the agents when something was found outside that it has not looked at, and at the click it was done or had nothing to look at. Without an agent in the click it never follows. **The summary** follows when what it is based on is no longer what it was, whether this check has changed it or somebody had before the click: it would otherwise still name the old score beside the new one. The sentence therefore says "has changed by then". A part that was missing at the click and that the person did not ask for ("Run a part again" beside something missing) does not follow: the check keeps what was left open. A document that arrives while the agents work starts nothing by itself (R8); if the playbook check runs in this check anyway, it reads that document too.

**F. Why the score is preliminary after a check,** the first that holds

| | Words |
|---|---|
| Another insured | "The insured changed after the AI check." |
| A document added or taken away | "The documents changed after the AI check." |
| A line added | "A line was added after the AI check." |
| A new playbook | "A new playbook was approved after the AI check." |
| A new finding from outside | "New findings from outside sources arrived after the AI check." |
| Other passages apply | "Other parts of the playbook apply to this file since the AI check." |

**Why it stays preliminary whatever is paid for,** the first that holds. The sentence stands at the top of the page "AI check" while the file is in review, has a score and AI is on, before the click and after it. If a reason of the table above holds too, that reason stands before it, and "The score is preliminary." goes.

| | Words |
|---|---|
| No playbook is approved | "The score of [50] stays preliminary: no playbook is approved yet." |
| The file has no document | "The score of [50] stays preliminary: this file has no documents to check." |
| The agents' instructions are not approved | "The score of [50] stays preliminary: the instructions for the agents are not approved." |
| The playbook check, or an agent, cannot run in this installation | "The score of [50] stays preliminary: [the check against the playbook] cannot run here." |

The work queue shows "Preliminary" for all of them, before the check and after it, and gives no reason: it never does. When the first document arrives, or a playbook is approved, it is the ordinary case: the score is preliminary, and the button offers the check.

**What "What it costs" says, line by line,** in this order. A line stands only where its row holds; a part that cannot run on this file is never named.

| When | Line |
|---|---|
| One agent is in the list | "The agent: a limit of [$3.00]. The last step of the run can go over it." |
| Two agents are in the list | "The agents: a limit of [$3.00] each, two for this file. The last step of a run can go over the limit." |
| The playbook check and the summary are in the list | "The playbook check and the summary: extra, usually less than $1 together. They have no limit." |
| Only one of these two is | "The playbook check: extra, usually less than $1. It has no limit." or "The summary: extra, usually less than $1. It has no limit." |
| No agent is in the list | the two lines above without "extra, " |
| An agent is in the list, and the playbook check is not but can follow | "If the agent finds something new, the playbook check can run again too: usually less than $1, without a limit." |
| The same, and the summary is done | in place of the line above: "The playbook check can run again too if the agent finds something new, and the summary is written again if what it is based on has changed by then: usually less than $1 together, without a limit." |
| The summary is done, an agent or the playbook check is in the list, and the playbook check cannot follow | "If what the summary is based on has changed by then, the summary is written again too: usually less than $1, without a limit." |
| An agent in the list had stopped at its limit | "[The property agent] starts again from the beginning and can stop at its limit again." Two: "… start again from the beginning and can stop at their limit again." |
| Another part in the list had failed | "What failed costs again." |
| Any part is done | "Nothing else runs, and nothing else costs anything." |

With two agents in the list the lines on what can follow say "the agents find". **The playbook check can follow** when it is done, and also when there was nothing for it to look at yet: no document and nothing from outside. In the second case it has never run, and the word "again" goes: "… the playbook check can run too: …". It cannot follow without an approved playbook, where the playbook looks for nothing in a file like this, where only agents can run, and when it was missing at the click and nobody asked for it.

**Every state of the list.** The line for the agents comes first in rows 1 to 9. The lines on a limit and on a failure come in before "Nothing else …" wherever they hold.

| | In the list | Not in the list | What the box says after the line for the agents |
|---|---|---|---|
| 1 | one or two agents, playbook check, summary | – | both, extra |
| 2 | one or two agents, playbook check | summary done | playbook check, extra · the summary can follow · nothing else |
| 3 | one or two agents, summary | playbook check done | summary, extra · the playbook check can run again · nothing else |
| 4 | one or two agents | both done | both can follow · nothing else |
| 5 | one or two agents, summary | nothing for the playbook check to look at yet | summary, extra · the playbook check can run |
| 6 | one or two agents | the same, and the summary done | both can follow, without "again" for the playbook check · nothing else |
| 7 | one or two agents, summary | the playbook check cannot run | summary, extra |
| 8 | one or two agents | the same, and the summary done | the summary can follow · nothing else |
| 9 | one or two agents | neither can run here | no further line |
| 10 | playbook check, summary | the agents done, or not able to run | both, without "extra" · nothing else, if an agent is done |
| 11 | playbook check | summary done | playbook check, without "extra" · the summary can follow · nothing else |
| 12 | summary | the rest done, or not able to run | summary, without "extra" · nothing else, if a part is done |

If one agent is in the list and the other is done, "Nothing else runs, …" ends the box in every row. If nothing is in the list, there is neither button nor box.

**The cost in "Run a part again".** One click there runs one part, so each part that is done has a line of its own, and the line names what can follow in the words of the table above:

- "An agent: a limit of [$3.00]. The last step of the run can go over it." and then the line on what can follow.
- "The playbook check: usually less than $1, without a limit." and, if the summary is done, "If what the summary is based on has changed by then, …".
- "The summary: usually less than $1, without a limit."

If the workbench stopped while a check was at work, the check is closed after ten minutes with that reason. Nothing is started again by itself.

While a check runs, the hand-off, the decline and the withdrawal are not held up. Their forms say that they stop it and that what it has cost so far is still charged. The step at work ends, no further one begins, and the label keeps what had finished at that moment (R11, R13): "Preliminary", unless every agent and the check of the documents had already ended.

**What called a model before goes, and is not switched off:** the listeners that read for the playbook and wrote the summary when a review began, the one that read again when documents changed, the nightly jobs `read_changed` and `rewrite_stale`, the routes `POST …/agent/runs`, `POST …/flags/read` and `POST …/summary`, the action `write_summary` and the permission `summary:write`. The agent's tool `start_playbook_reading` keeps its name and now only returns the flags that are held; the definition of the agents gets version 6 for that.

The likelihood, the tier and the endorsements never wait for it and are never labelled by it.

## 25. Amendment: papers that disagree with the file (the owner, 30 December 2026)

Each paper that says something else than the file has one line. No migration, permission, route or vocabulary value.

| | Decision | What it means |
|---|---|---|
| PD1 | The note | When a paper is read, each value it gives otherwise than the file holds goes into one note for that paper in the submission's `attention`: code `paper_differs`, `paper` (the document), `came` (when its reading finished) and `values` (each with `subject_type`, `subject_id`, `field` and what the paper `says`). A value is named by its record and field, never by the row that holds it. The file keeps the value it held |
| PD2 | When a value is settled | A person confirmed or corrected it after `came`; or its record, or the premises of its building, is removed; or the file now holds what the paper says, compared as the reader compares two values (`fields.same`). A later paper that repeats the held value settles nothing. A value with no row counts as open |
| PD3 | Who works it out | `app/intake/notes.py` alone, when it is read. The file, the queue, the brief, the team's counts and the agent's tool `get_conflicts` ask it. Reading writes nothing. A paper with no open value left has no line |
| PD4 | The sentences of the checks across papers | They carry `came` and the value they are about, and end by the same rule. `came` is that of the last paper that takes part: each that differs from what the file holds, and the one the held value came from. A later paper that only agrees does not move it. One stands only where no paper's line names its value; a line the hand-off has settled does not count for a sentence that came after it. A premises that only the statement of values lists waits for a word on the first part of its address the paper gives, or for its removal |
| PD5 | A value a person had settled | When a later paper says otherwise, the value's answer has `contradicted`. It counts in `needs_attention` and can be confirmed again; a corrected value stays corrected. Confirming all verified values leaves it out, and an unconfirmed value that a line or a sentence names too: the remark at the value stays as long as the paper is on the file, also when another paper of the same name is deleted |
| PD6 | Papers with one name | A document's answer has `received`, in words, only when another document of the file has the same name; with the time when both came on one day |
| PD7 | Files from before | A paper read before this has no note of this kind. Its disagreements stay at the values and in the sentences until the checks run again. Nothing stored is rewritten |
| PD8 | An outside delivery | Unchanged: it opens a file of its own and keeps its notes |
| PD9 | After a hand-off | The rule of section 15, F3, by time. The last hand-off that stands settles each line whose `came` lies before it: the line stays to read and asks nobody, and its values are no longer `contradicted`. The line of a paper that comes later is open on the file, and the email it came with is the news. Reading an email again or deleting another one moves no `came`. A file taken back to work has its lines open again. Above the button a line stands in its own words. The log gets "A document differs from the file in 2 values: …" with the names of the values, never a value or the paper's name |
| PD10 | What "Next" is given | The findings for the screen list a value as `contradicted_value`, with its record (`subject_id`), when a person had settled it, a later paper gives it otherwise, and a decision that stands read it (clearance, triage, the endorsements). They stand in the line's order, before the unconfirmed values. Only values of the submission and its insured: those of a list, such as the buildings, are named by the line alone. "Next" leads to each once in a window. One left as it was stays under "Still open", and "Next" leads to it again only after a person has confirmed or corrected another value. Requests to the broker and the summary do not read this kind |
| PD11 | What a person reads and what a model reads | A remark and a sentence are stored with the value as the program holds it ("2027-02-10", "450000"). The screen writes it for a person: the values page by the type of the value above it, the answers for the file, "Needs you" and the hand-off by `notes.on_screen`, which writes the dates in words. Where papers share a name, `fact_list` adds to a remark when its own paper was received. The agents' tools get the stored words, the log of a hand-off makes its digest from them, and nothing stored is rewritten |
