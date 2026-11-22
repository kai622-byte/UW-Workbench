# Build plan: underwriting workbench for commercial lines

Rewritten on 16 November 2026 (Step 0 of the roadmap). This plan takes in the approved design "Parallel build roadmap for the underwriting workbench (whole path first)" of 16 November 2026 and the engineering review of that design run against `main` at `08c19b7` (milestones 0, 1 and 1b merged). Where this plan and the design differ, this plan carries the owner's later answers. The plan of 14 and 15 November is in the Git history; section 14 lists what changed and why. Amended at the start of the contract step (Step 2): the document triage runs on is the carrier's appetite guide, not its underwriting guideline; and the workbench holds the fields triage reads, not the variables rating needs. Amended again the same day from the owner's functional requirements: property is back in scope, the submission opens as a file with topics, a triage result has a tier, and the screens are laid out in `docs/screens.md` (section 14). Amended on 18 November 2026 from the owner's notes on the built workbench: what joins the depth pass, and one label before the demo (Step 5 and section 14).

Background: [competitive research](research.md). The scope has moved since that research was written: section 14 says which of its conclusions no longer apply.

## 1. What we are building

A web application for the first half of a commercial underwriting decision. It takes a broker's submission in, checks it against the book, ranks it against the carrier's own appetite guide, assembles what is known about the risk, writes a summary of it that cites its sources, and hands it off ready for rating with a recommended set of endorsements. It records what happened afterwards. The underwriter decides; the workbench does the surrounding work and shows its evidence.

The value is the fast first decision. About 700 submissions a month reach the owner's team; about 20% are quoted and about 40% of quotes bind, so roughly 8 in 100 become policies. Today it takes a roundtable of experienced underwriters, checking each submission against the written appetite guide from memory, to find the 20%, and brokers wait two weeks to two months for an answer. The workbench gives a defensible no on the 80% that will never be quoted, and a ranked, prepared yes on the rest.

Three ideas from the research shape it:

| Idea | What it means here |
|---|---|
| Evidence | Every value links to where it came from: a page and quote in a document, an outside delivery, a data source, a named person, a rule, a table row or a recorded outcome |
| An appetite guide the carrier controls | The chief underwriting officer uploads the appetite guide; a model drafts rules; the CUO confirms each one. Changing the appetite guide changes the ranking with no code change |
| Steering by the book | Triage reads the carrier's profitability table and the broker's record of quotes and binds; the portfolio view shows the book against targets |

This is an original product in the same category as the vendors studied. It borrows ideas, not any vendor's screens, names or content.

**Why it is built this way.** The owner is head of pricing and underwriting at a carrier. The carrier looked at buying a workbench and was deterred by the cost and by sending internal data to vendors. IT and the business leader have agreed to let the owner build one. It is built at home on synthetic data, with an invented carrier's appetite guide, and moves to the employer when it is complete, where the only coding tool is GitHub Copilot. So everything company-specific is data loaded after the move, ingestion is built to be replaced, and the rules for coding agents live in `AGENTS.md`, which Copilot reads.

## 2. Scope

**In the workbench**

- Submission ingestion: broker email, upload and outside delivery. The built-in reader is one choice; an outside ingestion product may replace it (section 9a).
- Clearance: matching the insured, duplicates, competing brokers, renewals.
- Triage: the CUO's appetite guide as rules, the profitability table, the broker's hit ratio, a priority score with its reasons, a suggested decline.
- Risk analysis: losses, rule findings, what is missing, outside data behind a connector.
- Hand-off ready for rating: the underwriter's decision to go on to rating, logged, with the endorsement set recommended for the type of risk.
- Outcomes: quoted, bound, lost or withdrawn, recorded after the hand-off.
- Portfolio management: the funnel, the mix against targets, hit ratio by broker; indications counted on their own, with the ratios of indicated to quoted and to bound (the owner, 22 November 2026; `m5g-portfolio`).
- Renewals: a submission marked as a renewal shows the same insured's earlier values beside the new ones.

**Lines of business:** general liability, commercial auto, workers compensation, excess and commercial property.

**Not in the workbench**

- **Rating, quoting and binding.** Existing software does them. The workbench stops at "ready for rating" and never calculates, adjusts or estimates a premium. Automatic rating through the carrier's rating system is a possible future feature, not planned work.
- **Rating inputs.** The variables the rating system needs for each line are keyed there from the documents, as today. The workbench holds only the fields that clearance and the appetite guide read (section 8, triage fields): for example the SIC code, each line's governing state and limits requested, and the types of vehicle. Reading rating variables out of submission documents has to be tuned line by line; it is a possible later capability, built or bought, that plugs in through the replaceable reader (section 9a). From the depth pass the workbench also holds each line's exposure measures, so that the exposure can be shown, compared across terms and set against the losses (design decision 20); they are not gathered for rating and feed no premium.
- **Referral for authority.** At the owner's carrier the underwriting guideline governs referral, which happens after rating. It is a different document from the appetite guide: the workbench does not load, read or enforce it. The authority limits built in milestone 0 stay in place, unused, and nothing new is built on them.
- The quote letter, issuance, changes to a policy after binding, billing and claims.
- **Quote options, forms and quote documents.** With rating, they are the last two stages of the owner's functional requirements and the long-term picture; nothing is planned for them (section 12).
- **Rules that act by themselves.** No rule declines, changes a status, refers or sends an email. A rule gives a tier, points and a message; a person acts.
- **Sending anything to a broker.** The workbench never sends an email or any other message to a broker, not even when a person presses a button: there is no send button and no way to send. It drafts text for a person to copy into their own mail (design decision 17).
- **Unattended work that decides.** Refused by the owner on 17 November 2026: automatic declines; an agent that moves a submission between stages or confirms facts; free-form email to brokers written by an agent; rule points or weights that adjust themselves; web research on insureds written into facts (design decision 18).
- A broker portal, personal lines, reinsurance.

**Data.** Synthetic only. The generator produces brokers, insureds, submission packages and a history of closed submissions with known right answers. Nothing proprietary to the owner's employer enters the repository.

## 3. Who uses it

| Role | Main job in the workbench |
|---|---|
| Chief underwriting officer (CUO) | Owns the appetite guide, the profitability table, the endorsement sets, score settings and portfolio targets, in the CUO view. Submits each change to the appetite rules, the endorsement rules or the score settings for approval |
| Head of the profit centre | Approves or returns what the CUO submits. Reads the CUO view, the book, the portfolio and every submission. Changes nothing else |
| Underwriting manager | Assigns work, re-scores open submissions, sends a "needs information" submission on with a reason |
| Underwriter | Works the ranked queue, reviews the risk, declines or hands off ready for rating, records outcomes |
| Underwriting assistant | Resolves intake and clearance exceptions, chases missing information |
| Pricing actuary | Reads the book, the profitability table and the outcomes. Changes nothing in the first iteration; from the depth pass, loads the loss development and trend factors, which nobody else may load |
| Administrator | Users and connections |

The CUO role sits above the underwriting manager, and the head of the profit centre approves the CUO's changes; both roles are added in the contract step.

**Titles are data; the hierarchy is fixed.** Each role has a fixed key that the permissions hang on, and a title held on the role's record for the organisation, which can change without a code change. The two new roles get keys that name what they do, not a title: the configuration owner (titled "Chief underwriting officer" at home) and the configuration approver (titled "Head of the profit centre"). Screens, messages and exports show the title from the record and never spell one out, so the "CUO view" is headed with whatever the owner role is called. This plan keeps saying "CUO" and "head of the profit centre" for short. In the first iteration a title is changed in the loaded data; a screen for the administrator to rename a role waits for the depth pass. The pricing actuary used to own the mapping to the rating system; with rating out of scope the role is kept as a reader.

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
| Triaged | Runs the published appetite guide's rules, looks up the profitability tier, reads the broker's hit ratio, and computes a priority score with its reasons. Suggests a decline, of a line or of the whole submission, and never declines | Declines, withdraws, or moves it on to review |
| In review | Writes a summary that cites its sources. Shows the claims beside their loss runs, losses by line and year, the rule findings, the notes that need a person, what and which documents are missing, the insured values and premises of a property submission with hazard and crime grades, and outside data | Reviews; excludes or adds a claim; marks the submission as waiting on the broker; adds notes |
| Ready for rating | Recommends the endorsement set for the industry type, with its reason. Logs the hand-off | Adjusts endorsements with a reason; hands off; later records quoted, bound, lost or withdrawn |

"Rated" and "quoted" are no longer stages. Endings are blocked, declined, withdrawn, lost and bound. An outcome is a record on a submission that is ready for rating: "quoted" leaves it open; bound, lost and withdrawn end it (section 10, outcomes).

A renewal is a submission marked as one at clearance. It shows the same insured's earlier values beside the new ones, with differences flagged. Nothing from an earlier submission is confirmed automatically. There is no expiring-policy feed.

Intake, clearance and triage stay separate steps with separate queues, because each has a different owner.

## 5. Screens

1. **Work queue.** Tabs with live counts (arriving, to work, in review, waiting on broker, ready for rating, quoted, bound, closed). "To work" is ranked by priority score; each row shows the score, the tier and, on hover, the reasons. Search by insured, filters, a column chooser and saved views; renewals filterable. A submission that needs information, or whose decline is suggested, says so instead of showing a score.
2. **Submission file.** Header with insured, new or renewal, effective date, address, broker, assignee and stage, then topics down the side: an overview (score and reasons, the summary, conflicts, renewal changes, insured, coverages, insured values), then insured, coverages, clearance, renewal, triage, vehicles, liability classes, loss runs, findings, workplace safety, insured values, construction and protection, premises, hazard and crime grades, endorsements and hand-off, outcomes, files, activity. A topic with nothing in it is greyed; one that needs attention is marked.
3. **Intake and email pages.** Built in milestone 1.
4. **Clearance queue.** Flags waiting for a person, side by side.
5. **CUO view.** One place for what the CUO controls, open to the head of the profit centre to read. *Appetite guide:* the CUO uploads a PDF or Excel file and a model drafts rules from it. An assistant then walks the CUO through the guide passage by passage, showing each converted rule in plain words for the CUO to confirm, correct or reject. In a chat the model asks about passages it could not draft with confidence and the CUO answers or asks back; the model redrafts from the answers. The CUO decides each rule and each uncovered passage. *Also here:* the endorsement rules, the score settings (weights, points, minimum number of quotes for the hit ratio), the profitability table, the fields the CUO has added and the portfolio targets. A change to the appetite rules, the endorsement rules or the score settings is a draft that the CUO submits for approval.
6. **Approvals.** The head of the profit centre sees each submitted change, approves it or returns it with a comment. Only an approved version applies.
7. **Portfolio.** Five views behind one filter bar: overview (the flow from submissions to bound, counts by tier), exposures (a chosen measure by state and industry type, with the share lacking it), targets (the mix against targets), team (by underwriter) and producers (by broker and producer). Every count opens its submissions in the queue.

Every screen follows the M1b design rules (section 11, M1b) in light and dark. `docs/screens.md` is the wireframe: a layout for each screen, the workbench's own words for what it shows, and which lane builds each part. It was drawn from the owner's functional requirements, which describe what a screen must do and not how it looks; the workbench covers that ground in its own layout, look and wording.

## 6. Design decisions

