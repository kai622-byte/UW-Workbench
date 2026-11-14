# Competitive research: Kalepa, Federato, hyperexponential

Researched 14 November 2026 to inform the [build plan](plan.md).

**How to read this.** "Hypoexponential" in the original request is taken to mean hyperexponential (hx). The three vendors' websites could not be opened from the research environment, so everything below comes from search-result excerpts of their product pages, press releases and trade coverage. Feature descriptions are the vendors' own. Performance figures are vendor-reported and unverified. Nothing here is based on hands-on use of the products.

## At a glance

| | Kalepa Copilot | Federato | hyperexponential (hx) |
|---|---|---|---|
| Where it started | Reading the submission and researching the risk | Steering which risks get worked, using the portfolio | Pricing: actuarial models as governed Python code |
| How it describes itself | AI underwriting workbench | "RiskOps": an AI-native platform for the full policy lifecycle. Says it is not a workbench | Pricing and underwriting platform, now an "agentic underwriting workbench" |
| Coverage | Ingestion, clearance, triage, risk analysis, rating, quote and bind, portfolio management | Triage, single-screen workflow, quote and bind, policy administration, billing, claims (August 2026) | Submission ingestion and triage (September 2025), pricing and rating, portfolio intelligence |
| Signature capability | Extracted values validated by document-linked evidence, consistency checks and confidence scores | Appetite and winnability scores; Control Tower turns strategy into guardrails at the point of decision | Python model environment, rate changes without code, batch rating, quote versioning |
| Agent layer | Modular domain agents, with separate "judging" agents that re-check critical fields | Submission Triage agent, Orchestrate (bring your own agents), agentic quoting with written reasoning | AI Agents (2025), Hyperoperator (July 2026): broker email through to a priced, quoted risk |
| How it deploys | Integrates with the customer's core systems | A federated data graph over internal and external sources | As the front end, or headless behind an existing workbench |
| Customers named in press | Munich Re Specialty North America, Bowhead Specialty, Paragon, Bishop Street Underwriters, Merchants Insurance Group, SECURA | QBE, Ascot, Mission, Ledgebrook | Convex, Markel, Beazley, Aviva, Inigo, Conduit Re |
| Vendor-reported results | 58% less time to quote; 30–60% more premium per underwriter | Up to 15% higher hit rate; 94% guideline adherence for agentic quotes in back-testing | 2 points of loss ratio; 50% faster submission to quote |

## Kalepa: Copilot

Kalepa's strength is turning a messy submission into a researched, explained view of the risk.

- **Pipeline.** Seven modules in order: submission ingestion, clearance, triage, risk analysis, rating, quote and bind, portfolio management.
- **Ingestion.** Submissions arrive by forwarded email, portal or API. Documents are classified and data is extracted. Each extracted value is validated three ways: evidence linked to the source document, consistency checks across documents, and a confidence score. Kalepa's blog describes independent "judging" agents that re-check critical fields.
- **Clearance.** Conflict and completeness checks, sanctions screening, and confirmation that the producer is appointed.
- **Triage.** Ranks submissions by likelihood to bind and fit with appetite. Routing, escalation paths and intake rules are configurable per carrier.
- **Risk analysis.** One view of exposures, controls, terms and communications, adapted to the class of business instead of a fixed checklist. It classifies the business (NAICS) and produces a risk score with its reasoning attached, which the underwriter accepts or overrides.
- **Agents.** Modular and domain-specific: intake, document ingestion, exposure analysis, pricing guidance.
- **Integration.** Connected to customers' own systems, for example Paragon's agency management system.

**Worth taking:** provenance as a first-class feature. A value the underwriter cannot trace is a value the underwriter re-keys.

## Federato: RiskOps

Federato's strength is connecting each underwriting decision to the state of the whole book.

