# Build plan: underwriting workbench for commercial P&C

Proposal, 14 November 2026, revised after reading the three vendors' sites directly. Revised again the same day on the owner's direction: renewals are in scope, rating is done by an external rating system and never by the workbench, the platform is Azure, and language-model calls use the owner's own Anthropic API key during testing. A third revision the same day: document and loss-run extraction are built in but replaceable by a separately built, tuned capability, and triage uses the historical record of what was quoted and bound. Background: [competitive research](research.md).

## 1. What we are building

A web application that takes a broker's submission from the inbox to a bindable quote. It reads the documents, checks the submission against what is already on the books, ranks it against appetite and portfolio goals, assembles what is known about the risk, sends it to the carrier's rating system for a price and produces the quote. It does the same for renewals of policies already on the books. The underwriter decides. The system does the surrounding work and shows its evidence.

Each of the three products studied began with one strong idea and is now building toward the other two:

| Idea | Strongest in | What it means here |
|---|---|---|
| Evidence | Kalepa | Every value the system extracts or infers links to where it came from |
| Portfolio steering | Federato | Every score and warning is computed against the current book and its targets |
| A traceable price | hyperexponential | The workbench does not rate. Every premium comes from the carrier's rating system and is stored with the exact request, response and rater version, connected to triage and quoting |

Building from scratch, all three can share one record of the submission from the first day. That shared record is the main design constraint in this plan.

All three vendors now make the same argument about the category: software that only organises underwriting work is the baseline, and the value is in a system that prepares the decision before a person opens the file. This plan takes that as the target.

This is an original product in the same category. It borrows the ideas above, not any vendor's screens, names or content.

## 2. Scope of the first version

**In scope**

- US commercial lines, new business sent in by brokers by email, and renewals of bound policies.
- Two lines of business: commercial property and general liability. Property brings location data, hazard lookups and accumulation, which is where portfolio steering becomes visible. General liability brings class codes and exposure-based rating. Together they cover the standard submission package: application, statement of values and loss runs.
- The full path from intake to quote, plus referral and authority, a portfolio view and an audit trail.
- Renewals: the workbench opens a renewal ahead of expiry, carries forward what is known, and takes it through the same review, rating and quote steps.

**Out of scope for now**

- Policy issuance, endorsements, billing and claims. The workbench stops at bind and hands the bound quote to a policy admin system.
- **Rating.** The workbench does not calculate premium and does not attempt to. It sends the confirmed risk details to an external rating system and stores what comes back as a third-party result. No rate tables, factors or pricing models live in this product.
- A broker portal, personal lines, reinsurance.

**Data.** Synthetic only until a carrier is involved. A generator produces brokers, insureds and complete submission packages with known correct answers, which also become the test set for extraction (section 9).

## 3. Who uses it

| Role | Main job in the workbench |
|---|---|
| Underwriter | Works the ranked queue, reviews the risk, requests rating, quotes or declines; works renewals |
| Underwriting assistant | Resolves intake and clearance exceptions, chases missing information |
| Underwriting manager | Approves referrals, sets appetite and portfolio targets, watches the book |
| Pricing actuary | Reviews rating results and rate adequacy, owns the mapping between the workbench and the rating system |
| Administrator | Users, authority limits, data connections |

## 4. The life of a submission

| Stage | The system does | A person does |
|---|---|---|
| Received | Captures the email, takes the attachments out of it and stores each one unchanged. Decides whether it is a new submission, a follow-up to an existing one or unrelated. Splits an email that carries several submissions. Classifies each document | Nothing |
| Extracted | Hands each document to the extraction provider configured for its type: the built-in one or the separately built, tuned one (section 9). Checks what comes back and stores named insured, locations, values, exposures, claims and requested coverage, each value with its evidence | Confirms or corrects low-confidence values |
| Cleared | Matches the insured and broker to existing records; checks for duplicates, a competing broker, sanctions hits and missing documents; drafts the missing-information email | Resolves conflicts, sends the email |
| Triaged | Scores appetite fit, winnability and priority, with reasons. Winnability shows how often past quotes to this broker were bound. Shows an indicative price; assigns an underwriter | Reorders or reassigns if they disagree |
| In review | Looks up hazard and public data, analyses losses, checks guidelines, writes a cited risk summary | Reviews, asks questions, adds notes |
| Rated | Sends confirmed values to the rating system; shows the returned premium, its breakdown, alternatives and the effect on the portfolio | Adjusts terms, picks an option |
| Quoted | Checks authority; routes for approval when needed; produces the quote letter | Approves, issues, or declines with a reason |
| Bound | Sends the bound quote to the policy admin system | Records the outcome |

A renewal enters the same path without a broker email. The workbench opens it ahead of the expiry date from the expiring policy, with last year's confirmed values carried forward, and it starts at clearance. What changed since last year (values, exposures, new losses) is shown first.

A submission can also end as blocked at clearance, declined, lost or withdrawn. Every ending records a reason, because those reasons are the training data for better ranking later.

Documents often arrive late or out of order. A late document attaches to its submission, and the system reworks only the stages it affects.

Intake, clearance and triage stay separate steps with separate queues. Merging them into one inbox is the failure hyperexponential warns about, and each has a different owner.

## 5. Screens

1. **Work queue.** Ranked list. Each row shows a priority score from 0 to 100, a band (prefer, review, refer, decline), the reasons behind it, an indicative price and time in stage. Filters and saved views. New business and renewals share the queue and can be filtered apart.
2. **Submission workspace.** The main screen. A header with insured, broker, lines, effective date, stage and scores, then tabs:
   - Overview: summary, red flags, what is missing, suggested next step
   - Documents: the document beside the extracted fields; clicking a field highlights its source
   - Exposures: locations table and map, construction and protection details, liability classes
   - Losses: loss-run table, frequency and severity by year, large losses
   - Risk: hazard and public-data findings, guideline checks, each with a source
   - Rating: what was sent to the rating system, the premium and breakdown it returned, side-by-side options
   - Renewal (renewals only): this year against the expiring policy, and what changed
   - Quote: terms, conditions, quote letter, approval status
   - Activity: every change, note and email, in order
   
   An assistant panel answers questions about the file with citations and proposes actions for the user to confirm.
