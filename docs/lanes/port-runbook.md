# Part `port-runbook`: the first day at work, written down and tried at home

| | |
|---|---|
| Branch | `port-runbook` for the document, `port-runbook-gaps` for any code (Conductor may prefix them with the account's name) |
| Review link | None for Part 1. Part 2 is reviewed on the stack in its workspace |
| Model and effort | Part 1: Fable 5.2, high (an audit and a procedure). Part 2: Opus 5.5, high (code for the gaps the owner approves) |
| Starts after | Part 0 of plan section 12, "Preparing the move to work" |
| Runs beside | `port-hardening` and `port-docs` |
| Cut line | Part 1 ends with the owner choosing the gaps; Part 2 builds only those |
| Agent time | Part 1 about 1.5 hours. Part 2 is not known until the audit; one to two hours is likely |

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes").

This is the "First-day-at-work runbook" of plan section 11, "Background lanes". It was never built.

## Why

Design decision 9 says everything company-specific is data, loaded and not coded. That has only ever been proved by the seed, which loads the invented carrier's data by calling each stage's code. At work a person loads the real appetite guide, the tables and the sets through the screens, on a model route that has never answered this code. The first day should hold no surprise that could have been found at home.

## What the owner will judge

`docs/runbook-first-day.md`: a procedure the owner could follow alone on the first day, each step with who does it, the screen or command, what proves it worked and what to do if it did not. With it, the audit's table: for every kind of company data, whether a person can load it today without the seed. The owner chooses which gaps get code before the move.

## Part 1: the audit and the runbook

**The audit.** For each kind of data below, find the route and the screen that load it, the role that may, and whether it has ever been loaded other than by the seed (`api/app/seed/`, `STEPS`). Try each one on the workspace's stack with the invented files in `synth/uw_synth/inputs/`. Report each as: loads through a screen; loads through a route with no screen; seed only.

- The organisation, its roles and its people, without the synthetic book. `make seed` loads "the organisation, its users and the dataset" together: say whether a workbench can be started with the first and not the last.
- Industry types with their SIC codes.
- The appetite guide: uploaded and drafted by a model, and loaded from a rules file with no model (`/versions/load`); confirmed, submitted, approved.
- The profitability table; the score settings; the targets.
- The endorsement rules and sets.
- The playbook; the skill files of the underwriter agents.
- The development and trend factors, loaded by the pricing actuary.
- The fitted model of the likelihood to bind (`api/app/triage/bind_model.py`, format 1).
- The clearance settings and the tick's settings.
- The outcome history, through the outcome import (`docs/contracts/outcome-import.md`).
- The bureaus' class tables. At home they are not supplied; the owner's licence is personal. Say what the workbench needs and that whose licence covers them at work is the owner's question for the employer.

**The runbook,** in this order:

1. **Before the first day,** at home, the owner's: the employer's statement on ownership; where the repository will live; which coding tools are allowed; the name of the Opus 5.5 deployment on the company's Foundry and the terms it runs under; whether Anthropic's own service, the web search and the public hazard sources may be used.
2. **The copy is whole.** Clone, `make install`, `make check` with the expected counts, the stack up on synthetic data, the browser tests. No model yet.
3. **The model route.** `MODEL_ROUTE=foundry-claude` with the deployment's name, address and key. The list in `docs/lanes/bg-foundry-route.md`, "First run at work", as steps: each thing the first live answer must confirm, and what to do if it does not. Then `make eval-record` on the synthetic set, which gives the accuracy of that route before any real document. **Only synthetic documents go to a model until IT security's approval is written** (plan section 14, open question 6).
4. **The company's data,** in the order the audit shows one depends on another, each with its role. The appetite guide comes first; day one can load it from a rules file with no model.
5. **Real documents.** Where they may be kept (never in the repository, and no recording of one is ever committed); how a person makes the answer key for a first small set; running the accuracy report on them; reading it per field. Say what the evaluation tooling needs in order to read documents from outside the repository, and list it as a gap if it cannot today.
6. **Choosing the ingestion product.** The published shape (`docs/contracts/delivery.md`) checked against a candidate's output; a trial through the delivery route; what to compare with the built-in reader's report (plan section 14, open question 4).
7. **What stays off, and what switches it on:** the underwriter agents (Managed Agents is not offered on Foundry), the web search, the public hazard sources, the settable date, the review links. Then the threat model's open points that are production readiness, in their order, as the work that follows: sign-in with Entra ID first, since until it exists everyone signs in as an invented person.
8. **Carrying on with the coding tools:** where the rules are, how a change is made and checked without Conductor, and who reviews it.

Every step is tried at home where it can be, against a copy made as `port-export` will make it, or against `main` if that part has not merged. A step that cannot be tried at home (the Claude route on Foundry, real documents) says so. Trying the route on the owner's GPT deployment needs the key from Key Vault and the owner's say-so for that run; ask in the first message, and go on without it if the answer is no.

## Part 2: the gaps the owner approves

Each is a small change with tests, reviewed with `/review` and one Codex round. The likeliest, to be confirmed by the audit: a way to start a workbench with an organisation, its roles and named people and none of the synthetic book; a screen where a route has none; the evaluation reading documents from a folder outside the repository. **A gap that needs a new record, column, permission or vocabulary value is not built here:** it is written up as a contract amendment for the owner, and the runbook says the step waits for it.

## Left for later

- Production readiness (plan section 12): sign-in with Entra ID, managed identities, backup, the handling of personal data.
- The second implementation of the agents' loop for Foundry.
- Fitting the likelihood model on real outcomes, and the outcome import from the CRM, whose layout is unknown (open question 5).

## Files

| Owns in this part | What for |
|---|---|
| `docs/runbook-first-day.md` | Part 1 |
| The files of each approved gap, named in the Part 2 report before any code | Part 2 |

Part 1 changes no code. It names `docs/architecture.md` where `port-docs` has merged, and the plan's sections where it has not; `port-rehearsal` checks the links.

## Tests it adds

Part 1: none; the runbook's own steps are the trial, and the report says which were tried and what happened. Part 2: each gap's behaviour as a test, its rows in `api/tests/access/` if it adds a route, and a browser test if it adds a screen.

## Report at the end

Part 1: the audit's table; the steps tried and their results; the gaps, each with what it would take; the questions it found for the employer. Part 2: the local address and what to click for each gap, screenshots, test results, what Codex found, what was not done.
