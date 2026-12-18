---
title: Customer installation and setup wizard - Plan
type: feat
date: 2026-12-15
deepened: 2026-12-15
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
origin: docs/plans/enterprise-connectors.md
execution: code
---

# Customer installation and setup wizard - Plan

## Goal Capsule

- **Objective** — Customer IT can install Workbench once, verify who receives submission data and give underwriters browser access without maintaining a fork.
- **Means** — A private archive, a temporary installer and a single customer service (KTD1–KTD4).
- **Authority** — The owner's installation request scopes [the proposal](enterprise-connectors.md). [The project plan](../plan.md), [whole-path contract](../contracts/whole-path.md) and [connector guide](../enterprise-connectors.md) govern workflow, permissions and agent boundaries.
- **Execution** — One writer on the existing connector branch, local commits only. The coordinator receives the evidence. Owner and customer control signing and release.
- **Stop conditions** — Escalate a required change to data or permission contracts. Stop before live credentials, customer data, cloud changes, publication or interfering with the separate frozen review.

---

## Product Contract

### Summary

Ship the browser application with a first-run wizard that produces a configuration the operator can inspect and use. Support a private rehearsal and a customer installation on approved infrastructure.

### Problem Frame

The existing images start a development server and seed a demonstration book. The review gate still lets a visitor select a demo role. Those paths give IT no safe way to install an empty organisation or verify the destinations used by every process.

### Actors and Key Flows

- A1. An installer controls the host, protected configuration and service startup.
- A2. A mapped employee signs in to the existing application with the rights of their account.
- F1. A1 checks the archive, unlocks setup, chooses resources, checks settings, edits and saves a reviewed profile (R1–R5).
- F2. A1 supplies secret references, checks access, initialises once and starts the service. A2 opens the queue. A1 checks persistence after restart (R6–R9).

### Requirements

**Distribution and choices**

- R1. A versioned private archive includes verified deployable assets, locked dependencies, manifest, checksum and instructions to install independently of this checkout.
- R2. Keep private records, supplied content, credentials, debug files and environment state out of the distribution.
- R3. Only the installer can configure the service before its database exists. Close setup after export or expiry.
- R4. Offer keyboard navigation, visible progress, field corrections, back and edit, validation and a plain-language destination review before explicit export.
- R5. Retain a redacted summary and explain the difference between checked settings, reachable resources and unverified services. Keep secrets out of browser storage, URLs, exports, logs and evidence.

**Runtime and operation**

- R6. Support fresh isolated stores for synthetic rehearsal and dedicated customer PostgreSQL with PostGIS and Azure Blob. Refuse unsafe targets before migration.
- R7. Bootstrap separate administration and underwriting accounts without demo access, automatic business data or changed permissions.
- R8. Use the same resolved settings for API, background work and optional scheduled work. Disable AI, polling, live lookups, mail, telemetry and automatic replay by default.
- R9. Allow an explicit customer Foundry GPT deployment and compatible runner with no fallback. Offer optional offline UW Intelligence verification only.
- R10. Document prerequisites, stop, repeat installation, paired backup and restore, upgrade, rollback and production gates. Preserve existing development and demo operation.

### Acceptance Examples

- AE1. Covers R3–R5. After a host typo, the installer can correct it and review again. An expired or reused setup session cannot write.
- AE2. Covers R6–R8. Starting twice preserves a synthetic document and named user's changes. No sample book or unintended service call appears.
- AE3. Covers R8–R9. An unapproved endpoint, missing key or mismatched package digest fails the requested check without selecting another service.

### Scope Boundaries

The owner requests a working private installation. The existing development image would introduce seeding, so reuse its dependency inputs and build a separate entry point. Keep the original runner, package compiler and evidence rules. Corporate agents, MCP, rating, new permissions, live reference access and real submissions remain outside this change. Avoid a second installer for desktop users because only the host needs setup.

#### Deferred to Follow-Up Work

Customer IT must qualify its gateway, geography, retention, disaster recovery, least privilege and deployment before production. The owner controls redistribution rights, independent security review and signing. A future customer may request automated cloud provisioning.

---

## Planning Contract

### Assumptions

A dedicated POSIX account can run Python 3.13 with uv and reach approved dependency sources. A local PostgreSQL installation with PostGIS can run a private cluster. For the managed profile IT supplies dedicated empty resources, trusted CA material, separate database roles, a managed identity and an authenticating reverse proxy. The operator can run setup locally or through a protected loopback tunnel. Tests will establish exact tool availability.

### Key Technical Decisions

