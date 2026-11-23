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
| DP4 **Q3** | Events about people | Recorded: every action a person takes, and each time a person opens a submission file. Not recorded: time spent on a screen, scrolling, idle time. The operations views show times by stage, line, broker and team; a view by named person is open to the roles that read the portfolio's "Over time" by underwriter today | Record time on screen; or record no opens at all |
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
| DP16 **Q10** | The brief | One per person per working day, written by the tick at 06:00 in the organisation's time zone, which becomes a setting (America/New_York at home). Read on a Brief page; no email, no pop-up (design decision 16) | Another hour; one per week |
| DP17 | The settable date | On a review link only, switched on by a setting with an off default, the administrator sets "today" for the organisation. Every clock, window and the tick read it through one function, `app.clock.today`. It can only move forward: once the real date reaches a set date, the real date is today again (the owner, 23 November 2026). Never available at work | Run the tick with a date argument only |
| DP18 | The version guard | A submission carries a counter that rises with every change to it or to its records. Every action sends the counter the screen was drawn from; when it has moved, the action is refused with "this file has changed since you opened it" and the screen reloads. Reading is never refused | Compare timestamps |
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
| Write a suggestion; confirm its wording; read suggestions | `suggestion:give`; `suggestion:read` | the contract's code |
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
| `ask_item` | `submission_id` →; `kind` (`document`, `field`, `loss_run_year`, `loss_run_by_line`, `named_insureds`); `label`; `field`; `line`; `asked_on`; `received_on`; `received_by` (`email`, `delivery`, `person`) | The list of what is missing, worked out by code, as it was asked for. An item is ticked off when what it names arrives |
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
| `suggestion` | `user_id` →; `screen`; `said`; `restated`; `subject`; `model`; `prompt_version`; `status` (`drafted`, `kept`, `withdrawn`); `kept_at` | Kept only once the person confirms the wording. Nothing acts on one |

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
- **People:** `file_opened` (DP4).
- **Configuration:** `version_submitted`, `version_approved`, `table_loaded`.