1. **A fact with provenance is the core record.** Every value has a source (a page and quote in a document, an outside delivery, a data source, or a named person), a confidence and a status: proposed, confirmed or overridden. Rules read proposed and confirmed facts, and every reason says which.
2. **The hand-off is a logged decision.** A person hands a submission in review off as ready for rating, with its endorsement set; who and when are logged. The workbench prepares no rating inputs, so nothing about them blocks a hand-off. (This replaces the earlier rule about proposed, missing and required rating inputs.)
3. **Deterministic core, AI at the edges.** Clearance, rule evaluation, scoring and permissions are ordinary tested code. A model reads documents, drafts rules from the appetite guide and summarises. A model never decides a submission and never sets a price.
4. **The appetite guide is data the CUO controls.** Rules are drafted by a model from the uploaded appetite guide, clarified with the CUO in a chat, or loaded from a file, and apply only once the CUO has confirmed them and the head of the profit centre has approved the version. The chat helps draft; it never applies a rule by itself. A rule holds no code (section 10, rule format).
5. **Scores come with reasons.** The priority score lists every rule, table row and count behind it, and which factors were left out and why.
6. **The workbench never rates.** No rate tables, factors, pricing models or premium estimates. A premium may be stored only inside a recorded outcome, exactly as the existing system reported it, entered by a named person or an import. An indicated figure is held the same way (the owner, 19 November 2026): the underwriter types the figure they got from the rating system into a recorded outcome of the kind "indicated"; the workbench never calculates, checks or adjusts it, and no rule or score reads it. From the depth contract step an outcome also takes the premium of each line, as reported, which the system of record's figure later replaces. The one other premium held is the premium of a policy under an excess submission, exactly as the submission reports it (the owner, 18 November 2026): it is shown with its source and is never calculated with, tested by a rule or read by a score. The profitability table holds a tier label and a note per line, state and industry type; it never feeds, adjusts or estimates a premium. The loss development and trend factors of the depth pass are a table the pricing actuary loads to show losses developed and trended; they too never feed, adjust or estimate a premium.
7. **API first.** Every screen action is an API call, and every submission lists which actions are allowed next and which need a person (`allowed_actions`).
8. **Ingestion is replaceable.** The workbench always stores what arrived, checks it and turns it into facts. Who reads the documents is a choice: the built-in reader, or an outside product delivering structured data in a published shape (section 9a).
9. **Everything company-specific is data.** The appetite guide, the profitability table, endorsement sets, score weights, targets and the outcome history are loaded, not coded. At home they are invented; at work the carrier's own are loaded.
10. **Everything is logged.** One append-only activity log records human and machine actions, including the model and prompt version behind every model output and the appetite guide version behind every rule result. A declined or deprioritised submission always shows why.
13. **Text a model wrote is labelled and cites its sources.** A summary or a question written by a model sits inside a "Written by AI" label with the model and the time. A summary sentence is shown only if every source it cites exists and every figure in it equals a cited value.
14. **Feedback is captured.** A person can give a score, a summary or an outside finding a thumbs up or down with a comment. It is stored for the CUO to read and changes nothing by itself.
15. **Unknown is shown and counted.** A missing value is "unknown", never blank and never zero, and a total or a chart says how much of it is unknown.
11. **Stale decisions are shown, not silently kept** (section 10). When a fact that a completed decision rested on changes, the submission says which decision may no longer hold.
12. **A change to how submissions are ranked takes two people.** A new version of the appetite rules, the endorsement rules or the score settings is a draft until the CUO submits it and the head of the profit centre approves it. The person who submitted cannot approve. A model may draft, explain and ask; it never submits or approves.
16. **Unattended work has two outputs.** Work the workbench does with nobody at the screen, on a schedule or because something changed, does two things only: it updates the submission file, and it writes a daily brief for each person. The brief is the only notification channel; there is no other alert, email or pop-up.
17. **Nothing is sent to a broker.** The workbench never sends anything to a broker, even with a person pressing send. It has no send button and no way to send. Where a person needs to write to a broker (a request for what is missing, a follow-up, a decline), the workbench drafts the text and the person copies it into their own mail.
18. **What unattended work never does.** It never declines a submission, moves one between stages or confirms a fact; it never writes free-form email to a broker; rule points and weights never adjust themselves; and web research on an insured is never written into facts. A decline always traces to a rule and a named person.
19. **A flag a model spots is a reading, not a decision** (the owner, 18 November 2026; for the depth pass). The playbook, an experienced underwriter's knowledge of what to look for in an industry, is a document of its own beside the appetite guide. Where a playbook passage describes something only reading can find, a model reads the submission for it and records what it found with the page and the words, as it records any value. The flag moves the score by the points the CUO has set for a flag, never by a number the model gives, and the score says whether a person has confirmed it.
20. **Exposure is held to be understood, not to rate** (the owner, 18 November 2026; for the depth pass). Each line's exposure measures are held with their sources so the file can show the size and shape of the risk. Which measures is decided by research before the depth contract step (Step 5). The workbench still prepares no rating inputs and never rates (decisions 2 and 6).

## 7. Architecture

