# Build plan: underwriting workbench for commercial casualty

Rewritten on 16 November 2026 (Step 0 of the roadmap). This plan takes in the approved design "Parallel build roadmap for the underwriting workbench (whole path first)" of 16 November 2026 and the engineering review of that design run against `main` at `08c19b7` (milestones 0, 1 and 1b merged). Where this plan and the design differ, this plan carries the owner's later answers. The plan of 14 and 15 November is in the Git history; section 14 lists what changed and why.

Background: [competitive research](research.md). The scope has moved since that research was written: section 14 says which of its conclusions no longer apply.

## 1. What we are building

A web application for the first half of a commercial underwriting decision. It takes a broker's submission in, checks it against the book, ranks it against the carrier's own guideline, assembles what is known about the risk, and hands it off ready for rating with the inputs the underwriter needs and a recommended set of endorsements. It records what happened afterwards. The underwriter decides; the workbench does the surrounding work and shows its evidence.

The value is the fast first decision. About 700 submissions a month reach the owner's team; about 20% are quoted and about 40% of quotes bind, so roughly 8 in 100 become policies. Today it takes a roundtable of experienced underwriters, checking each submission against the written guideline from memory, to find the 20%, and brokers wait two weeks to two months for an answer. The workbench gives a defensible no on the 80% that will never be quoted, and a ranked, prepared yes on the rest.

Three ideas from the research shape it:

| Idea | What it means here |
|---|---|
| Evidence | Every value links to where it came from: a page and quote in a document, an outside delivery, a data source, a named person, a rule, a table row or a recorded outcome |
| A guideline the carrier controls | The chief underwriting officer uploads the guideline; a model drafts rules; the CUO confirms each one. Changing the guideline changes the ranking with no code change |
| Steering by the book | Triage reads the carrier's profitability table and the broker's record of quotes and binds; the portfolio view shows the book against targets |

This is an original product in the same category as the vendors studied. It borrows ideas, not any vendor's screens, names or content.

**Why it is built this way.** The owner is head of pricing and underwriting at a carrier. The carrier looked at buying a workbench and was deterred by the cost and by sending internal data to vendors. IT and the business leader have agreed to let the owner build one. It is built at home on synthetic data, with an invented carrier's guideline, and moves to the employer when it is complete, where the only coding tool is GitHub Copilot. So everything company-specific is data loaded after the move, ingestion is built to be replaced, and the rules for coding agents live in `AGENTS.md`, which Copilot reads.

## 2. Scope

**In the workbench**

- Submission ingestion: broker email, upload and outside delivery. The built-in reader is one choice; an outside ingestion product may replace it (section 9a).
- Clearance: matching the insured, duplicates, competing brokers, renewals.
- Triage: the CUO's guideline as rules, the profitability table, the broker's hit ratio, a priority score with its reasons, a suggested decline.
- Risk analysis: losses, rule findings, what is missing, outside data behind a connector.
- Hand-off ready for rating: the rating inputs for each line, from the documents and the people who filled them in, and the endorsement set recommended for the type of risk.
- Outcomes: quoted, bound, lost or withdrawn, recorded after the hand-off.
- Portfolio management: the funnel, the mix against targets, hit ratio by broker.
- Renewals: a submission marked as a renewal shows the same insured's earlier values beside the new ones.

**Lines of business:** general liability, commercial auto, workers compensation and excess. Commercial property is parked: its records and reader stay, frozen, and nothing new is built on them (section 11, Step 2).

**Not in the workbench**

- **Rating, quoting and binding.** Existing software does them. The workbench stops at "ready for rating" and never calculates, adjusts or estimates a premium. Automatic rating through the carrier's rating system is a possible future feature, not planned work.
- The quote letter, issuance, changes to a policy after binding, billing and claims.
- A broker portal, personal lines, reinsurance.

**Data.** Synthetic only. The generator produces brokers, insureds, submission packages and a history of closed submissions with known right answers. Nothing proprietary to the owner's employer enters the repository.

## 3. Who uses it

| Role | Main job in the workbench |
|---|---|
| Chief underwriting officer (CUO) | Owns the guideline, the profitability table, the rating field sets, the endorsement sets, score weights and portfolio targets. Publishes guideline versions |
| Underwriting manager | Assigns work, approves referrals, re-scores open submissions, sends a "needs information" submission on with a reason |
| Underwriter | Works the ranked queue, reviews the risk, declines or hands off ready for rating, records outcomes |
| Underwriting assistant | Resolves intake and clearance exceptions, chases missing information |
| Pricing actuary | Reads the book, the profitability table and the outcomes. Changes nothing |
| Administrator | Users and connections |

The CUO role sits above the underwriting manager and is added in the contract step. The pricing actuary used to own the mapping to the rating system; with rating out of scope the role is kept as a reader.

## 4. The life of a submission

```
                 outside delivery ─┐
 broker email ──> received ──> extracted ──> cleared ──> triaged ──> in review ──> ready for rating
                     │             │            │           │            │              │
                     │             │            v           v            v              │ outcomes:
                     │             │         blocked     declined     declined          │ quoted (stays open)
                     │             │                     withdrawn    withdrawn         ├─> bound
                     └─────────────┴──> withdrawn                                       ├─> lost
                                                                                        └─> withdrawn
```

| Stage | The system does | A person does |
|---|---|---|
| Received | Captures the email or delivery and stores it unchanged. Decides whether an email is a new submission, a follow-up or unrelated. Classifies each document | Resolves what the system was not sure about |
| Extracted | Reads values out of each document through the configured reader, or takes the values an outside delivery carries. Checks them and stores them as proposed facts with their evidence | Confirms or corrects values |
| Cleared | Matches the insured to existing records by name, tax ID and address. Flags a duplicate or a competing broker. Finds the same insured's submissions from the last three years and marks a renewal | Resolves each flag: carry on, block as a duplicate, or choose which broker's submission proceeds |
| Triaged | Runs the published guideline's rules, looks up the profitability tier, reads the broker's hit ratio, and computes a priority score with its reasons. Suggests a decline when a decline rule fires | Declines, withdraws, or moves it on to review |
| In review | Shows losses by line and year, the rule findings, the notes that need a person, what is missing, and outside data | Reviews; adds notes |
| Ready for rating | Lists the rating inputs per line with their source and status, the missing ones, and the recommended endorsement set. Exports them for keying into the rating system | Adjusts endorsements with a reason; hands off; later records quoted, bound, lost or withdrawn |