- **Positioning.** Federato argues that a workbench organises the work, while RiskOps directs it. It has since expanded past underwriting into policy administration, billing and, in August 2026, claims, all on one "federated context graph".
- **Data graph.** Pulls internal and external data into a single screen. In the QBE case study the platform went live in eight weeks and replaced 14 tools. Data partners named include Planck, Relativity6, HazardHub, Groundspeed and CogniSure.
- **Triage.** Picks submissions out of the underwriter's inbox, scores them on appetite and winnability in real time, and ranks them.
- **Control Tower (October 2025).** Turns strategy documents and underwriting guidance into guardrails. Goals, appetite and prioritisation are embedded in the workflow, and guidance appears beside each decision, based on live portfolio data.
- **Agents.** Submission Triage and Orchestrate became generally available in April 2025. Agentic quoting, launched in October 2025, produces a complete quote in minutes with an explanation of its reasoning. Federato's maturity model ends with AI fully executing deals that clearly fit strategy, with underwriters auditing a random sample.
- **Workflow.** Submission to bind in one place, covering quoting, binding, invoicing and document management, with an auditable activity trail.
- **Company.** Raised a $100 million Series D in November 2025 led by Goldman Sachs Alternatives, taking total funding past $180 million.

**Worth taking:** the queue should be ordered by what the portfolio needs, and the underwriter should see the portfolio effect of a quote before issuing it.

## hyperexponential (hx)

hx's strength is pricing. It began as a pricing platform for specialty insurers and has built outward to the rest of the underwriting journey.

