# Build plan: underwriting workbench for commercial P&C

Proposal, 14 November 2026, revised after reading the three vendors' sites directly. Background: [competitive research](research.md).

## 1. What we are building

A web application that takes a broker's submission from the inbox to a bindable quote. It reads the documents, checks the submission against what is already on the books, ranks it against appetite and portfolio goals, assembles what is known about the risk, prices it and produces the quote. The underwriter decides. The system does the surrounding work and shows its evidence.

Each of the three products studied began with one strong idea and is now building toward the other two:

| Idea | Strongest in | What it means here |
|---|---|---|
| Evidence | Kalepa | Every value the system extracts or infers links to where it came from |
| Portfolio steering | Federato | Every score and warning is computed against the current book and its targets |
| Pricing as code | hyperexponential | Prices come from versioned Python models and rate tables, connected to triage and quoting |

Building from scratch, all three can share one record of the submission from the first day. That shared record is the main design constraint in this plan.

All three vendors now make the same argument about the category: software that only organises underwriting work is the baseline, and the value is in a system that prepares the decision before a person opens the file. This plan takes that as the target.

This is an original product in the same category. It borrows the ideas above, not any vendor's screens, names or content.

## 2. Scope of the first version

**In scope**

- US commercial lines, new business, sent in by brokers by email.
- Two lines of business: commercial property and general liability. Property brings location data, hazard lookups and accumulation, which is where portfolio steering becomes visible. General liability brings class codes and exposure-based rating. Together they cover the standard submission package: application, statement of values and loss runs.
- The full path from intake to quote, plus referral and authority, a portfolio view and an audit trail.

**Out of scope for now**

- Policy issuance, endorsements, billing and claims. The workbench stops at bind and hands the bound quote to a policy admin system.
- Renewals and a broker portal (milestone 7), personal lines, reinsurance.
- Filed rates for the admitted market. The pricing models shipped here are illustrative. Bureau loss costs are licensed content, and a carrier would bring its own models.

**Data.** Synthetic only until a carrier is involved. A generator produces brokers, insureds and complete submission packages with known correct answers, which also become the test set for extraction (section 9).

## 3. Who uses it

| Role | Main job in the workbench |
|---|---|
| Underwriter | Works the ranked queue, reviews the risk, prices, quotes or declines |
| Underwriting assistant | Resolves intake and clearance exceptions, chases missing information |
| Underwriting manager | Approves referrals, sets appetite and portfolio targets, watches the book |
| Pricing actuary | Maintains pricing models and rate tables, runs rate-change studies |
| Administrator | Users, authority limits, data connections |

## 4. The life of a submission

| Stage | The system does | A person does |
|---|---|---|
| Received | Captures the email and attachments. Decides whether it is a new submission, a follow-up to an existing one or unrelated. Splits an email that carries several submissions. Classifies each document | Nothing |
| Extracted | Pulls named insured, locations, values, exposures, losses and requested coverage into the schema, each value with its evidence | Confirms or corrects low-confidence values |
| Cleared | Matches the insured and broker to existing records; checks for duplicates, a competing broker, sanctions hits and missing documents; drafts the missing-information email | Resolves conflicts, sends the email |
| Triaged | Scores appetite fit, winnability and priority, with reasons; shows an indicative price; assigns an underwriter | Reorders or reassigns if they disagree |
| In review | Looks up hazard and public data, analyses losses, checks guidelines, writes a cited risk summary | Reviews, asks questions, adds notes |
| Priced | Runs the pricing model on confirmed values; shows the breakdown, alternatives and the effect on the portfolio | Adjusts terms, picks an option |
| Quoted | Checks authority; routes for approval when needed; produces the quote letter | Approves, issues, or declines with a reason |
| Bound | Sends the bound quote to the policy admin system | Records the outcome |

A submission can also end as blocked at clearance, declined, lost or withdrawn. Every ending records a reason, because those reasons are the training data for better ranking later.

Documents often arrive late or out of order. A late document attaches to its submission, and the system reworks only the stages it affects.

Intake, clearance and triage stay separate steps with separate queues. Merging them into one inbox is the failure hyperexponential warns about, and each has a different owner.

## 5. Screens