3. **Clearance queue.** Duplicates and conflicts side by side, with one-click resolution.
4. **Referrals.** The approver's inbox: what was asked, why it exceeded authority, approve or send back.
5. **Portfolio.** Goals with live progress, funnel from received to bound, hit ratio by broker and class, mix against plan, quoted against technical price, insured value by geography. A what-if view tests an appetite or rate change against the current book.
6. **Rating connection.** How workbench fields map to the rating system's inputs, a log of every request and response, connection health, and batch re-rating requests.
7. **Rules and settings.** Appetite rules, guidelines and authority limits. Each rule shows how often it fires, and a change is run against past submissions before it goes live. Also autonomy levels, connections and users.
8. **Renewals.** Policies coming up for renewal by expiry date, with the state of each renewal.

## 6. Design decisions

1. **A fact with provenance is the core record.** Every value has a source (a page and quote in a document, a data provider, or a user), a confidence and a status: proposed, confirmed or overridden. Screens, rules and pricing all read facts. A quote can be issued only on confirmed facts. An indicative price may be requested on proposed facts and is labelled as indicative.
2. **Deterministic core, AI at the edges.** Clearance, rules and authority are ordinary tested code. Language models read documents, research, summarise, draft and propose. A model never sets a price, and neither does the workbench.
3. **Scores come with reasons.** Appetite, winnability and priority each list the rules or factors behind them. Winnability rests on the workbench's own record of quotes and binds, and moves as that record grows (section 9b). Version 1 is transparent rules and weights. A learned model replaces the weights once there is outcome data to train on.
4. **The portfolio is an input, not a report.** Targets and limits feed the ranking, and the rating screen shows what a quote would do to the book before it is issued.
5. **Rating is called in, never computed.** The premium comes from an external rating system through one adapter. The workbench builds the request from confirmed facts, and stores the request, the full response, the rater's name and version, and the time, exactly as received. A stored quote can therefore be traced to the rating result behind it. The workbench never adjusts, recomputes or estimates a premium. When the rating system is unavailable, the submission waits and says so.
6. **API first.** Every screen action is an API call, and every submission reports which actions are allowed next and which need a person. The agent in milestone 7 uses the same API, under the same authority limits as the role it runs for.
7. **A workbench, not a policy or rating system.** It ends at bind with a clean hand-off, and it asks the rating system for every price. Renewals start from the policy system's record of the expiring policy. Kalepa and hyperexponential both stay in front of the policy system. Only Federato chose to become one.
8. **Everything is logged.** One append-only activity log records human and machine actions, including which model and prompt version produced each AI output. Anyone should be able to reconstruct a decision from it: data used, model version, output, review and override. An override is recorded as data with a reason, and a declined or deprioritised submission always shows why.
9. **Rules are tested before they go live.** Each rule shows how often it fires, and a change is run against past submissions first. Kalepa reports rules that flagged most submissions or almost none, and scores that all fell in one narrow band. Those do not help anyone rank work.
10. **Autonomy is a setting per task.** Each task has a level: inform, recommend, act with override, or act alone. Levels are set by line of business and size, and enforced in code.

## 7. Architecture

```mermaid
flowchart LR
  EM["Broker email, upload, API"] --> ING["Ingest and classify"]
  ING --> EXT["Extract facts with evidence: built-in or plugged-in provider"]
  EXT --> CLR["Clearance"]
  CLR --> TRI["Triage and scoring"]
  TRI --> ENR["Enrichment"]
  PUB["Public and third-party data"] --> ENR
  ENR --> DB[("PostgreSQL")]
  DB <--> API["API"]
  API <--> WEB["Web app"]
  API <--> RAT["Rating adapter"]
  RAT <--> EXT2["External rating system"]
  PAS2["Policy admin: expiring policies"] --> API
  API <--> RUL["Rules: appetite, guidelines, authority"]
  API <--> AGT["AI layer"]
  API --> PAS["Bind hand-off to policy admin"]
```

The pipeline stages on the left run as background jobs. Each stage is idempotent and records its result against the submission, so a failed stage can be retried without redoing the others.

The platform is Azure, because most carriers run on Microsoft. Each service has a local stand-in, so the whole stack still starts with one command on a laptop.

| Layer | Choice | In production on Azure | Locally |
|---|---|---|---|
| Web app | React, TypeScript, Vite, TanStack Query and Table, Tailwind with shadcn/ui, PDF.js, MapLibre | Azure Container Apps (or Static Web Apps) | Vite dev server |
| API | Python, FastAPI, Pydantic, SQLAlchemy, Alembic | Azure Container Apps, images in Azure Container Registry | Docker Compose |
| Database | PostgreSQL with PostGIS | Azure Database for PostgreSQL flexible server, PostGIS extension enabled | PostGIS container |
| Files | Azure Blob Storage. Original documents are kept unchanged | Storage account, reached with a managed identity | Azurite emulator |
| Background jobs | A Postgres-backed queue (Procrastinate). Until mailbox polling goes live, intake runs in the API process with idempotent, retryable steps | Same database. Move to Azure Service Bus only if volume demands it | Same |
| Extraction | A provider per document type, called as a Python function. A built-in provider attempts every document; the organisation's own tuned extraction capability, built separately, plugs into the same place (section 9) | The chosen provider | Built-in provider |
| Rating | An adapter that calls the carrier's rating system. No rating logic of our own (section 10) | The carrier's rater, over its API | A rating simulator used only for development and tests |
| AI | Claude through the Anthropic Python SDK, with the owner's own Anthropic API key during testing | Key held in Azure Key Vault. Claude through Microsoft Foundry is the alternative if a carrier requires model traffic to stay inside its Azure tenant | Key in `.env` |
| Sign-in | OpenID Connect with Microsoft Entra ID, roles, authority limits | Entra ID app registration | Development login |
| Mail | Microsoft Graph for Microsoft 365 mailboxes | Graph, with a managed identity | Uploaded `.eml` files |
| Secrets and telemetry | Azure Key Vault, Application Insights | Same | `.env`, console logs |
| Delivery | Containers, GitHub Actions for tests and deployment | Azure Container Apps | Docker Compose |

