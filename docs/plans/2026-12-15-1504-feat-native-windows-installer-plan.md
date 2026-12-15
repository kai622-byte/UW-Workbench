---
title: Native Windows installer - Plan
type: feat
date: 2026-12-15
deepened: 2026-12-15
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Native Windows installer - Plan

## Goal Capsule

- **Objective** — A Windows user can evaluate Workbench on one PC and reopen the same synthetic submission after restarting it.
- **Means** — Install a private runtime and open the existing browser workflow from Start (KTD1–KTD5).
- **Authority** — Owner item 40 extends the [installation plan](2026-12-15-1053-feat-customer-installation-wizard-plan.md). The [project plan](../plan.md) and [whole-path contract](../contracts/whole-path.md) govern the application.
- **Execution** — One writer makes local commits on the existing enterprise connectors branch. Deliver privately to the coordinator with no PR or publication. The owner controls subsequent qualification and release.
- **Stop conditions** — Stop before changing contracts, machines outside the workspace, installed systems, cloud resources or real records. Use temporary build tools only.

---

## Product Contract

### Summary

Package Workbench for Windows 11 x64 with a per-user setup program. Offer local rehearsal through the first-run wizard and open the sign-in page on later launches.

### Problem Frame

The private preview requires a POSIX host. A Windows evaluator with a single PC cannot run its database, setup or application locally.

### Requirements

**Installation**

- R1. Produce a versioned native x64 installer with a repeatable build, verified dependencies, checksums and an installed file manifest.
- R2. Support standard-user setup, Start menu launch and Installed Apps removal. Provide silent install and removal.
- R3. Keep configuration and stores separate from the program across repair, upgrade and removal.
- R4. Refuse conflicts and incompatible versions with actionable recovery guidance.

**Local operation**

- R5. Retain the real wizard's single-use access, edit, destination review and explicit save before preflight and initialisation.
- R6. Restrict this binary to synthetic data with AI, UW Intelligence, scheduling, customer hosting and external providers unavailable.
- R7. Protect both stores and the browser session. Keep credentials out of URLs, arguments, logs, evidence and releases.
- R8. Run the API, migrations and built web assets locally with clean shutdown and no launch downloads.
- R9. Preserve existing POSIX rehearsal and customer options. Keep the current roles and application contracts.

### Key Flows and Acceptance Examples

- F1. The evaluator installs, unlocks setup, reviews the local destinations and saves. The launcher checks resources and opens Workbench.
- F2. The evaluator signs in, uploads synthetic mail with an attachment, stops and restarts, then downloads the original.
- AE1. Covers R3, R4. With the app running, removal fails. After a clean stop, removal and reinstallation preserve F2.
- AE2. Covers R5–R7. A forged customer request or expired setup code cannot write configuration.
- AE3. Covers R3, R7. A missing half of a completed pair blocks startup without recreating the missing store.

### Scope Boundaries

No WSL, Docker, hosted dependency, provisioning, sample book, live credentials or customer submissions. Retain the shared deployment's gateway requirement. A machine service would extend database lifetime past the evaluation session and needs a separate operating model. Reconsider it only for an approved shared Windows deployment.

#### Deferred to Follow-Up Work

Require native qualification before claiming support. Signing, publisher authentication, independent dependency and redistribution clearance, and production security review remain separate.

---

## Planning Contract

### Assumptions

The evaluator controls one private, non-elevated account on local NTFS with a current default browser. Other processes running as that account and system administrators are trusted. The build host has no authorised Windows execution environment. Use a disposable Windows account for subsequent native tests.

### Key Technical Decisions