Worked out from it and never stored, by one function per question in one module (`app/operations/`, the portfolio lane's) so the figures are the same on every screen: for each submission the first time of each milestone and the working time between them (received to extracted, to cleared, to triaged, to review, to completed, to quoted, to closed; time waiting on the broker taken out and shown apart); by line, industry type, tier, broker, office, team and month. The quote ratio and bind ratio are the portfolio's, counted as section 9b counts them. Every figure opens the submissions behind it.

The seeded history carries only the times the synthetic import would: received, quoted and the ending. Its other times are unknown and shown so.

## 6. The score

Unchanged in structure (the owner expects to revisit it after discussion at the carrier). Three additions: a playbook flag takes the flag's points, once per playbook passage, and once per rule where two passages hold the same rule (the same record, line, conditions and outcome; the owner, 19 November 2026), the score naming both passages; a dropped line leaves the tier and the score; when a `bind_model` version is approved, the likelihood factor comes from it in place of the adjusted ratio, capped as before, and the score names the version.

## 7. What unattended work does

The tick runs once a day and after `clock:set`. Its jobs, each safe to run again: open the clearance window for submissions held as too early; lapse clearances past `cleared_until`; make a broker of record letter effective when its rescission days have passed; list quotes with no outcome (DP9); write follow-up drafts for asks past `follow_up_days`; refresh rule results, scores and summaries marked stale by a changed fact; write each person's brief; weekly, the appetite replay over the open book and the calibration memo. It never declines, moves a stage, confirms a fact, sends anything or changes a point or a weight.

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
| R2 | Removing a row, with a reason, and restoring it. The mark of DP12; the first named insured is the insured and is not removed; a building is not restored while its premises is removed. To the decisions and the lanes' listeners a removal is the row's values going and a restore their coming back (`app.decisions`), so a decision that rested on them is flagged as for any changed value | `app/rows.py` |
| R3 | The three actions, offered from extracted to in review under `fact:review`, in one stage file | `app/workflow/rows.py`, a line in `STAGE_FILES` |
| R4 | One set of routes for every kind: `POST /submissions/{id}/rows/{kind}` (values by field name), `…/{row_id}/remove` (a reason), `…/{row_id}/restore`. Each answers the row's id and removal mark; the lanes read the row back through their own topics | `app/routers/rows.py`; `web/src/lib/api/rows.ts`; `api/tests/access/rows_records.py` |

Each reader of the rows leaves a removed one out of what it shows and counts (`app.measures.present`): the property topics' totals are `m5i-property`'s to do, the summary's sources and the Exposure topic `m5d-risk`'s. A correction of a value already held stays the value review (`app.intake.review`). No migration, permission or grant changes. The lanes draw the rows and their buttons; neither defines the actions again.

## 13. Amendment: values the workbench can hold (the owner, 22 November 2026)

**Why.** `fields.coerce` (`app/extraction/fields.py`), which types every value a reader, a delivery or a person gives, accepted a money value of "NaN" (stored; the premises list then failed to load), "Infinity" (an error no caller caught), "1e20" (more than `Numeric(16, 2)` holds: a 500), a negative amount, and a state of "Colorado" (a two-character column: a 500). On the reader and delivery paths one such value failed the whole run or delivery. Found by `m5i-property` on 21 November 2026; the owner agreed the rules below on 22 November 2026.

| | Decision | What it means |
|---|---|---|
| L1 | Refused where it is read | `fields.coerce` refuses what cannot be read as the type or held by its column, and raises `ValueError` only: a number that is not finite, has more than fourteen digits before the point once rounded to the cent, is written with anything but plain digits, a point and an exponent of at most four digits, or runs to more than 64 characters; a whole number beyond 32 bits; text with a NUL character or longer than its column; a state that is not one of the fifty states and DC by its two-letter code ("co" reads as CO; "Colorado" is refused, not looked up; territories such as PR are refused) |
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
| F2 | The standing picture | Each working day's brief carries one row for every open submission assigned to the person, from extracted to ready for rating: reference, insured, stage, working days in the stage (from `stage_entered_at`), the open wait (party, thing, since, due), the effective date and the days to it, the count of open ask items, the follow-up step, the count of attention items, and its marks. A value not held is "unknown" and counted. Written with the brief and kept with it; it says when it was written. The work queue stays the live view |
| F3 | Three groups | **Needs you:** any mark of F5 to F8, attention items, or a wait on the underwriter. **Waiting on others:** an open wait on the broker, the manager, the configuration owner or an outside source, within its time. **Moving:** the rest. Each group has its count; within one, the soonest effective date first and unknown last |
| F4 | The team's files | For a person who holds `submission:assign`: one row for each underwriter with open files, counts only (open, needs them, waiting on the broker, nothing moved, past a date, effective soon, follow-ups ready to copy, follow-ups unanswered), each row opening the work queue narrowed to that underwriter; and the triaged submissions assigned to nobody (the first 20, then a count), which leave the items. No rank and no score of a person. With no team record, the team is every underwriter of the organisation. Both roles that hold `submission:assign` read the portfolio by underwriter (`portfolio:read`), which is what DP4 asks of a view by named person |
| F5 | Nothing has moved | After `quiet_days` working days with no movement the row says "nothing has moved for N working days". Movement is an event on the submission by a person other than `file_opened`, or something arriving for it (`email_received`, `document_received`, `delivery_received`, `ask_item_received`, a `waiting_ended` by reply or delivery, an outcome import). What the system or a model did is not movement. It applies to an assigned file from extracted to in review that has no open wait, or an open wait with no date on a party other than the broker. Not to a wait on the broker (F7), a wait with a date (F6) or a file ready for rating (DP9) |
| F6 | Past its date; effective soon | An open wait with `due_on` before today says "due N days ago", whoever the party. A file before ready for rating with an effective date within `effective_soon_days` says "effective in N days"; one whose date has passed says so. A missing effective date is "unknown", never soon |
| F7 | Follow-up steps | An open ask item falls due for a first follow-up `follow_up_days` after `asked_on`, and not before the day after the `due_on` of an open wait on the broker, if it has one. It falls due for the next `follow_up_days` after the last copied follow-up naming it. After `follow_up_limit` copied follow-ups name it the tick prepares no more for it; `follow_up_days` after the last, the brief says "two follow-ups copied, no reply: call the broker or close the file" (the number in words from the setting). Closing is a person's action; the tick ends nothing. A `draft` of template `follow_up` a person wrote and copied counts as a step for the items it names. A person may write one at any time and is never refused |
| F8 | One contact, one week, every file | The contact is the submission's `producer_id`; with none, its `office_id`; with none, its `broker_id`. For one underwriter and one contact there is at most one `follow_up` not yet copied. It names every open file assigned to that underwriter at that contact with items due: one greeting, one sign-off, each file by insured and reference, each item with the date it was asked. None is prepared within `broker_contact_days` of the last follow-up that underwriter copied to that contact (a `follow_up`, or a `draft` of template `follow_up` on any of the contact's files). Until copied it is written again when its content would differ; once copied it is never changed |
| F9 | Said once | An item is written once: a stage entered, the broker's reply, a follow-up ready to copy (first or second), follow-ups unanswered, nothing has moved (once for each quiet spell, keyed by the last movement), a wait past its date, effective soon. Found as today, by looking for the item in the person's earlier briefs. The daily items `attention` and `waiting` are no longer written: both are on the file's row. `approval` items are unchanged; `unassigned` moves to F4 |
| F10 | Copy is all the workbench knows | Nothing is sent and no sent time is held (design decision 17). Every step and every window counts from `copied_at`. A prepared follow-up never copied stays "ready, not copied" on the file's row and brings no second one |

