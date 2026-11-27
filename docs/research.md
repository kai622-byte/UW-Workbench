# Competitive research: three vendors

Second pass, 14 November 2026. It informs the [build plan](plan.md).

**How this was done.** About 40 pages were read directly on the three vendors' websites: every product page, the how-it-works and engineering articles, and recent announcements. They are listed outside the repository. The first pass relied on search excerpts because the sites were blocked; this version replaces it. Every page that failed to load in the first pass has since been read. Two of them now redirect: Vendor B's page for its former risk-operations platform goes to its platform overview, and Vendor C's page for its renewals product goes to its pricing and rating page.

**Limits.** Feature descriptions are the vendors' own. Performance figures are vendor-reported and unverified. Nobody here has used the products, and the only views of their screens are the fragments shown on marketing pages.

## Headline facts

- **Vendor A has dropped its earlier assistant product name**; the product now carries the company's name. It reports fast growth in revenue and customers, and positive cash flow.
- **Vendor B now sells itself as a core system**, built around AI from the start: policy administration, billing and payments, claims, product definition, a portfolio steering console and partner portals. Its old underwriting-platform, submission-triage and rate-price-quote pages redirect to Policy Administration.
- **None of the three calls its product a plain workbench any more.** Each argues that a workbench organises work, while its own product performs the preparation and hands the underwriter a decision-ready file.

## At a glance

| | Vendor A | Vendor B | Vendor C |
|---|---|---|---|
| Describes itself as | AI underwriting platform for insurers | A core system built around AI | Agentic underwriting workbench; pricing and underwriting platform |
| Started from | Reading submissions and researching the risk | Steering underwriting with the portfolio | Actuarial pricing models in Python |
| Modules | Submission ingestion, clearance, triage, risk analysis, rating, quote and bind, portfolio management | Policy administration (includes intake, triage, quoting), billing and payments, claims, product definition, portfolio steering, partner portals | A coordinating agent, a workflow composer, pricing and rules engines, portfolio analytics |
| Relationship to the policy system | Integrates with it; argues that taking up AI need not mean replacing the core system | Replaces it | Sits before it; the policy system remains the system of record |
| Pricing | Embed Excel models, call external raters, or rate natively | Product-level rating, defined together with forms and eligibility | Pricing engines in Python with governed releases |
| Vendor-reported results | Better combined ratio; more premium per underwriter; less time to quote; high appetite compliance | More high-appetite policies bound; higher hit ratio; most referrals automated; far fewer systems | Better loss ratio; faster quote to bind; models built much faster; a large volume of premium on the platform |
| Time to go live, as claimed | Weeks | Months for the first line, less for each one after | Not stated |

## Vendor A

### What each module does

- **Submission ingestion.** Submissions arrive by email auto-forwarding, portal integration or API. Documents are classified and data extracted quickly, with no up-front model training. It claims to handle every format in one workflow, including handwritten notes, messy spreadsheets and complex loss runs. Every output is checked against the document it came from, for consistency across documents, and against confidence thresholds. A customer reported high accuracy in its proof of concept.
- **Clearance.** Four parts: routing and assignment by rules plus live context (line of business, geography, broker relationship, capacity, portfolio constraints); entity resolution that matches a submission to existing accounts and policies, flags broker conflicts and identifies the broker of record; sanctions screening and compliance checks that flag or hold; and configurable control logic for routing, thresholds and escalation paths. It claims near-perfect accuracy on entity resolution.
- **Triage.** A reinforcement-learning model of the likelihood to bind, trained on past outcomes and live workflow signals. Each submission is scored on appetite alignment, guideline compliance, profitability potential and win probability, rolled into one priority score. Portfolio targets by geography, industry and exposure feed the score. Every ranking shows which factors drove it.
- **Risk analysis.** One view combining submission documents, internal data and third-party data, from hazard data to financial indicators. It flags inconsistencies, missing information, adverse media and regulatory issues. The view adapts to the class, coverage and line of business in place of a fixed checklist. Every insight is traceable to its source.
- **Rating.** Inputs are filled in automatically. Models can be embedded Excel workbooks, external engines or native. Quote scenarios are version-controlled. Rating results flow back into triage, so prioritisation reflects how price and terms affect the chance of binding.
- **Quote and bind.** A fully populated quote is generated once a submission clears triage and analysis. A forms library applies the right forms and endorsements by coverage, jurisdiction and risk characteristics. Data flows into quote and binder documents and out to core systems.
- **Portfolio management.** A live view by geography, industry, peril and premium, updated as submissions and renewals move. Appetite changes, growth targets and risk tolerances feed triage, routing and prioritisation directly. The system recommends where to widen or narrow appetite, and adapts scoring and guardrails as the book changes.