- KTD1. **Use a clean build tree.** Select committed runtime files and compile the web application from locked inputs. Exclude seed entry points, recordings, workbooks, private inputs, tests and review deployment assets. Keep only the synthetic dependency required at runtime. Separate static setup assets from the application.
- KTD2. **Run setup outside the app.** Bind to numeric loopback, require a short-lived random capability from an owner-only file, check Host and exact Origin on writes and accept only bounded JSON. Follow [OWASP's custom header guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html). Keep the capability in memory and consume it with exclusive export. No credential entry for downstream services.
- KTD3. **Resolve a closed profile.** Use typed validation again at every command. Derive addresses from constrained names, load secrets from fixed private files, discard inherited environment and dotenv defaults. A summary projects only reviewed fields. Reuse the Foundry validator and package verifier in the API. Distinguish local verification from live checks.
- KTD4. **Bind each request to a person.** The customer gateway alone can reach a private Unix socket. It validates issuer, audience, actor and user, strips caller headers and supplies immutable tenant and object IDs per [Microsoft guidance](https://learn.microsoft.com/en-us/entra/identity-platform/claims-validation). Map to User.external_subject and recheck the session against that identity. Use an expiring one-use proof per synthetic account in rehearsal. Avoid trusting forwarded headers on a local TCP port because another process could send them. Keep installed tokens in memory.
- KTD5. **Own the store pair.** Use a private Unix socket for a fresh rehearsal cluster and [verify-full](https://www.postgresql.org/docs/16/libpq-ssl.html) for managed PostgreSQL. Check PostGIS, roles and container before change. Match a stable installation identity to both stores, reject unrelated data and serialize initialisation. Migrate with Alembic and bootstrap in a transaction. Give runtime only required access. Never reset. Bind the organisation UUID to an exclusive document marker before migration. If interrupted, resume only a matching initialisation with an empty database or a complete known schema and matching tenant. After bootstrap record completion outside SQL. A completed pair can never re-enter fresh setup, even if the database appears empty. A missing marker on a populated installation requires paired restore.
- KTD6. **Use the existing worker model.** Serve built assets and API together with one worker. Respect connection limits and task pools in api/app/config.py. Use the existing tick with its due check only on explicit opt-in. Require a separate operator action for scheduling. Keep provider calls out of setup, startup and checks.

### High-Level Technical Design

**Components**

```mermaid
flowchart TB
  Browser --> Gateway --> Socket --> Workbench
  Workbench --> PostgreSQL
  Workbench --> Blob
  Workbench -->|opt in| Foundry
  Tick --> PostgreSQL
```

**Setup protocol**

```mermaid
sequenceDiagram
  Operator->>Setup: Launch privately
  Operator->>Setup: Authenticate and validate draft
  Setup-->>Operator: Destinations and limits
  Operator->>Setup: Confirm export
  Setup->>Profile: Exclusive write
  Setup-->>Operator: Close access
```

**Service lifecycle**

```mermaid
stateDiagram-v2
  [*] --> Configured
  Configured --> Checked
  Checked --> Initialised
  Initialised --> Running
  Running --> Stopped
  Stopped --> Checked
```

**Initialisation decisions**

```mermaid
flowchart TB
  Check{Valid profile and access?} -->|no| Refuse
  Check -->|yes| Empty{Fresh pair?}
  Empty -->|yes| Initialise
  Empty -->|no| Own{Matching installation?}
  Own -->|no| Refuse
  Own -->|yes| Verify{Schema compatible?}
  Verify -->|yes| Preserve
  Verify -->|no| Refuse
```

**Configuration flow**

```mermaid
flowchart TB
  Draft --> Validation --> Profile --> Resolver
  Files[Private files] --> Resolver
  Resolver --> API
  Resolver --> Job
  Profile --> Summary
```

**Mode choices**

| Setting | Rehearsal | Customer |
| --- | --- | --- |
| Database | Private cluster | Dedicated database |
| Originals | Local folder | Existing private container |
| Identity | Synthetic | Gateway |
| AI | Off | Off or Foundry GPT |
| Reference | Offline check | Offline check |

**Command boundary**

```mermaid
flowchart TB
  Operator --> Setup
  Operator --> Summary
  Operator --> Preflight
  Operator --> Initialise
  Operator --> Serve
  Operator --> Tick
```

### System-Wide Impact and Risks

The login form currently calls dev-users directly and the client caches tokens in local storage. The installed UI needs a separate sign-in path. The existing API lifespan tries to create a container and reaps interrupted agent work, so check storage first and prevent two service instances. The review script schedules mailbox and brief jobs separately. Exclude its credentials and job defaults. A lost store or interrupted upgrade must stop before serving partial state. Use KTD5 for partial setup. The health route in `api/app/main.py` derives its top-level status from SQL alone. Check storage separately, including write-once access during initialisation. Keep operator actions out of the agent tool set. A missing AgentSettings row would default web search on. Insert it explicitly.

---

## Implementation Units

### U1. Resolve destinations and worker settings

- **Goal** — Give every command one validated profile.
- **Requirements** — R5, R8, R9.
- **Dependencies** — None.
- **Files** — `api/app/installation/profile.py`, `api/app/config.py`, `api/tests/test_installation.py`.
- **Approach** — Apply KTD3 and KTD6. Mirror `api/app/agent/package.py` verification and `docs/enterprise-connectors.md` requirements.
- **Test scenarios** — Profile tests check resolution without contacting services.
  1. Poison inherited settings and verify no key, mail, live list or sample option survives.
  2. Covers AE3. Reject alternate hosts, bad rates and mismatched bytes.
  3. Check an authorised synthetic configuration resolves the chosen host, runner, effort, rates, pools and job flag without printing secrets.
- **Verification** — Identical reviewed destinations across entry points.

### U2. Keep setup private and accessible

- **Goal** — Complete F1 from a clean extraction.
- **Requirements** — R3–R5, R9.
- **Dependencies** — U1.
- **Files** — `api/app/installation/wizard.py`, `web/setup.html`, `web/src/setup.tsx`, `api/tests/test_installation.py`, `scripts/install-browser.mjs`.
- **Approach** — Implement KTD2 with the existing theme, buttons, marks and labelled form controls. Show job behaviour, what may leave and exact storage destinations. Bind export to the validated review.
- **Test scenarios** — Request tests cover authorisation. Browser checks cover navigation.
  1. Covers AE1. Correct a field by keyboard and edit after review.
  2. Reject wrong origin, host, code, stale review and second save.
  3. Inspect storage and exported JSON for leakage.
- **Verification** — Saved profile works without an application database. No privileged listener remains.

### U3. Bootstrap people and sign in

- **Goal** — Admit only mapped active users to F2.
- **Requirements** — R7, R10.
- **Dependencies** — U1.
- **Files** — `api/app/routers/auth.py`, `api/app/auth/deps.py`, `api/tests/access/rows_account.py`, `api/tests/access/test_who_may_do_what.py`, `api/tests/test_auth.py`, `web/src/pages/SignIn.tsx`, `web/src/lib/auth.tsx`, `web/src/lib/api/account.ts`, `web/src/lib/api/client.ts`.
- **Approach** — Use KTD4 and the existing token issuer, permission table and active-user checks. Use a dedicated installed entry for sign-in. Keep the development picker behind its current guard.
- **Test scenarios** — API tests cover the trusted boundary. The customer's proxy requires separate qualification.
  1. Refuse missing, mismatched, inactive and unmapped identities.
  2. Reject a different gateway user presenting another session.
  3. Verify the original picker still works in development and is refused in both installed modes.
- **Verification** — Existing access matrix and installed browser sign-in agree.

### U4. Initialise and run the service

- **Goal** — Operate F2 without seeding.
- **Requirements** — R5–R10.
- **Dependencies** — U1, U3.
- **Files** — `api/app/installation/stores.py`, `api/app/installation/__main__.py`, `api/app/main.py`, `api/app/intake/startup.py`, `api/tests/test_installation.py`, `scripts/install-browser.mjs`.
- **Approach** — Apply KTD5 and KTD6. Create roles from existing definitions, distinct people and tenant settings with web search off. Record bootstrap through `api/app/activity.py`. Serve only a checked matching installation.
- **Test scenarios** — Isolated cluster and browser prove local persistence. Doubles check managed routing.
  1. Covers AE2. Install, upload invented mail, restart and reopen it.
  2. Refuse a foreign store, missing extension, missing runtime secret and mismatched organisation.
  3. Interrupt setup after the marker write and check a matching retry and refusal of a different tenant.
  4. Check repeated initialisation and job opt-in leave the expected account count.
- **Verification** — Check health fields individually and inspect stored data across restart.

### U5. Assemble and rehearse the private release

- **Goal** — Deliver the archive and operational evidence.
- **Requirements** — R1–R10.
- **Dependencies** — U1–U4.
- **Files** — `scripts/build-install.py`, `scripts/install-browser.mjs`, `docs/installation.md`, `docs/plan.md`, `Makefile`.
- **Approach** — Apply KTD1. Move demo-only imports behind development guards and share role definitions outside the seed. Verify the unseeded import in the archive. Document dependencies, host security, identity mapping, network grants, backups, paired restore, roll forward and rollback. Keep private evidence outside Git.
- **Execution note** — Prove a clean extraction with no development checkout on the import path.
- **Test scenarios** — Archive checks catch missing or extra files that source tests cannot.
  1. Rebuild from one revision twice and compare digests.
  2. Change a payload file and verify startup refuses it.
  3. Complete F1 and F2 with browser screenshots and check the guide against actual commands.
- **Verification** — Report exact tested bytes, branch, checks, limitations and paths.

---

## Verification Contract

Run focused installation and auth tests, existing Foundry and intelligence replays, project `make check` and browser regression tests on isolated resources. Use the installation browser script against a separate fresh extraction. Inspect desktop and narrow screens, keyboard focus, errors and the destination summary. Review the manifest and scan the extracted payload and support material for sensitive content. Record skipped services explicitly.

---

## Definition of Done

U1–U5 meet their verification outcomes or name specific unresolved limitations. The handoff includes the reviewed plan, operator guide, tested unsigned archive, SHA-256, screenshots and verification report in a private directory. Remove experimental code, stop temporary privileged sessions and leave only scoped local commits.
