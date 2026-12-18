# Enterprise connectors

Proposal, 15 December 2026. The [plan](../plan.md#6-design-decisions), [whole-path contract](../contracts/whole-path.md) and [depth contract §17](../contracts/depth.md#17-amendment-the-underwriter-agents-the-owner-23-november-2026) govern what the workbench may do. This proposal leaves those decisions in force.

## What exists

| Component | At the reviewed revision |
| --- | --- |
| UW Intelligence | Main `a7ed88e8f179c58dc5f208f64a141024334c677f` is a research and training library. Its tree has no callable network API, MCP server, deployment definition or approved integration export. `README.md:7–24` describes offline use and marks the Workbench skill ZIP as draft. `intelligence/phase1/README.md:38–52` and `compile.py:11–25,93–109` describe source metadata and compile the structured catalog and offline guide. Shared criteria and stable source IDs coexist with a separate hotel reference. The source directory lists public and commercial references and their limits; a listing conveys no right to redistribute or access them. `intelligence/review.py:61–126` offers local planning and comparison helpers, and `intelligence/verify.py:9–89` tests catalog and draft scope locally. `game/tests/offline.cjs:2–15` exercises a separate training runtime. Phase 1B is a proposed research pilot. The owner’s desired shared capability needs a rights-cleared release. |
| Model tasks | Workbench main [`5f87b1a`](https://github.com/kai622-byte/UW-Workbench/tree/5f87b1a73746d5679f755750eaa19c0d70e7197e) selects Anthropic, Foundry Claude or Foundry GPT for existing model tasks. It checks route-specific inputs and refuses a missing configuration. [Route selection](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/app/llm.py#L794-L855) |
| Agent runs | A person starts a background run. Code selects Property for commercial property, Casualty for the four casualty lines, and both for mixed submissions. The actual runner uses Anthropic Managed Agents and refuses the Foundry routes. The `Runner` protocol is the seam for a second implementation. [Run start](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/app/agent/work.py#L111-L174) · [Runner](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/app/agent/runner.py#L115-L142) · [Platform restriction](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/app/llm.py#L1028-L1047) |
| Controls | The contract fixes the tool list. Tools resolve the caller’s current permissions and tenant, and the run pins its two-person-approved skill version. Skill pages come from Workbench. Findings resolve sources against what that run actually saw. Tests replay run events and check the tool list and access boundaries. [Tool context](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/app/agent/tools/base.py#L41-L77) · [Skill tools](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/app/agent/tools/skills.py#L15-L48) · [Evidence checks](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/app/agent/checks.py#L144-L205) · [Recorded run test](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/tests/test_agent_run.py#L78-L154) |
| Hosting | SQLAlchemy opens the configured PostgreSQL database. The common file store uses a configured Azure Blob container (connection string or managed identity), or a local store for offline work. The review gate and the app’s development user picker are separate. The review deployment script is a reference implementation. [Database](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/app/db.py#L10-L23) · [Document store](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/api/app/storage.py#L104-L126) · [Review app settings](https://github.com/kai622-byte/UW-Workbench/blob/5f87b1a73746d5679f755750eaa19c0d70e7197e/infra/azure/deploy-review.sh#L335-L357) |

## Proposed boundaries

```mermaid
flowchart LR
  User["Underwriter"] --> WB["Workbench workflow and permissions"]
  WB --> P["Property review"]
  WB --> C["Casualty review"]
  P --> R["Selected runner"]
  C --> R
  P --> K["Optional UW Intelligence lookup"]
  C --> K
  K --> B["Pinned reference bundle in tenant"]
  R -->|A. Tool calls| M["Approved model deployment"]
  R -->|B. Scoped task| A["Approved customer agent"]
  A -.->|C. Optional delegated reads| MCP["Allowlisted MCP tools"]
  MCP -.-> WB
  R --> E["Workbench evidence and human review"]
  E --> WB
  WB --> DB["Customer PostgreSQL"]
  WB --> Blob["Customer document store"]
```

- **A. Microsoft-first pilot.** Add a Workbench-owned implementation behind `app/agent/runner.py` for one IT-approved Foundry GPT deployment that supports the required tool calls. Drive the existing dispatch and evidence checking from `app/agent/work.py`. Reuse the approved skills and lifecycle, duplicate-call protection, caps and deadlines. `MODEL_ROUTE` alone selects the existing model client. Runner selection is a separate choice and fails closed. Preserve the case workflow from intake and clearance through triage, risk, human hand-off ready for rating, recorded outcomes and portfolio views. [Microsoft tool calling](https://learn.microsoft.com/en-us/azure/foundry/openai/concepts/programmatic-tool-calling)
- **B. Named corporate agent.** If IT requires it, test one published agent using its supported invocation endpoint. Send a versioned task with a run ID, deadline, bounded excerpts and temporary audience-scoped source references, field policy and approved skill release. Require structured candidate findings with each compared value, period and quote. Resolve those against originals server-side, mark failed citations for review and make retries idempotent. Use the same run and review flow across providers. Deny unauthorized tools and destinations. [Foundry hosted agent endpoints](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/hosted-agents)
- **C. MCP is optional inbound tool access.** Where an approved agent needs to call Workbench, expose a small read-only allowlist through a separate contract review. Verify delegated user, audience, tenant, active case access and purpose on every call. Give a workload identity only its own limited scopes and test delegation separately from unattended jobs. Apply carrier connector policies. [Copilot Studio MCP controls](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-add-components-to-agent)
- **Hosting.** Give IT the same signed release with two installation paths in its subscription and network. Provision dedicated resources or connect approved existing PostgreSQL with PostGIS and Azure Blob. Preflight versions, TLS, network, extensions, permissions and secret references before migration. Separate migration and runtime roles. Prefer managed identities where supported. Map Entra identities to Workbench roles and disable the demo picker in the production profile. Test combined database and document restore, citation re-opening, upgrade rollback and exit export. Defer other database engines to a named requirement. [Bicep existing resources](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/existing-resource)
- **Data flow.** Inventory processing geography, model and agent history, logs, mail, exports, caches and backups for the actual service. Approve web search, public lookups and suggestion email independently. Global Azure-sold model deployments can process data across geographies, and turning off response storage leaves other retention questions to review. Test deletion with cited quotes, run records and backups. [Foundry data handling](https://learn.microsoft.com/en-us/legal/cognitive-services/openai/data-privacy)

## Shared reference lookup

Keep the lookup alongside both agents. A run requests a line and a controlled topic ID. The customer installation holds a local release, so it can look up guidance without network access or a model. No insured names, documents, identifiers or case narrative flow to UW Intelligence. Neither model tasks nor storage go through the lookup.

The proposed release process records ownership and rights for each derived entry, the underlying citation and locator, scope and limits, reviewer and approval date, version, digest and review-by date. The owner and carrier approve redistribution and use. A method used as an agent skill goes through the existing two-person Workbench approval. Operational references remain separate from evidence about a submission and from carrier policy. No criterion is an appetite tier, playbook flag, price, authority threshold or evidence of a case fact. Treat retrieved text as reference data. Case claims still need checked submission sources and human review.

Pin the approved library release and digest beside the provider, instructions and skill version at run start once the contract permits live use. Keep a resolvable citation for the lifetime of each retained finding. Reject revoked, expired or mismatched releases for new lookups. Mark past references superseded when relevant, retain their historical versions per carrier policy and keep case findings subject to existing staleness checks. A missing release leaves the normal review available. A miss means the current release has no entry for the topic.

**First slice.** Default-off local adapter, with an explicit digest, a tenant scope and invented fixtures only. Exercise a read-only boundary with the existing run tool context and line selector, for both agent kinds. Return disabled, unavailable, no match or a cited reference. The pilot adapter adds no tool, route, finding source or endpoint under the present contract. A contract amendment, real release approval, run pinning and evidence/UI decisions precede any live agent exposure. Agent steps for dedicated outside-data gap filling, next-step recommendations and schedule modification remain unavailable.

## Synthetic acceptance and milestones

| Line | Synthetic question for the pilot |
| --- | --- |
| Commercial property | Check whether a roof repair invoice covers the building named in the water loss. |
| General liability | Compare the operations performed at an event with the operations described in the application. |
| Commercial auto | Reconcile the fleet schedule against dispatch records for the same operating period. |
| Workers compensation | Check who employed the temporary crew during the payroll period in question. |
| Excess | Compare the requested layer and underlying limits with the supplied underlying schedule. |

1. Qualify one carrier and named sponsor. Ask what blocked approval, whether a signed image and model endpoint are allowed or a corporate agent is required, and who owns identity, storage and AI data approvals.
2. Use the existing four simulated casualty cases and their answer key (28 expected findings in the earlier pilot baseline), then add a clean control and a property case. Pin the release, permissions, skill and replay inputs. Require every agreed critical issue to be supported by verifiable sources. Compare false alarms, misses, time and cost to the reference runner. Scripted replays measure regression only.
3. Exercise revoked access mid-run, duplicate calls, changed source values, invalid references, interrupted runs and unsupported provider capabilities. Require no unauthorized disclosure, tool use or automated decision. Include the disabled, expired and no-match paths.
4. Have a carrier engineer install, upgrade and restore without a fork, and export data, documents and audit trail. Bring the existing [IT review pack](../review-pack/README.md) with data flows, threat model, model inventory, decisions and supply-chain controls, plus the actual deployment’s SBOM and open issues. The pack describes an earlier snapshot and needs the connector and deployment deltas for this review. A broader representative evaluation and explicit approval precede production use.

## Rehearse the offline lookup

In the isolated workspace, use its configured test PostgreSQL with PostGIS. Run:

```sh
uv run --frozen pytest api/tests/test_intelligence.py
```

The replay harness creates real Property and Casualty runs for one mixed submission and calls `app.agent.intelligence.lookup` with each run’s existing tool context. It exercises all five lines and checks permission, tenant, line and bundle boundaries. It sends no model request. The fixture is `api/tests/fixtures/intelligence-demo.json`.

For an offline harness, set `INTELLIGENCE_DEMO_ENABLED=true`, the exact synthetic tenant UUID in `INTELLIGENCE_DEMO_ORGANISATION_ID`, the absolute JSON path in `INTELLIGENCE_DEMO_BUNDLE` and its reviewed SHA-256 in `INTELLIGENCE_DEMO_BUNDLE_SHA256`. The test sets and restores these itself. The `uw-intelligence-reference-v1` bundle accepts synthetic entries only. Each exact line/topic pair identifies one bounded note with a source, source edition and locator. A successful result carries the release, digest and review-by date alongside the citation. An unreadable, invalid, changed, expired or wrong-tenant bundle returns unavailable. Disabled and no match are separate outcomes. Access outside the run’s permissions or lines is refused.
