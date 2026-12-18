---
title: Azure Databricks Apps for UW Workbench - Plan
date: 2026-12-15
type: feat
deepened: 2026-12-15
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Azure Databricks Apps for UW Workbench - Plan

## Goal Capsule

- **Objective** — Carrier IT can rehearse installing the workbench and demonstrate that named underwriters can reopen their files after a restart.
- **Means** — An optional Azure Databricks App running the shared browser and API (KTD1).
- **Authority** — The owner's local-only brief governs delivery. `docs/plan.md`, `docs/contracts/whole-path.md` and `docs/contracts/depth.md` govern underwriting, permissions and evidence. The restricted security review on 15 December constrains release.
- **Execution** — One local change set on `kai622-byte/enterprise-connectors` from clean `9984b8bab813b910ef2bae7d34f1b4f24c468001`. The implementer hands over private artifacts. IT owns workspace qualification and any later deployment.
- **Stop conditions** — No publication, cloud mutation, live credentials, paid calls, real data, private corpus, schema amendment or disruption to installed systems. Refuse an unsupported mode and finish independent work.

---

## Product Contract

### Summary

Give operators a reproducible package, separate setup and runtime checks, and proof from a disposable synthetic installation. Keep AI and scheduling independent and off by default.

### Problem Frame

The existing service expects a private gateway socket, user-owned files and a persistent host. A workspace installation needs to authenticate people across the managed proxy and preserve records and originals when compute disappears.

### Actors and key flows

- A1. IT approves a workspace, principals, resource pair, assignments and optional endpoint.
- A2. An enrolled person uses the existing Workbench actions for their roles.
- A3. A job principal runs only approved scheduled work.
- F1. A1 checks permissions, initializes the stores, withdraws migration access and starts the app (R1–R4).
- F2. A2 signs in, uploads a synthetic email and retrieves the original attachment after a restart (R2–R4).
- F3. A2 requests a review or A3 runs a due brief only after the corresponding opt-in (R5–R6).

### Requirements

**Installation and custody**

- R1. Ship a private, repeatable build of the compiled UI and API with explicit platform configuration. Preserve existing deployment modes.
- R2. Verify the named workspace user against an active organisation and role mapping on every protected request. Deny demo and unsupported access.
- R3. Keep operator upgrades separate from least-privilege Lakebase Postgres runtime access with PostGIS, verified TLS and renewable credentials.
- R4. Keep originals in the assigned private Unity Catalog volume through the existing store contract. Refuse a missing half or mismatched pair.

**Optional work**

- R5. Support an approved Databricks serving endpoint for both agent kinds where tool, evidence, usage and cancellation semantics hold. Keep UW Intelligence on its existing scoped offline path.
- R6. Offer opt-in Lakeflow scheduled work where retries and restarts cannot duplicate the day's work.

**Handoff**

- R7. Supply local proof, checksum, setup, rollback, security gaps and workspace checks separately.

### Scope boundaries

Keep rating, rules, role grants, new agent tools and live reference lookup outside this change. No mailbox, public lookups, mail delivery, customer data or approval for hosted use. A new database engine or machine delivery channel would need a separate contract.

### Acceptance examples

- AE1. Covers R2. A colleague presents an enrolled person's Workbench session with their own forwarded identity. The API refuses it.
- AE2. Covers R3–R4. A database resource grants CREATE or the volume has a foreign marker. Serving stops before business writes.
- AE3. Covers R5–R6. An ordinary restart cannot dispatch a model call or start a scheduled run.

---

## Planning Contract

### Assumptions

These are implementation assumptions for IT to validate. Each installation has one organisation, one workspace, dedicated stores, private ingress and a single app replica. Operators can pin names and identifiers outside the distribution and run maintenance from an approved environment. IT can provide dedicated job compute with an isolated Python 3.13 environment. Account assignments, endpoint policy, data retention, grants and ingress need independent review.

### Key Technical Decisions