- KTD1. **Build two Windows AMD64 executables in Go.** A setup program with a ZIP payload and a small launcher can share installation checks. This gives the installer itself the requested machine type and lets the Mac inspect the exact archive. A package that needs a Windows build host would leave the owner without a binary.
- KTD2. **Pin the runtime.** Reuse the committed allowlist and Vite builds in `scripts/build-install.py`. Add the [CPython 3.14 embedded distribution](https://docs.python.org/3.14/using/windows.html#the-embeddable-package), isolated import paths and Windows wheels selected from the hashed lock, including time zone data. Prefer the [PostgreSQL 17 x64 binaries](https://www.postgresql.org/download/windows/) with the matching [PostGIS 3 ZIP](https://postgis.net/documentation/getting_started/install_windows/released_versions/). Verify archive hashes and include notices. If unavailable, require a verified local prerequisite and explain how to satisfy it before starting.
- KTD3. **Stage under Local AppData.** Give the current user a protected inheritable ACL. Reject redirections, unexpected ownership and broad access. Hold a Windows file lock through maintenance or use. Verify before activation, preserve the previous version until replacement succeeds and refuse downgrades. Use distinct staging, active and previous paths. If interrupted between renames, recover the recognised previous tree before retrying. Register only per-user entries. Remove only owned program files.
- KTD4. **Keep setup separate.** The server tells the shared form which options apply and rejects unsupported profiles on review, save and reload. Reuse `wizard.py` for Host, Origin, deadline and exclusive publication. Use `service.py` for numeric loopback, one-use sign-in and in-memory sessions. Open the browser only after binding. Show the user where to read private proofs.
- KTD5. **Replace socket trust with SCRAM.** Create a dedicated cluster on numeric IPv4 loopback with a free port. Generate distinct secrets for migration and runtime, use [initdb's password file](https://www.postgresql.org/docs/17/app-initdb.html) and [require SCRAM in libpq](https://www.postgresql.org/docs/17/libpq-connect.html). Never attach to an existing server by port. Run only absolute packaged tools with a clean environment. Use Windows Unicode paths and a local ASCII alias where database tools need it.
- KTD6. **Retain store ownership checks.** Reuse `stores.py` for claims, advisory locks, schema checks, bootstrap, grants and verification. A matching interrupted claim can resume. Unknown contents require investigation or paired restore. Drain the server before stopping its database. Use a [Windows job object](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects) to contain child processes if the launcher exits unexpectedly.

### High-Level Technical Design

**Package layout and data flow**

```mermaid
flowchart TB
  Snapshot --> Builder
  Archives --> Builder
  Builder --> Setup
  Setup --> Program
  Program --> Launcher
  Launcher --> API
  API --> State[Private state outside Program]
```

**Setup protocol**

```mermaid
sequenceDiagram
  Launcher->>Wizard: Bind and publish private proof
  User->>Wizard: Unlock and review
  Wizard-->>User: Local destinations
  User->>Wizard: Confirm
  Wizard->>State: Save once
  Launcher->>API: Start after checks
```

**Activation decisions**

```mermaid
flowchart TB
  Lock{Exclusive?} -->|no| Stop
  Lock -->|yes| Version{Compatible?}
  Version -->|no| Stop
  Version -->|yes| Stage{Verified?}
  Stage -->|no| Stop
  Stage -->|yes| Activate
```

**Service lifecycle**

```mermaid
stateDiagram-v2
  [*] --> Private
  Private --> Setup: no profile
  Setup --> Check: saved
  Private --> Check: configured
  Check --> Running: stores verified
  Running --> Drain
  Drain --> Stopped
  Check --> Stopped: refused
```

**Mode and command boundaries**

| Entry | Scope | Ends when |
| --- | --- | --- |
| Setup | Windows current user | Program registered |
| First launch | Synthetic setup | Sign-in opens or checks fail |
| Relaunch | Saved local profile | User stops application |
| Remove | Current user program | State retained |
| POSIX | Existing guide | Existing command exits |

### System-Wide Impact and Risks

The launcher replaces the POSIX process boundary. The import of fcntl in `api/app/installation/__main__.py` and mode checks in `profile.py` cannot protect Windows files. Keep the POSIX checks intact. Verify Windows-specific wheel dependencies, DLL search paths and migration resources from the delivered bytes. Unsupported paths, permission changes and a partial database must fail visibly before the user can act on the wrong installation. A checksum detects corruption but cannot identify the publisher.

---

## Implementation Units

### U1. Limit the wizard to available destinations

- **Goal** — Complete F1 with a local-only profile.
- **Requirements** — R5–R7, R9.
- **Dependencies** — None.
- **Files** — `api/app/installation/wizard.py`, `api/app/installation/profile.py`, `web/src/setup.tsx`, `api/tests/test_installation.py`, `scripts/install-browser.mjs`.
- **Approach** — Apply KTD4. Describe the actual database transport and post-save behaviour.
- **Test scenarios** — Request tests cover policy. Browser tests cover presentation.
  1. Covers AE2. Reject a forged profile, stale review and reused unlock.
  2. Complete keyboard review and save without offering unsupported options.
  3. Confirm the POSIX customer form still validates.
- **Verification** — A saved local profile resolves only to the approved services.

### U2. Run the private cluster and application

- **Goal** — Run F2 without Unix dependencies.
- **Requirements** — R3–R9.
- **Dependencies** — U1.
- **Files** — `api/app/installation/windows.py`, `api/app/installation/service.py`, `api/app/installation/profile.py`, `api/tests/test_windows_installation.py`, `scripts/install-browser.mjs`.
- **Approach** — Apply KTD4–KTD6. Keep platform adapters outside the shared business logic. Preserve the review receipt across restart. Give the evaluator a visible Stop action outside the browser. Verify that closing the tab leaves the service available until Stop drains it.
- **Test scenarios** — A disposable TCP cluster exercises actual authentication and migrations. Native process controls require U4.
  1. Initialise and restart with a path containing spaces and non-ASCII text.
  2. Covers AE3. Remove a marker or present a different profile and expect refusal.
  3. Refuse an incorrect database password and unauthenticated browser reads.
  4. Verify health fields and compare attachment bytes after restart.
- **Verification** — No automatic seed, provider request or residual listener.

### U3. Package, register and remove the runtime

- **Goal** — Deliver a self-contained per-user setup experience.
- **Requirements** — R1–R4, R7, R8.
- **Dependencies** — U2.
- **Files** — `scripts/build-windows.py`, `scripts/windows/main_windows.go`, `scripts/windows/package.go`, `scripts/windows/package_test.go`, `scripts/installation/windows-smoke.ps1`.
- **Approach** — Apply KTD1–KTD3 and KTD6. Verify manifest hashes before executing bundled code. Keep the application and database in the same supervised lifetime.
- **Execution note** — Inspect the actual built PE files and extract the exact embedded distribution.
- **Test scenarios** — Portable tests cover extraction and rollback. U4 covers Windows shell integration.
  1. Reject a changed payload, an extra file and unsafe archive entries.
  2. Covers AE1. Refuse concurrent changes and preserve state across removal.
  3. Interrupt activation after moving the old program. Retry and verify a valid program with the original stores.
  4. Grant another user read access to the state folder and expect refusal before launching a child.
  5. Present a newer installed version and check setup refuses replacement.
- **Verification** — The versioned installer and launcher both target AMD64 and contain no development state.

### U4. Qualify and document the private preview

- **Goal** — Make the supported path reproducible for the evaluator.
- **Requirements** — R1–R9.
- **Dependencies** — U1–U3.
- **Files** — `scripts/installation/windows-smoke.ps1`, `scripts/install-browser.mjs`, `docs/windows.md`, `docs/plan.md`, `docs/installation.md`.
- **Approach** — Document prerequisites, launch, shutdown, upgrade, paired recovery, silent commands and removal. Supply local Windows checks without provisioning a runner.
- **Test scenarios** — Exercise the delivered files where possible. Identify platform substitutions.
  1. Compare the installer hash after reassembly from pieces below 50 MB.
  2. Verify setup, launch, repair, removal and recovery from a fresh Windows account when available.
  3. Run the POSIX browser rehearsal and authentication regression tests.
- **Verification** — Report tested revision, paths, results and outstanding platform gates.

---

## Verification Contract

Use isolated databases for installation, auth and connector tests. Run the relevant Python and web checks from `make check` and Playwright against local installed builds. Inspect the file list, dependency versions, licences, PE headers and secret scan. Reconcile every skipped native check with the local Windows harness. Keep real screenshots private and exclude credentials.

---

## Definition of Done

Deliver U1–U4 with a clean branch, the reviewed plan, setup executable, SHA-256, operator guide and evidence outside Git. Report unresolved tests and the unsigned state. Remove experiments and stop temporary services. Leave signing, distribution and Windows acceptance with the owner.