Proposed repository layout:

```
api/        FastAPI service, database models, pipeline stages, rules
web/        React application
rating-sim/ Stand-in rating service for development and tests only
synth/      Synthetic data generator
evals/      Labelled test set and scoring for extraction and agents
docs/       This plan and the research
```

## 8. Data model

| Record | Holds |
|---|---|
| Organisation, user, role, authority limit | Who can do what, up to which limits |
| Broker, producer | Agency, contact, whether appointed |
| Insured | Legal name, tax ID, industry code, addresses; the target of duplicate matching |
| Submission | New business or renewal, lines requested, effective date, stage, assigned underwriter, originating email, the expiring policy it renews |
| Document | Stored file, type, page text |
| Fact | Field, value, source (document, page or cell, quote), confidence, status, which extraction provider and version produced it, whether its evidence was verified, and what the checks flagged |
| Extraction run | Document, slot, provider and version, status, the provider's output as received, what the checks found |
| Location, building | Address, coordinates, construction, occupancy, protection, values |
| Liability exposure | Class code, exposure basis and amount |
| Loss | One row per claim: policy period, claim number, dates of loss and report, line, status (open, closed, reopened), paid, reserved, description, valuation date, carrier |
| Inbound email | The email as received, kept unchanged; what it was read as; why it is waiting for a person; the submissions it opened or followed up |
| Enrichment result | Provider, response, date retrieved |
| Score | Kind, value, reasons, rule version |
| Rule set | Appetite, guideline and authority rules, versioned |
| Rating request and result | The request sent, the response received, rater name and version, status, when |
| Quote | Version, the rating result it rests on, terms |
| Expiring policy | Policy number, term, premium, the values and exposures it was written on; received from the policy admin system |
| Referral | Reason, approver, decision |
| Decision | Quote, decline, lost or withdrawn, with reason code. The source of the win rates used in triage |
| Portfolio target | Limit or goal by class, geography or broker |
| Activity event | Who or what did what, when, to which record |

## 9. AI layer

| Step | Approach | Safeguard |
|---|---|---|
| Read the email | One model call decides whether it is a new submission, a follow-up or unrelated, and whether it carries more than one submission | Uncertain emails go to the intake queue. Nothing is dropped silently |
| Classify documents | One model call per document | Unknown types go to the intake queue |
| Extract from PDFs (built-in provider) | The PDF is sent to the model whole. Output is constrained to the submission schema, and each field carries a page number and a verbatim quote | Code checks that the quote appears on that page and that values agree across documents. An independent judging pass, given more context than the extractor, re-checks the fields that matter most for the line of business (named insured, values, dates, loss totals). Disagreements go to a person |
| Draft rules from guidelines | A model reads uploaded guideline documents and proposes rules and goals | Nothing takes effect until a person approves it and its test run looks sensible |
| Extract from spreadsheets (built-in provider) | Code reads the cells. The model only maps the broker's column headings to the schema | Numbers are never retyped by a model |
| Risk summary and questions | Model calls with citations switched on, so each sentence links to its passage | Statements without a citation are marked as such |
| Research | A tool-using model with access to the enrichment connectors and web search | Sources shown; findings stored as proposed facts |
| End-to-end agent (milestone 7) | The SDK's tool runner, with the workbench API as its tools | Approval hooks on every action that changes state; authority enforced by the API, not the prompt |

### 9a. Extraction is attempted here and replaceable

Reading individual values out of a broker's documents has to be tuned, document type by document type, before it is reliable enough to trust. The workbench therefore draws a line through intake:

**Always done by the workbench.** Capturing the email, taking the attachments out of it, storing each file unchanged, deciding which submission it belongs to, classifying the document, sending it to an extraction provider, checking what comes back, and turning it into facts for a person to review.

**Done by an extraction provider.** Reading the values out of a document. There are two slots, each configured separately per organisation:

| Slot | Documents | What the provider returns |
|---|---|---|
| Submission documents | Application, statement of values, schedules, in PDF or Excel | Named insured, locations, buildings, values, exposures, requested coverage |
| Loss runs | Loss runs in PDF or Excel, in any carrier's layout | One record per claim: claim number, policy period, date of loss, date reported, line, status (open, closed, reopened), paid, reserved, description; plus the valuation date, carrier and any stated totals |

Each slot is filled by the built-in provider or by a plugged-in one. The built-in provider is the workbench's own attempt, described in the table above. It ships first, it is measured, and it is good enough to demonstrate the product. The plugged-in provider is a tuned extraction capability that the owner's organisation builds itself, outside this product. It is expected to beat the built-in attempt, loss runs above all, and takes over a slot without anything else changing.

For now a provider is simply a Python function with the signature below, registered under a name and chosen per slot in configuration. The built-in provider is one such function. The place for the internally built capability is held by a placeholder function until that capability exists; when it does, it is either imported as a function or wrapped in one that calls it. No network service, queue or plug-in framework is built for this yet.

The interface is the same for both:

```python
def extract(document: StoredDocument, kind: DocumentType) -> ExtractionResult: ...

class ExtractionResult(BaseModel):
    provider: str              # name the function is registered under
    version: str
    values: list[ExtractedValue]

class ExtractedValue(BaseModel):
    field: str                 # a path in the workbench schema, e.g. "claims[3].paid"
    value: Any
    page: int | None           # PDF page, or
    cell: str | None           # spreadsheet sheet and cell
    quote: str | None          # the text the value was read from
    confidence: float | None   # as reported by the provider
```

Whatever the provider, the workbench treats its output the same way:

- **It is checked, not trusted.** The quoted text must appear on the stated page or cell. Values must agree across documents. For loss runs, claims must add up to any stated totals, and every claim needs a status and a date. Failures go to a person.
- **It becomes proposed facts.** Each fact records which provider and version produced it, alongside its page and quote. A provider that cannot supply a page or quote still works, but its values are marked as unevidenced and reviewed more closely.
- **It is measured.** The labelled test set scores any provider, per field. A candidate provider can run in the background beside the current one on the same documents, so the two are compared on evidence before switching.
- **It is logged.** Every run keeps the provider's raw output.

### 9b. Winnability from the workbench's own record

Triage tells the underwriter how likely a submission is to be won, using what actually happened to earlier ones.

- **What is counted.** Every submission that reaches a quote ends as bound, lost or withdrawn, with a reason. From those the workbench works out the share of quotes that were bound, for the broker, the producer, the class of business, the line and the size of account, over a rolling period. The default is the last 24 months, and a manager can lengthen it.
- **What the underwriter sees.** The numbers, not only a score: for example "Bound 7 of 31 quotes from this broker in the last 24 months (23%). Book average 18%." The count is always shown, so a rate based on three quotes does not read like one based on three hundred.
- **Small samples.** A rate is pulled toward the book average in proportion to how little history there is. A broker with one quote and one bind is not shown as certain to bind.
- **How it feeds the ranking.** Winnability is one input to the priority score, beside appetite fit and size, with a weight a manager can see and change. A change is tested against past submissions before it goes live, like any other rule.
- **The loop.** Each recorded outcome updates the rates, so the ranking shifts as the record grows without anyone retuning it. Once there is enough history, a model trained on outcomes can replace the simple rates, judged by whether it predicts binds better on held-back data.
- **Guard against a closed loop.** If a broker is ranked low, fewer of its submissions are quoted, and its rate never gets the chance to recover. So the effect of winnability on priority is capped, the reason for a low rank is always shown, and a manager can see which brokers the ranking is holding down and how thin the evidence is.
- **Before there is history.** A new carrier has no record in the workbench, but its existing system can export past quote and bind outcomes. The workbench imports that export (a file of past submissions with broker, class, line, size, dates and outcome), so win rates are meaningful from the first day. For demonstration, the synthetic generator produces a history of closed submissions in which brokers have different true win rates.

Notes for implementation:

- Access: the Anthropic API directly, with the owner's own API key, for testing. The key is read from the environment and never committed. The model client sits behind one small module so a carrier can later switch to Claude through Microsoft Foundry without touching the callers.
- Model: `claude-opus-5-5` for every step to begin with. Whether a cheaper model or lower effort holds quality on a given step is decided later from eval results and measured cost.
- The API's built-in citations cannot be combined with schema-constrained output. That is why extraction carries evidence inside the schema and verifies it in code, while free-text summaries use built-in citations.
- PDFs up to 32 MB and 600 pages can be sent in a single request. Larger packages are split by document.
- The instructions, schema and guidelines form a stable prefix that is cached across calls. Test runs and backfills go through the batch interface at half price.
- **Evals come first.** The synthetic generator knows the right answer for every field it writes. Milestone 1 ships a labelled set and reports accuracy per field on every change to a prompt or model, for whichever extraction provider is configured.
- **Quality is also measured in use.** A sample of live submissions, stratified by line of business, document type and difficulty, is judged continuously. Results are reported with confidence intervals and tracked over time. That is how a silent regression, or the real effect of a new model, becomes visible.

## 10. Rating integration

The workbench does not rate. It prepares the risk, asks the carrier's rating system for a premium, and records the answer as a third-party result. There are no rate tables, factors or pricing models in this product, and nothing in it estimates a premium when the rating system has not answered.

**The adapter.** One interface, implemented once per rating system:

```python
class RatingAdapter(Protocol):
    def rate(self, request: RatingRequest) -> RatingResult: ...

class RatingRequest(BaseModel):
    submission_id: UUID
    line: Line
    indicative: bool               # True when any input fact is still proposed
    inputs: dict[str, Any]         # built from facts, in the rater's own field names
    options: list[CoverageOption]  # limit and deductible combinations to rate

class RatingResult(BaseModel):
    rater: str                     # which rating system answered
    rater_version: str             # as reported by the rater
    reference: str                 # the rater's own id for this run
    premiums: list[OptionPremium]  # one per option, with the rater's breakdown as given
    messages: list[str]            # referrals, declines and warnings from the rater
    raw_response: dict[str, Any]   # stored unchanged
```

What the workbench does around the call:

- **Builds the request from facts.** A firm rating request uses confirmed facts only. A mapping, owned by the pricing actuary, says which workbench field feeds which rater input. Missing inputs are listed for the underwriter instead of being guessed.
- **Stores everything.** Request, response, rater version and time are kept unchanged and logged. A quote points at the rating result it rests on.
- **Shows, does not alter.** The rating screen displays the premium and breakdown as returned. An underwriter's adjustment is recorded as a separate, reasoned change to the quoted price, beside the rater's price, which is what rate-adequacy reporting needs.
- **Options.** Several limit and deductible combinations are sent and shown side by side.
- **Indicative rating.** If the rating system accepts unconfirmed inputs, the same call runs at triage and the queue shows an early price, labelled indicative. If it does not, the queue has no price until review.
- **Batch re-rating.** The open pipeline or the in-force book can be sent again, for example after the carrier changes its rates. The workbench only orchestrates and compares the results.
- **Failure.** Time-outs and errors are retried, then shown. A submission waiting on the rater says so. Nothing is quoted without a result.

**For development and tests** a small rating simulator stands in for the carrier's system. It lives outside the product (`rating-sim/`), answers the same interface with made-up premiums, and is labelled as a simulator wherever its output appears. It exists so the path from email to quote can be demonstrated; it is not a pricing model and is never deployed for a carrier.

## 11. Milestones