1. **Work queue.** Ranked list. Each row shows a priority score from 0 to 100, a band (prefer, review, refer, decline), the reasons behind it, an indicative price and time in stage. Filters and saved views.
2. **Submission workspace.** The main screen. A header with insured, broker, lines, effective date, stage and scores, then tabs:
   - Overview: summary, red flags, what is missing, suggested next step
   - Documents: the document beside the extracted fields; clicking a field highlights its source
   - Exposures: locations table and map, construction and protection details, liability classes
   - Losses: loss-run table, frequency and severity by year, large losses
   - Risk: hazard and public-data findings, guideline checks, each with a source
   - Pricing: inputs, premium breakdown, side-by-side options
   - Quote: terms, conditions, quote letter, approval status
   - Activity: every change, note and email, in order
   
   An assistant panel answers questions about the file with citations and proposes actions for the user to confirm.
3. **Clearance queue.** Duplicates and conflicts side by side, with one-click resolution.
4. **Referrals.** The approver's inbox: what was asked, why it exceeded authority, approve or send back.
5. **Portfolio.** Goals with live progress, funnel from received to bound, hit ratio by broker and class, mix against plan, quoted against technical price, insured value by geography. A what-if view tests an appetite or rate change against the current book.
6. **Pricing admin.** Model versions, rate tables with change approval, batch re-rating.
7. **Rules and settings.** Appetite rules, guidelines and authority limits. Each rule shows how often it fires, and a change is run against past submissions before it goes live. Also autonomy levels, connections and users.

## 6. Design decisions

1. **A fact with provenance is the core record.** Every value has a source (a page and quote in a document, a data provider, or a user), a confidence and a status: proposed, confirmed or overridden. Screens, rules and pricing all read facts. A quote can be issued only on confirmed facts. An indicative price may use proposed facts and is labelled as indicative.
2. **Deterministic core, AI at the edges.** Clearance, rules, authority and pricing are ordinary tested code. Language models read documents, research, summarise, draft and propose. A model never sets a price.
3. **Scores come with reasons.** Appetite, winnability and priority each list the rules or factors behind them. Version 1 is transparent rules and weights. A learned model replaces the weights once there is outcome data to train on.
4. **The portfolio is an input, not a report.** Targets and limits feed the ranking, and the pricing screen shows what a quote would do to the book before it is issued.
5. **Pricing is versioned code plus versioned tables.** A stored quote names the model version, the table version and the exact inputs, so it can be reproduced to the cent.
6. **API first.** Every screen action is an API call, and every submission reports which actions are allowed next and which need a person. The agent in milestone 6 uses the same API, under the same authority limits as the role it runs for.
7. **A workbench, not a policy system.** It ends at bind with a clean hand-off. Kalepa and hyperexponential both stay in front of the policy system. Only Federato chose to become one.
8. **Everything is logged.** One append-only activity log records human and machine actions, including which model and prompt version produced each AI output. Anyone should be able to reconstruct a decision from it: data used, model version, output, review and override. An override is recorded as data with a reason, and a declined or deprioritised submission always shows why.
9. **Rules are tested before they go live.** Each rule shows how often it fires, and a change is run against past submissions first. Kalepa reports rules that flagged most submissions or almost none, and scores that all fell in one narrow band. Those do not help anyone rank work.
10. **Autonomy is a setting per task.** Each task has a level: inform, recommend, act with override, or act alone. Levels are set by line of business and size, and enforced in code.

## 7. Architecture

```mermaid
flowchart LR
  EM["Broker email, upload, API"] --> ING["Ingest and classify"]
  ING --> EXT["Extract facts with evidence"]
  EXT --> CLR["Clearance"]
  CLR --> TRI["Triage and scoring"]
  TRI --> ENR["Enrichment"]
  PUB["Public and third-party data"] --> ENR
  ENR --> DB[("PostgreSQL")]
  DB <--> API["API"]
  API <--> WEB["Web app"]
  API <--> PRC["Pricing engine"]
  API <--> RUL["Rules: appetite, guidelines, authority"]
  API <--> AGT["AI layer"]
  API --> PAS["Bind hand-off to policy admin"]
```

The pipeline stages on the left run as background jobs. Each stage is idempotent and records its result against the submission, so a failed stage can be retried without redoing the others.