**Records** (amends section 4.2).

| Record | Fields | Notes |
|---|---|---|
| `tick_settings` (changed) | adds `follow_up_limit` (2); `broker_contact_days` (7); `quiet_days` (5); `effective_soon_days` (14) | Beside `quote_no_outcome_days`, `follow_up_days` and `brief_hour`. Changed by the CUO under `config:edit`, logged, without approval |
| `brief` (changed) | adds `standing` (JSON: `files`, one entry for each open file of the person with the values of F2, its marks and its group; and, for a person who assigns, `team`, one entry for each underwriter with the counts of F4, and the unassigned) | Written by the tick after its other jobs. Empty on a brief written before this amendment, shown as "not written that day" |
| `follow_up` (new) | `user_id` → (whose mail it is); `broker_id` →; `office_id` → and `producer_id` → (each may be empty); `body`; `written_at`; `copied_at`; `copied_by_user_id` →; `removed_at` (set when a deleted email blanks the body) | One text to one contact, written by code. At most one row not yet copied for an underwriter and a contact. No sent time |
| `follow_up_file` (new) | `follow_up_id` →; `submission_id` →; `step` (1 upward); `items` (JSON: the ask items named) | The files a follow-up covers, and where a file's step is counted from |

**Actions and routes** (amends section 3). No new permission, no new grant and no new action on a submission; `copy_draft` is unchanged.

| Action | Permission | Notes |
|---|---|---|
| Read the follow-ups prepared for you, and those you copied | `submission:note`, and only the person it was written for | Shown on the Brief page and on the Drafts panel of each file it names |
| Mark a follow-up copied | the same | Before it is marked, what arrived since is ticked off. If the items it names are no longer the ones due, it is refused with "this follow-up has changed since it was written", written again and shown again, as DP18 refuses an action on a changed file. Marking writes `copied_at` and, on every file named, an activity entry and the existing event `draft_copied` with the follow-up and the step in its measures. No new event kind |
| Change the tick's numbers | `config:edit` | Section 3 gave this to the clearance lane; no route or screen offers it today. This amendment's lane builds it for all seven numbers, in the configuration owner's view |

Each route has its rows in `api/tests/access/`.

**The tick** (amends section 7). "Write follow-up drafts for asks past `follow_up_days`" becomes "prepare one follow-up for each underwriter and contact with items due (F7, F8)": the tick no longer writes a `draft` of template `follow_up`. A last job writes the standing picture into each person's brief (F2 to F6). Both are safe to run again for the same day. The tick still never declines, moves a stage, confirms a fact, sends anything or changes a point or a weight.

**What it changes elsewhere.**

- **The Drafts panel on a file** shows the prepared follow-up that names the file, as "part of a follow-up to (the contact) covering N files", with its whole text and Copy; and says when the last follow-up to that contact was copied. A follow-up a person writes on one file stays a `draft`, as today, and may still be worded by a model at that person's request.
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