### What the screens show

The home page shows a 0–100 score with a band and its reasons: a low score in the worst band (a director in current litigation, layoffs detected, incumbent carrier non-renewing), a middling one in a cautionary band (permits showing recent major remodels, much of the schedule not sprinklered) and a high one in the preferred band (target class, clean driver history, no auto losses in the loss runs). A submissions list tags each account Preferred, Refer or Decline.

### How it works underneath

Vendor A has published more engineering detail than the other two.

- **Extraction and judging agents.** Extraction is a breadth task: thousands of data points per submission. Judging is a depth task: a separate set of models checks a small set of critical fields against the source with more context than the extractor had, cross-referencing documents. The critical fields differ by line of business.
- **Quality is measured statistically.** Samples are stratified by line of business, document type and difficulty. Quality scores are reported with confidence intervals and tracked over time, so a silent regression or a new model's real effect shows up. Vendor A's argument is that manual review cannot scale, and that simple rules can check the form of a value but not its meaning.
- **The control layer around the models.** It routes each task to the right model, tool, rule or person at run time. Deterministic rules enforce authority limits. It keeps the state of each account: what is done, which evidence supports each conclusion, what is unresolved. When a late document arrives, it reworks only the affected parts.
- **Levels of automation.** Five levels, chosen by the complexity of the decision and the cost of getting it wrong: AI decides; AI decides and a person can override; AI recommends; AI informs; a person decides.
- **A lesson about rules.** Configuring a system is the first real test of an insurer's guidelines. Vendor A reports rules that flagged most submissions, rules that almost never fired, and scores that all landed in one narrow band. Hard declines are documented; what makes one in-appetite risk better than another usually is not.

## Vendor B

### The platform today

- **Policy administration.** Submission intake and quoting through servicing and renewals on one policy record. AI ingests and triages against eligibility, appetite and rating criteria, then drafts a quote quickly for the best-fit deals. The underwriter reviews, edits and approves. After bind it handles endorsements (including out-of-sequence ones), renewals, cancellations, reinstatements and premium audits. Statuses, routing rules and approvals are configurable per program, and a customer describes testing rules before deploying them.
- **Portfolio steering console.** Four parts:
  - *Insights*: live premium, loss, retention and mix, filtered by line, program or partner, with reports for reinsurers and capital partners.
  - *Goals*: targets for accumulation, renewal and rate, such as an average rate increase on a line, with each submission's effect on the goal shown.
  - *Rules*: flag, prioritise or decline submissions as they arrive; clear in-appetite risks automatically.
  - *Scoring*: fit, goals, likelihood to bind and urgency.
  
  Existing guidance and strategy documents can be uploaded to generate first-draft objectives and controls. It also monitors deployed models for performance and bias.
- **Product definition.** Rating, forms and eligibility defined together, on one data schema across lines. Definitions are versioned with a full audit history, and a base product takes state-level overrides.

### How triage works

An article of Vendor B's gives the sequence:

1. Decide whether an email is a new submission, part of an ongoing deal or unrelated.
2. Classify each attachment: application, statement of values, loss run.
3. Extract only what is needed to judge eligibility, appetite and likelihood to bind.
4. Check appetite against rules, guidelines, historical underwriting data and the current state of the portfolio.
5. Predict the likelihood to bind from the outcomes of similar past submissions and from the history of dealings between underwriter, broker and account.
6. Put the best first and decline the clearly unsuitable automatically.

### Other details