| Layer | Choice | Why |
|---|---|---|
| Web app | React, TypeScript, Vite, TanStack Query and Table, Tailwind with shadcn/ui, PDF.js, MapLibre | Dense, table-heavy internal tool; needs a document viewer and a map |
| API | Python, FastAPI, Pydantic, SQLAlchemy, Alembic | Pricing models and document work are Python; one language for actuaries and engineers |
| Database | PostgreSQL with PostGIS | Relational core; geography for accumulation |
| Files | S3-compatible object storage (MinIO in development) | Original documents are kept unchanged |
| Background jobs | A Postgres-backed queue (Procrastinate) | No extra infrastructure. Revisit a workflow engine such as Temporal only if long-running flows demand it |
| AI | Claude through the Anthropic Python SDK | Section 9 |
| Sign-in | OpenID Connect, roles, authority limits | Standard for carrier IT |
| Delivery | Docker Compose locally, GitHub Actions for tests, containers in production | Cloud-neutral |

Proposed repository layout:

```
api/        FastAPI service, database models, pipeline stages, rules
web/        React application
pricing/    Pricing model kit and reference models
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
| Submission | Lines requested, effective date, stage, assigned underwriter, originating email |
| Document | Stored file, type, page text |
| Fact | Field, value, source, confidence, status |
| Location, building | Address, coordinates, construction, occupancy, protection, values |
| Liability exposure | Class code, exposure basis and amount |
| Loss | Policy year, claim, paid, reserved, status |
| Enrichment result | Provider, response, date retrieved |
| Score | Kind, value, reasons, rule version |
| Rule set | Appetite, guideline and authority rules, versioned |
| Pricing model, rate table | Versions, approval state |
| Quote | Version, inputs snapshot, model and table versions, breakdown, terms |
| Referral | Reason, approver, decision |
| Decision | Quote, decline, lost or withdrawn, with reason code |
| Portfolio target | Limit or goal by class, geography or broker |
| Activity event | Who or what did what, when, to which record |

## 9. AI layer

| Step | Approach | Safeguard |
|---|---|---|
| Read the email | One model call decides whether it is a new submission, a follow-up or unrelated, and whether it carries more than one submission | Uncertain emails go to the intake queue. Nothing is dropped silently |
| Classify documents | One model call per document | Unknown types go to the intake queue |
| Extract from PDFs | The PDF is sent to the model whole. Output is constrained to the submission schema, and each field carries a page number and a verbatim quote | Code checks that the quote appears on that page and that values agree across documents. An independent judging pass, given more context than the extractor, re-checks the fields that matter most for the line of business (named insured, values, dates, loss totals). Disagreements go to a person |
| Draft rules from guidelines | A model reads uploaded guideline documents and proposes rules and goals | Nothing takes effect until a person approves it and its test run looks sensible |
| Extract from spreadsheets | Code reads the cells. The model only maps the broker's column headings to the schema | Numbers are never retyped by a model |
| Risk summary and questions | Model calls with citations switched on, so each sentence links to its passage | Statements without a citation are marked as such |
| Research | A tool-using model with access to the enrichment connectors and web search | Sources shown; findings stored as proposed facts |
| End-to-end agent (milestone 6) | The SDK's tool runner, with the workbench API as its tools | Approval hooks on every action that changes state; authority enforced by the API, not the prompt |

Notes for implementation:

- Model: `claude-opus-5-5` for every step to begin with. Whether a cheaper model or lower effort holds quality on a given step is decided later from eval results and measured cost.
- The API's built-in citations cannot be combined with schema-constrained output. That is why extraction carries evidence inside the schema and verifies it in code, while free-text summaries use built-in citations.
- PDFs up to 32 MB and 600 pages can be sent in a single request. Larger packages are split by document.
- The instructions, schema and guidelines form a stable prefix that is cached across calls. Test runs and backfills go through the batch interface at half price.
- **Evals come first.** The synthetic generator knows the right answer for every field it writes. Milestone 1 ships a labelled set and reports accuracy per field on every change to a prompt or model.
- **Quality is also measured in use.** A sample of live submissions, stratified by line of business, document type and difficulty, is judged continuously. Results are reported with confidence intervals and tracked over time. That is how a silent regression, or the real effect of a new model, becomes visible.

## 10. Pricing engine

A pricing model is a Python class with typed inputs and a typed, itemised result. Rate tables are data, versioned separately, so the pricing team can change a factor without a code release. A sketch of the shape:

```python
class CommercialProperty(PricingModel):
    id = "commercial_property"

    class Inputs(BaseModel):
        locations: list[Location]      # built from confirmed facts only
        deductible: Decimal
        limit: Decimal

    def price(self, x: Inputs, tables: RateTables) -> Breakdown:
        lines = [
            Line(f"Base, {loc.address}",
                 loc.insured_value / 100
                 * tables.lookup("base_rate", loc.construction, loc.protection_class))
            for loc in x.locations
        ]
        lines.append(Line("Deductible credit", tables.lookup("deductible_factor", x.deductible)))
        return Breakdown(lines)
