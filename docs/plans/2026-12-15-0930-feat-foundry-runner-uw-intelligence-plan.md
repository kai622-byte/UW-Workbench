---
title: Microsoft underwriting runner and UW Intelligence releases - Plan
type: feat
date: 2026-12-15
deepened: 2026-12-15
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
origin: docs/plans/enterprise-connectors.md
execution: code
---

# Microsoft underwriting runner and UW Intelligence releases - Plan

## Goal Capsule

- **Objective** — Underwriters can investigate Property and Casualty submissions on a customer’s Microsoft deployment. Operators can separately check which guidance an authorised run could consult offline.
- **Means** — Use the Workbench tool loop and a curated local release (KTD1, KTD4).
- **Authority** — The owner’s pilot scope narrows [the proposal](enterprise-connectors.md) to path A and reference packaging. [Depth contract §17](../contracts/depth.md) governs agent behaviour alongside [the whole-path contract](../contracts/whole-path.md) and [the workbench plan](../plan.md).
- **Execution** — One local branch, scoped commits, no PR or deployment. Hand the evidence and synthetic example to the coordinator. The owner and carrier control any rollout.
- **Stop conditions** — Escalate if a working runner needs a new permission, migration or protected tool. Keep any live reference use behind a separate contract decision.

---

## Product Contract

### Summary

Offer the existing Run action through Foundry GPT. Supply a repeatable offline build and lookup for reviewed excerpts covering all five lines.

### Problem Frame

Selecting Foundry for ordinary tasks currently leaves the agents unavailable. UW Intelligence has research catalogs and draft skills, while the existing lookup accepts a hand-written synthetic file with no release approval process.

### Actors and flows

- A1. A person with `agent:run` starts a review and judges the findings.
- A2. The installation operator selects the model and verifies release identity. Rights holders and the carrier decide what may be distributed and used.
- F1. A1 requests a run. Workbench pins skills and cap, answers model calls, checks evidence and records the ending (R1–R4).
- F2. A2 builds a local release. An offline rehearsal attaches it to a run, checks access and resolves exact topics (R5–R8).

### Requirements

**Runner**

- R1. An explicit runner choice supports both agents on a customer’s GPT deployment without a hosted agent or Anthropic key. Preserve the default Managed Agents path.
- R2. Refuse incompatible routes, missing authentication, unusable pricing or unsupported capabilities without switching providers.
- R3. Recheck current authority and case scope at each tool. Keep approved skills, evidence checks and human decisions under §17 A1–A16.
- R4. Bound spend and duration, prevent duplicate execution, respect cancellation and record outcomes under A11 and A19.

**Reference release**

- R5. Build deterministic packages from curated input with versioned source locators, rights, permitted use, approval evidence, review dates and independent integrity checks.
- R6. Bind a release to a run and tenant. Distinguish disabled, unavailable, denied, stale, invalid, no match and cited results.
- R7. Keep guidance outside the evidence ledger, model traffic, facts, policy and scores. Neither the build nor lookup sends a case to UW Intelligence.
- R8. Supply synthetic examples, operator instructions and the exact contract proposal for future live use. The existing agents work without a release.

### Acceptance Examples

- AE1. Covers R1, R3, R4. A mixed file starts two runs. Each receives its own skill list and returns a checked tool result before completing. A fabricated quote counts for nothing.
- AE2. Covers R2, R4. A missing rate prevents a run. Losing access between turns prevents the next disclosure.
- AE3. Covers R5–R7. A Property run can resolve repairs, a Casualty run can resolve fleet, and neither can cite guidance as a document.
- AE4. Covers R6, R8. Replacing the package mid-run cannot change an earlier pin. An expired release yields no guidance and leaves case review available.

### Scope Boundaries

No new tool, route, grant, external search provider, skill upload, automated decision, rating input or customer infrastructure. No bulk catalog import. A listing alone gives no redistribution rights.

#### Deferred to Follow-Up Work