- KTD1. Use a separate `app.yaml` command and a locked uv project for Python 3.13. The [default Apps Python](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/system-env) is 3.11, below `api/pyproject.toml`. Reuse `api/app/installation/service.py` for same-origin assets and listen on the injected port. Build from committed files with [uv dependencies](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/dependencies).
- KTD2. Resolve the [forwarded OAuth token](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/auth) with [SCIM Me](https://docs.databricks.com/api/scim/v1/me) at the pinned workspace. Bind the verified numeric ID and workspace to the existing external subject and short-lived memory session. Ignore browser identity claims. Require the platform ingress to replace headers and enforce CAN USE. Keep app OAuth separate.
- KTD3. Compare [resource values](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/environment-variables) to independent pins. Use [direct endpoint metadata](https://docs.databricks.com/api/postgres/v1/get-endpoint) and [new database credentials](https://docs.databricks.com/api/postgres/v1/generate-database-credential) per physical connection. Verify role, schema, [PostGIS](https://learn.microsoft.com/en-us/azure/databricks/oltp/projects/extensions), effective grants, revision and organisation. [Automatic CREATE](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/lakebase) must be revoked or avoided through manual provisioning. Exclude transaction pooling. Take a shared maintenance lock plus a separate exclusive server lock on one dedicated, non-reconnecting session. Monitor that same session with bounded probes. Exit the process on loss so background work stops too. Drain before maintenance.
- KTD4. Use [Files 2.0](https://docs.databricks.com/api/files/v2/upload-file) through the workspace host with overwrite disabled. Compare collisions, validate tenant keys and constrain recursive deletion. A marker identifies the dedicated [volume](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/uc-volumes). Reconcile contents separately on restore.
- KTD5. Limit the preview to a pinned external GPT endpoint qualified for [stateless Responses](https://learn.microsoft.com/en-us/azure/databricks/machine-learning/model-serving/query-openai-responses) with explicit storage refusal and encrypted continuation. Pay-per-token models reject the storage parameter. Reuse the Workbench tool loop. Block ordinary model tasks and nested paid playbook calls. Require substantive tool progress and durable evidence before retiring prior findings. Never substitute a provider.
- KTD6. Use a [separate Run as principal](https://learn.microsoft.com/en-us/azure/databricks/jobs/how-to/run-jobs-with-service-principals) for a bounded daily brief job using existing brief code and tick records. [Serverless Python](https://learn.microsoft.com/en-us/azure/databricks/release-notes/serverless/environment-version) cannot be assumed to meet the API minimum. Take the shared maintenance lock and an exclusive transaction lock before reading the local due hour and existing tick for that day. Commit the brief and tick together so a crash permits a retry. Exclude full tick because it includes model tasks.

### High-Level Technical Design

```mermaid
flowchart TB
  Browser --> Proxy --> Workbench
  Workbench --> Me[Workspace identity]
  Workbench --> DB[Lakebase]
  Workbench --> Files[Private volume]
  Workbench -->|optional| GPT[Approved endpoint]
  Operator --> DB
  Operator --> Files
  Job -->|optional| DB
```

- **Login protocol** — forwarded token → current user → scoped account → session → verified user and role on each call.
- **Installation states** — empty → reserved volume → committed schema and accounts → completed pair. A partial pair requires operator reconciliation.
- **Lifecycle** — preflight → maintenance window → install → serve → drain → paired backup before upgrade.
- **Connection decisions** — wrong binding, unexpected authority or lost lease → refuse. New connection → repeat identity and resource checks.
- **Evidence flow** — tool reads → checked quotes → stored record → completion. A failed record leaves earlier evidence in place.
- **Modes** — default → interactive file work only. Model binding → person-started agent. Job configuration → due brief only.
- **Interfaces** — operator commands handle checks and changes. Runtime exposes the existing UI and API. No new business routes.

### System-wide impact and risks

Keep settings isolated before imports that cache dependencies. Preserve existing local and Azure store selection elsewhere. Revocation, released code integrity, mixed-line access, retained transcripts, parser limits, spend and restored deletions remain IT gates under the restricted review. A marker alone cannot prove complete recovery. Never infer production readiness from offline proof.

---

## Implementation Units

### U1. Bind a workspace and a named person

- **Goal and requirements** — R1–R2, F1–F2. Establish platform access before the API sees requests.
- **Dependencies** — Existing installed settings and authentication.
- **Files** — `api/app/databricks/config.py`, `api/app/databricks/workspace.py`, `api/app/databricks/server.py`, `api/app/auth/deps.py`, `api/app/routers/auth.py`, `api/tests/test_databricks.py`.
- **Approach** — Follow KTD1–KTD2 and `api/app/installation/profile.py`. Keep tokens out of logs and reject conflicting or ambiguous headers. Disable sender-key delivery and key issuance because delivery bypasses the user dependency. Exercise both refusals.
- **Test scenarios**
  - Covers AE1. A substituted identity cannot use the issued session.
  - Missing token, disabled user, duplicate headers and wrong workspace all refuse access.
  - Same-origin browser sign-in returns only the assigned rights.
- **Verification** — Transport tests prove local decisions. IT must verify proxy behavior.

### U2. Install and reopen a dedicated pair

- **Goal and requirements** — R3–R4, F1–F2. Separate privileges and preserve originals.
- **Dependencies** — U1.
- **Files** — `api/app/databricks/database.py`, `api/app/databricks/volume.py`, `api/app/databricks/operator.py`, `api/app/db.py`, `api/app/storage.py`, `api/app/installation/stores.py`, `api/tests/test_databricks.py`, `scripts/test-databricks.py`.
- **Approach** — KTD3–KTD4. Reuse existing migrations, role definitions and activity records. Keep account creation explicit and out of restart.
- **Test scenarios**
  - Covers AE2. Refuse elevated runtime, conflicting resources and unknown revisions.
  - A reconnect requests fresh credentials. Terminate the dedicated backend and observe process exit. A concurrent installer or second server must fail.
  - Reject traversal and differing duplicate bytes. Delete only the target prefix across pages.
  - Restart preserves users, original bytes and append-only audit protections.
- **Verification** — Real disposable Postgres with PostGIS tests SQL. Transport doubles cannot qualify Lakebase or volume ACLs.

### U3. Qualify optional reviews and daily briefs

- **Goal and requirements** — R5–R6, F3. Preserve the existing limits at both optional entrypoints.
- **Dependencies** — U1–U2.
- **Files** — `api/app/llm.py`, `api/app/agent/foundry.py`, `api/app/agent/work.py`, `api/app/databricks/job.py`, `api/tests/test_databricks.py`, `scripts/test-databricks.py`.
- **Approach** — KTD5–KTD6. Keep dispatch in Workbench. Use the existing run ledger, permissions, cap, deadline and cancellation checks. Validate the approved skill version and refuse a changed scope. Exercise the no-web tools with malicious or unverified citations. Use a distinct version for a limited file review that reads existing flags only. Omit the paid reading tool from the definition and reject it at dispatch. Never count refused tools as progress.
- **Test scenarios**
  - Covers AE3. Defaults refuse AI and scheduling.
  - Property and Casualty replay valid tools. Missing usage, unknown tools, cancellation or incomplete evidence prevent completion.
  - A concurrent due run cannot enter. Rollback leaves a retry possible. Replaying a committed day adds nothing.
- **Verification** — Compare recorded requests and local changes. Endpoint semantics and Lakeflow execution need IT checks.

### U4. Package and exercise the actual distribution

- **Goal and requirements** — R1–R7. Deliver a private package and evidence.
- **Dependencies** — U1–U3.
- **Files** — `scripts/build-databricks.py`, `infra/databricks/app.yaml`, `infra/databricks/pyproject.toml`, `infra/databricks/uv.lock`, `scripts/test-databricks.py`, `docs/databricks.md`, `docs/plan.md`.
- **Approach** — Follow `scripts/build-install.py`. Use an Apps-specific allowlist separate from operator inputs. Check for rehearsal launchers, demo secrets and setup UI in the output. Document permissions, opt-ins, paired recovery and rollback.
- **Test scenarios**
  - Repeated builds from one revision have the same digest and exclude developer state.
  - Exercise F2 through a real browser against the extracted build with synthetic platform dependencies.
  - Validate manifest and API shapes offline against published contracts.
- **Verification** — Record which behaviors require live qualification alongside the local results.

---

## Verification Contract

Use the repository's `make check` and `make cso` on disposable data. Review the threat model, installed profiles, SDK contracts and release contents. Exercise negative access, store, job and model scenarios alongside packaged Playwright tests. Record failed or unavailable checks first.

---

## Definition of Done

Each unit has the evidence described above or a specific documented limitation with unsupported activation refused. Remove experimental code. Deliver the plan, setup and rollback, private archive and digest, evidence and IT checklist outside the checkout. Record final commit and worktree state.