```

The engine provides:

- **Reproducibility.** A quote stores the model's git commit, the table version and the inputs. Re-running it returns the same premium.
- **Options.** Several limit and deductible combinations priced side by side.
- **Technical against quoted price.** The model's price is kept beside the price the underwriter charged, which is what rate-adequacy reporting needs.
- **Table changes with approval.** Edit, review, approve, effective date.
- **Batch rating.** Re-price the in-force book or the open pipeline against a proposed table.
- **Testing.** Each model has example cases with expected premiums that run in CI.
- **Indicative pricing.** The same model runs at triage on unconfirmed values, so the queue shows an early price and the ranking can use it.
- **External raters.** An adapter lets a carrier call an existing rater or spreadsheet model in place of a native one. This comes after the first version.

The two reference models follow the factor structure in hyperexponential's public pricing guides:

- **Commercial property.** A base rate per $100 of insured value, multiplied by factors for construction, occupancy and protection. Then a sprinkler credit, a catastrophe load from peril scores, a deductible credit and an adjustment for loss experience. Protection class 10 and long vacancy act as gates, not factors.
- **General liability.** Classification code and exposure base (payroll, sales or area), then territory, increased-limit factors and loss experience. Premises and operations is rated separately from products and completed operations. High-hazard classes are declined outright.

## 11. Milestones

Each milestone ends with something that can be demonstrated. Milestones 0 to 4 are the minimum useful product. Milestone 5 is what separates it from a document-reading tool.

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
- **Seeded submissions stop at "in review".** Later stages need quotes and decisions, which arrive in milestone 4.
- **Three actions so far:** assign, assign to me, and add a note. Each is checked against the caller's role in the API and reported in the submission's allowed actions.
- **Liability class codes are our own** (`GL-nnnn`). Bureau classification codes are licensed content, like bureau loss costs.
- **Object storage image.** The official MinIO image is no longer published, so Docker Compose uses the community build (`pgsty/minio`). The API speaks only the S3 protocol, so any compatible store works.
- **Activity log is append-only in the database**, by trigger, and a submission with history cannot be deleted. Removing a tenant's data in milestone 7 will need a deliberate, logged path.

**M1. Intake and extraction**
- Upload of emails, PDFs and spreadsheets; mailbox polling
- Email reading: new submission, follow-up or unrelated; splitting of emails that carry several submissions; late documents attach and rework only the affected stages
- Document classification, extraction with evidence, spreadsheet column mapping, loss-run parsing
- Cross-document consistency checks and the judging pass on critical fields
- Review screen: document beside fields, click to source, confirm or override
- Labelled test set and per-field accuracy report

Done when a synthetic broker email becomes a structured submission with no manual keying, and accuracy per field is reported in CI. Accuracy targets are set after the first baseline.

**M2. Clearance and triage**
- Insured and broker matching, duplicate and competing-broker detection, appointed-producer check, sanctions screening against the public OFAC list, completeness check with a drafted email
- Versioned appetite rules, winnability heuristic, priority score with reasons, assignment rules
- Firing rate for each rule, score distribution, and a test run of any rule change against past submissions
- First-draft rules proposed from uploaded guideline documents, for a person to review
- A drafted decline for submissions clearly outside appetite, so brokers get a fast answer
- Ranked work queue and clearance queue

Done when seeded duplicates are caught, every score shows its reasons, changing an appetite rule reorders the queue, and the scores spread across the bands instead of bunching in one.

**M3. Risk workspace**
- Connectors for free public data: Census geocoding, FEMA flood zones, USGS earthquake hazard, wildfire risk, OSHA inspection history
- Location map and details, loss analytics, guideline checks
- Cited risk summary and question-answering panel

Done when an underwriter can see what the risk is, what is wrong with it and what is missing on one screen, with a source behind every statement.

**M4. Pricing, quote and referral**
- Pricing model kit, reference models for property and general liability, rate tables with approval
- Pricing screen with breakdown and side-by-side options
- Indicative price in the work queue, feeding the priority score
- Authority limits, referral workflow, decision capture with reason codes
- Forms library, with rules for which forms and endorsements attach to a quote
- Quote letter as PDF, bind hand-off as JSON with a webhook

Done when a submission goes from email to quote letter end to end, a stored quote reproduces to the cent, and a quote above the underwriter's authority cannot be issued without approval.

**M5. Portfolio**
- Dashboards: funnel, hit ratio, mix against plan, quoted against technical price, insured value by geography
- Goals (premium, accumulation, rate change) with live progress. Each submission shows its effect on the goals it touches, so a risk that would overshoot a goal reads as out of appetite
- Limits that feed the ranking; portfolio effect shown on the pricing screen
- What-if runs of an appetite or rate change against the current book before it is deployed
- Batch re-rating; similar-risk lookup

Done when changing a goal reorders the queue and raises a warning at the point of quote.

**M6. Agent**
- An agent that takes a submission to a decision-ready file, drafts broker emails and proposes quote or decline with reasons
- Autonomy set per task, by line of business and size: inform, recommend, act with override, or act alone. For example, decline what is clearly outside appetite, draft quotes for the mid-range, and escalate anything large. A sampled human audit covers whatever runs alone
- Every agent action checked in code against appetite rules, authority limits, confidence thresholds and premium bounds before anything reaches a broker
- A trace of each agent action: what triggered it, the data and rules used, the result
- Monitoring of throughput, how often underwriters override the agent and why, and consistency
- Always-on checks for concentration building up and for quoted prices drifting below technical price

Done when the share of test-set files the agent prepares without correction is measured and reported, and tests prove no agent action can exceed the authority of its role.

**M7. Production readiness**
- Single sign-on, tenant isolation, secrets, handling of personal data, backup
- A model inventory: every AI model, prompt and pricing model in use, with its version and owner
- Live connections: Microsoft 365 and Gmail mailboxes, a policy admin system, paid data providers
- Renewals, broker analytics, further lines of business

## 12. Risks

| Risk | Response |
|---|---|
| Extraction errors on messy documents, loss runs above all, since every carrier formats them differently | Labelled test set from the first milestone, evidence check in code, second-pass verification on price-driving fields, human review below a confidence threshold |
| No outcome history to train winnability | Start with transparent rules. Record every outcome and reason from day one, declines included |
| Appetite rules that do not separate a good risk from a better one. Guidelines usually document the hard declines and little else | Firing rates and score distributions on the rules screen, test runs before a change goes live, a reason captured on every override |
| Cost of commercial data | Free public sources first, behind a connector interface that paid providers can plug into later |
| Regulation of AI in underwriting. The NAIC's 2023 model bulletin expects governance, documentation and human oversight | Deterministic pricing, logged AI outputs with model and prompt versions, underwriter decides, sampled audits for anything automated |
| Synthetic data is cleaner than real submissions | Build noise into the generator: scans, mixed layouts, contradictions between documents. Test on real packages as soon as a carrier provides them |
| Application forms. ACORD forms are copyrighted | The generator produces applications with equivalent fields in its own layout. Real forms are tested when a licensed user supplies them |
| Scope drifting into policy administration | Hold the line at bind hand-off |

## 13. Choices to confirm

These are the defaults this plan assumes. Any of them can change before M0 starts.

1. **Lines of business:** commercial property and general liability first.
2. **Purpose:** a demonstrable product on synthetic data, structured so a real carrier can be added as a tenant later.
3. **Stack:** Python and FastAPI, React and TypeScript, PostgreSQL.
4. **AI provider:** Claude.
5. **Name:** "underwriting-workbench" is a placeholder.