- **Portfolio-aware appetite.** Vendor B's own example: the goal is a set amount of a certain restaurant class in an area. A workbench reminds the underwriter of the goal. Vendor B shows that most of it is already written, so a large submission that would overshoot it is now out of appetite.
- **Provenance.** Every field carries a source citation and a confidence score, whether it came from an attachment, the open web or a data provider. Users can trace and correct it from anywhere in the workflow. It also separates several submissions that arrive in one email.
- **Workflow composer.** An IT user describes a workflow in plain language, the system proposes a chain of sub-agents, the user reviews each step and publishes it.
- **Missing information.** An agent requests it from the broker and updates the record when the reply arrives.

## Vendor C

### The four parts of the platform

- **A coordinating agent.** One agent that coordinates specialist agents for ingestion, triage, pricing preparation and referral. It works in four ways: straight-through where rules, confidence thresholds and authority allow; pausing for human review; answering ad hoc pricing, appetite and portfolio questions; and always-on monitoring for concentration, loss-ratio drift and adequacy drift. Every action is checked against pricing logic, appetite rules, authority limits, confidence thresholds and premium bounds before anything goes to the broker or is bound. Approvals can be given by email or on a phone. A decision log records every action, model call and data access. It was announced recently, with a limited rollout to customers to follow.
- **A workflow composer.** Links triage, enrichment, appetite, pricing, referral and approval into one governed path, with straight-through steps and review points set per line of business. It handles parallel, forked and merged paths, mid-term adjustments, and composite products. Each workflow exposes, through an API, its status, its state, the actions allowed next and the points where a person is required, so agents can act on it safely.
- **Pricing and rules engines.** Pricing, rating, appetite and authority logic in one governed place, callable by people, workflows, APIs and agents. Logic is built in Python, by low-code configuration, or with an AI assistant, and released through versioned deployment with peer review and automated tests. Excel models are refactored to Python and validated by running both in parallel.
- **Portfolio analytics.** Live performance and rate change, built up from the underlying risks. What-if scenarios test a pricing, appetite or strategy change against the live book before it reaches the workflow. Portfolio signals appear inside underwriting, pricing, referral and renewal screens.

### Features worth noting

- **Indicative pricing at triage.** A price appears in the underwriter's first view of a submission to support early selection. Full pricing is one click away.
- **Appetite as a model.** Appetite rules and guidelines are codified as configurable models, and alternative appetite structures can be tested for their effect on volume, mix and profitability.
- **Declines are data.** Every submission becomes a structured record, the declines included, which are usually lost, so quote and bind ratios can be measured by segment, broker and channel.
- **An underwriting assistant** that stress-tests rates and turns model output into explanations for brokers and auditors.
- **The autonomy slider.** Vendor C's example: let agents fully handle small submissions that clearly fit appetite, prepare drafts for the mid-range, and escalate the largest or anything outside guidelines. It measures agents on throughput, on how often underwriters override them, and on consistency.

### Its view of the category

Vendor C lists five components of a workbench: intake, triage and appetite matching, workflow orchestration, pricing and rating, and portfolio intelligence. It names three capabilities few vendors have in production: agent-led submission-to-quote, continuous underwriting (re-triage when something material changes), and closed-loop feedback from claims and billing. It notes that the NAIC model bulletin on AI has been adopted by more than 20 states, and that an audit record should let anyone reconstruct a decision: data sources, model version, outputs, review actions and overrides.

Its workbench guide describes three generations:

1. **Legacy workbenches** centralise intake, cases and task queues. The price, the appetite check and the judgment still happen elsewhere.
2. **AI-assisted workbenches** read emails, extract data and summarise. Most of that value sits before the decision, and the underwriter still assembles it by hand if pricing and appetite live in other tools.
3. **Agentic workbenches** connect submission data, enrichment, pricing, appetite, authority and audit in one governed process. Routine steps advance on their own and judgment points pause for a person, who remains the underwriter of record.

The same guide adds several specifics:

- Each workflow stage runs in one of three modes: straight-through, human-in-the-loop, or human-over-the-loop. Thresholds are set by stage, line of business, appetite and authority.
- Governance has to shape the workflow from the start: decision logs, escalation triggers, confidence thresholds, a model inventory, human review points and reasoning that can be replayed. Manual overrides are captured as structured data. A declined or deprioritised submission must show a visible reason.
- Underwriters reach the system from several places: a desk agent, an email inbox for forwarded submissions, a laptop for deep review, a phone for an indicative price.
- Adding lines of business should add logic, not screens. The view adapts to the risk: a fast path for a simple submission, deeper checks for a borderline one.
- Its advice to buyers is to ignore feature lists and watch one real submission move from broker email to portfolio review, counting the manual handoffs.

### Pricing references

Vendor C publishes pricing guides by line of business. Two matter for our reference models:

- **Commercial property.** The exposure base is total insured value, which is often stale. The technical price has three layers: attritional, large loss and catastrophe. Construction, occupancy and protection apply as multiplicative factors on a base rate per $100 of value. Sprinkler credits run at roughly 20% on buildings and 10% on contents. Catastrophe load comes from modelled average annual loss and peril scores for wildfire, flood and hail. Some factors act as gates: protection class 10, vacancy beyond 60 days.
- **General liability.** Several exposure bases on one policy: payroll for contractors, area for premises, sales for products. The classification code is the dominant factor, followed by jurisdiction, loss experience (rated separately for premises and operations and for products and completed operations), increased-limit factors and size of risk. High-hazard classes are declined outright. Premium is audited after expiry.

## Where the three have converged

1. **The system prepares; the underwriter judges.** All three run intake, clearance, triage and analysis before a person opens the file.
2. **Evidence on every value.** Vendor A's source-linked evidence, Vendor B's citations and confidence scores, and Vendor C's decision log are the same idea.
3. **The portfolio steers the queue.** All three feed targets and limits into scoring and show the effect of a risk on the book at the point of decision.
4. **Pricing is connected to triage.** Vendor A feeds rating results back into prioritisation, Vendor C shows an indicative price at triage, and Vendor B triages against rating criteria.
5. **Autonomy is configurable, and enforced by rules.** Each lets the carrier set where agents act alone, where they pause and where they escalate. Authority limits are deterministic checks, not instructions to a model.
6. **Rules are owned by the business.** Appetite, guidelines and rate tables are changed by underwriting and pricing staff without engineers, with versions and audit history.

They differ on the policy system. Vendor B has become one. Vendor A and Vendor C stay in front of it.

## What this changes in our plan

Written on 14 November 2026. On 16 November the scope changed: the workbench stops at ready for rating and never rates (plan section 14). Rows marked *superseded* no longer apply.

| Finding | Change |
|---|---|
| Indicative pricing at triage (Vendor C, Vendor A) | *Superseded.* The workbench shows no price; triage uses the appetite guide, a profitability tier and the broker's hit ratio |
| Email handling (Vendor B) | Classify each email as new, follow-up or unrelated; split emails that carry several submissions; attach late documents and rework only what they affect |
| Extraction quality as statistics (Vendor A) | Add sampled, stratified quality measurement with confidence intervals, tracked over time |
| Rules that do not differentiate (Vendor A) | Show how often each rule fires and how scores are distributed; test a rule change on past submissions before it goes live |
| Guidance documents as a starting point (Vendor B) | Draft rules and goals from uploaded guidelines for a person to review |
| Goals with live progress (Vendor B) | Each submission shows its effect on the goals it touches |
| What-if on the live book (Vendor C) | Test appetite changes before deploying them (depth pass). Rate changes are out of scope |
| Allowed next actions (Vendor C) | The workflow API states what may happen next and where a person is required |
| Levels of automation (Vendor A, Vendor C) | Autonomy is set per task, by line and size, with override rate as the main measure |
| Forms logic (Vendor A, Vendor B) | A forms library with rules for which forms attach to a quote |
| Reference pricing factors (Vendor C) | *Superseded.* No pricing models of any kind in the workbench |
| Governance list (Vendor C) | Overrides recorded as data with a reason; a model inventory with versions and owners |
| Fast answers for brokers (Vendor C, Vendor B) | A drafted decline for submissions clearly outside appetite |
| "Watch one submission end to end" (Vendor C) | Adopted as the standing acceptance test for every milestone |

## Sources

The research rests on about 40 public pages on the three vendors' websites, read on 14 November 2026, listed outside the repository.