"Rated" and "quoted" are no longer stages. Endings are blocked, declined, withdrawn, lost and bound. An outcome is a record on a submission that is ready for rating: "quoted" leaves it open; bound, lost and withdrawn end it (section 10, outcomes).

A renewal is a submission marked as one at clearance. It shows the same insured's earlier values beside the new ones, with differences flagged. Nothing from an earlier submission is confirmed automatically. There is no expiring-policy feed.

Intake, clearance and triage stay separate steps with separate queues, because each has a different owner.

## 5. Screens

1. **Work queue.** Ranked by priority score, with the reasons behind it and time in stage. Filters and saved views; renewals filterable. A submission that needs information, or that a decline rule would decline, says so instead of showing a score.
2. **Submission.** Header with insured, broker, lines, effective date and stage, then the stage's own panels: documents and values (built), clearance findings, triage reasons and score, risk, rating inputs and endorsements, outcomes, activity.
3. **Intake and email pages.** Built in milestone 1.
4. **Clearance queue.** Flags waiting for a person, side by side.
5. **Guideline.** The CUO uploads a PDF or Excel guideline. Beside the drafted rules is a chat in which the model asks about passages it could not draft with confidence and the CUO answers or asks back; the model redrafts from the answers. The CUO sees each drafted rule beside its passage, decides each rule and each uncovered passage, and publishes.
6. **Settings for the CUO.** Profitability table, rating field sets per line, endorsement sets, score weights, minimum number of quotes for the hit ratio, portfolio targets.
7. **Portfolio.** Funnel from received to bound, mix by line, industry type and state against targets, hit ratio by broker.

Every screen follows the M1b design rules (section 11, M1b) in light and dark.

## 6. Design decisions

1. **A fact with provenance is the core record.** Every value has a source (a page and quote in a document, an outside delivery, a data source, or a named person), a confidence and a status: proposed, confirmed or overridden. Rules read proposed and confirmed facts, and every reason says which.
2. **The hand-off rule.** A submission may be handed off ready for rating with proposed or missing inputs. Each is marked as such in the export, and the hand-off is logged. The CUO can mark fields in a line's set as required; a required field must have a value first. (This replaces "quotes may only use confirmed facts".)
3. **Deterministic core, AI at the edges.** Clearance, rule evaluation, scoring and permissions are ordinary tested code. A model reads documents, drafts rules from the guideline and summarises. A model never decides a submission and never sets a price.
4. **The guideline is data the CUO controls.** Rules are drafted by a model from the uploaded guideline, clarified with the CUO in a chat, or loaded from a file, and apply only once the CUO has confirmed them and published the version. The chat helps draft; it never applies a rule by itself. A rule holds no code (section 10, rule format).
5. **Scores come with reasons.** The priority score lists every rule, table row and count behind it, and which factors were left out and why.
6. **The workbench never rates.** No rate tables, factors, pricing models or premium estimates. A premium may be stored only inside a recorded outcome, exactly as the existing system reported it, entered by a named person or an import. The profitability table holds a tier label and a note per line, state and industry type; it never feeds, adjusts or estimates a premium.
7. **API first.** Every screen action is an API call, and every submission lists which actions are allowed next and which need a person (`allowed_actions`).
8. **Ingestion is replaceable.** The workbench always stores what arrived, checks it and turns it into facts. Who reads the documents is a choice: the built-in reader, or an outside product delivering structured data in a published shape (section 9a).
9. **Everything company-specific is data.** The guideline, the profitability table, rating field sets, endorsement sets, score weights, targets and the outcome history are loaded, not coded. At home they are invented; at work the carrier's own are loaded.
10. **Everything is logged.** One append-only activity log records human and machine actions, including the model and prompt version behind every model output and the guideline version behind every rule result. A declined or deprioritised submission always shows why.
11. **Stale decisions are shown, not silently kept** (section 10). When a fact that a completed decision rested on changes, the submission says which decision may no longer hold.

## 7. Architecture

```
  broker email ──> mailbox / upload ─┐
                                     ├─> intake ──> reader (built-in or outside) ──> checks ──> facts
  outside product ──> delivery API ──┘                                                          │
                                                                                                v
   CUO: guideline PDF/Excel ──> model drafts rules ──> CUO decides ──> published rule set
                                                                            │
   facts ──> clearance ──> triage (rules + profitability table + hit ratio) ──> score + reasons
                                                                            │
   outside data connector ──> risk ──> hand-off: rating inputs + endorsement set ──> export
                                                                            │
                                          outcomes (quoted, bound, lost, withdrawn) ──> hit ratio, portfolio

   PostgreSQL <──> API (FastAPI) <──> web app (React)        Blob Storage: originals, unchanged
```

Background work runs in the API process with steps that are safe to run again; a scheduled job checks the mailbox. Each Azure service has a local stand-in.

| Layer | Choice | On Azure | Locally |
|---|---|---|---|
| Web app | React, TypeScript, Vite, TanStack Query and Table v9, Tailwind with hand-written shadcn-style components | Container Apps (nginx container beside the API) | Vite dev server |
| API | Python, FastAPI, Pydantic, SQLAlchemy, Alembic | Container Apps, images in Container Registry | uvicorn |
| Database | PostgreSQL with PostGIS | Azure Database for PostgreSQL flexible server | One database pair per Conductor workspace (section 11, Step 1) or Docker Compose |
| Files | Blob Storage, originals never changed | Storage account, managed identity | A directory on disk (`LocalStore`), or Azurite in Docker Compose |
| Model | One module (`app/llm.py`) calls the model. Today Claude through the Anthropic API with the owner's key. Later also Claude or a GPT model through Microsoft Foundry, chosen by configuration | Key in Key Vault | Key in `.env`; tests replay recordings or use the answer-key stand-in |
| Mail | Microsoft Graph | Shared mailbox in the owner's developer tenant (synthetic email only) | A folder |
| Sign-in | Development user picker now; Entra ID in production readiness | Review links gated by Azure's sign-in layer (Step 1) | Development login |
| Delivery | GitHub Actions: CI on every pull request; a review link per lane | Container Apps | Docker Compose or the workspace's own processes |