Live deployment qualification, comparative evaluation on representative cases, release signing and revocation infrastructure, historical reference display and live contract approval remain with the owner and IT. Corporate agents, MCP and hosting from the proposal require separate work.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **Explicit pairing** (R1, R2). Require `AGENT_RUNNER=foundry-gpt`, matching live `MODEL_ROUTE` and web off. This keeps the separate playbook reading on the same route. Use the existing key and deployment settings in `api/app/llm.py`. Limit this pilot to HTTPS Azure v1 resource endpoints.
- KTD2. **Stateless sequence** (R3, R4). Follow [Microsoft’s Responses guide](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/responses) and [v1 reference](https://learn.microsoft.com/en-us/rest/api/aifoundry/azureopenai/responses). Keep `store=false`, replay all ordered output items including encrypted reasoning, then append function results by call ID. Explicitly allow optional schema fields and validate calls locally. Use only `tools.given(False)`. Reject unexpected output and incomplete endings. Require successful skill discovery, standing and an investigative read plus a playbook attempt before a final message can retire earlier findings.
- KTD3. **Local metering** (R4). Require positive bounded operator-supplied USD rates per million input and output tokens. Charge all input at the full rate. Sum exact decimal usage, compare before another request and round up only for cent storage. Allow at most the current request to cross the cap as A11 permits. Unknown usage ends the run with unknown total. Limit turns, calls, output tokens and request time. Disable SDK retries and redirects.
- KTD4. **Curated export** (R5). At private UW Intelligence revision `a7ed88e`, `intelligence/catalog.json` and `intelligence/phase1/knowledge.json` share criteria IDs, line mapping and source dictionaries. Join an explicit reviewed selection to those fields. Package only reviewed wording and its citation, never the whole criterion, draft ZIP or unrelated metadata. Tie the approved selection to the source digest and verify the finished package against a separately trusted digest.
- KTD5. **Offline binding** (R6, R7). Bind the verified identity once at run preparation in the offline harness. Require the same run, active scope, current approval, review date and digest on subsequent reads. Use the existing `ToolContext` checks, without registering a tool or inserting guidance into a prompt. Keep synthetic and rights-cleared material distinguishable.
- KTD6. **Definition identity** (R1, R4). `api/app/models/agent.py` requires a definition on success and three non-null platform fields. For Responses use the actual deployment, v1 protocol number and Azure resource host. Version the Workbench definition separately and exclude these identifiers from Managed Agents operations. Include the host in equality checks to avoid reusing a deployment name on a different resource. Record no remote session ID for stateless requests. Never treat a skipped legacy deletion as successful.

### System-Wide Impact

The API at `api/app/routers/agent.py` commits before scheduling. `work._prepare` may reuse a current definition without calling the runner’s define method, so both paths need the same instructions and schemas. Final status matters because `work._end` retires prior findings only on success. The stored record should identify the route, rates, usage and definition without storing authentication data. Only a new human request retries a stopped run.

### High-Level Technical Design

**Ownership**

```mermaid
flowchart TB
  Person --> Workbench --> Runner
  Runner <--> Responses
  Runner --> Dispatcher --> Evidence
  Workbench --> Audit
  Rehearsal --> Context --> Release
```

**Selection and capability checks**

```mermaid
flowchart TB
  Choice -->|default| Managed
  Choice -->|Foundry| Config{Live GPT and valid settings?}
  Config -->|yes| Web{Web off?}
  Web -->|yes| LocalLoop
  Web -->|no| Refuse
  Config -->|no| Refuse
  Choice -->|unknown| Refuse
```

**Protocol**

```mermaid
sequenceDiagram
  Workbench->>Azure: Instructions, functions, reference and lines
  Azure-->>Workbench: Ordered output and usage
  Workbench->>Tools: Validated call under current user
  Tools-->>Workbench: Checked answer
  Workbench->>Azure: History and matched output
  Azure-->>Workbench: Completion and usage
```

**Lifecycle**

```mermaid
stateDiagram-v2
  [*] --> Working: committed
  Working --> Working: tool transaction
  Working --> Failed: refusal, timeout or interruption
  Working --> Capped: spend reached
  Working --> Finished: completed review
  Working --> Deleted: submission removed
```

**Release data flow**

```mermaid
flowchart LR
  Catalog --> Join
  Selection --> Join --> Package --> Verify --> Pin
  TrustedDigest --> Verify
```

**Lookup decisions**

```mermaid
flowchart TB
  Request --> Access{Run and line allowed?}
  Access -->|no| Denied
  Access -->|yes| Pin{Available and current?}
  Pin -->|no| Reason
  Pin -->|yes| Topic{Exact match?}
  Topic -->|yes| Citation
  Topic -->|no| Miss
```

**Operator interface** — Build takes a catalog and reviewed selection and emits a package with its digest. Verify takes package and expected digest and returns success or a safe reason with nonzero exit. A lookup accepts only line and topic within its bound context.

### Assumptions and risks

- IT supplies a compatible reasoning deployment and conservative rates for its billing terms. Usage-based costs are estimates. A separate playbook reading remains outside the cap per `api/app/agent/tools/playbook.py`.
- Approval records and digest distribution need independent human verification. The local builder can verify consistency, never confer rights.
- Stateless replay resends prior case material to the same endpoint. IT must approve processing geography, retention, filtering and access before deployment.
- A run can disappear or lose authority during a request. Recheck before dispatch, before sending results and on completion. A synchronous call already sent cannot be recalled.

---

## Implementation Units

### U1. Implement the bounded Responses loop

- **Goal** — Translate Foundry responses to Workbench calls and endings.
- **Requirements** — R2–R4, F1. **Dependencies** — Existing Runner and OpenAI SDK.
- **Files** — `api/app/llm.py`, `api/app/agent/foundry.py`, `api/app/agent/runner.py`, `api/tests/test_agent_foundry.py`.
- **Approach** — Apply KTD2 and KTD3 behind the Runner boundary. Keep SDK imports in the model module. Use a local HTTP transport to exercise actual SDK serialization.
- **Test scenarios**
  - Replay reasoning, multiple calls and results in order through completion.
  - Reject malformed arguments, unknown tools and repeated call IDs before duplicate effects.
  - Return a redirect and verify there is no second destination.
  - Stop at the cap, deadline or turn limit. Reject missing usage, content refusal, partial output and an HTTP error without leaking payloads.
- **Verification** — Request bodies and terminal events prove the protocol. This seam cannot establish database permissions or live service compatibility.

### U2. Connect the Run action

- **Goal** — Start and audit both agents through the existing workflow.
- **Requirements** — R1–R4, F1. **Dependencies** — U1.
- **Files** — `api/app/config.py`, `api/app/agent/work.py`, `api/app/agent/definition.py`, `api/app/agent/forgetting.py`, `api/tests/conftest.py`, `api/tests/test_agent_foundry.py`, `api/tests/test_agent_run.py`.
- **Approach** — Follow `api/app/routers/agent.py` commit-before-schedule and `work._answer` transactions. Apply KTD1 and KTD6 to new and reused definitions. Keep checks in `api/app/agent/checks.py`.
- **Test scenarios**
  - Covers AE1. Start a mixed file, read approved skills, return page evidence, check actual findings and inspect stored records.
  - Covers AE2. Deny incompatible settings, web, replay, revoked access and a departed case.
  - Repeat a run under a cached definition, then switch providers without reusing foreign IDs. Retain duplicate-run protection and existing default replays.
  - Lose usage on the second request. Verify the close path does not substitute earlier partial costs for the unknown total.
  - End a run that only produced prose as failed and keep the earlier findings current.
- **Verification** — Database and API tests prove the selection, activity, isolation and evidence paths with local transport only.

### U3. Build and verify reference releases

- **Goal** — Produce reproducible offline packages.
- **Requirements** — R5, R8, F2. **Dependencies** — Existing synthetic reference fixture.
- **Files** — `api/app/agent/package.py`, `api/tests/fixtures/intelligence-demo.json`, `api/tests/fixtures/intelligence-selection.json`, `api/tests/test_intelligence_package.py`.
- **Approach** — Apply KTD4 using strict bounded schemas and deterministic JSON. Provide a module CLI and synthetic source and selection spanning all five lines.
- **Test scenarios**
  - Build twice with identical bytes and verify the expected digest.
  - Reject duplicate topics, unknown source, mismatched line or edition, malformed and oversized input, invalid rights, draft approval and expired review.
- **Verification** — Exercise the CLI on synthetic inputs. No private artifact enters the checkout.

### U4. Rehearse both contexts and document operation

- **Goal** — Demonstrate reference isolation alongside the working runner.
- **Requirements** — R5–R8, F2. **Dependencies** — U2, U3.
- **Files** — `api/app/agent/intelligence.py`, `api/tests/test_intelligence.py`, `api/tests/test_agent_foundry.py`, `.env.example`, `docs/plan.md`, `docs/enterprise-connectors.md`.
- **Approach** — Extend the prior lookup with KTD5. Exercise it from an offline harness at the same run boundary as U2. Describe operator setup, cost and privacy limits, rollback and the proposed §17 amendment.
- **Test scenarios**
  - Covers AE3. Exercise all lines and ensure no disclosure to the provider or evidence ledger.
  - Covers AE4. Change a pin, expire or remove a package, and distinguish each failure from a valid miss.
  - Check inactive actors, wrong tenant, wrong run, line change and an absent release.
- **Verification** — Repeat the documented build, verification and integrated offline rehearsal. Check that the protected registry is unchanged.

---

## Verification Contract

Use this workspace’s PostgreSQL with PostGIS and synthetic fixtures. Run focused pytest for the new suites, existing agent, route and access tests, then `make check` and `git diff --check`. Run the local browser suite against the isolated stack for the existing Run surface. Report failures and limits separately from passing results. No live inference, private catalog ingestion or deployment.

---

## Definition of Done

U1–U4 meet their verification criteria. The proposal and prior baseline remain traceable. Remove abandoned attempts and generated artifacts from the diff. Return local commits, test evidence, remaining approval gates, a plan copy and a synthetic package outside the checkout.
