# Build plan: underwriting workbench for commercial P&C

Proposal, 14 November 2026. Background: [competitive research](research.md).

## 1. What we are building

A web application that takes a broker's submission from the inbox to a bindable quote. It reads the documents, checks the submission against what is already on the books, ranks it against appetite and portfolio goals, assembles what is known about the risk, prices it and produces the quote. The underwriter decides. The system does the surrounding work and shows its evidence.

Each of the three products studied began with one strong idea and is now building toward the other two:

| Idea | Strongest in | What it means here |
|---|---|---|
| Evidence | Kalepa | Every value the system extracts or infers links to where it came from |
| Portfolio steering | Federato | Every score and warning is computed against the current book and its targets |
| Pricing as code | hyperexponential | Prices come from versioned Python models and rate tables, connected to triage and quoting |

Building from scratch, all three can share one record of the submission from the first day. That shared record is the main design constraint in this plan.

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
| Received | Captures the email and attachments, classifies each document | Nothing |
| Extracted | Pulls named insured, locations, values, exposures, losses and requested coverage into the schema, each value with its evidence | Confirms or corrects low-confidence values |
| Cleared | Matches the insured and broker to existing records; checks for duplicates, a competing broker, sanctions hits and missing documents; drafts the missing-information email | Resolves conflicts, sends the email |
| Triaged | Scores appetite fit, winnability and priority, with reasons; assigns an underwriter | Reorders or reassigns if they disagree |
| In review | Looks up hazard and public data, analyses losses, checks guidelines, writes a cited risk summary | Reviews, asks questions, adds notes |
| Priced | Runs the pricing model on confirmed values; shows the breakdown, alternatives and the effect on the portfolio | Adjusts terms, picks an option |
| Quoted | Checks authority; routes for approval when needed; produces the quote letter | Approves, issues, or declines with a reason |
| Bound | Sends the bound quote to the policy admin system | Records the outcome |

A submission can also end as blocked at clearance, declined, lost or withdrawn. Every ending records a reason, because those reasons are the training data for better ranking later.

Intake, clearance and triage stay separate steps with separate queues. Merging them into one inbox is the failure hyperexponential warns about, and each has a different owner.

## 5. Screens

1. **Work queue.** Ranked list with appetite, winnability and priority, reasons on hover, time-in-stage, filters and saved views.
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
5. **Portfolio.** Funnel from received to bound, hit ratio by broker and class, mix against plan, quoted against technical price, insured value by geography.
6. **Pricing admin.** Model versions, rate tables with change approval, batch re-rating.
7. **Settings.** Appetite rules, guidelines, authority limits, connections, users.

## 6. Design decisions

1. **A fact with provenance is the core record.** Every value has a source (a page and quote in a document, a data provider, or a user), a confidence and a status: proposed, confirmed or overridden. Screens, rules and pricing all read facts. Pricing reads only confirmed facts.
2. **Deterministic core, AI at the edges.** Clearance, rules, authority and pricing are ordinary tested code. Language models read documents, research, summarise, draft and propose. A model never sets a price.
3. **Scores come with reasons.** Appetite, winnability and priority each list the rules or factors behind them. Version 1 is transparent rules and weights. A learned model replaces the weights once there is outcome data to train on.
4. **The portfolio is an input, not a report.** Targets and limits feed the ranking, and the pricing screen shows what a quote would do to the book before it is issued.
5. **Pricing is versioned code plus versioned tables.** A stored quote names the model version, the table version and the exact inputs, so it can be reproduced to the cent.
6. **API first.** Every screen action is an API call. The agent in milestone 6 uses the same API, under the same authority limits as the role it runs for.
7. **A workbench, not a policy system.** It ends at bind with a clean hand-off.
8. **Everything is logged.** One append-only activity log records human and machine actions, including which model and prompt version produced each AI output.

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
| Classify documents | One model call per document | Unknown types go to the intake queue |
| Extract from PDFs | The PDF is sent to the model whole. Output is constrained to the submission schema, and each field carries a page number and a verbatim quote | Code checks that the quote appears on that page before the fact counts as evidenced. A second independent pass re-derives the fields that drive price (named insured, values, dates, loss totals); disagreements go to a person |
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

## 11. Milestones

Each milestone ends with something that can be demonstrated. Milestones 0 to 4 are the minimum useful product. Milestone 5 is what separates it from a document-reading tool.

**M0. Foundations**
- Repository scaffold, Docker Compose, CI
- Core schema and migrations, sign-in with seeded users and roles, activity log
- Synthetic data generator, first version
- Application shell with a work queue over seeded data

Done when one command starts the stack, the queue shows 50 seeded submissions and CI passes.

**M1. Intake and extraction**
- Upload of emails, PDFs and spreadsheets; mailbox polling
- Document classification, extraction with evidence, spreadsheet column mapping, loss-run parsing
- Review screen: document beside fields, click to source, confirm or override
- Labelled test set and per-field accuracy report

Done when a synthetic broker email becomes a structured submission with no manual keying, and accuracy per field is reported in CI. Accuracy targets are set after the first baseline.

**M2. Clearance and triage**
- Insured and broker matching, duplicate and competing-broker detection, appointed-producer check, sanctions screening against the public OFAC list, completeness check with a drafted email
- Versioned appetite rules, winnability heuristic, priority score with reasons, assignment rules
- Ranked work queue and clearance queue

Done when seeded duplicates are caught, every score shows its reasons, and changing an appetite rule reorders the queue.

**M3. Risk workspace**
- Connectors for free public data: Census geocoding, FEMA flood zones, USGS earthquake hazard, wildfire risk, OSHA inspection history
- Location map and details, loss analytics, guideline checks
- Cited risk summary and question-answering panel

Done when an underwriter can see what the risk is, what is wrong with it and what is missing on one screen, with a source behind every statement.

**M4. Pricing, quote and referral**
- Pricing model kit, reference models for property and general liability, rate tables with approval
- Pricing screen with breakdown and side-by-side options
- Authority limits, referral workflow, decision capture with reason codes
- Quote letter as PDF, bind hand-off as JSON with a webhook

Done when a submission goes from email to quote letter end to end, a stored quote reproduces to the cent, and a quote above the underwriter's authority cannot be issued without approval.

**M5. Portfolio**
- Dashboards: funnel, hit ratio, mix against plan, quoted against technical price, insured value by geography
- Targets and limits that feed the ranking; portfolio effect shown on the pricing screen
- Batch re-rating; similar-risk lookup

Done when changing a portfolio target reorders the queue and raises a warning at the point of quote.

**M6. Agent**
- An agent that takes a submission to a decision-ready file, drafts broker emails and proposes quote or decline with reasons
- Autonomy set per class of business: assist, prepare, or act within limits (for example, decline what is clearly outside appetite), with a sampled human audit
- Monitoring of agreement with underwriters and reasons for overrides

Done when the share of test-set files the agent prepares without correction is measured and reported, and tests prove no agent action can exceed the authority of its role.

**M7. Production readiness**
- Single sign-on, tenant isolation, secrets, handling of personal data, backup
- Live connections: Microsoft 365 and Gmail mailboxes, a policy admin system, paid data providers
- Renewals, broker analytics, further lines of business

## 12. Risks

| Risk | Response |
|---|---|
| Extraction errors on messy documents, loss runs above all, since every carrier formats them differently | Labelled test set from the first milestone, evidence check in code, second-pass verification on price-driving fields, human review below a confidence threshold |
| No outcome history to train winnability | Start with transparent rules. Record every outcome and reason from day one |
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