Repository layout:

```
api/        FastAPI service, models, intake, extraction, rules, scoring
web/        React application
synth/      Synthetic world: insureds, brokers, documents, history, invented guideline
evals/      Labelled sets and scoring for extraction and rule drafting
infra/      Azure scripts for review links and the mailbox
docs/       This plan, the research, the contract and lane work orders (from Step 2)
```

## 8. Data model

Built (milestones 0 and 1):

| Record | Holds |
|---|---|
| Organisation, user, role, authority limit | Who can do what |
| Broker, producer | Agency, contact, whether appointed |
| Insured | Legal name, tax ID, NAICS code, mailing address; the target of matching |
| Submission | Lines requested, effective date, stage, assignment, requested coverage by line (JSON), attention items |
| Inbound email, email link, mailbox status | The email as received and what it was read as |
| Document, page, extraction run | Stored file, type, text; each reading with its provider, version, output and findings |
| Fact | Field, value, source, evidence, confidence, status, flags, who reviewed it |
| Location, building | Parked with property |
| Liability exposure | Class code (`GL-nnnn`, our own), exposure basis and amount |
| Loss | One row per claim |
| Activity event | Who or what did what, when, to which record; append-only |

Added in the contract step (Step 2); the data dictionary in `docs/contracts/whole-path.md` is the authority:

| Record | Holds |
|---|---|
| CUO role | Above the underwriting manager |
| Insured SIC code and industry type | SIC beside NAICS; tables mapping SIC and NAICS to industry types |
| Line records | Vehicles and drivers (commercial auto), payroll by class (workers compensation, class codes our own), underlying policies (excess) |
| Guideline document and version, passage | The uploaded file, each passage (a sentence, list item or table row) and how it is covered |
| Clarification thread | Per guideline draft: each message from the model or the CUO, the passages it is about, and the rules or notes it created or changed. Kept with the version it led to |
| Rule, note | A rule in the rule format with its passage; a statement that needs a person |
| Rule result | Per submission and rule: fired, did not fire, could not be evaluated (with missing fields) or not applicable; the guideline version; whether each fact read was proposed or confirmed |
| Score and its parts | Priority score, each factor, its weight, and which factors were left out |
| Settings | Score weights, points per prefer and flag, profitability points per tier, the hit-ratio constant and minimum quotes, required rating fields |
| Profitability table | Tier label and note per line, state and industry type. Never a premium |
| Clearance finding | Match, duplicate or competing broker, and how a person resolved it |
| Submission link | A submission and the same insured's earlier ones; renewal mark |
| Rating field set | Per line, the fields the CUO chose, which are required |
| Endorsement set, selection | Per industry type; per submission, what was selected and why each change was made |
| Outcome | Quoted, bound, lost or withdrawn, when, who, the premium as reported if the person has it |
| Outside data result | What the connector returned, when, labelled synthetic at home |
| Ingestion sender, delivery | Who may deliver (with a hashed key); each delivery as received, its product and version, status and findings. Facts point at their delivery |
| Portfolio target | Count of submissions or bound policies by line, industry type or state |
| Stage changes | "Ready for rating" added; "rated" and "quoted" retired |

## 9. AI layer

| Step | Approach | Safeguard |
|---|---|---|
| Read the email | One call: new submission, follow-up or unrelated; several submissions in one email | Uncertain emails wait for a person |
| Classify documents | One call per document | Unknown types wait for a person |
| Extract from PDFs (built-in reader) | The PDF is sent whole; output constrained to the extraction schema; each value with a page and verbatim quote | Code checks the quote is on the page, values agree across documents, loss runs add up; a judging pass re-checks critical fields |
| Extract from spreadsheets | Code reads cells; the model maps column headings | Numbers are never retyped by a model |
| Draft rules from the guideline | The model reads the uploaded PDF or Excel and drafts rules in the rule format, each with its passage, and notes for what the format cannot express | Nothing applies until the CUO decides every rule and every uncovered passage and publishes. Measured against the owner's expected rules file |
| Clarify the guideline | A chat on the draft. The model asks one question per passage it could not draft with confidence (an unclear threshold, an undefined term, a statement that may need two rules); the CUO answers or asks back; the model proposes new or changed rules and notes from the answers, each citing the passage and the message | A proposal from the chat is a drafted rule like any other: the CUO still decides it. The thread is stored with the version, so every rule shows the passage and the answer behind it |

Implementation notes:

- Only `app/llm.py` imports a model SDK. Each model task has a prompt version beside its prompt; recorded responses in `evals/recordings/` are keyed by it, and CI replays them. No test calls a live model.
- Model: `claude-opus-5-5` for every step to begin with. A cheaper model per step is decided from measured accuracy and cost.
- The second model route (Claude or GPT through Microsoft Foundry) is a background lane after the demo. It is tried at home only if the owner's own Azure subscription can deploy those models; otherwise it is built at home and first run at work.

### 9a. Ingestion is replaceable

Reading values out of broker documents has to be tuned document type by document type before it can be trusted, and only synthetic documents exist at home. So ingestion as a whole can be replaced.

**Always done by the workbench:** storing what arrived unchanged, deciding which submission it belongs to, checking every value, turning values into facts, and putting them in front of a person.

**Done by the chosen reader:** reading the values. Two choices:

1. **The built-in reader** (milestone 1): a provider function per slot (submission documents, loss runs), chosen in configuration. A placeholder holds the place of an internally built capability.
2. **An outside ingestion product**, delivering a submission as structured data in a published shape to `POST /api/ingestion/deliveries`. The request is signed with a key belonging to that sender; the key is stored hashed on the sender's record. A delivery carries values and, where the product can supply them, the original documents and the page and quote for each value. A value without evidence is stored as a fact naming the product, its version and the delivery, marked unevidenced and shown that way. The same checks apply as for the built-in reader, except the check of a quote against its page. At home a command posts the synthetic generator's output to the same route, which is how submissions in commercial auto and workers compensation arrive without readers for their documents.

Either way the values land through the same writer and the same field schema (`app/extraction/fields.py`, extended in the contract for the new line records), so the review screen, rules and hand-off read them the same way.

### 9b. Hit ratio and the priority score