- **Pricing models as code.** Actuaries build and deploy models in a web-based Python environment. The platform handles deployment, version control, audit trails and approval workflows.
- **Rates management.** Pricing teams change parameters and rate tables without changing model code or raising IT tickets.
- **Batch rating.** Reprices a whole portfolio in minutes, for rate-change studies.
- **Governance.** Quote-level versioning, built-in peer review, and underwriting guidelines and authorities held in the platform so one change applies to every model.
- **Workbench.** Submission ingestion, pricing and rating, AI agents and portfolio intelligence in one workspace. Submission data is structured before the underwriter sees it, and pricing runs directly on that data ("pricing-connected triage"). It can also run headless behind another vendor's workbench.
- **Portfolio Intelligence.** A live view of rate adequacy, portfolio performance and trends.
- **Agents.** Hyperoperator, announced in July 2026, takes a broker email to a priced and quoted risk inside the carrier's own models, appetite rules and authority paths. It works through email, Microsoft Teams, Slack and mobile, and is in controlled rollout.
- **A useful definition.** hx draws the line between a workbench (decisions before bind) and a policy admin system (the policy's life after bind). It also separates intake (is the submission complete and valid), clearance (may we work on it) and triage (how it ranks), and warns against merging them into one inbox step.

**Worth taking:** pricing belongs inside the workflow as versioned, testable code, with rate tables that the pricing team controls separately.

## What all three agree on

1. **The pipeline order.** Intake, clearance, triage, enrichment and risk analysis, pricing, quote and bind, then portfolio feedback. McKinsey's June 2026 "underwriting operating system" article describes the same shape in six domains: intake, risk selection, pricing, quote-bind-issue, portfolio management and operational performance.
2. **AI proposes and the underwriter decides.** Every score, extraction and draft quote comes with reasons, and the underwriter can override it. McKinsey's phrase is "machine-first, human-governed", with cases routed by complexity, confidence and required authority.
3. **Agents inside guardrails.** All three launched agent products in 2025–26. In each case the agent acts within the carrier's rules, pricing models and authority limits.
4. **Outcomes feed back.** Bind results, broker behaviour, pricing adequacy and claims are meant to refine the rules and the ranking over time.

## Where they differ, and what this means for our build

| Capability | Strongest example | Our approach |
|---|---|---|
| Document extraction with evidence | Kalepa | Core data primitive from the first milestone |
| Clearance (duplicates, sanctions, appointed producer) | Kalepa | Deterministic checks, own queue |
| Appetite and winnability ranking | Federato | Transparent rules first, learned model once outcome data exists |
| Portfolio guardrails at the point of decision | Federato | Targets feed the ranking; portfolio effect shown on the quote screen |
| Pricing models, rate tables, batch rating | hx | Python model kit, versioned tables, reproducible quotes |
| Headless and API-first | hx | Every screen action is an API call, and agents use the same API |
| Policy admin, billing, claims | Federato | Out of scope. Hand off the bound quote |
| End-to-end agent | hx, Federato | Last milestone, after the deterministic pipeline is trusted |

## Sources

Kalepa
- [Kalepa home page](https://kalepa.com/) and [Risk Analysis](https://kalepa.com/platforms/risk-analysis)
- [The Next Phase of Underwriting Intelligence: Agentic AI](https://www.kalepa.com/resources/agentic-ai-next-phase)
- [Copilot reduces time to quote by 97%](https://www.kalepa.com/resources/copilot-reduces-time-to-quote-by-97)
- [Munich Re Specialty North America deploys Kalepa's Copilot (Coverager)](https://coverager.com/munich-re-specialty-north-america-deploys-kalepas-copilot/)
- [Bishop Street Underwriters partners with Kalepa (FF News)](https://ffnews.com/newsarticle/insurtech/bishop-street-underwriters-partners-with-kalepa-to-power-the-next-generation-of-top-performing-mgas/)
- [Paragon expands use of Copilot (FF News)](https://insurtech.ffnews.com/newsarticle/insurtech/paragon-insurance-expands-use-of-kalepas-copilot-to-four-additional-programs)
- [Merchants Insurance Group selects Copilot (FF News)](https://insurtech.ffnews.com/newsarticle/insurtech/merchants-insurance-group-selects-kalepas-copilot-underwriting-platform-to-power-underwriting-excellence)
- Third-party profiles: [FlowHunt review](https://flowhunt.io/ai-companies/kalepa-ai-powered-underwriting-platform-review), [YesPress profile](https://yespress.io/kalepa.md)

Federato
- [RiskOps platform](https://federato.ai/riskops), [end-to-end workflow](https://federato.ai/platform/end-to-end-workflow), [Control Tower](https://federato.ai/platform/control-tower), [policy administration](https://www.federato.ai/platform/policy-administration)
- [Federato vs. an underwriting workbench](https://www.federato.ai/articles/federato-vs-underwriting-workbench-how-are-they-different)
- [Submission Triage and Orchestrate launch](https://www.federato.ai/articles/submission-triage-orchestrate-agentic-ai-launch)
- [Enterprise-grade agentic AI launch (FF News)](https://ffnews.com/newsarticle/insurtech/federato-launches-the-first-enterprise-grade-agentic-ai-for-the-insurance-industry/) and [Carrier Management coverage](https://www.carriermanagement.com/news/2025/10/30/280877.htm)
- [QBE case study](https://www.casestudies.com/company/federato/case-study/qbe-goes-live-in-8-weeks-with-federato)
- [$100 million Series D (Business Wire)](https://www.businesswire.com/news/home/20251118957886/en/)
- [Federato launches Claims (FinTech Global)](https://fintech.global/2026/08/04/federato-launches-claims-to-close-underwriting-loop/)
- [Ledgebrook joins forces with Federato](https://insurancenewsnet.com/oarticle/ledgebrook-joins-forces-with-federato-to-improve-the-broker-experience-and-attract-top-underwriting-talent)

hyperexponential
- [hx Renew](https://hyperexponential.com/hx-renew), [Underwriting Workbench](https://www.hyperexponential.com/explore/workbench), [hx for actuaries](https://www.hyperexponential.com/solutions/actuaries), [hx for underwriters](https://www.hyperexponential.com/solutions/underwriters)
- [Underwriting workbench guide](https://www.hyperexponential.com/blog/underwriting-workbench) and [what to look for in a workbench](https://www.hyperexponential.com/blog/what-to-look-for-in-commercial-insurance-underwriting-workbench)
- [Submission triage in insurance](https://www.hyperexponential.com/blog/submission-triage-insurance)
- [Triage announcement](https://www.hyperexponential.com/newsroom/hyperexponential-announces-triage-expanding-its-ai-powered-platform-across-the-full-commercial-p-c-underwriting-journey)
- [Hyperoperator announcement](https://www.hyperexponential.com/newsroom/hyperexponential-introduces-hyperoperator) and [Reinsurance News coverage](https://www.reinsurancene.ws/hyperexponential-launches-hyperoperator-to-automate-commercial-pc-underwriting-workflows/)
- [Conduit Re customer story](https://hyperexponential.com/us/customer-stories/conduit-re), [Inigo partnership (Intelligent Insurer)](https://www.intelligentinsurer.com/news/inigo-partners-with-hyperexponential-to-improve-pricing-strategy-31955)

Industry
- [McKinsey: The future underwriting operating system](https://www.mckinsey.com/industries/financial-services/our-insights/insurance-blog/the-future-underwriting-operating-system-from-inbox-to-ai-nerve-center)
- [FurtherAI: underwriting workflow software buyer's guide](https://www.furtherai.com/blog/underwriting-workflow-software)
- [Ping Intel: ACORD forms, loss runs and the unstructured data problem](https://pingintel.com/acord-forms-loss-runs-and-the-unstructured-data-problem/)