Each milestone ends with something that can be demonstrated. Milestones 0 to 4 are the minimum useful product. Milestones 5 and 6 are what separate it from a document-reading tool.

The standing test, borrowed from hyperexponential's advice to buyers, is to watch one submission move from broker email as far as the product reaches, and count the manual handoffs. The count should fall with every milestone.

**M0. Foundations**
- Repository scaffold, Docker Compose, CI
- Core schema and migrations, sign-in with seeded users and roles, activity log
- Synthetic data generator, first version
- Application shell with a work queue over seeded data

Done when one command starts the stack, the queue shows 50 seeded submissions and CI passes.

Built. Decisions taken while building it, which later milestones inherit:

- **Facts and typed tables.** Section 8 lists both a fact record and typed records such as building and loss. The typed tables hold the current value for querying; a fact for the same record and field holds its source, confidence and status. Whatever writes a value writes its fact.
- **Seeded facts name the generator as their source.** Until milestone 1 renders documents, seeded facts have the provider source `synthetic-seed`. They are proposed for submissions that have not cleared and confirmed for those that have.
- **Seeded submissions stop at "in review".** Later stages need rating results and decisions, which arrive in milestone 4.
- **Three actions so far:** assign, assign to me, and add a note. Each is checked against the caller's role in the API and reported in the submission's allowed actions.
- **Liability class codes are our own** (`GL-nnnn`). Bureau classification codes are licensed content, like bureau loss costs.
- **Document storage is Azure Blob Storage**, with the Azurite emulator in Docker Compose. (The first build used MinIO; it was replaced when the platform became Azure.)
- **The stage after review is called "rated"**, not "priced", because the price comes from the rating system.
- **Renewals are not in the schema yet.** The submission gains its new-business-or-renewal marker and the expiring policy record in milestone 5.
- **Activity log is append-only in the database**, by trigger, and a submission with history cannot be deleted. Removing a tenant's data in milestone 8 will need a deliberate, logged path. (Milestone 1 added one such path, for a single email: see "Deleting a received email" below.)

**M1. Intake and extraction**
- Synthetic document packages rendered from the generator: application in our own layout, statement of values, loss runs in several layouts as PDF and Excel, broker email
- Upload of emails; attachments taken out and stored unchanged in Blob Storage; mailbox polling
- Continuous inbox (added by the owner on 2026-11-15): brokers' emails are sent or forwarded to one central mailbox, checked continuously; each email is read as a new submission, unrelated, or an update to an existing submission, from the email chain or from its content (insured name, effective date or year, and how close its date is to the submission's earlier emails)
- Email reading: new submission, follow-up or unrelated; splitting of emails that carry several submissions; late documents attach and rework only the affected stages
- Document classification
- The extraction provider interface, with two slots: submission documents and loss runs
- Built-in provider for submission documents: PDF extraction with evidence, spreadsheet column mapping
- Built-in provider for loss runs: one record per claim with status, dates, paid and reserved, from PDF and Excel
- Checks applied to any provider's output: evidence on the page, agreement across documents, loss-run totals, and the judging pass on critical fields
- A placeholder function in the plugged-in position for each slot, so switching providers is tested and not only designed
- Review screen: document beside fields, click to source, confirm or override
- Labelled test set and per-field accuracy report, per provider

Done when a synthetic broker email becomes a structured submission with no manual keying, loss runs arrive as claims with a status, accuracy per field is reported in CI, and switching a slot from the built-in function to the placeholder needs configuration only.

Accuracy targets are set after the first baseline. Where the built-in provider falls short of them, that is the work for the internally built capability.

Built, except where noted. Decisions taken while building it, which later milestones inherit:

- **No accuracy baseline yet, by the owner's choice.** No Anthropic API key was available while this milestone was built, so the built-in provider has not run against the live API. Everything it needs is in place and tested with a stand-in model that answers from the answer key; the report shows the built-in provider as not measured until `make eval-record` is run with a key. On 2026-11-15 the owner decided not to run it yet: measuring and tuning extraction is saved for a later milestone, when the provider for each slot is settled, and the owner may plug in a third-party provider. Accuracy targets wait for it too. When the time comes, the owner records it with the "Measure extraction accuracy" workflow, started by hand in GitHub Actions: it reads the key from the review links' Key Vault (`infra/azure/record-accuracy.sh`), runs the test set (72 documents) through the providers named when starting it (the built-in one by default, or a plugged-in one), saves the responses under `evals/recordings` on the branch and shows the report in the run summary. A full run was estimated at $25–45 of API usage; a rerun sends only what is not recorded yet.
- **Each reading shows how sure it was.** A run's confidence is the average confidence of the values it read, after the checks and the judging pass have lowered doubtful ones, shown with the number of values under 70% (`app/extraction/confidence.py`). The review screen shows one figure for submission documents and one for loss runs, over the values now on the submission; each attachment on the email page shows its own run's. It is the reading's own estimate, not accuracy: the accuracy report measures that.
- **Recorded responses make accuracy reportable in CI.** The model client has three modes: live, record and replay. CI replays recorded responses, so the report is the same on every run and costs nothing. A recording is keyed by task, prompt version, model, instructions, schema and document bytes; change any of them and the document shows as not measured until it is recorded again.
- **The extraction schema is one list of field paths** (`insured.legal_name`, `claims[3].paid`), each with a type. The model returns values as text with a page and quote; code turns them into typed values. Providers that return values in their own shape map them to these paths.
- **The provider's values are text, evidence is per value.** A value whose quote is not on its page is still stored, marked "source not found" with its confidence capped, so the reviewer sees it instead of losing it.
- **Facts: one current fact per record and field.** A document's reading replaces a proposed value that came from the email or the seed. It does not replace a value from another document or one a person has reviewed: the disagreement is added to that fact as a flag.
- **The email's own reading is a fact too** (source `email-reading`), until a document says the same thing with evidence.
- **Follow-ups by reply header first.** A reply in a thread whose email opened exactly one submission is attached without a model call. Everything else is read by the model against the broker's open submissions.
- **Matching by content** (continuous inbox). The model is given each open submission's insured, effective date, broker and the dates its emails arrived, and this email's date and, if forwarded, who forwarded it; it is told that the same insured with a matching effective date or policy year, arriving days or weeks after the earlier emails, is a follow-up, and the same insured a year later is next year's renewal, a new submission. An uncertain reading still waits for a person.
- **Forwarded emails are read as the original.** Inline forwards (Outlook, Gmail, Apple Mail) and forwards attached whole are recognised; the sender, name and subject come from the original, and who forwarded it is kept (`forwarded_by`). A reply quoting earlier mail is not mistaken for a forward. An inline forward loses the thread, so its follow-ups are matched by content. The stored .eml is the forward, unchanged.
- **Insureds and brokers are not matched yet.** Intake opens a new insured for each new submission; matching to existing records is clearance (milestone 2). The broker is found from the sender's address or domain; an unknown sender waits for a person.
- **A submission moves to "extracted"** when every document that can be read has been read with at least one value. Review of facts happens in that stage.
- **Provider configuration is per deployment, not yet per organisation**: two environment variables. A per-organisation setting arrives with the second tenant (milestone 8).
- **Background work runs in the API process**, not in Procrastinate. Each step records what it has done and `process_email` can be run again, so a retry picks up where it stopped. One organisation's intake is worked one email at a time.
- **The central mailbox is read through Microsoft Graph** (`GraphMailbox`), with a folder as the local stand-in. The owner chose (2026-11-15) a shared mailbox in their personal Microsoft 365 developer tenant for building and review, pulled forward from milestone 8; a carrier's production mailbox is still milestone 8. The app registration has a client secret kept in Key Vault (renewed every 6 months by rerunning `infra/azure/setup-mailbox.sh`) and no tenant-wide Graph permission: an Exchange role assignment limits it to reading and moving mail in that one mailbox. Taken-in messages move to a "Taken in" folder, so the Inbox holds only what is waiting. Synthetic email only.
- **A scheduled job checks the mailbox every 2 minutes** (owner's choice, about $0–2 a month), so mail is taken in while the review link sleeps: a Container Apps job running `python -m app.intake.poll` once, with the API image. Only one milestone's link watches the mailbox (`INTAKE_MAILBOX_MILESTONE`), so two links never take the same email; the test twin never does. One check runs at a time (an advisory lock); a check stores each message, commits, then moves it, so a crash takes it again and the same bytes are never stored twice; it then works every email still waiting. Each check is recorded (`mailbox_status`), and the Intake page shows the mailbox, when it was last checked and any error. Locally, `python -m app.intake.poll --every 60` does the same. Graph change notifications could replace the schedule later.
- **Not built:** running a candidate provider in the background beside the current one (the accuracy report compares providers instead); the batch interface for backfills; splitting PDFs over 32 MB; scanned or contradictory synthetic documents (section 12). Direct upload of a single document to a submission, outside an email, is also left out.
- **Deleting a received email** (added at the owner's request, after a real email was uploaded to a review link by mistake). Whoever uploaded it, or an underwriting manager, can delete it with a reason. Everything goes: the stored files, the documents, the facts read from them, a submission the email opened (with its records), and from a submission it only followed up, the documents it brought and the records only they described. The activity log keeps its events (who did what, when, to which record) but their summaries and details are redacted; this is the one exception to the append-only rule, enforced by the database trigger (migration 0003), and the deletion itself is logged with its reason. Values that a deleted document set on the insured or the submission are cleared where the record allows; required ones (the insured's name, the lines) stay.
- **Loss, line, policy year and status can be empty** on a claim when a loss run does not give them; the checks then send the claim to a person. A claim without a claim number is not stored.

**Review links for each milestone.** Added during milestone 1, at the owner's request, after the setup in Build-Mode-Messenger (its PLAN.md section 18). Reviewing a milestone needs no Docker, Git or terminal: each milestone gets a permanent link on Azure (`uw-workbench-m1`, `uw-workbench-m2`, …), published on every push to its branch, and earlier milestones keep working at theirs. The README's "Review links" section explains it for the reviewer, with costs. Decisions:

- **One resource group, `uw-workbench-review`,** with its own small PostgreSQL server (one database per milestone, PostGIS switched on), a Basic container registry, a Key Vault, a storage account for documents, and the apps; they run on the Consumption profile in a shared environment (below). A server of its own costs about $16 a month from the first day, because the 12-month free allowance is already used by Build-Mode-Messenger; the owner chose separation over sharing that server.
- **Each app holds two containers:** nginx serving the built web app (`web/Dockerfile.static`) and passing `/api` to the API beside it. It scales to zero and wakes on the next visit. The first start migrates and seeds the synthetic book.
- **Documents go to Blob Storage, reached with the app's own managed identity;** shared-key access is switched off, so no storage key exists. This is the production design in section 7, arriving early. Each milestone has its own folder.
- **The milestone link has the owner's Anthropic key, if one is saved,** and takes in the synthetic sample inbox on its first start, so the review screen opens with documents read by Claude. The test twin never gets the key.
- **Intake resumes on start.** An app that sleeps can be stopped part-way through reading an email; emails left in "received" are worked again on the next start. Every step was already safe to rerun.
- **Sign-in stays the development user picker on the links.** Anyone with a link can act as any synthetic user; the key's spending limit bounds the cost. Proper sign-in arrives in milestone 8.
- **Each build checks its own link:** health with database and storage, then a demo sign-in. It then deploys a throwaway twin, runs the browser tests in `web/e2e` against it and deletes it. On the twin the tests cover sign-in, the queue, the review screen on seeded facts, permissions, and an upload being stored and waiting for a person; document reading is measured by the accuracy report, not there.
- **The Container Apps environment is Build-Mode-Messenger's.** The subscription may hold only one environment, and a second subscription could not be created, so the owner chose to share it. The apps still live in this project's resource group; this project's GitHub identity gets a custom role on Messenger's environment that only reads it and places apps in it. App logs land in Messenger's log workspace. If a second environment becomes possible, rerunning setup creates it and deploy moves each app (its address changes once).
- **GitHub Actions signs in with workload identity federation** and can change only the review resource group, plus place apps in the shared environment. The workflow is skipped until the one-time setup script has been run.

**M1b. Design refresh** (added by the owner on 2026-11-15)

The look of Build-Mode-Messenger (its PLAN.md section 19), brought to the workbench: highly minimal, with Le Corbusier colour used sparingly and a little motion. No change to what any screen does or says.

- **Monochrome by default:** page, panels, text, borders, buttons, links and selections in black, white and greys, with three text shades (primary, secondary, faint) and no bold. Flat surfaces with thin borders, no shadows or gradients; the main action is the one dark button.
- **Colour means "look here", only on an icon, each with its own shape:** an ochre dot when something waits on the reader (an email to resolve, values to review), an ultramarine ring for something in progress (an email being read, a document being extracted), a burnt sienna diamond for something held (no language model configured, a reading not sure enough), a vermilion triangle for something failed. Good news stays grey with a dark tick. Colour is never the only signal: every mark has its shape and words.
- **Motion where something is happening:** three ultramarine dots rise in turn beside work in progress, and new rows ease in; with "reduce motion" set on the device, nothing moves.
- **Light and dark themes,** matching Messenger's palettes (dark is warm charcoal, with the accents retuned to glow). Each person chooses Light, Dark or Match my device; the choice is saved on their account (a `theme` column on the user), so it follows them to any device, as in Messenger.
- **A build check** fails if a screen uses a colour, shadow or gradient outside the theme, an accent outside the shared mark components, bold text, or text below WCAG AA contrast, in either theme.

Done when every screen follows these rules in light and dark at desktop and phone width, the check runs in CI, and before-and-after screenshots of every screen are in `docs/demos/` for the owner's review on the M1b link.

As built (`docs/demos/m1b.md`):
- The palettes and marks are in `web/src/index.css` and `web/src/components/ui/marks.tsx`, the check in `web/src/design-rules.test.ts`. Which mark each status gets is in `web/src/lib/status.ts`: an email being read is in progress; one that needs a person waits on the reader; "no language model", "not read for lack of a model" and "the reading was not sure" are held; a failed reading or check is failed; processed, confirmed and corrected get the tick. Stages, lines and document types are plain grey tags, since they are not calls to look.
- The account setting is `app_user.theme` (`light`, `dark` or `device`, default `device`; migration 0006), read in `GET /api/me` and changed with `PATCH /api/me`. It is a display preference, not a change to any record, so it is not written to the activity log. The browser keeps a copy (`uw-theme`) that `index.html` applies before the first paint.
- One font weight throughout (owner, 2026-11-15: "too many bold fonts; reduce the bold formatting to shade difference to signal hierarchy"). Headings differ by size, labels and secondary lines by shade; the check rejects medium as well as bold.
- Quiet outlines (owner, 2026-11-15, from a picture of the Claude app: "the borders of each box are too obvious"): the page is a warm off-white (charcoal in dark), panels share its colour, and their outlines and dividers are hairlines the check keeps under 1.25:1 against the page. Form fields keep a firmer edge (3:1, WCAG AA) so they can be found.
- Two allowances in the check: the yellow marker over the quoted source text in a document (`--highlight`, a theme token in both palettes, checked for contrast) and documents themselves, which are shown on white paper in both themes, as printed.
- On a phone the sidebar becomes a bar at the top and the account and theme move to the foot of the page; the review screen stacks the document above the values.
- The Messenger repository could not be attached to the session that built this, so the palettes follow this section and Messenger's section 19 as described here, not its `theme.ts` values. Matching them exactly is a token change in `index.css`.

**M2. Clearance and triage**
- Insured and broker matching, duplicate and competing-broker detection, appointed-producer check, sanctions screening against the public OFAC list, completeness check with a drafted email
- Outcome records (bound, lost, withdrawn, declined, with reasons), and a synthetic history of closed submissions with different win rates by broker
- Import of past quote and bind outcomes exported from the carrier's existing system
- Win rates by broker, producer, class, line and account size over the last 24 months by default, with counts, adjusted for small samples
- Versioned appetite rules, winnability from those win rates, priority score with reasons, assignment rules
- Firing rate for each rule, score distribution, and a test run of any rule change against past submissions
- First-draft rules proposed from uploaded guideline documents, for a person to review
- A drafted decline for submissions clearly outside appetite, so brokers get a fast answer
- Ranked work queue and clearance queue

Done when seeded duplicates are caught, every score shows its reasons, the underwriter sees the broker's quoted and bound counts behind the winnability figure, recording new outcomes moves that figure and the ranking, changing an appetite rule reorders the queue, and the scores spread across the bands instead of bunching in one.

**M3. Risk workspace**
- Connectors for free public data: Census geocoding, FEMA flood zones, USGS earthquake hazard, wildfire risk, OSHA inspection history
- Location map and details, loss analytics, guideline checks
- Cited risk summary and question-answering panel

Done when an underwriter can see what the risk is, what is wrong with it and what is missing on one screen, with a source behind every statement.

**M4. Rating integration, quote and referral**
- Rating adapter, field mapping, stored requests and results, the rating simulator for development
- Rating screen: what was sent, the returned premium and breakdown, side-by-side options, underwriter adjustments recorded beside the rater's price
- Indicative price in the work queue, feeding the priority score, where the rater supports it
- Authority limits, referral workflow, decision capture with reason codes on real quotes, feeding the win rates from here on
- Forms library, with rules for which forms and endorsements attach to a quote
- Quote letter as PDF, bind hand-off as JSON with a webhook

Done when a submission goes from email to quote letter end to end, every quoted premium traces to a stored rating result, no premium is ever produced inside the workbench, and a quote above the underwriter's authority cannot be issued without approval.

**M5. Renewals**
- Expiring policies received from the policy admin system (a file or API feed; bound quotes from this workbench count too)
- A renewal opened automatically a set number of days before expiry, with last year's confirmed values carried forward as facts whose source is the expiring policy
- What changed: this year against expiring, for values, exposures and losses; updated loss runs requested from the broker with a drafted email
- The same clearance, triage, review, rating and quote steps, with the renewal rated afresh by the rating system
- Renewals list by expiry date; new business and renewals filterable in the work queue
- Retention and renewal rate change reported

Done when a bound policy produces a renewal ahead of its expiry with nothing re-keyed, the underwriter sees what changed, and the renewal quote traces to a new rating result.

**M6. Portfolio**
- Dashboards: funnel, hit ratio, retention, mix against plan, quoted against rated price, insured value by geography
- Goals (premium, accumulation, rate change) with live progress. Each submission shows its effect on the goals it touches, so a risk that would overshoot a goal reads as out of appetite
- Limits that feed the ranking; portfolio effect shown on the rating screen
- What-if runs of an appetite change against the current book before it is deployed
- Batch re-rating through the rating system; similar-risk lookup

Done when changing a goal reorders the queue and raises a warning at the point of quote.

**M7. Agent**
- An agent that takes a submission or renewal to a decision-ready file, drafts broker emails and proposes quote or decline with reasons
- Autonomy set per task, by line of business and size: inform, recommend, act with override, or act alone. For example, decline what is clearly outside appetite, draft quotes for the mid-range, and escalate anything large. A sampled human audit covers whatever runs alone
- Every agent action checked in code against appetite rules, authority limits, confidence thresholds and premium bounds before anything reaches a broker
- A trace of each agent action: what triggered it, the data and rules used, the result
- Monitoring of throughput, how often underwriters override the agent and why, and consistency
- Always-on checks for concentration building up and for quoted prices drifting below the rated price

Done when the share of test-set files the agent prepares without correction is measured and reported, and tests prove no agent action can exceed the authority of its role.

**M8. Production readiness on Azure**
- Sign-in with Microsoft Entra ID, tenant isolation, secrets in Key Vault, managed identities, handling of personal data, backup
- Deployment to Azure Container Apps with Azure Database for PostgreSQL and Blob Storage, from GitHub Actions
- A model inventory: every AI model and prompt in use, and the rating system version behind each quote, with its owner
- Live connections: the carrier's Microsoft 365 mailboxes through Microsoft Graph (milestone 1 connects a mailbox in a developer tenant, with synthetic email), a policy admin system, the carrier's rating system, paid data providers
- Broker analytics, further lines of business

## 12. Risks

| Risk | Response |
|---|---|
| Extraction errors on messy documents, loss runs above all, since every carrier formats them differently | Labelled test set from the first milestone, evidence check in code, second-pass verification on price-driving fields, human review below a confidence threshold |
| No outcome history for winnability at a new carrier | Import past quote and bind outcomes exported from the carrier's existing system. Show counts beside every rate and pull thin samples toward the book average. Record every outcome and reason from day one, declines included |
| Winnability reinforces itself: brokers ranked low get fewer quotes and never recover | Cap its weight in the priority score, always show the reason, report which brokers are being held down and on how much evidence |
| The built-in extraction is not reliable enough on real documents | It is one provider behind an interface. The internally built, tuned capability takes over a slot by configuration, and both are scored on the same test set first |
| The plugged-in extractor returns values without evidence, or in its own shape | Its wrapping function maps its output to the workbench schema. Values without a page and quote are marked unevidenced and reviewed more closely |
| Appetite rules that do not separate a good risk from a better one. Guidelines usually document the hard declines and little else | Firing rates and score distributions on the rules screen, test runs before a change goes live, a reason captured on every override |
| Cost of commercial data | Free public sources first, behind a connector interface that paid providers can plug into later |
| Regulation of AI in underwriting. The NAIC's 2023 model bulletin expects governance, documentation and human oversight | Premiums only from the carrier's rating system, logged AI outputs with model and prompt versions, underwriter decides, sampled audits for anything automated |
| Synthetic data is cleaner than real submissions | Build noise into the generator: scans, mixed layouts, contradictions between documents. Test on real packages as soon as a carrier provides them |
| Application forms. ACORD forms are copyrighted | The generator produces applications with equivalent fields in its own layout. Real forms are tested when a licensed user supplies them |
| Scope drifting into policy administration or rating | Hold the line at bind hand-off. Every premium comes from the rating system; the simulator stays out of the product |
| The rating system is slow, unavailable, or cannot rate unconfirmed inputs | Retries and a visible waiting state; indicative price is optional; the queue ranks without a price when there is none |
| No real rating system or policy feed to build against yet | An adapter interface agreed first, a simulator behind it, and a file-based expiring-policy feed, so a carrier's systems can be connected without changing the workbench |

## 13. Choices to confirm

These are the defaults this plan assumes. Those marked confirmed were settled by the owner; the rest can still change.

1. **Lines of business:** commercial property and general liability first.
2. **Purpose:** a demonstrable product on synthetic data, structured so a real carrier can be added as a tenant later.
3. **Stack:** Python and FastAPI, React and TypeScript, PostgreSQL, hosted on Azure. Confirmed.
4. **AI provider:** Claude, through the owner's own Anthropic API key for testing. Confirmed.
5. **Name:** "underwriting-workbench" is a placeholder.
6. **Rating:** external only. Confirmed. Still open: which rating system to connect first, and whether it can rate unconfirmed inputs for an indicative price.
7. **Renewals:** in scope. Confirmed. Still open: how expiring policies arrive from the policy admin system, and how many days before expiry a renewal opens.
8. **Extraction:** built in, with a place per slot for the organisation's own tuned capability, which is built separately. For now providers are plain Python functions and that place holds a placeholder. Confirmed.
9. **Winnability:** from the historical share of quotes bound, by broker and other cuts, over 24 months by default. Past outcomes are imported from an export of the existing system. Confirmed. Still open: the layout of that export.