**Hit ratio.** Quotes bound divided by quotes issued, per broker, over the last 24 months. A submission counts as quoted when it has a quoted outcome. The adjusted ratio is (binds + k × book average) ÷ (quotes + k), with k = 10 by default, set by the CUO. Below a minimum number of quotes for the broker (10 by default, set by the CUO) the factor is left out and shown as "not enough history". The counts are always shown: "Bound 7 of 31 quotes from this broker in the last 24 months (23%). Book average 18%." Splitting by industry type waits for the depth pass. `m2c-triage` owns the calculation; `m2g-portfolio` reads it.

**Priority score.** A decline rule that fires takes the submission out of the ranking and suggests a decline. Otherwise the score is 0 to 100, a weighted average of three factors, each 0 to 100:

- **Guideline fit:** starts at 50 and moves by a CUO-set number of points for each prefer and each flag, held between 0 and 100.
- **Profitability:** a CUO-set number per tier. One tier per line, looked up by line, the insured's home state (the state of its mailing address) and industry type. With no matching row the line shows "no tier". The score uses the lowest tier among the submission's lines.
- **Hit ratio:** 50 at the book average, moving 2 points for each percentage point above or below, limited to 25 to 75 (the cap). With a book average of 18%, an adjusted ratio of 23% scores 60.

When a factor is left out, its weight is shared among the others and the score says which factors it rests on. "Refer" does not change the score; it marks the submission as needing the manager (enforcing that approval waits for the depth pass). A prefer, flag or refer rule that could not be evaluated leaves the score unchanged and shows its missing fields.

**Guard against a closed loop.** The cap limits how far a broker's record can move its submissions, the count is always visible, and the portfolio view shows hit ratio by broker with its evidence.

## 10. Contract decisions and the rule format

Each decision is a proposed default. The owner confirms or changes it when reviewing the data dictionary, before any lane starts. Rows marked *(confirmed)* were confirmed by the owner on 16 November, after the engineering review.

| Question | Default |
|---|---|
| Key for industry-driven data | Industry type, for the guideline, the profitability table and the endorsement sets alike. The SIC code determines it; without one, a NAICS-to-industry-type table is used; if both are present and disagree, SIC wins and the disagreement is flagged |
| Excess limit requested | A field of the excess line in the requested coverage (`requested_coverage.excess.limit`). Asking for it puts the excess line on the submission. The demo email is general liability plus excess. Excess inputs that come from underlying policies show as missing at hand-off, which the hand-off rule allows |
| A rule that cannot be evaluated | Results are fired, did not fire, could not be evaluated (listing the missing fields), and not applicable. A rule with any condition known to be false did not fire, whatever else is missing. A field belonging to a line the submission does not request is not applicable, and a condition on it is false. Only a field that should be present and is absent gives "could not be evaluated". A submission whose decline rule could not be evaluated is not ranked; it shows "needs information" until the field is supplied, or until a manager or the CUO sends it on to review with a logged reason |
| Incomplete loss history *(confirmed)* | A calculated value over losses (claim count, incurred) is "could not be evaluated" unless loss runs cover every policy year in the period, per requested line. A claim with no paid or reserved amount makes the incurred total unknown, not zero |
| Guideline version on a re-run | A re-run triggered by a changed fact keeps the version the submission was triaged under. Every result shows its version. The CUO or a manager can re-score one submission or all open ones against the current version |
| Publishing a version | An upload creates a draft. The CUO decides each drafted rule and each passage the model did not cover. One publish step makes the draft current; it is refused while anything is undecided |
| Several rules from one statement *(confirmed)* | A guideline statement with "or" becomes several rules that share the passage. Score points for prefer and flag count once per passage, however many of its rules fire |
| Clearance flags | A person chooses: carry on; mark as a duplicate of an earlier submission and end it as blocked, with a reason; or, for a competing broker, choose which broker's submission proceeds and end the other as blocked, with a reason |
| Outcomes and stages | An outcome is a record on a submission that is ready for rating. Quoted leaves it open; bound, lost and withdrawn end it. Recording bound or lost creates the quoted outcome if none exists. A withdrawal with no quoted outcome is not a quote. The funnel and the hit ratio count submissions with a quoted outcome |
| Hand-off | See design decision 2 |
| Outside delivery | See section 9a |
| Facts changed after a decision *(confirmed)* | When a fact that a completed clearance, triage, endorsement selection or hand-off rested on is confirmed, corrected or replaced, the submission gets an attention item naming the decision that may no longer hold. Clearance re-runs its matching when the insured's name, tax ID or address changes. Nothing is reversed automatically; a person decides. Rules re-run as below |
| Home state | The state of the insured's mailing address |
| Portfolio units (thin slice) | Counts of submissions and of bound policies. A premium-based mix waits for the depth pass |

**The rule format.** Rules are data. A model drafts them from the uploaded guideline, and they can be loaded from a file.

- **What a rule tests.** A rule names the kind of record it applies to (the submission, the insured, a vehicle, a driver, a payroll class, an underlying policy, a liability exposure or a claim) and one or more conditions. Each condition is a field, a comparison (equals, is not, is one of, is not one of, greater than, less than, is missing) and a value. All conditions must hold, on the same record when the record repeats. There is no "or" inside a rule; that is written as several rules sharing a passage. A rule on the submission can also read the insured's fields. Example: record, the submission; conditions, industry type is one of (contractors) and excess limit requested is greater than 5,000,000; outcome, decline; source, section 3.2 of the guideline.
- **Which fields.** One catalogue of rule-testable fields, defined in the contract beside `app/extraction/fields.py`, says what each field is and where its value is read. The evaluator, the rules-file loader and the drafting prompt all read that catalogue.
- **Several records.** A rule on a repeating record fires if any one record matches, and its reason names that record.
- **Calculated values.** A short list the contract names and defines, for example the number of claims with a date of loss in the last five policy years, and total incurred over the same period. A rule cannot define a new calculation.
- **What a rule returns.** An outcome (decline, refer, prefer or flag), its passage, and a message.
- **What it cannot express.** A comparison between two fields, a condition across two different repeating records, and anything that needs judgement. Those become notes shown as "needs a person". To catch what the model skips, the CUO sees the guideline with every passage marked as covered by a rule, covered by a note, or not covered, and must decide each uncovered passage before publishing. Two risks remain, and only the CUO reading each rule beside its passage catches them: a rule can misstate its passage, and a passage can be partly covered.
- **When rules run.** At triage, and again whenever a fact a rule reads changes. Rules read proposed and confirmed facts, and the reason shows which.