```
  broker email ──> mailbox / upload ─┐
                                     ├─> intake ──> reader (built-in or outside) ──> checks ──> facts
  outside product ──> delivery API ──┘                                                          │
                                                                                                v
   CUO: appetite guide PDF/Excel ──> drafted rules ──> CUO decides ──> published rule set
                                                                            │
   facts ──> clearance ──> triage (rules + profitability table + hit ratio) ──> score + reasons
                                                                            │
   outside data connector ──> risk ──> hand-off: endorsement set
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
| Delivery | GitHub Actions: CI on every pull request; a standing review link for `main`, and one for a lane only on request; lanes are reviewed on the workspace's own stack | Container Apps | Docker Compose or the workspace's own processes |

Repository layout:

```
api/        FastAPI service, models, intake, extraction, rules, scoring
web/        React application
synth/      Synthetic world: insureds, brokers, documents, history, invented appetite guide
evals/      Labelled sets and scoring for extraction and rule drafting
infra/      Azure scripts for review links and the mailbox
docs/       This plan, the research, the contract and lane work orders (from Step 2)
```

## 8. Data model

Built (milestones 0 and 1):

| Record | Holds |
|---|---|
| Organisation, user, role, authority limit | Who can do what. Authority limits are unused: referral for authority is out of scope (section 2) |
| Broker, producer | Agency, contact, whether appointed |
| Insured | Legal name, tax ID, NAICS code, mailing address; the target of matching |
| Submission | Lines requested, effective date, stage, assignment, requested coverage by line (JSON), attention items |
| Inbound email, email link, mailbox status | The email as received and what it was read as |
| Document, page, extraction run | Stored file, type, text; each reading with its provider, version, output and findings |
| Fact | Field, value, source, evidence, confidence, status, flags, who reviewed it |
| Location, building | The premises and buildings of a property submission |
| Liability exposure | Class code (`GL-nnnn`, our own), exposure basis and amount |
| Loss | One row per claim |
| Activity event | Who or what did what, when, to which record; append-only |

Added in the contract step (Step 2); the data dictionary in `docs/contracts/whole-path.md` is the authority:

| Record | Holds |
|---|---|
| Configuration owner and configuration approver roles | Titled "Chief underwriting officer" and "Head of the profit centre" in the loaded data. The owner sits above the underwriting manager; the approver approves the owner's changes. Role titles are data (section 3) |
| Insured SIC code and industry type | SIC beside NAICS. The mapping from SIC code to industry type (sub-industry and segment) is part of each appetite guide version |
| Triage fields by line | For each requested line, its governing state and the limits requested; for commercial auto, the types of vehicle with a count of each; and any other field the owner's appetite guide tests. No schedules of vehicles, drivers, payroll classes or underlying policies: those are rating variables (section 2) |
| Appetite guide document and version, passage | The uploaded file, each passage (a sentence, list item or table row) and how it is covered |
| Clarification thread | Per appetite guide draft: each message from the model or the CUO, the passages it is about, and the rules or notes it created or changed. Kept with the version it led to |
| Rule, note | A rule in the rule format with its passage; a statement that needs a person |
| Rule result | Per submission and rule: fired, did not fire, could not be evaluated (with missing fields) or not applicable; the appetite guide version; whether each fact read was proposed or confirmed |
| Score and its parts | Priority score, the tier, each factor, its weight, and which factors were left out |
| Score settings, in versions | Score weights, points per prefer and flag, profitability points per tier, the hit-ratio constant and minimum quotes. Each score names the version it used |
| Approval | For a version of the appetite rules, the endorsement rules or the score settings: who submitted it and when, who approved or returned it, and the comment |
| Field added by the CUO *(proposed)* | Its name, type and choices, and whether it sits on the submission or on one line. Its values are facts, from a person or an outside delivery. One value per submission or line; a list or a calculated value is a contract change |
| Profitability table | Tier label and note per line, state and industry type. Never a premium |
| Clearance finding | Match, duplicate or competing broker, and how a person resolved it |
| Submission link | A submission and the same insured's earlier ones; renewal mark |
| Endorsement rule, recommendation, selection | Rules in the rule format whose result is "recommend this endorsement" with a reason, in versions like the appetite rules *(proposed)*. Per submission: what was recommended, what was selected, and why each change was made |
| Outcome | Quoted, bound, lost or withdrawn, when, who, the premium as reported if the person has it |
| Outside data result, finding, location grade | What a source returned and when, labelled synthetic at home; each finding with its source and the name it matched; a hazard or crime grade per location |
| Submission summary | The summary a model wrote, each sentence with the sources it cites; the model and prompt version |
| Feedback, saved view | A person's thumbs up or down on a score, a summary or a finding; a person's named view of a table |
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
| Draft rules from the appetite guide | The model reads the uploaded PDF or Excel and drafts rules in the rule format, each with its passage, and notes for what the format cannot express | Nothing applies until the CUO decides every rule and every uncovered passage and publishes. Measured against the owner's expected rules file |
| Walk the CUO through the draft | Passage by passage: the passage, then each rule drafted from it, for the CUO to confirm, correct or reject | The plain wording of a rule is written by code from the rule itself, not by the model, so what the CUO confirms is exactly what will run |
| Summarise a submission | One call when a submission enters review, and again when a person asks: an opening, then exposure, financials, claims and flags for each line, each sentence citing the facts, rule results, claims or findings it rests on, and what is missing | Code keeps a sentence only if every citation resolves and every figure equals a cited value. Labelled as written by AI. The model is never asked for a recommendation |
| Clarify the appetite guide | A chat on the draft. The model asks one question per passage it could not draft with confidence (an unclear threshold, an undefined term, a statement that may need two rules); the CUO answers or asks back; the model proposes new or changed rules and notes from the answers, each citing the passage and the message | A proposal from the chat is a drafted rule like any other: the CUO still decides it. The thread is stored with the version, so every rule shows the passage and the answer behind it |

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

Either way the values land through the same writer and the same field schema (`app/extraction/fields.py`, extended in the contract for the triage fields of the new lines), so the review screen and rules read them the same way. A reader for rating variables, if one is built or bought later, extends the same schema and arrives the same way.

### 9b. Hit ratio and the priority score

**Hit ratio.** Quotes bound divided by quotes issued, per broker, over the last 24 months. A submission counts as quoted when it has a quoted outcome. The adjusted ratio is (binds + k × book average) ÷ (quotes + k), with k = 10 by default, set by the CUO. Below a minimum number of quotes for the broker (10 by default, set by the CUO) the factor is left out and shown as "not enough history". The counts are always shown: "Bound 7 of 31 quotes from this broker in the last 24 months (23%). Book average 18%." Splitting by industry type waits for the depth pass. `m2c-triage` owns the calculation; `m2g-portfolio` reads it.

**Priority score.** The workbench suggests a decline and never declines; a person does. A decline rule on a line suggests declining that line: the line is flagged and the submission stays ranked. When decline rules fire on every requested line, or one fires on the submission itself, the submission leaves the ranking and shows "decline suggested". Otherwise the score is 0 to 100, a weighted average of three factors, each 0 to 100:

- **Appetite fit:** starts at 50 and moves by a CUO-set number of points for each prefer and each flag, held between 0 and 100. A decline rule that fired on one line counts as a flag. In the owner's appetite guide a Preferred line is a prefer, an Undesirable line a decline on that line, and Considered, N/A and the commentary are comments, which do not move it (contract, sections 5 and 6).
- **Profitability:** a CUO-set number per tier. One tier per line, looked up by line, the line's governing state and industry type. With no matching row the line shows "no tier"; with no governing state it shows "governing state missing" and has no tier. The score uses the lowest tier among the submission's lines.
- **Hit ratio:** 50 at the book average, moving 2 points for each percentage point above or below, limited to 25 to 75 (the cap). With a book average of 18%, an adjusted ratio of 23% scores 60.

When a factor is left out, its weight is shared among the others and the score says which factors it rests on. A comment does not change the score; it is shown with the submission. A prefer or flag rule that could not be evaluated leaves the score unchanged and shows its missing fields.

**Guard against a closed loop.** The cap limits how far a broker's record can move its submissions, the count is always visible, and the portfolio view shows hit ratio by broker with its evidence.

## 10. Contract decisions and the rule format

The owner approved every decision in this section, and every decision in the contract (`docs/contracts/whole-path.md`, section 1), on 16 November 2026. Where the contract states a decision more precisely, the contract governs. Rows marked *(confirmed)* were confirmed by the owner on 16 November, after the engineering review.

| Question | Default |
|---|---|
| Key for industry-driven data | Industry type, which is the sub-industry in the owner's appetite guide, with its segment above it; for the appetite guide, the profitability table and the endorsement rules alike. The SIC code determines it through the mapping in the appetite guide version. With no SIC code, or one not in the mapping, the industry type is missing and the submission needs information; the NAICS code is not used in its place |
| Excess limit requested | A field of the excess line in the requested coverage (`requested_coverage.excess.limit`). Asking for it puts the excess line on the submission. The demo email is general liability plus excess. |
| A rule that cannot be evaluated | Results are fired, did not fire, could not be evaluated (listing the missing fields), and not applicable. A rule with any condition known to be false did not fire, whatever else is missing. A field belonging to a line the submission does not request is not applicable, and a condition on it is false. Only a field that should be present and is absent gives "could not be evaluated". A submission whose decline rule could not be evaluated is not ranked; it shows "needs information" until the field is supplied, or until a manager or the CUO sends it on to review with a logged reason |
| Incomplete loss history *(confirmed)* | A calculated value over losses (claim count, incurred) is "could not be evaluated" unless loss runs cover every policy year in the period, per requested line. A claim with no paid or reserved amount makes the incurred total unknown, not zero |
| Appetite guide version on a re-run | A re-run triggered by a changed fact keeps the version the submission was triaged under. Every result shows its version. The CUO or a manager can re-score one submission or all open ones against the current version |
| Publishing a version *(confirmed)* | An upload creates a draft. The CUO decides each drafted rule and each passage the model did not cover, then submits the draft; submitting is refused while anything is undecided. The head of the profit centre approves it, which makes it current, or returns it with a comment. The person who submitted cannot approve. The same steps apply to a version of the endorsement rules and of the score settings. Loads of the profitability table and changes to portfolio targets are logged without approval *(proposed)* |
| Endorsement recommendations *(proposed)* | Rules in the rule format, run by the same evaluator, each returning one endorsement to recommend and the reason shown. Loaded from a file by the CUO. A recommendation is advice: the underwriter adds or removes endorsements with a logged reason |
| Fields the CUO can add *(proposed)* | The CUO adds a field in the CUO view, or confirms one the model proposes when the appetite guide tests something the workbench does not hold. Rules can test it. A person or an outside delivery supplies its value; the built-in reader does not read it. Until a value arrives a rule on it could not be evaluated |
| Several rules from one statement *(confirmed)* | An appetite guide statement with "or" becomes several rules that share the passage. Score points for prefer and flag count once per passage, however many of its rules fire |
| Clearance flags | A person chooses: carry on; mark as a duplicate of an earlier submission and end it as blocked, with a reason; or, for a competing broker, choose which broker's submission proceeds and end the other as blocked, with a reason. Added on 17 November 2026 (contract section 10): the incumbent broker on a renewal is shown as protected and a person decides; a submission without a named insured, an address, an effective date and stated lines is not cleared until they arrive, or a person clears it with a reason; a flag found after clearance is resolved where the submission stands, up to in review. For the depth pass: a clearance lasts 60 days, any reply from the broker renews it, and the CUO or the head of the profit centre may revoke one kept alive without substance |
| Outcomes and stages | An outcome is a record on a submission that is ready for rating. Quoted leaves it open; bound, lost and withdrawn end it. Recording bound or lost creates the quoted outcome if none exists, except lost after an indication with no quote, which is not a quote (the owner, 22 November 2026). A withdrawal with no quoted outcome is not a quote. The funnel and the hit ratio count submissions with a quoted outcome |
| Hand-off | See design decision 2 |
| Outside delivery | See section 9a |
| Facts changed after a decision *(confirmed)* | When a fact that a completed clearance, triage, endorsement selection or hand-off rested on is confirmed, corrected or replaced, the submission gets an attention item naming the decision that may no longer hold. Clearance re-runs its matching when the insured's name, tax ID or address changes. Nothing is reversed automatically; a person decides. Rules re-run as below |
| State for a line | Each requested line has a governing state, read from the submission or entered by a person. It is the state the profitability table and the appetite guide's rules use for that line. The mailing address is not used in its place when it is missing (was: the home state, the state of the mailing address; changed at the start of the contract step, for the owner to confirm) |
| Portfolio units (thin slice) | Counts of submissions and of bound policies. A premium-based mix waits for the depth pass |

**The rule format.** Rules are data. A model drafts them from the uploaded appetite guide, and they can be loaded from a file.

- **What a rule tests.** A rule names the kind of record it applies to (the submission, which carries the insured's fields and each requested line's fields; a type of vehicle on the commercial auto line; a liability exposure; or a claim) and one or more conditions. Each condition is a field, a comparison (equals, is not, is one of, is not one of, greater than, less than, is missing) and a value. All conditions must hold, on the same record when the record repeats. There is no "or" inside a rule; that is written as several rules sharing a passage. Example: record, the submission; conditions, industry type is one of (contractors) and excess limit requested is greater than 5,000,000; outcome, decline; source, section 3.2 of the appetite guide.
- **Which fields.** One catalogue of rule-testable fields, defined in the contract beside `app/extraction/fields.py`, says what each field is and where its value is read. The evaluator, the rules-file loader and the drafting prompt all read that catalogue.
- **Several records.** A rule on a repeating record fires if any one record matches, and its reason names that record.
- **Calculated values.** A short list the contract names and defines, for example the number of claims with a date of loss in the last five policy years, and total incurred over the same period. A rule cannot define a new calculation.
- **What a rule returns.** An outcome (decline, flag, prefer or comment), its passage, and a message. There is no "refer": referral belongs to the underwriting guideline, after rating. An endorsement rule returns one endorsement to recommend, with its reason.
- **What it cannot express.** A comparison between two fields, a condition across two different repeating records, and anything that needs judgement. Those become notes shown as "needs a person". To catch what the model skips, the CUO sees the appetite guide with every passage marked as covered by a rule, covered by a note, or not covered, and must decide each uncovered passage before publishing. Two risks remain, and only the CUO reading each rule beside its passage catches them: a rule can misstate its passage, and a passage can be partly covered.
- **When rules run.** At triage, and again whenever a fact a rule reads changes. Rules read proposed and confirmed facts, and the reason shows which.

## 11. Roadmap

Built so far: milestones 0, 1 and 1b. From here the build is trunk and lanes, whole path first: one foundation step, one contract that fixes the shape of every stage, a thin real slice of each stage built in parallel lanes, a demo, then depth passes. Time figures are estimates. The owner's review time is the limit, not agent time.

### Built

**M0. Foundations.** Repository, Docker Compose, CI, core schema, sign-in with seeded users and roles, the activity log, the synthetic generator, and a work queue. Decisions it left that still hold:

- **Facts and typed tables.** Typed tables hold the current value for querying; the fact for the same record and field holds its source, confidence and status. Whatever writes a value writes its fact.
- **Liability class codes are our own** (`GL-nnnn`). Bureau codes are licensed content. The same applies to the new lines' class codes. (From 18 November 2026 the bureaus' class tables may be used from the owner's files, under the owner's personal licence: Step 5.)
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

**M1b. Design refresh.** *(Superseded on 20 November 2026 by the navy theme; see section 11, "The navy theme". What follows is the history.)* Highly minimal, after Build-Mode-Messenger: monochrome, three text shades, one font weight, panels in the page colour with hairline borders, one dark button per screen; colour only on marks that mean "look here" (ochre dot waits on the reader, ultramarine ring in progress, burnt sienna diamond held, vermilion triangle failed, grey tick done), always with words; three rising dots beside work in progress; light and dark themes saved on the account (`app_user.theme`, migration 0006). `web/src/design-rules.test.ts` enforces the rules on every non-test source file and runs in `pnpm test`, so CI checks every new screen. As built: `docs/demos/m1b.md`.

**M2b. The rules (`m2b-rules`, pull request #10, merged 17 November 2026).** The rule format, the evaluator, versions and approval, the CUO view and Approvals. Decisions it left that still hold:

- **Rule evaluation has one entry point,** `app.rules.evaluate.evaluate(db, submission, version, trigger)`. It runs only an approved version, or a superseded one for a re-run, and only its confirmed rules; a draft never applies.
- **Approval has one owner,** `app.approval` (submit, approve, return, what waits), for every kind of version. A kind's checks before submitting are listed in `READY`; `m2c-triage` adds the score settings' checks there.
- **A rules file names its passages.** Loading a file makes a passage, with no document, for each value in its Passage column, so rules sharing a passage count once (P8). Accepted by the owner on 17 November 2026; to be written into the contract as amendment 2.
- **The seed approves the expected appetite rules** (`app.seed.rules`: loaded, confirmed and submitted by the CUO, approved by the head of the profit centre). Tests that need no approved appetite version step it down.
- **Every changing route commits before it answers, and the config routes are never cached.** The session commits after the response, so a page that re-read at once could miss the change; on the Azure twin it did. A lane's routes that a page re-reads after a change should commit first.
- **Navigation entries can carry a permission**, and a label can be a component (the CUO view is named from the role's title). The Approvals list needs `config:approve`.
- **Left from its QA:** an underwriter who types `/cuo` sees two permission errors rather than a plain "not for your role" (low).

**M2h. The appetite guide uploaded (`m2h-appetite-upload`, pull request #20, both halves, merged; its branch and review link are removed).** Upload, passages, drafting, what changed, the walk-through and submit; then the chat, rules from a plain instruction, proposed fields and the coverage view. Decisions it made:

- **Passages.** In Excel, a table's columns whose headings name the class (segment, industry, SIC code, description, name) are its row headings; every other cell is a passage. A table with no other columns (the SIC mapping) is a reference: shown to the model, not walked through. In a PDF, each list item and each sentence is a passage, under its headings. A step of the walk-through is a row of a table or the text under a heading.
- **SIC codes in an uploaded guide** are shown in the walk-through as changes against the base version and are accepted with the version when it is submitted; they have no decision of their own (the owner's choice, 17 November 2026).
- **Two rules are the same** when they test the same record, line and conditions to the same outcome, points and message; a drafted rule the same as a confirmed one of the base version is `carried`, already confirmed. A base rule the draft has nothing for is listed as removed, under the step it came from, and can be kept.
- **The drafting prompt is shown the current version's rules** for how rules are named and worded; the guide decides what they say. The accuracy report drafts with no current version, so it measures reading the guide alone.
- **Where drafting stands is read from the activity log** (started, drafted, failed); a failed draft can be drafted again.
- **The chat (the owner's choices, 17 November 2026).** The questions are a model task of their own (`guide.ask`), run once right after drafting, one per passage the draft could not cover with confidence; replies are a second task (`guide.reply`), run after each message. A proposed field becomes active when the CUO confirms a rule on it (`/api/guide/rules/{id}/confirm`); rejecting the field retires it and rejects its rules. A proposal to change a rule is a new undecided rule naming the one it would replace; the old one is never touched.
- **The browser test runs with no model** (the twin has no key): upload, drafting refused, the walk-through of the passages by hand. Drafting itself is tested in the API with the answer-key stand-in (`evals/uw_evals/drafting.py`), which never runs in the product.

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
| Review links per lane | The workflow publishes on pushes to `main`, which has a standing link. A lane branch (`m*` or `*/m*`, so Conductor's `kai622-byte/` prefix works) gets a link only when the workflow is run by hand on it; the owner otherwise reviews a lane on the stack in its Conductor workspace (owner, 21 November 2026: a build took about half an hour per push). Every lane opens a pull request on its first push so CI runs. Deleting a branch removes its link, if any, with its database, document folder and any mailbox job (`remove-review.sh` accepts lane names) |
| The gate | Links are restricted to named Microsoft accounts by Azure's sign-in layer on the Container App, in front of both containers; no path is exempt. Order on first creation: create the app reachable only from the runner's address, run the health and sign-in checks, apply and confirm the sign-in restriction, then lift the address restriction. On every later push: write the spec with the runner-only address restriction, update, check, then restore. The gate's settings live inside the spec the script writes, because every push replaces the whole app definition. A failed first creation deletes the app; a failed update keeps the previous version running. If address restriction cannot be made to work, the fallback is to create the app with outside access off, check it through Azure, apply the sign-in restriction, then switch access on. Test twins are restricted to the runner's address and never get a model key; if that cannot work, browser tests run inside the runner against a local stack |
| Model key and sample inbox | Only the `main` link gets the model key and takes in the sample inbox. A lane link gets the key only when its work order says the lane calls the model (`m2h-appetite-upload`), and never the sample inbox. The key has a spend limit |
| First live run | Once the gate holds, one run of the sample inbox on the `main` link with the live model, and time to fix what it shows |
| Instructions | `AGENTS.md` and the lane work-order template in `docs/lanes/` |

Manual check for the gate (no automated test can sign in as a person): sign in through the gate on `main`; the development login works; every `/api` call works; a request without a gate session is refused, `/api` included.

As built (16 November 2026), where it differs from or adds to the table:

- **Workspaces.** Databases are `uw_<workspace>_<checksum>_dev` and `_test` (the checksum is of the workspace folder, so two workspaces never share one). One PostgreSQL server serves every workspace on the machine; the setup script starts it if needed. The Run button starts the API and the web app on the workspace's ports. `run_mode` is concurrent: nothing but the server process is shared.
- **Shared files.** `app/workflow/` lists its stage files in `STAGE_FILES`, `app/seed/` its steps in `STEPS`, `web/src/lib/api/index.ts` its stage files, and `web/src/pages/submission/index.tsx` its topics in `TOPICS`; a lane adds one line to each list it uses. A stage's own refusal rule (for example "already assigned to you") is part of its action.
- **Who may do what** is `api/tests/access/`: every route, for every role and with no session, and every action in `allowed_actions`, against a rows file per stage. A route or action without a row fails the test.
- **The gate** is Azure's sign-in layer (Microsoft Entra) on each link, with an app registration made by `infra/azure/setup-review-gate.sh`: only people assigned to it can sign in, and the link accepts only the named accounts. The build itself is also allowed through, with its own token, so it can check a link through the gate; that is why the session moved to its own header. The gate's settings are a separate part of the app in Azure (`authConfigs`), written by `deploy-review.sh` on every push alongside the app definition.
- **A failed update keeps the previous version running** because a new version is added beside the running one with no traffic, checked at its own address through the gate, and given the traffic only once it passes.
- **Model key.** The links that get it are named in the `REVIEW_MODEL_KEY_LINKS` repository variable (`main` when unset). The sample inbox goes to `main` only, and only with the key.
- **Review database server (open question 8).** The smallest server allows 50 connections; each app's pool can open up to 15, and apps sleep when unused, so `main`, three lanes and their twins fit in normal use. If "too many connections" appears, cap each app's pool in a contract step.

### Step 2. The whole-path contract (about 2 days plus the owner's review)

One change to `main` that fixes the shape of every stage before any lane starts. Two sessions: Fable 5.2 writes the data dictionary, the decisions and the work orders; the owner reviews them; Opus 5.5 writes the code.

The owner supplies first (the session asks for them at the start): an invented carrier's appetite guide of two or three pages, keyed on SIC industry type and excess limit, as PDF and Excel; the expected rules for it as a rules file; the industry types with the SIC codes behind each; and endorsement sets for two or three industry types. The appetite guide is written as if the triage fields it tests are available; the contract takes its field list from it.

Documentation:

- **Written (16 November 2026), for the owner's review.** `docs/contracts/whole-path.md`, the work orders in `docs/lanes/` and the order for the contract's own code, `docs/lanes/m2-contract.md`. The owner's files arrived as two Excel workbooks: the appetite guide (a grid of sub-industry by line, with its SIC mapping) and the endorsement recommendations. The PDF and the expected rules are derived from them by code.
- **`docs/contracts/whole-path.md`:** the data dictionary (every new record and field, section 8), the decisions in section 10 confirmed or changed by the owner, the rule-field catalogue, and the calculated values.
- **The stage and action table:** each row is one action or move, the role allowed to do it, and the lane that builds it.
- **A work order per lane** in `docs/lanes/`, naming its branch, model and effort at the top, its cut line if it must split, and whether its link needs the model key.

Code:

- **Lines of business.** General liability, commercial auto, workers compensation, excess and property, with their triage fields (section 8) in the extraction schema and the rule-field catalogue, so a delivery, the review screen and rules all reach them. Property's records, reader and tests stay as built.
- **The built-in reader gains the triage fields a general liability and excess application carries:** SIC code, governing state and excess limit requested, with any other the appetite guide tests there, in the schema, the synthetic application and the prompt, with a new prompt version. Sample-inbox emails are general liability, some with excess, some with property.
- **Stages, roles, permissions.** "Ready for rating" added; "rated" and "quoted" retired. The CUO and head of the profit centre roles. Every permission in the stage and action table, with its grants, declared in `permissions.py`. An unused permission shows nothing; actions arrive with their lanes.
- **Records** in section 8, the data shapes the API sends and receives, and the matching TypeScript types.
- **Joins between lanes.** One function for every stage change, which tells the lanes that listen; one for "a fact changed", which raises the attention item on a decision that rested on it and lets a lane re-run its work; one for a person entering a value a field lacks. They are what let one stage start the next without a lane editing another lane's file.
- **Seed.** The seeded open book stops at "extracted". Each lane adds a seed step that runs its own stage code on the seeded book, so seeded state comes from the same code as real submissions.
- **Synthetic inputs.** Submissions in the five lines, carrying the triage fields; about 600 closed submissions over 36 months across 8 brokers of uneven size, with outcomes, so that 3 or 4 brokers pass ten quotes in 24 months and the rest do not (counts checked when written); the owner's appetite guide as PDF and Excel; an invented profitability table; endorsement sets. The closed history stands in for the outcome import and is labelled synthetic.

- **Shared screen pieces, built once.** The submission file with its topics; one table component (search, sort, column chooser, paging, export, saved views); the queue's tabs with counts; the feedback control; the "Written by AI" label.

Not in the contract: routes and workflow actions, except the two shared routes for saved views and feedback. No action appears in `allowed_actions`, and no stage's own screen appears, until the lane that builds it has merged. A lane that finds the contract missing something does not change the schema: a small contract amendment goes to `main` on its own, and open lanes pick it up.

### Step 3. Thin-slice lanes (parallel)

Each slice is real end to end or absent. Before the first lane starts: the model key works on the `main` link (the first live run, Step 1), and a second-model code reviewer works. Codex now runs (it reviewed this plan). If it becomes unavailable, the fallback is a fresh Claude session in another workspace, a weaker check of the same model family, and the owner is told so on each lane.

| Lane | Starts after | Thin slice | Cut line if it must split | Left for depth |
|---|---|---|---|---|
| `m2a-clearance` | The contract | Match the insured by name, tax ID and address. Flag a duplicate and a competing broker for a person. Find the same insured's submissions from the last three years, mark a renewal, show earlier values beside new ones with differences flagged. Moves extracted to cleared | (1) matching and flags, (2) renewals | Sanctions screening, missing-document check, the drafted email |
| `m2b-rules` | The contract | The rule format, reading the fields of the contract's catalogue, the rules-file loader, the evaluator with its four results, appetite guide versions from a loaded rules file. Rules have a name, a named set and optionally their own points; a rules table with search and the number of submissions each rule fired on; a rule added or edited by hand in a draft. Submitting a version, approval or return by the head of the profit centre, and the list of what waits for approval, used by every versioned change. Fields the CUO adds *(proposed)*. The only owner of rule evaluation | (1) format, catalogue, loader, evaluator, (2) versions, approval, fields the CUO adds | Firing rates, test runs against past submissions, comparing versions |
| `m2c-triage` | `m2b-rules` and `m2a-clearance` | Rule results as reasons in two parts (appetite and book fit; likelihood to bind, as a level); the tier, set by the rules that fired; a suggested decline. The profitability tier with its row. Broker hit ratio with counts; "not enough history" below the minimum quotes. Priority score with visible weights and "how the score is worked out"; the ranked queue with score and tier and reasons on hover; thumbs up or down on a score. Score settings in versions, changed by the CUO and approved like a rule version. Re-score one or all open submissions. Record a decline or withdrawal. Moves cleared to triaged and on to review | (1) rules, tier, score, queue, (2) hit ratio, re-score | Drafted decline, assignment rules, outcome import |
| `m2h-appetite-upload` | `m2b-rules` | The CUO uploads the appetite guide as PDF or Excel; the model drafts rules with their passages; the walk-through, passage by passage, where the CUO confirms, edits or rejects each rule in plain words; the clarification chat on the draft, in which the CUO can also ask for a rule in plain words; notes and uncovered passages; fields the model proposes *(proposed)*; the draft is submitted for approval when everything is decided. Its link gets the model key | (1) upload, drafting, walk-through, submit, (2) clarification chat, coverage view, proposed fields | Test run of a new version against past submissions |
| `m2d-risk` | `m2c-triage` | The claims table beside its loss runs: exclude or add a claim, find a row in its source, export. Losses by line and year, saying where no loss run covers a year. Rule findings and notes that need a person, what is missing and which documents are missing. "Waiting on broker". Workplace safety inspection history behind a connector, answered by a synthetic stand-in labelled synthetic, each finding with its source and the name it matched. Then the summary written by a model. Its link gets the model key | (1) loss runs, findings, waiting, outside data, (2) the summary | Drafts for the broker to copy, large losses marked against a CUO-set threshold, more sources, question panel |
| `m2i-property` | `m2d-risk` | The property topics: insured values with their parts and by premises, construction, occupancy and protection with "unknown" counted, the premises table. Hazard and crime grades per location from a second synthetic source | (1) values, distributions, premises, (2) grades | The per-premises profile of class-specific attributes, a map, grades as rule fields |
| `m2e-handoff` | `m2c-triage` | The hand-off: a person moves a submission from review to ready for rating, logged. Endorsements recommended by the approved endorsement rules, each with its reason; adjusted with a logged reason. The CUO loads a new endorsement rules file and submits it for approval. Records quoted, bound, lost or withdrawn, with the premium as reported if the person has it | (1) hand-off, outcomes, (2) endorsements | Endorsement rules beyond industry type and line, an outcome import |
| `m2f-ingestion` | The contract; started after `m2e-handoff`, which its last test needs | Ingestion as one replaceable stage: the delivery route, sender keys, the published shape, checks, facts marked unevidenced where they arrive without evidence. The generator posts submissions in the new lines through it. Done when a fresh delivery in each of the five lines reaches "ready for rating" | (none needed) | Readers for new document types, accuracy work |
| `m2g-portfolio` | `m2c-triage` | Five views behind one filter bar: the flow from submissions to bound with counts by tier; a chosen measure by state and industry type with the share lacking it; the mix against CUO targets, in counts; underwriters; brokers and producers with their rates. Every count opens its submissions in the queue. Premium only where an outcome recorded it | (none needed) | Targets feeding the ranking, premium totals, a forecast, a map, what-if |

Added to the depth lists on 18 November 2026, from the owner's notes: Step 5, "The owner's notes of 18 November 2026"; each lane's work order carries its share under "Left for depth".

**Order.** Start `m2b-rules` and `m2a-clearance`. Until one merges, no third lane opens. After each merge, start lanes in this order until three are open or none is eligible: `m2c-triage`, `m2h-appetite-upload`, `m2e-handoff`, `m2d-risk`, `m2i-property`, `m2g-portfolio`, `m2f-ingestion`. `m2c-triage` needs both first lanes merged, so after the first merge the third lane is `m2h-appetite-upload` if `m2b-rules` merged, and none if only `m2a-clearance` did.

**Status, 17 November 2026.** All nine lanes are merged (`m2f-ingestion` last, #29); their branches and review links are removed. Next: the design pass (Step 3b), on branch `m3b-design`.

**`m2g-portfolio`, choices made in the lane (17 November 2026; the owner approved 1 and 2, 3 and 4 await their review).** (1) The work queue gained the portfolio's filters (effective date range, producer, segment, governing state, "unknown" industry type and state, not yet triaged, open, outcome, stage reached) and an "All" tab, so every portfolio count opens exactly its submissions; the conditions live in `app/portfolio/filters.py` and the queue calls them. (2) Generator 0.4.0: the closed history also carries each line's governing state and limits, premises (with values on property), vehicles, and an assigned underwriter, each with its fact; the history has no tier, since triage never ran on it. (3) The portfolio opens on effective dates from 365 days ago with no end date, so the open book, whose cover starts in the coming weeks, is in it. (4) "Quoted" counts a quoted outcome, or a bound or lost one (recording either creates the quote). (5) At the owner's request the distributions by industry type and state get charts in colour, after Le Corbusier's Polychromie architecturale: industry types coloured by segment, states in one hue; the only colour outside the marks, confined to `components/ui/chart.tsx` (AGENTS.md, Web).

**Time.** Nine lanes with at most three open take at least four rounds, because triage waits for two lanes and risk, hand-off, portfolio and property wait for triage; three lanes (rules, appetite upload, risk) are expected to be built in two halves. Each round lasts as long as the owner's reviews take; the agent work in a round is about a day (estimate). With the owner's weekly review hours known (open question 7), this becomes a date.

### Step 3b. Design pass before the demo

Every lane builds to the M1b design rules. Before the demo, one pass walks the whole path for look and feel, and the owner signs it off. Agents cannot sign in through the gate, so the pass walks every screen in both themes on its own stack and publishes its fixes on its own link (`m3b-design`, which gets the model key so the appetite upload and the summary can be seen).

**The owner's calls in the pass (17 November 2026).** (1) More contrast: the text shades are set further apart, hairlines and the selected fill are firmer (the hairline limit rises from 1.25:1 to 1.45:1), and a fourth shade, disabled, marks a control that cannot be used now, so what is greyed out can be told from what is available. (2) More of Le Corbusier's colour for what needs attention, still only from the marks and always with words: marks a size larger; a notice that waits, is held or failed sits on a pale wash of its pigment with a rule of the pigment at its left; counts that wait on the reader carry the ochre dot (queue tabs, Clearance and Approvals in the menu); routine states lose their ochre (a claim's unconfirmed values). A coloured edge on queue rows was offered and declined. (3) Every layout, wording and behaviour finding of the pass is fixed in it.

**A second palette (the owner, 18 November 2026).** After trying several palettes after Le Corbusier's colour keyboards, the owner chose Ciel (céruléen and sky) as a choice beside the monochrome default, light and dark, under "Palette" in the side menu. It tints the page, the side menu, the selected item, field edges and the dark button; the marks and the charts are unchanged. Kept in the browser for now; saving it on the account needs a column and so waits for a contract step. Saved on the account since the depth contract's Part 1 (DP19). **Ciel is the default** (the owner, 20 November 2026): a new account, and every account at the time, starts in Ciel; monochrome stays the other choice.

**The navy theme (the owner, 20 November 2026).** The monochrome and Ciel palettes are deleted. The look now comes from two files the owner supplied: a tokens file (surfaces, a four-ink text ladder T1 to T4, the navy chrome, the exception signals, type roles, layout tokens, fields, disabled states and charts) and a reference page. The tokens keep their own names and values in `web/src/index.css`; Tailwind's colour names are fed from them, so screens keep their class names. Rank comes from ink and weight (400, 500, 600), never from size or capitals, replacing "one font weight". The shell is a navy top bar (the product, the organisation, the person and their account controls) over a 1440px page with the menu down the side on the ground. Colour that means "look here" is now the exception signals (pass, refer, fail), each with its icon (check, triangle, octagon) and a word: waiting is refer, failed and held are fail, done is pass, and in progress has no signal. A row that is itself the exception carries its signal's tint; a figure the API says is out of line is drawn in the out-of-guideline ink with the triangle; queue rows stay untinted. The palette leaves the account (migration 0027 drops `app_user.palette`, the one schema change, made directly at the owner's request rather than in a contract step). Charts have four categorical slots and an "Other" neutral. One of the owner's values was raised to pass the contrast rules (dark T4 on the selected surface; marked in `index.css`), and every colour the tokens do not yet cover is marked `no token yet` there for the owner to supply. `web/src/design-rules.test.ts` checks the rules in the light and the dark theme.

**The page fills the screen (the owner, 21 November 2026).** People work on 14-inch laptops and wide external monitors, so the layout fits the width it is given: the 1440px content cap from the tokens file is not applied, and the page fills the viewport with 24px side padding. Grids of cards use `auto-fit` with a minimum width (metric cards 200px, section cards 320 to 420px), so the number per row grows with the screen and the cards stretch to fill it; a table beside prose sits in a 3:2 two-up row that stacks when narrow; prose keeps a readable measure of about 85 characters. Both navigation columns stay at the left (the owner decided not to move the menu to the top bar), each as wide as its words up to 200px, a waiting count close beside its label. The overview's cards are packed into balanced columns with the Score card first, and a metric tile is shown only for what no card already shows (the owner, 21 November 2026). Checked at 1280, 1536 and 1920 wide.

**One signal mode (the owner, 21 November 2026).** The color-vision-safe setting tried on 20 November is withdrawn: there is one way of drawing the exception signals, with no setting and nothing saved on the account. It keeps the standard signals and borrows two things from the color-vision-safe tokens: the fail and refer chips take the stronger colours (a solid fail block, an outlined amber refer chip) and a 4px radius for every chip. Pass stays the green chip, so Attractive keeps its colour, and out-of-guideline numbers stay in the fail ink. The blue-grey exception tint first borrowed from the color-vision-safe tokens is withdrawn the same day (the owner): exception rows and notices take the standard warm tints, cream for refer and pale pink for fail, so an exception stands out from the table header; the notice's rule and icon still carry the signal's ink.

### Step 4. The demo

On the `main` link: the CUO uploads the appetite guide, is walked through the rules drafted from it, answers the model's questions about it in the chat, confirms its rules and submits them; the head of the profit centre approves. A synthetic broker email (general liability with excess) is read, cleared, triaged, reviewed and handed off ready for rating with its endorsement set. A submission whose every requested line is Undesirable for its class shows "decline suggested" and is declined by the underwriter with its reason; one with a single Undesirable line stays ranked with that line flagged. The CUO uploads the guide again with one cell changed and is walked through the change. A property submission shows its insured values, premises and hazard grades. The file opens on a summary written by a model, each sentence leading to its sources. A renewal shows its earlier values beside the new ones. A delivery in commercial auto arrives from the outside route. The portfolio view shows where the book stands. Every value on screen traces to a document, a delivery, a named person, a rule, a table row or a recorded outcome, and anything synthetic standing in for the outside world is labelled.

Before the demo (the owner, 18 November 2026): the losses by line and year say "undeveloped, untrended" (`docs/screens.md` section 5). It is the only item of the owner's notes of that day that changes what the demo shows; a small change to the loss runs topic, coded on Opus after this amendment merges.

### Step 5. Depth passes

**Where it stands (19 November 2026).** The demo of Step 4 was given on the `main` link on 18 November 2026 and went well; the workbench as demonstrated is the tag `demo-2026-11-18`, also kept as a frozen copy of the repository. The depth contract, `docs/contracts/depth.md`, was approved by the owner on 19 November 2026 (its section 10). Its code is built on Opus from `docs/lanes/m5-contract.md`, in three parts: the machinery (pull request #42) and the long page (#55) are merged, and the records and the synthetic world (Part 3, 20 November 2026) follow; the work order's "As built" sections list the choices made. The seven depth lanes then run from their work orders in `docs/lanes/`, at most three open: `m5c-triage`, `m5h-playbook`, `m5a-clearance`, `m5d-risk`, `m5i-property`, `m5e-handoff`, `m5g-portfolio`.

A depth contract step first (schema for sanctions screening, assignment rules, the outcome import, the clearance rules of contract section 10.3 (broker of record letters, the 90-day window and expiry, wholesale chains, clearance settings), the waiting-on record, the scheduled tick, the version guard on actions and the settable date on review links ("Time and the brief" below), what the owner's notes of 18 November 2026 need (below), and anything else the depth items need), then one stage per lane in this order: triage, appetite guide, clearance, risk, property, hand-off, portfolio. Also in depth: text for the broker drafted from the submission with templates, as drafts to copy (a person copies the text into their own mail; the workbench sends nothing and needs no permission to send from the shared mailbox, design decision 17); more outside sources, each under its own licence; the queue's board layout and bulk actions; conditions grouped with "any". Ingestion depth (readers for new document types, accuracy on real documents) waits for the move to work. Then the remaining work in section 12.

**Triage design assistant** (part of triage depth). In the CUO view, the CUO or the head of the profit centre discusses what triage should rest on and uploads supporting files. The model proposes appetite rules and score settings as a draft, shown with a test run against the closed history so the effect on the ranking can be judged. The draft then goes through the same confirmation and approval as any other. It waits for depth because it sits on the rules, the score settings, the approval step and test runs against past submissions, which must exist first. Changing the structure of the score (a new factor) is a later step again: factors stay ordinary tested code, never something a model writes.

**Time and the brief** (the owner's decisions of 17 November 2026; design decisions 16 to 18). What the workbench does unattended is built in this order, and nothing of it before the demo:

1. In the depth contract step: a waiting-on record (for each open submission, one party, one thing and one date); a scheduled tick; a version guard on actions, so an action taken on a file that has changed since it was opened is refused and says so; and a settable date on review links, so that time passing can be shown.
2. Clocks, closing quotes that never got an outcome, and the daily brief.
3. Refresh on a changed fact: the rule results, the score and the summary are worked out again, and the file says "changed since you opened it". A completed decision is still only flagged, never reversed (design decision 11).
4. The prepared ask: the list of what is missing worked out by code, a drafted request to copy, the items ticked off on the "waiting on broker" mark as they arrive, and follow-up drafts in the brief.
5. Decline wording to copy.
6. An appetite replay over the open book, and a weekly calibration memo. The memo reports; it changes no points and no weights.

**The owner's notes of 18 November 2026.** The owner walked the built workbench and wrote down what it should also do. Each note was sorted: already built, already planned, new and needing only the screen, or new and needing data the workbench does not hold. What was kept is here; the layouts are in `docs/screens.md` section 12. None of it is built before the demo, except the one label in Step 4.

Needing only the screen and the API, built in the depth lane of its stage:

- **The submission file as one long page.** Every topic follows on one page; the list on the left leads to a topic's place. Several files open at once, as tabs. The owner's name for the view is "UW analysis". The frame is a shared file, so it is rebuilt once, in the depth contract step's code, before the depth lanes add topics to it.
- **Portfolio.** Periods of last month and last quarter; views by month and by quarter; each target set against the share of the year gone, counted in days; a view of the quote rate, the bind rate and the mix by tier over time, by effective date, which the roles that read the portfolio can narrow to one underwriter; a map on the views by state.
- **Queue.** A column for the SIC code behind the industry type. The NAICS code is still not used for the industry type (section 10).

Needing the depth contract step first:

- **Exposure measures by line, and an exposure topic** (design decision 20). Held today: annual revenue, payroll and employees for the insured, liability classes with their basis and amount, types of vehicle with counts, and property values by premises and building. Not held: payroll by class and state, exposure by policy year, and whatever else the research names. The research comes first, in its own planning session: for general liability, commercial auto, workers compensation, excess and property, what the bureaus (ISO, NCCI) measure exposure by, which of those measures an underwriter needs to judge a risk, and how each is best shown. It works from public material and from the bureaus' class tables, which the owner supplies: the owner holds a personal licence for them that allows their use here (the owner, 18 November 2026). A table enters the repository only as a file from the owner, kept with the owner's other inputs (`synth/uw_synth/inputs/`); nobody, and no model, writes bureau codes or wording from memory. Whether the synthetic world's own class codes give way to the bureaus' is part of the research's proposal; until the contract step says so they stay (section 13). The research ends in a proposal for the data dictionary, which the owner approves before the contract step writes it. The research was done on 18 November 2026 from public material, without the bureaus' tables, which were not yet supplied: `docs/exposure-research.md` holds it, the proposal, the decisions it asks of the owner with the owner's replies of that day, what the owner's workbook of portfolio measures changed in it, and what remains to check against the tables. Decided by the owner the same day: the record of a policy under an excess submission holds that policy's premium as reported (design decision 6). Also decided that day: the bureaus' class tables are not supplied at home and are loaded after the move to work, so the synthetic world keeps its own class codes and gains its own for workers compensation; a recorded outcome takes a premium for each line; and the experience modification belongs to the rating step and stays out. The owner has decided every point of the proposal (its section 8), so the depth contract step can write it. Among them: one exposure record for every line, in which unlike measures are never added; a list of vehicles by identification number, kept to the number and the model year, so that a vehicle's age is known, and from depth contract 14 the make and model as printed (this amends "no schedules of vehicles" in section 8); a roof year on a building; wildfire as a hazard subject; size bands suggested by code from what a view shows. A second form of rule, on the share of a submission's records that meet a condition, is agreed in principle and set aside with every other revision of the rule format until the owner has discussed it inside the carrier: section 10 is unchanged.
- **Named insureds.** Every organisation the submission asks to cover, under the first named insured, with how each is related. Read from a schedule of named insureds, a new document type, or from the broker's email; a person adds, corrects or removes one. It matters most for liability: it says which organisations and subsidiaries would be covered.
- **The playbook and its flags** (design decision 19). A record for the playbook in versions, beside the appetite guide; its passages; and flags of two kinds. A flag that fields or grades can decide is a rule in the rule format, run by the evaluator. A flag that needs reading is spotted by a model in the submission's documents and outside findings and stored with its page and words, checked by code like any reading. Approved by the owner on 18 November 2026: the CUO submits a playbook version, written by the underwriting lead, and the head of the profit centre approves it, like the appetite rules, because its flags move the score (design decision 12); a spotted flag counts from the moment it is recorded, shown as not yet confirmed, as a proposed fact is; it counts once per playbook passage, by the points set for a flag in the score settings, and once where two passages hold the same rule (the owner, 19 November 2026); a person can confirm it or dismiss it with a reason, and a dismissed flag moves nothing. A flag changes the points and the reasons, never the tier (the owner, 20 November 2026).
- **Crime grades for violent crime**, as new subjects beside burglary, theft and vandalism, and **grades as fields a rule can test**, so a flag can rest on a grade.
- **Premises added, corrected and removed by a person** in the premises topic: action rows in the stage and action table, with a logged reason for a removal. No new record.
- **Losses developed and trended.** A table of development factors and trend factors by line, in versions, loaded only by the pricing actuary (a new permission); the valuation date of each loss run; exposure by policy year. The loss grid gains a second view that applies them and sets the result against exposure. The first view stays as reported and says "undeveloped, untrended".
- **The broker's office.** A record between broker and producer, because one broker's offices can stand differently with the carrier. On the submission, in the portfolio's producer view, and available to the hit ratio.
- **Suggestions.** A person writes a suggestion for the workbench in their own words; a model restates it in the workbench's names for things and sorts it under a subject; the person confirms the wording. Stored for people to read. Nothing acts on a suggestion, and no agent is fed from it (design decision 14).
- **A modelled likelihood to bind.** A statistical model of binding in place of the adjusted ratio of section 9b, reading for example the broker's and the office's record and the days from receipt to the effective date. The depth contract adds what it needs to learn from: the office, and a record of what was known about each submission when it was quoted. The model itself is fitted at work, on real outcomes; the synthetic history can prove only that the plumbing works. A fitted model is a version that is submitted and approved like the score settings and never refits itself (design decision 18). The file a fitted model arrives in (format 1, `api/app/triage/bind_model.py`) is a logistic regression whose inputs are named from a list kept in code: the broker's and the office's hit ratio against the book, the days from receipt to the effective date, renewal, the number of lines, the broker's kind, and the industry segment or type; a model with an input missing for a submission is not used there, and the adjusted ratio stands. Under an approved model a broker with few quotes is still scored, their record pulled toward the book average; "not enough history" (section 9b) applies only where the model cannot be used for a submission (the owner, 20 November 2026). At home a placeholder with coefficients set by hand stands in (`synth/uw_synth/inputs/likelihood-model.json`, the owner, 20 November 2026), since the synthetic history binds at random.
- **The book as an earlier version would have scored it.** Rules, score settings and every score already name their versions. Showing the portfolio under another version needs the replayed results stored, which comes with test runs against past submissions.
- **Every event, kept for operations analysis** (the owner, 18 November 2026). The workbench should become a machine that feeds its own data: everything that happens on it is recorded in PostgreSQL with its time, from the moment a submission arrives to the moment it is completed, and the times an indication and a quote go out, so that the operation can later be studied and tuned towards goal measures such as the quote ratio and the bind ratio. What exists: the activity log (`activity_event`, append-only by trigger) already records each state change with its time, its actor and its submission, and a submission holds its received time and the time it entered its stage. What the depth contract step decides, on Fable: an event record built for analysis beside or from the activity log (a fixed list of event kinds, each with the submission, the line where it applies, the person or system, and the time; nothing updated or deleted); which times count as "completed"; how the times of an indication and a quote reach it, since both happen outside the workbench (design decision 6: an indication is a price, and the workbench sends nothing, design decision 17), most likely from the outcome import or a person recording them, never from the workbench pricing or sending; whether time spent on a screen is recorded at all, given the people it would measure; and the measures read from it (time to quote, time in each stage, quote and bind ratios by broker, office, line and tier). Studying the data and proposing changes is analysis for people: nothing in it changes a rule, a weight or a score by itself (design decisions 12 and 18), and a model fitted on it is a version submitted and approved like the score settings.

Later than the depth pass:

- **The structure of the score.** The owner expects the scoring and the tiers to change after discussion at the carrier, possibly to a score built from rule points alone, with the likelihood to bind kept apart. Until then the structure of section 9b stands, and what can change without code (points, weights, tier points) stays in the score settings.
- **Loss ratio in the portfolio**, from the carrier's system of record for premium and losses (section 12).

Changed on 19 November 2026 (depth contract, DP2): the indication template becomes a working draft to copy, and "indicated" a recorded outcome with the figure the underwriter typed; nothing is sent, and only the attachment switch stays "Not available yet". Sending from the workbench is a question for the carrier. As first written: Shown but not built (the owner, 18 November 2026): a switch for adding attachments to a drafted email, a template for an indication, and a mark that an indication was sent. The workbench sends nothing (design decision 17) and an indication is a price (design decision 6), so none of the three can work as the design stands. They are drawn in the drafts panel as controls that cannot be used, each saying it is not available yet, to show where the workbench may go; making one work needs the decision behind it reopened first. The named templates are built as drafts to copy: missing loss runs, and a missing list of named insureds.

### Background lanes

After Step 4, at most two at a time:

| Lane | Output |
|---|---|
| Second model route | `app/llm.py` gains Claude and a GPT model through Microsoft Foundry, chosen by configuration |
| Review pack for IT | Data-flow diagram, threat model, software bill of materials in CI, secret scanning, model inventory, decision log |
| First-day-at-work runbook | Loading the real appetite guide, tables and sets; choosing the ingestion product; running the accuracy report on real documents; continuing with Copilot |

### How a lane runs

1. The owner creates a workspace in Conductor from `main` and tells the agent to do the lane's work order. The work order names the branch, model and effort.
2. The agent builds, runs the tests against its own database, checks its screens in a browser against its own running stack, runs the browser tests against it, and opens a pull request. CI runs.
3. The agent reports: the workspace's local address, what to click, screenshots, test results and what it did not do.
4. A second model reviews the code; the agent fixes what it finds.
5. The owner judges the lane on the workspace's running stack (the Run button in Conductor) as an underwriter would, or on an Azure link asked for by hand. Comments go back to the agent.
6. The lane merges into `main` and its branch is deleted, which removes its link if it had one. The workspace is archived, which drops its databases.
7. Open lanes rebase on `main` before their next push.

Rules for every lane: one owner per file, and index files take one-line additions only; no migrations in a lane; no lane open longer than about three days, and if it must split, its halves run one after the other at the cut line its work order gives; never two lanes on the same stage at once; two lanes until the first merge, then up to three.

Which model does what (the owner's rule, 16 November 2026): planning and architecture (plan and design reviews, plan rewrites, the contract's data dictionary and decisions, work orders) on Fable 5.2 at high or extra-high effort; coding (the foundation, the contract's code, every lane, fixes) on Opus 5.5 at high effort. In Conductor the owner chooses the model per workspace.

## 12. After the demo

- Depth passes (Step 5).
- Production readiness on Azure: sign-in with Entra ID in the app, tenant isolation, secrets in Key Vault, managed identities, personal data handling, backup, a model inventory.
- The move to work: the repository is transferred; IT reviews it with the review pack; it is deployed in the company's tenant; an ingestion product is chosen; the company's appetite guide, tables and sets are loaded as data; Copilot continues from `AGENTS.md`.
- Possible later, and the long-term picture in the owner's functional requirements: rating and quote options priced from the data already captured; forms and quote documents; rating inputs for each line read from submission documents by a tuned or bought reader; export to the policy system and a data warehouse; loss ratio in the portfolio, read from the carrier's system of record for premium and losses, which needs a connection to it and the rule on where a premium may be stored reopened; an agent that prepares a decision-ready file under the same permissions. Each would need the "never rates" decision reopened and content that is not the employer's.

## 13. Risks

| Risk | Response |
|---|---|
| A wrong merge in a shared file that no one who reads code checks | Shared files split by stage; permissions and schema written only in contract steps; one owner per file; a table-driven test of who may do what; a second-model code review on every lane |
| A rule misstates or partly covers its passage | The CUO reads each rule beside its passage; uncovered passages must be decided before publishing; drafting is measured against the owner's expected rules |
| Missing data reads as good news | Four rule results; incomplete loss history is "could not be evaluated"; "needs information" instead of a score |
| A decision silently outlives the facts it rested on | Changed facts raise an attention item naming the decision (section 10) |
| Hit ratio reinforces itself | Capped effect, counts always shown, minimum quotes, hit ratio by broker on the portfolio view |
| Outcome records at the carrier are a weak guide for new types of risk | Appetite guide and profitability carry the ranking when the hit ratio is left out |
| The built-in reader is not good enough on real documents | Ingestion is replaceable; an outside product delivers through the same checks |
| An outside product sends values without evidence | Stored, marked unevidenced and shown that way |
| Review links exposed | Gate on every link; no key on lane links that do not need it; addresses no longer published while the repository is private |
| Synthetic data is cleaner than real submissions | Noise in the generator; real documents tested only after the move |
| Approval to use Claude or GPT on insured and claimant data | Both routes through Foundry; the review pack; the owner expects yes (open question 6) |
| Scope drifting into rating or policy administration | The workbench stops at ready for rating; premium only inside a recorded outcome |
| ACORD forms and bureau codes are licensed | Our own application layout. Our own class codes in the synthetic world; the bureaus' class tables only from the owner's files, under the owner's personal licence (Step 5, 18 November 2026) |

## 14. Changes and open questions

What changed on 16 November 2026, from the plan of 14-15 November:

| Before | Now |
|---|---|
| Inbox to bindable quote; rating through an adapter; quote letter; bind hand-off | Inbox to ready for rating. No rating adapter, no simulator, no quote letter. Premium only inside a recorded outcome |
| Lines: commercial property and general liability | General liability, commercial auto, workers compensation, excess, and property (parked in the morning of 16 November, back in scope the same day) |
| Extraction pluggable per document; always from the email | Ingestion as a whole replaceable; an outside product may deliver structured data |
| Winnability over 24 months, adjusted for small samples | Kept as the hit ratio, with a minimum number of quotes and a stated formula (section 9b) |
| Endorsements out of scope | Changes after binding stay out; recommending the endorsement set for a new submission is in |
| Renewals opened from an expiring-policy feed | A renewal is a submission marked as one, shown beside the same insured's earlier values |
| Quotes may only use confirmed facts | The hand-off rule (design decision 2) |
| Only one module imports the Anthropic SDK | Only one module imports a model SDK |
| Appetite rules versioned in code | The CUO's appetite guide as data: uploaded, drafted, decided, published |
| Milestones M2 to M8 in order | Foundation, contract, parallel lanes, demo, depth passes (section 11) |
| Intake, clearance and triage separate "because hyperexponential warns against one inbox" | Kept separate because each has a different owner. A re-check of hyperexponential's pages found they do not say this |

What changed at the start of the contract step (16 November 2026), on the owner's correction:

| Before | Now |
|---|---|
| "The guideline": one document the CUO uploads, which triage runs on | The appetite guide. At the owner's carrier the appetite guide drives triage; the underwriting guideline governs referral after rating, which is out of scope (section 2). Every record, screen and lane is named for the appetite guide; the lane is `m2h-appetite-upload` |
| The underwriting manager approves referrals | Removed from the manager's job. Authority limits stay, unused |
| The owner supplies an invented guideline | The owner supplies an invented appetite guide (PDF and Excel) and its expected rules. No underwriting guideline is needed |
| Rating inputs per line prepared for hand-off: field sets the CUO edits, required fields, an export to key from | Dropped. Rating variables are keyed in the rating system from the documents, as today. Reading them from documents is a later, pluggable capability (sections 2 and 12) |
| Records for vehicles, drivers, payroll by class and underlying policies | Not built. Each line carries only its triage fields: governing state, limits requested, types of vehicle for commercial auto, and whatever else the appetite guide tests. The appetite guide decides the field list |
| The hand-off rule: proposed and missing inputs marked in the export, required fields first | The hand-off is a logged decision by a person, with the endorsement set (design decision 2) |
| Profitability looked up by the insured's home state | By each line's governing state (section 10); approved |
| The owner supplies rating fields for each line | Not needed |
| The CUO publishes a version alone | The CUO submits; the head of the profit centre, a new role, approves or returns. Covers the appetite rules, the endorsement rules and the score settings (design decision 12) |
| Screens "Guideline" and "Settings for the CUO" | One CUO view, with a walk-through of the drafted rules, and an approvals screen |
| One endorsement set per industry type | Endorsement recommendations from rules in the rule format, changed by the CUO and approved *(proposed)*. `m2e-handoff` starts after `m2b-rules` |
| The fields rules can test are fixed in code | The CUO can also add a field *(proposed)* |
| (not planned) | A triage design assistant, in the depth pass (Step 5) |
| A guideline keyed on excess limit, with rules of any shape | The owner's appetite guide is a grid: sub-industry (from the SIC code) by line, each cell Preferred, Considered, Undesirable or N/A, with a commentary per sub-industry. No criteria beyond the grid for now; later uploads may add them, which is what the walk-through, the chat and added fields are for |
| A decline rule takes the submission out of the ranking | The workbench never declines. An Undesirable line is flagged with a suggestion to decline that line; the whole submission is suggested for decline only when every line is |
| Outcome "refer" | Removed. Commentary and the neutral statuses are comments |
| NAICS as a fallback for the industry type | Removed. SIC only; missing means needs information |
| Endorsement sets with titles | Fifteen endorsements known by number; titles are proprietary and are loaded at work |
| `m2c-triage` after `m2b-rules`; `m2d-risk` and `m2e-handoff` after `m2b-rules` or the contract | `m2c-triage` after `m2b-rules` and `m2a-clearance`; `m2d-risk`, `m2e-handoff` and `m2g-portfolio` after `m2c-triage`: a lane's link has nothing to show until the stage before it exists |
| (after the owner's functional requirements) Property parked | Property is a fifth line. Its records and reader stay live; the frozen fixture and the test move are dropped; a ninth lane, `m2i-property`, builds its topics and the hazard and crime grades |
| A submission page of stacked panels | A submission file with topics down the side and an overview on top (`docs/screens.md`) |
| A score with its factors | A score, a tier set by the rules that fired, and reasons in two parts: appetite and book fit, and likelihood to bind |
| A summary left for depth | Written by a model in the first iteration, citing its sources, labelled, with feedback |
| A queue ranked by score | The same, under tabs with counts, with search and saved views; "waiting on broker" is a status a follow-up email clears |
| Rules confirmed or rejected | Also named, grouped in sets, given their own points, added or edited by hand, or drafted by the assistant from a plain instruction |
| A portfolio of three figures | Five views behind one filter bar, every count opening its submissions |
| Rating and quote documents | Still out, by the owner's decision on reading both documents together |
| Role names used as if fixed | A role has a fixed key and a title that is data. The new roles' keys name their function, so a change of title touches no code (section 3) |

Research corrections: in `docs/research.md`, the conclusions "indicative pricing at triage" and "reference pricing factors" no longer apply, because the workbench does not rate. The vendor pages were not re-read for this rewrite beyond the re-check of 16 November.

Open questions:

1. What must the demo show, and by when, for IT and the business leader to make this the official build? (The owner's assignment: one written question to them this week.)
2. Model credentials at home: a direct Anthropic key with a spend limit is required (the appetite guide upload calls a model); Foundry deployments are optional.
3. Where the SIC code comes from when a broker gives only NAICS or neither: the thin slice reads it from the application or a person enters it. Until then the submission needs information (contract, decision P6).
4. Which ingestion products the company is likely to consider; check the published shape against one at work.
5. How outcomes reach the workbench at work: recorded by underwriters, or imported from the CRM, whose export layout is unknown.
6. Written approval from IT security for Claude or GPT through Foundry on insured and claimant data.
7. How many hours a week the owner can review; it sets the number of open lanes and the dates.
8. Whether the smallest review database server holds the `main` link, three lane links and their twins. Checked in Step 1: yes in normal use (Step 1, as built).
9. A written statement from the employer on ownership before the repository is transferred. No step waits for it. The repository stays private until the build is complete.

10. Settled in the contract as proposed (decision P4: no "refer"; commentary is a comment). Was: whether a rule may return "refer" (sections 9b and 10). Referral for authority is out of scope, so "refer" at triage would be a different thing under the same name. Proposed: drop it, leaving decline, prefer and flag, unless the owner's appetite guide has a category that means "ask a manager before working this", in which case it is kept under another name. The owner decides in the contract review.

Settled since the design: Conductor reads its setup and archive scripts from `.conductor/settings.toml` on `main`, and gives each local workspace ten ports from `CONDUCTOR_PORT`.

Approved by the owner on 17 November 2026 (contract section 10, amendment 1): clearance gains the carrier's clearance rules. In `m2a-clearance` now: incumbent protection shown to a person, and the qualifying submission. In the depth contract step: broker of record letters with a rescission window, the 90-day timing window and expiry, scope per policy term, wholesale chains, and a clearance settings record.

Decided by the owner on 17 November 2026 (unattended work, for the depth pass; sections 2 and 6, Step 5): unattended work has two outputs, the updated submission file and a daily brief per person, and the brief is the only notification channel. The workbench never sends anything to a broker, even with a person pressing send; it drafts text to copy, so "replying to the broker from the submission" in Step 5 became "drafts to copy" and the permission to send from the shared mailbox is not needed. Refused: automatic declines; an agent that moves stages or confirms facts; free-form agent email to brokers; rule points or weights that adjust themselves; web research on insureds written into facts. The depth build order is in Step 5 under "Time and the brief".

Decided by the owner on 18 November 2026 (notes on the built workbench; Step 5, "The owner's notes of 18 November 2026", and `docs/screens.md` section 12). Before the demo: the loss grid says "undeveloped, untrended". For the depth pass: the submission file as one long page with several files open as tabs; an exposure topic resting on exposure measures by line, after research into what the bureaus measure (design decision 20, which amends the "rating inputs" line of section 2); named insureds; a playbook, separate from the appetite guide, whose flags, including those a model spots, move the score by the points set for a flag (design decision 19); crime grades for violent crime; premises added and removed by a person; losses developed and trended with factors only the pricing actuary loads (which changes that role from a reader, section 3); the broker's office; suggestions restated by a model and acted on by nobody; a modelled likelihood to bind, fitted at work; more periods, prorated targets, rates over time and maps in the portfolio. After the depth pass: the structure of the score, and loss ratio. Shown as not available yet, and not built: the attachment switch, the indication template and the indication-sent mark. Also settled that day: the playbook is submitted by the CUO and approved by the head of the profit centre; a flag a model spotted counts before a person confirms it and says so; and the bureaus' class tables may be used, from the owner's files, under the owner's personal licence.

Open after these notes:

11. Settled on 18 November 2026: no document is required for a submission to qualify for clearance. The four values are the minimum (contract section 10, A-P1); the underwriter asks for the rest while the submission moves on.
12. Settled on 18 November 2026 as proposed: the CUO submits the playbook the underwriting lead writes and the head of the profit centre approves it; a flag a model spotted counts before a person confirms it, shown as not yet confirmed.
13. Settled on 18 November 2026: the owner's licence for the bureaus' class tables is personal and allows them here. They come in only as the owner's files (Step 5).

Proposed on 21 November 2026 (the underwriting guideline as gates before rating, and what moves the score; for the owner to approve point by point). The owner asked how the appetite guide, the underwriting guideline, the playbook's flags and the conflicts between sources should fit together, so that an underwriter reading the tier and the score knows what to do next and whether a decline or a referral lies ahead; and agreed that day to bring the underwriting guideline into scope as gates before rating, as a proposal. Nothing below is decided. Until a point is approved, sections 2, 6, 9b and 10, the contracts and `AGENTS.md` stand as written. Keeping the likelihood to bind apart from the score is not proposed again here: it stays under "The structure of the score" in Step 5, waiting on the discussion at the carrier.

The proposal rests on one separation: five questions asked in a fixed order, each with its own kind of answer, and only one of them a number.

| # | Question | Read from | Answer | On the score |
|---|---|---|---|---|
| 1 | Do we know enough to judge? | Missing fields; values that disagree across sources | Needs information, or provisional with what it rests on | Nothing |
| 2 | Is it allowed, and who must sign? | The underwriting guideline | Decline suggested, referral needed (the role named), or no gate found before rating | Nothing: a gate is not weighed against points |
| 3 | Do we want this class? | The appetite guide | The tier, for each line and for the submission | Where the score starts |
| 4 | How good is this risk within its class? | The playbook's flags, from fields and from what a model reads | Points up and down, each with its passage and evidence | The movement |
| 5 | Will we win it? | The broker's record or the likelihood model | A level | As section 9b today |

14. **The underwriting guideline comes into scope as gates before rating.** A third document beside the appetite guide and the playbook: versions of its own, rules in the rule format, run by the one evaluator (`m2b-rules`), submitted by the CUO and approved by the head of the profit centre. This reverses "Referral for authority" in section 2, the first rows of the table of 16 November above, and contract decision P4 (question 10). On approval the plan (sections 2, 3, 4, 6, 8, 9b and 10), `AGENTS.md` and `docs/screens.md` are corrected in the same change, and a contract step writes the records, the permissions and the one migration; no lane starts before it. The guideline in the repository is invented, as the appetite guide is, and nothing of the employer's guideline enters the repository. At the owner's request of 21 November 2026 it was written by a model and waits for the owner's reading: `synth/uw_synth/inputs/underwriting-guideline.xlsx` holds 55 passages, and `guideline_key.py` beside it says what each should become (11 rules that suggest a decline, 19 that refer, 5 comparisons with the letter of authority, 5 passages decided after rating and 15 that need a person). Every threshold in it is invented. The rules file derived from the key waits for the contract step, since the loader does not yet know `refer`.
15. **What a guideline rule returns.** `decline`, as an appetite rule does, citing the guideline's passage; and a new outcome, `refer`, naming the role whose sign-off the guideline requires (the role's key; its title is data). Neither moves the score or the tier. A guideline decline on the submission shows "decline suggested" in place of a score, and one on a line suggests declining that line, as section 9b has it for the appetite guide; unlike an Undesirable line it takes no flag points, because a gate is not weighed. The CUO may override a guideline's decline (the owner, 21 November 2026), and nobody else may. Proposed from that: where the guideline suggests declining the submission, the underwriter declines it or the CUO sends it on with a logged reason, as a manager or the CUO sends on a submission that needs information today (section 10); where it suggests declining one line, keeping that line takes the CUO's logged reason in the same way. The override is the CUO's own action, with a permission of its own, and the file shows it beside the rule it set aside. "Refer" was dropped on 16 November because at triage it would have been a different thing under the same name; here it is the guideline's own referral, found early.
16. **Only what is known before rating.** A guideline rule tests the fields the workbench holds (the industry type, limits requested, the governing state, the calculated loss values, years in business, total insured value, types of vehicle, grades, and the exposure measures of design decision 20). A trigger that rests on a premium, a rate deviation or a credit cannot be a rule, because the workbench never rates: its passage is kept as a note marked "decided after rating", and the file counts those. So the file says "referral needed" with the rule and the role, or "no referral trigger found before rating; N passages can only be checked after rating". It never says "within authority". Answered by the owner on 21 November 2026: referral by size does differ by person, so the authority limits of milestone 0 come back into use (point 22).
17. **A gate acts through a person.** No rule refers, as no rule declines. The gate is shown from triage on, re-run when a fact it read changes, and named in the hand-off's log entry when it is still open. The workbench shows that a referral will be needed and logs it; it does not record the referral or the sign-off, which happen after rating as today (confirmed by the owner, 21 November 2026).
18. **What the underwriter reads, and the next action.** In this order wherever a submission is listed or opened: the gate, the tier, the score, the likelihood to bind. The next action is looked up by code from those states and worded by code, never by a model: needs information, ask the broker for the named fields (a draft to copy); decline suggested, decline with the cited reason or send it on with a logged reason; referral needed, decide whether the risk is worth the sign-off and raise it before the work; no gate, work in rank order; provisional, settle the values that disagree before the hand-off.
19. **One scale; the appetite category sets the start.** No change to how appetite fit is worked out: it starts at 50, a Preferred cell adds the prefer points and an Undesirable line takes off the flag points, so with the first settings the three statuses start at 60, 50 and 35, and Considered is the neutral 50. The categories are not each re-centred on 50: the queue needs one number to rank on, and 50 as a true average would mean a score that moves when other submissions change and cannot list its own points. What the CUO sets is the gap between the categories against the worth of one flag (today one flag outweighs the gap); "how the score is worked out" says where each status starts, and a replay shows the spread before a settings version is submitted.
20. **Green flags from the playbook.** A playbook rule, and a passage a model reads submissions against, may return `prefer` as well as `flag`: a green flag takes the prefer points, once per passage, and is confirmed or dismissed like any spotted flag. A spotted green flag rests on words found on a page; finding no red flag is never a green one, and a passage that could not be read because its document has not arrived is listed with what the score left out. No playbook flag changes the tier (the owner, 20 November 2026). This amends section 4 of the depth contract ("a playbook rule returns `flag` or `comment` only").
21. **Missing and conflicting values never move the score.** Missing stays "could not be evaluated" (section 10). Where a value a rule read disagrees with another source (the application against the loss runs, a document against an outside finding), the score is worked out on the value held, says it is provisional and counts those values. A disagreement that is itself a hazard (operations described in public that the application leaves out, an exposure that looks understated) moves the score only as a playbook flag: a passage to read for, the CUO's points, a person's confirmation (design decision 19). What a model finds about an insured online stays an outside finding with its source and is never written into facts (design decision 18); a person confirming a value is what makes it a fact.
22. **The letter of authority.** From the owner's answer of 21 November 2026: how much a person may write before referring the file is set by their letter of authority, a document of its own beside the underwriting guideline, and one that is updated constantly. Authority differs between people at the same level (one underwriter may write excess up to $10,000,000, another up to $20,000,000); managers hold more (in the owner's example between $15,000,000 and $25,000,000); above them come the head of the profit centre and then the CUO, each with a letter of their own. The file is referred up that line a step at a time, and one signature is enough, that of the first person whose letter covers the amount. The owner's example: the head of the profit centre may sign up to $25,000,000, so a risk of $35,000,000 goes to the head of the profit centre, who has to refer it on to the CUO. The CUO generally may approve anything (the owner, the same day), so the line always ends with the CUO. Proposed:
    - **Held per person.** The authority limits of milestone 0 (one amount per person, line and kind: liability limit, total insured value, premium) come back into use and gain the date each amount applies from, with the earlier amounts kept, so a gate shown on a past day can still be explained. Premium authority is held as written and never tested: it is decided after rating (point 16). The CUO's authority is recorded as having no limit. That is a stated authority and is held as one: an amount left empty still means "no authority on record", never "no limit".
    - **Compared by code, not by a rule.** The rule format has no comparison between two values (section 10), and the amount is the person's, not the guideline's. For each requested line the evaluator's owner compares the limit requested (for property, the total insured value) with the authority of the person the submission is assigned to. Above it: "referral needed", naming the amount, the person's authority, and the line the file goes up (the manager, then the head of the profit centre, then the CUO) as far as the first person whose letter covers it, so the underwriter sees both who it goes to next and who can sign. A limit that is missing, a submission not yet assigned, or a person with no authority on record for that line gives "could not be evaluated" and says which; no authority on record is never read as none (missing is not zero). The comparison is run again when the submission is reassigned, when the limit changes and when the person's authority changes.
    - **Who keeps it.** Only the head of the profit centre and above, which is to say the head of the profit centre and the CUO, may change a letter of authority (the owner, 21 November 2026): a permission of its own, declared in the contract step and granted to those two roles. A change is loaded from a file or made by hand and is logged with who made it and the date it applies from; it takes no second approval. Nobody changes their own letter (the owner, the same day): the API refuses it, so the head of the profit centre's letter is changed by the CUO and the CUO's by the head of the profit centre.
    - **Invented here.** The repository's letter of authority is invented and names the seeded people (`synth/uw_synth/inputs/letter-of-authority.xlsx`: three underwriters with excess at $10,000,000 or $20,000,000, the manager at $20,000,000, the head of the profit centre at $25,000,000 and the CUO with no limit, each with figures for the other lines, total insured value and premium); the employer's is never loaded at home. Nothing reads it yet. In the synthetic book no excess limit is above $25,000,000, so only property's total insured value shows a file going past the head of the profit centre.
    - **For the contract step.** Decided by the owner on 21 November 2026: a second manager is seeded with excess authority of $15,000,000, so that the spread among managers shows. Still to settle there: the seed loading the letter in place of the three authority rows it writes today; premium authority, which a letter gives once for all lines while the record wants a line; and whether the line a file goes up is read from the roles, as proposed here, or from who each person reports to.