## 11. Roadmap

Built so far: milestones 0, 1 and 1b. From here the build is trunk and lanes, whole path first: one foundation step, one contract that fixes the shape of every stage, a thin real slice of each stage built in parallel lanes, a demo, then depth passes. Time figures are estimates. The owner's review time is the limit, not agent time.

### Built

**M0. Foundations.** Repository, Docker Compose, CI, core schema, sign-in with seeded users and roles, the activity log, the synthetic generator, and a work queue. Decisions it left that still hold:

- **Facts and typed tables.** Typed tables hold the current value for querying; the fact for the same record and field holds its source, confidence and status. Whatever writes a value writes its fact.
- **Liability class codes are our own** (`GL-nnnn`). Bureau codes are licensed content. The same applies to the new lines' class codes.
- **Document storage is Blob Storage**, Azurite in Docker Compose, a directory when neither is configured.
- **The activity log is append-only in the database**, by trigger. The one exception is redacting summaries when a received email is deleted (milestone 1).
- Superseded: "the stage after review is called rated" (now "ready for rating"); "seeded submissions stop at in review" (now "extracted", Step 2).

**M1. Intake and extraction.** A synthetic broker email becomes a structured submission: attachments stored unchanged, documents classified, read by a provider per slot, checked, and put before a person beside its source. Decisions it left that still hold:

- **No accuracy baseline yet, by the owner's choice** (2026-11-15). The built-in reader has never run against the live model; `evals/recordings/` is empty. The "Measure extraction accuracy" workflow (started by hand; key from Key Vault through `infra/azure/record-accuracy.sh`) records a baseline when wanted; a full run of the 72-document set was estimated at $25-45. The first live run of the sample inbox moves to the end of the foundation step.
- **Each reading shows how sure it was** (`app/extraction/confidence.py`): the reading's own estimate, not accuracy.
- **Recorded responses make accuracy reportable in CI.** The model client has live, record and replay modes; a recording is keyed by task, prompt version, model, instructions, schema and document bytes.
- **The extraction schema is one list of field paths** (`app/extraction/fields.py`), each with a type. Providers return text with a page and quote; code turns it into typed values.
- **A value whose quote is not on its page is still stored**, marked "source not found" with its confidence capped.
- **One current fact per record and field.** A document's reading replaces a proposed value from the email or the seed, not a value from another document or one a person has reviewed; the disagreement becomes a flag.
- **The email's own reading is a fact** (source `email-reading`) until a document says the same with evidence.
- **Follow-ups by reply header first**, then by content: the model is given each open submission's insured, effective date, broker and email dates.
- **Forwarded emails are read as the original** (inline and attached forwards from Outlook, Gmail and Apple Mail, including HTML-only Outlook forwards and the `[mailto:]` sender form). Who forwarded it is kept.
- **Insureds and brokers are not matched yet.** Intake opens a new insured for each new submission; matching is clearance (`m2a-clearance`). The broker is found from the sender's address or domain.
- **A submission moves to "extracted"** when every readable document has been read with at least one value.
- **Provider configuration is per deployment** (two environment variables).
- **Background work runs in the API process.** `process_email` can be run again and picks up where it stopped.
- **The central mailbox is read through Microsoft Graph**, a shared mailbox in the owner's Microsoft 365 developer tenant, limited by an Exchange role assignment to that one mailbox. A scheduled Container Apps job checks it every 2 minutes, from one link only (`INTAKE_MAILBOX_MILESTONE`). Synthetic email only.
- **Deleting a received email.** Whoever uploaded it, or a manager, can delete it with a reason; everything read from it goes, and the activity log redacts its events' summaries (migration 0003).
- **Claims may lack loss date, line, policy year or status**; the checks send them to a person. A claim with no claim number is not stored. A new claim's paid and reserved start at zero in the typed table (see the "incomplete loss history" decision in section 10).
- **Review links** (`infra/azure`, README "Review links"): one Container App per link holding nginx and the API, scaling to zero, its own database and document folder in resource group `uw-workbench-review`, in Build-Mode-Messenger's Container Apps environment (one environment per subscription). GitHub Actions signs in with workload identity federation. Each build checks health and a demo sign-in, then runs the browser tests against a throwaway twin (`-verify`) with no model key. Public access to the m1 and m1b links was switched off on 2026-11-16.

**M1b. Design refresh.** Highly minimal, after Build-Mode-Messenger: monochrome, three text shades, one font weight, panels in the page colour with hairline borders, one dark button per screen; colour only on marks that mean "look here" (ochre dot waits on the reader, ultramarine ring in progress, burnt sienna diamond held, vermilion triangle failed, grey tick done), always with words; three rising dots beside work in progress; light and dark themes saved on the account (`app_user.theme`, migration 0006). `web/src/design-rules.test.ts` enforces the rules on every non-test source file and runs in `pnpm test`, so CI checks every new screen. As built: `docs/demos/m1b.md`.

### Step 0. Land what is built (this change)

1. Done: the Outlook forward fix brought into M1b; `m1-intake-extraction` and `m1b-design-refresh` merged into `main` (pull requests #2 and #3).
2. Done (16 November 2026, by the foundation agent with the owner's go-ahead): the `uw-workbench-m1` and `uw-workbench-m1b` apps, their databases and document folders were deleted; there were no mailbox jobs. Both links had carried the model key on every version while they were public without a password, so the key is to be replaced (owner).
3. This rewrite: the plan, `AGENTS.md` (the repository rules, which Copilot reads) and `CLAUDE.md` (imports `AGENTS.md`), and corrections to the research (section 14).

### Step 1. Foundation (about 2 days, mostly serial; no visible change)

Done when two Conductor workspaces run the full test suite at the same time and both pass, CI fails on a second migration head, and the owner has signed in through the gate on the `main` link.

| Part | What changes |
|---|---|
| Workspace setup, merged first | `.conductor/settings.toml` with a setup script and an archive script. Conductor reads it from `main`, so this part merges before the rest of the step is tested. The setup script checks for uv, Node, pnpm, PostgreSQL with PostGIS and the Playwright browser and stops with a clear message if one is missing; installs dependencies; creates the workspace's own development and test databases; and writes `.env` with ports from `CONDUCTOR_PORT` (ten per workspace). The test setup reads that file. Storage uses the local directory stand-in; no Azurite. The archive script drops the databases |
| Session header | The web app sends its session token in the workbench's own header instead of `Authorization: Bearer`, so it cannot clash with Azure's sign-in layer (`web/src/lib/api.ts`, `api/app/auth/deps.py`) |
| Shared files | `workflow.py` becomes a package: one file per stage owning its actions, and an index that imports them (one-line additions). `seed.py` becomes a package with one seed step per stage. `web/src/lib/api.ts` and `Submission.tsx` split by stage. `permissions.py`, `enums.py` and `schemas.py` are not split for lanes: only contract steps edit them. No behaviour change |
| Who may do what | One table-driven test, written first from the role checks now in `test_submissions.py`, `test_review.py` and `test_auth.py`, then held as one rows file per stage |
| Migrations and dependencies | Migrations are written only in contract steps. CI fails if Alembic has two heads. A dependency known in advance is added in the contract; a lane that needs one later regenerates the lockfile after rebasing and never merges it by hand |
| Review links per lane | The workflow publishes on pushes to `main`, `m*` and `*/m*` branches (so Conductor's `kai622-byte/` prefix works). `main` gets a standing link. Every lane opens a pull request on its first push so CI runs. Deleting a branch removes its link, database, document folder and any mailbox job (`remove-review.sh` accepts lane names) |
| The gate | Links are restricted to named Microsoft accounts by Azure's sign-in layer on the Container App, in front of both containers; no path is exempt. Order on first creation: create the app reachable only from the runner's address, run the health and sign-in checks, apply and confirm the sign-in restriction, then lift the address restriction. On every later push: write the spec with the runner-only address restriction, update, check, then restore. The gate's settings live inside the spec the script writes, because every push replaces the whole app definition. A failed first creation deletes the app; a failed update keeps the previous version running. If address restriction cannot be made to work, the fallback is to create the app with outside access off, check it through Azure, apply the sign-in restriction, then switch access on. Test twins are restricted to the runner's address and never get a model key; if that cannot work, browser tests run inside the runner against a local stack |
| Model key and sample inbox | Only the `main` link gets the model key and takes in the sample inbox. A lane link gets the key only when its work order says the lane calls the model (`m2h-guideline-upload`), and never the sample inbox. The key has a spend limit |
| First live run | Once the gate holds, one run of the sample inbox on the `main` link with the live model, and time to fix what it shows |
| Instructions | `AGENTS.md` and the lane work-order template in `docs/lanes/` |

Manual check for the gate (no automated test can sign in as a person): sign in through the gate on `main`; the development login works; every `/api` call works; a request without a gate session is refused, `/api` included.

As built (16 November 2026), where it differs from or adds to the table:

- **Workspaces.** Databases are `uw_<workspace>_<checksum>_dev` and `_test` (the checksum is of the workspace folder, so two workspaces never share one). One PostgreSQL server serves every workspace on the machine; the setup script starts it if needed. The Run button starts the API and the web app on the workspace's ports. `run_mode` is concurrent: nothing but the server process is shared.
- **Shared files.** `app/workflow/` lists its stage files in `STAGE_FILES`, `app/seed/` its steps in `STEPS`, `web/src/lib/api/index.ts` its stage files, and `web/src/pages/submission/index.tsx` its panels in `PANELS`; a lane adds one line to each list it uses. A stage's own refusal rule (for example "already assigned to you") is part of its action.
- **Who may do what** is `api/tests/access/`: every route, for every role and with no session, and every action in `allowed_actions`, against a rows file per stage. A route or action without a row fails the test.
- **The gate** is Azure's sign-in layer (Microsoft Entra) on each link, with an app registration made by `infra/azure/setup-review-gate.sh`: only people assigned to it can sign in, and the link accepts only the named accounts. The build itself is also allowed through, with its own token, so it can check a link through the gate; that is why the session moved to its own header. The gate's settings are a separate part of the app in Azure (`authConfigs`), written by `deploy-review.sh` on every push alongside the app definition.
- **A failed update keeps the previous version running** because a new version is added beside the running one with no traffic, checked at its own address through the gate, and given the traffic only once it passes.
- **Model key.** The links that get it are named in the `REVIEW_MODEL_KEY_LINKS` repository variable (`main` when unset). The sample inbox goes to `main` only, and only with the key.
- **Review database server (open question 8).** The smallest server allows 50 connections; each app's pool can open up to 15, and apps sleep when unused, so `main`, three lanes and their twins fit in normal use. If "too many connections" appears, cap each app's pool in a contract step.

### Step 2. The whole-path contract (about 2 days plus the owner's review)

One change to `main` that fixes the shape of every stage before any lane starts. Two sessions: Fable 5.2 writes the data dictionary, the decisions and the work orders; the owner reviews them; Opus 5.5 writes the code.

The owner supplies first (the session asks for them at the start): an invented carrier's guideline of two or three pages, keyed on SIC industry type and excess limit, as PDF and Excel; the expected rules for it as a rules file; the rating fields for each of the four lines, written from general knowledge; and endorsement sets for two or three industry types.

Documentation:

- **`docs/contracts/whole-path.md`:** the data dictionary (every new record and field, section 8), the decisions in section 10 confirmed or changed by the owner, the rule-field catalogue, and the calculated values.
- **The stage and action table:** each row is one action or move, the role allowed to do it, and the lane that builds it.
- **A work order per lane** in `docs/lanes/`, naming its branch, model and effort at the top, its cut line if it must split, and whether its link needs the model key.

Code:

- **Lines of business.** General liability, commercial auto, workers compensation and excess, with their records (section 8) and their fields in the extraction schema and the rule-field catalogue, so a delivery, the review screen and rules all reach them.
- **Property parked.** Its records, reader and tests stay, tested against a small frozen set of property documents. The generator makes property only for that set; the seeded book and the sample inbox carry the four lines. Fixtures and tests that used property data move to the new lines. Allow time for this: about 8 in 10 generated submissions carry property today.
- **The built-in reader gains two fields:** SIC code and excess limit requested, in the schema, the synthetic application and the prompt, with a new prompt version. Sample-inbox emails are general liability, some with excess.
- **Stages, roles, permissions.** "Ready for rating" added; "rated" and "quoted" retired. The CUO role. Every permission in the stage and action table, with its grants, declared in `permissions.py`. An unused permission shows nothing; actions arrive with their lanes.
- **Records** in section 8, the data shapes the API sends and receives, and the matching TypeScript types.
- **Seed.** The seeded open book stops at "extracted". Each lane adds a seed step that runs its own stage code on the seeded book, so seeded state comes from the same code as real submissions.
- **Synthetic inputs.** Submissions in the four lines; about 600 closed submissions over 36 months across 8 brokers of uneven size, with outcomes, so that 3 or 4 brokers pass ten quotes in 24 months and the rest do not (counts checked when written); the owner's guideline as PDF and Excel; an invented profitability table; endorsement sets; rating field sets. The closed history stands in for the outcome import and is labelled synthetic.

Not in the contract: routes and workflow actions. No action appears in `allowed_actions`, and nothing appears on screen, until the lane that builds it has merged. A lane that finds the contract missing something does not change the schema: a small contract amendment goes to `main` on its own, and open lanes pick it up.

### Step 3. Thin-slice lanes (parallel)

Each slice is real end to end or absent. Before the first lane starts: the model key works on the `main` link (the first live run, Step 1), and a second-model code reviewer works. Codex now runs (it reviewed this plan). If it becomes unavailable, the fallback is a fresh Claude session in another workspace, a weaker check of the same model family, and the owner is told so on each lane.

| Lane | Starts after | Thin slice | Cut line if it must split | Left for depth |
|---|---|---|---|---|
| `m2a-clearance` | The contract | Match the insured by name, tax ID and address. Flag a duplicate and a competing broker for a person. Find the same insured's submissions from the last three years, mark a renewal, show earlier values beside new ones with differences flagged. Moves extracted to cleared | (1) matching and flags, (2) renewals | Sanctions screening, missing-document check, the drafted email |
| `m2b-rules` | The contract | The rule format, the rule-field catalogue in code, the rules-file loader, the evaluator with its four results, guideline versions, publishing a loaded rules file. The only owner of rule evaluation | (none needed) | Firing rates, test runs against past submissions, comparing versions |
| `m2c-triage` | `m2b-rules` | Rule results as reasons; a suggested decline. The profitability tier with its row. Broker hit ratio with counts; "not enough history" below the minimum quotes. Priority score with visible weights; ranked queue. Re-score one or all open submissions. Record a decline or withdrawal. Moves cleared to triaged and on to review | (1) rules, tier, score, queue, (2) hit ratio, re-score | Drafted decline, assignment rules, outcome import |
| `m2h-guideline-upload` | `m2b-rules` | The CUO uploads the guideline as PDF or Excel; the model drafts rules with their passages; the clarification chat on the draft; the CUO confirms, edits or rejects each rule, sees notes and uncovered passages, and publishes the draft when everything is decided. Its link gets the model key | (1) upload, drafting, deciding each rule, (2) clarification chat and coverage view | Test run of a new version against past submissions |
| `m2d-risk` | `m2b-rules` | One screen: losses by line and year with large losses marked, rule findings and notes that need a person, what is missing, and workplace safety inspection history (inspections, violations, penalties) behind a connector, answered by a synthetic stand-in labelled synthetic | (none needed) | More sources, cited summary, question panel |
| `m2e-handoff` | The contract | Rating inputs per line with value, source and status, missing ones listed; an export to key from. The CUO edits each line's field set. Endorsement set pre-selected from the industry type with its reason; adjusted with a logged reason. Moves review to ready for rating. Records quoted, bound, lost or withdrawn, with the premium as reported if the person has it | (1) inputs, export, hand-off, (2) endorsements, outcomes | Sending inputs to a rating system, form rules beyond industry |
| `m2f-ingestion` | The contract | Ingestion as one replaceable stage: the delivery route, sender keys, the published shape, checks, facts marked unevidenced where they arrive without evidence. The generator posts submissions in the new lines through it. Done when a fresh delivery in each of the four lines reaches "ready for rating" | (none needed) | Readers for new document types, accuracy work |
| `m2g-portfolio` | `m2c-triage` | Funnel counts from received to bound. Mix by line, industry type and state against CUO targets, in counts. Hit ratio by broker. Premium only where an outcome recorded it | (none needed) | Targets feeding the ranking, premium mix, what-if |

**Order.** Start `m2b-rules` and `m2a-clearance`. Until one merges, no third lane opens. After each merge, start lanes in this order until three are open or none is eligible: `m2c-triage`, `m2h-guideline-upload`, `m2e-handoff`, `m2d-risk`, `m2f-ingestion`, `m2g-portfolio`.

**Time.** Eight lanes with at most three open take at least three rounds. Each round lasts as long as the owner's reviews take; the agent work in a round is about a day (estimate). With the owner's weekly review hours known (open question 7), this becomes a date.

### Step 3b. Design pass before the demo

Every lane builds to the M1b design rules. Before the demo, one pass walks the whole path on the `main` link for look and feel, and the owner signs it off.

### Step 4. The demo

On the `main` link: the CUO uploads the guideline, answers the model's questions about it in the chat, and confirms its rules. A synthetic broker email (general liability with excess) is read, cleared, triaged, reviewed and handed off ready for rating with its endorsement set. A submission above the excess limit is declined with its reason. A renewal shows its earlier values beside the new ones. A delivery in commercial auto arrives from the outside route. The portfolio view shows where the book stands. Every value on screen traces to a document, a delivery, a named person, a rule, a table row or a recorded outcome, and anything synthetic standing in for the outside world is labelled.

### Step 5. Depth passes

A depth contract step first (schema for sanctions screening, assignment rules, the outcome import and anything else the depth items need), then one stage per lane in this order: triage, guideline, clearance, risk, hand-off, portfolio. Ingestion depth (readers for new document types, accuracy on real documents) waits for the move to work. Then the remaining work in section 12.

### Background lanes

After Step 4, at most two at a time:

| Lane | Output |
|---|---|
| Second model route | `app/llm.py` gains Claude and a GPT model through Microsoft Foundry, chosen by configuration |
| Review pack for IT | Data-flow diagram, threat model, software bill of materials in CI, secret scanning, model inventory, decision log |
| First-day-at-work runbook | Loading the real guideline, tables and sets; choosing the ingestion product; running the accuracy report on real documents; continuing with Copilot |

### How a lane runs

1. The owner creates a workspace in Conductor from `main` and tells the agent to do the lane's work order. The work order names the branch, model and effort.
2. The agent builds, runs the tests against its own database, checks its screens in a browser against its own running stack, and opens a pull request. CI runs; the lane's review link updates.
3. The agent reports: the link, what to click, screenshots, test results and what it did not do.
4. A second model reviews the code; the agent fixes what it finds.
5. The owner judges the link as an underwriter would. Comments go back to the agent.
6. The lane merges into `main` and its branch is deleted, which removes its link. The workspace is archived, which drops its databases.
7. Open lanes rebase on `main` before their next push.

Rules for every lane: one owner per file, and index files take one-line additions only; no migrations in a lane; no lane open longer than about three days, and if it must split, its halves run one after the other at the cut line its work order gives; never two lanes on the same stage at once; two lanes until the first merge, then up to three.

Which model does what (the owner's rule, 16 November 2026): planning and architecture (plan and design reviews, plan rewrites, the contract's data dictionary and decisions, work orders) on Fable 5.2 at high or extra-high effort; coding (the foundation, the contract's code, every lane, fixes) on Opus 5.5 at high effort. In Conductor the owner chooses the model per workspace.

## 12. After the demo

- Depth passes (Step 5).
- Production readiness on Azure: sign-in with Entra ID in the app, tenant isolation, secrets in Key Vault, managed identities, personal data handling, backup, a model inventory.
- The move to work: the repository is transferred; IT reviews it with the review pack; it is deployed in the company's tenant; an ingestion product is chosen; the company's guideline, tables and sets are loaded as data; Copilot continues from `AGENTS.md`.
- Possible later: automatic rating through the carrier's rating system, commercial property, an agent that prepares a decision-ready file under the same permissions.

## 13. Risks

| Risk | Response |
|---|---|
| A wrong merge in a shared file that no one who reads code checks | Shared files split by stage; permissions and schema written only in contract steps; one owner per file; a table-driven test of who may do what; a second-model code review on every lane |
| A rule misstates or partly covers its passage | The CUO reads each rule beside its passage; uncovered passages must be decided before publishing; drafting is measured against the owner's expected rules |
| Missing data reads as good news | Four rule results; incomplete loss history is "could not be evaluated"; "needs information" instead of a score |
| A decision silently outlives the facts it rested on | Changed facts raise an attention item naming the decision (section 10) |
| Hit ratio reinforces itself | Capped effect, counts always shown, minimum quotes, hit ratio by broker on the portfolio view |
| Outcome records at the carrier are a weak guide for new types of risk | Guideline and profitability carry the ranking when the hit ratio is left out |
| The built-in reader is not good enough on real documents | Ingestion is replaceable; an outside product delivers through the same checks |
| An outside product sends values without evidence | Stored, marked unevidenced and shown that way |
| Review links exposed | Gate on every link; no key on lane links that do not need it; addresses no longer published while the repository is private |
| Synthetic data is cleaner than real submissions | Noise in the generator; real documents tested only after the move |
| Approval to use Claude or GPT on insured and claimant data | Both routes through Foundry; the review pack; the owner expects yes (open question 6) |
| Scope drifting into rating or policy administration | The workbench stops at ready for rating; premium only inside a recorded outcome |
| ACORD forms and bureau codes are licensed | Our own application layout and class codes |

## 14. Changes and open questions

What changed on 16 November 2026, from the plan of 14-15 November:

| Before | Now |
|---|---|
| Inbox to bindable quote; rating through an adapter; quote letter; bind hand-off | Inbox to ready for rating. No rating adapter, no simulator, no quote letter. Premium only inside a recorded outcome |
| Lines: commercial property and general liability | General liability, commercial auto, workers compensation, excess. Property parked |
| Extraction pluggable per document; always from the email | Ingestion as a whole replaceable; an outside product may deliver structured data |
| Winnability over 24 months, adjusted for small samples | Kept as the hit ratio, with a minimum number of quotes and a stated formula (section 9b) |
| Endorsements out of scope | Changes after binding stay out; recommending the endorsement set for a new submission is in |
| Renewals opened from an expiring-policy feed | A renewal is a submission marked as one, shown beside the same insured's earlier values |
| Quotes may only use confirmed facts | The hand-off rule (design decision 2) |
| Only one module imports the Anthropic SDK | Only one module imports a model SDK |
| Appetite rules versioned in code | The CUO's guideline as data: uploaded, drafted, decided, published |
| Milestones M2 to M8 in order | Foundation, contract, parallel lanes, demo, depth passes (section 11) |
| Intake, clearance and triage separate "because hyperexponential warns against one inbox" | Kept separate because each has a different owner. A re-check of hyperexponential's pages found they do not say this |

Research corrections: in `docs/research.md`, the conclusions "indicative pricing at triage" and "reference pricing factors" no longer apply, because the workbench does not rate. The vendor pages were not re-read for this rewrite beyond the re-check of 16 November.

Open questions:

1. What must the demo show, and by when, for IT and the business leader to make this the official build? (The owner's assignment: one written question to them this week.)
2. Model credentials at home: a direct Anthropic key with a spend limit is required (the guideline upload calls a model); Foundry deployments are optional.
3. Where the SIC code comes from when a broker gives only NAICS or neither: the thin slice reads it from the application or a person enters it.
4. Which ingestion products the company is likely to consider; check the published shape against one at work.
5. How outcomes reach the workbench at work: recorded by underwriters, or imported from the CRM, whose export layout is unknown.
6. Written approval from IT security for Claude or GPT through Foundry on insured and claimant data.
7. How many hours a week the owner can review; it sets the number of open lanes and the dates.
8. Whether the smallest review database server holds the `main` link, three lane links and their twins. Checked in Step 1: yes in normal use (Step 1, as built).
9. A written statement from the employer on ownership before the repository is transferred. No step waits for it. The repository stays private until the build is complete.

Settled since the design: Conductor reads its setup and archive scripts from `.conductor/settings.toml` on `main`, and gives each local workspace ten ports from `CONDUCTOR_PORT`.
