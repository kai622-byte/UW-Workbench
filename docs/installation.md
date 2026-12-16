# Workbench installation · 1.0.0 preview

**Private, unsigned evaluation release. Use synthetic data until your organisation qualifies the installation.** One protected host serves the browser app and API. The temporary setup process is separate. Users need only a browser. This path needs no source repository, owner subscription or review link.

For isolated synthetic evaluation on one Windows 11 x64 PC, use the separate native Windows preview and its guide. The instructions below cover the POSIX release.

## Choose where the data will go

| Destination | Local rehearsal | Customer host |
| --- | --- | --- |
| Records, extracted values, decisions and activity | New socket-only PostgreSQL cluster | Dedicated PostgreSQL database with PostGIS |
| Original mail, attachments and other stored files | Private `originals` directory | Existing private Azure Blob container |
| People | Two invented accounts with one-use codes | Named Entra users behind a customer-managed gateway |
| AI | Off | Off by default. An explicit choice sends model work to one customer Foundry GPT deployment |
| UW Intelligence | Optional offline file check | Optional offline file check |
| Network | Numeric loopback, one machine | HTTPS through the gateway to a private Unix socket |

The customer path **requires** an independently secured gateway. Workbench does not implement an Entra login, provision cloud resources, validate your region or qualify a live model. IT owns the gateway, credentials, stores, retention, monitoring, backup and recovery. Have a security reviewer check these controls before any real data. Obtain owner approval, rights clearance and an authenticated release digest before redistribution. The included checksum detects corruption. It does not authenticate the publisher.

## Prepare a host

Use a dedicated non-root account on a POSIX host with Unix sockets, advisory locks, hard links, a private filesystem, a trusted executable PATH, Python 3.14 with venv, uv 0.13.7, tar and a SHA-256 checker. Use a current Chromium browser. The release includes both web builds and Python application code. Install the exact dependency wheels from a trusted cache, wheelhouse or approved package index. For headless hosts use an authenticated local tunnel for setup only. Never forward a setup port to a shared network.

For rehearsal put PostgreSQL 16 or newer with matching PostGIS 3 on PATH, including initdb, pg_ctl, postgres and pg_config. The account alone may reach its private trust-authenticated socket. For both targets use a short absolute path under a private parent, at most 80 characters, with letters, digits, dots, slashes, underscores or hyphens. Keep state outside the extracted release. Use an empty directory and a new path per installation.

In a private directory with one archive and its matching checksum, compare the digest to the independently supplied value. Stop on any discrepancy. The following example uses shasum. On Linux, sha256sum -c works too.

```sh
umask 077
shasum -a 256 -c uw-workbench-*.tar.gz.sha256
tar -xzf uw-workbench-*.tar.gz
cd uw-workbench-*/
uv venv --no-config --no-python-downloads --python 3.14 .venv
uv pip sync --no-config --python .venv/bin/python --only-binary :all: --require-hashes requirements.txt
./workbench verify-files
STATE="$HOME/uw-state"
./workbench "$STATE" setup
```

For a prefilled uv cache set `UV_OFFLINE=1` for the dependency steps. For a local wheelhouse add `--no-index --find-links /approved/wheels` to sync. Refuse any missing dependency. Keep the release and venv private and read-only to other accounts. Do not add files, including dotenv, logs or state, to the extracted folder. Every launch compares all payload files with manifest.json. The outer digest covers the manifest. Protect the Python environment separately. For a new version always extract to a new directory.

## Use the setup window

1. Open the exact numeric loopback address printed by setup. Read `setup.code` from STATE privately and enter it once. Never put it in a URL, screenshot, ticket, recording or shell argument. The listener expires after 15 minutes. Reloading after unlock requires a new setup run. For a tunnel choose the same free loopback port on both ends with `setup --port 49178`.
2. Choose **Local rehearsal** for a clean synthetic install. Choose **Customer host** only on the intended customer machine. Enter the database, Blob names and two distinct people's tenant, object IDs and lowercase email addresses. The first account administers the installation's business application. The other works on submissions. Neither grants host access.
3. Leave AI and scheduling off unless approved. Use the optional offline check only with a separately reviewed, in-date package and its independently trusted SHA-256. Put `reference.json` in STATE before checking it. For a tenant-scoped release match the UUID on the form. No reference is included or sent to a live agent. Keep the reviewed file available for subsequent checks. An expired or changed release blocks startup.
4. Use **Check settings**. Return to a completed step to edit. Check the actual addresses, recipients and services. Confirm and choose **Save configuration**. This saves a new private `profile.json` and closes setup. It writes no database or Blob data. The profile contains identifiers and contact information. Do not share it.
5. Use `./workbench "$STATE" summary` for a redacted review, even when stores are offline. It omits email addresses, full identity IDs and secrets. It still shows internal destinations. Treat it as private. Setup refuses to replace a profile. For a mistake before first installation use a fresh state path. Never point a fresh profile at occupied stores.

## Verify before launch

Run the separately reviewed `scripts/verify-release.py` from a protected checkout with a trusted Python and cryptography library. Never run an unverified launcher to obtain its own approval. Verify the authenticated archive digest before extraction. In an isolated directory inspect member types and paths, extract into a fresh directory and verify the expanded tree before installing anything.

```sh
"$VERIFIER" -IB "$TOOLS/scripts/verify-release.py" "$KIT" --archive "$ARCHIVE" \
  --trust "$PUBLIC_KEYS" --approval "$ARCHIVE_APPROVAL"
"$PYTHON" -IB "$TOOLS/scripts/verify-release.py" "$RUNTIME" --action "$ACTION" \
  --profile "$PROFILE" --trust "$PUBLIC_KEYS" --approval "$LAUNCH_APPROVAL"
```

Use the second command on an independently qualified, read-only copy of the target interpreter and packages. Add `--account "$PERSON"` for enrolment or revocation. For inventory only, replace the trust and approval arguments with `--measure`. Compare the resulting scope with the controlled build and the requested change. Measurement grants no access. Recheck before and after promotion. Protect the launcher, base image, standard library, native libraries, package cache and verifier independently. Require a signed provenance record for the exact source revision, CI result, tool versions, OS image, wheel hashes, licenses, SBOM and destination. Sign each wrapper separately. Refuse unexpected code, missing files, changed dependencies or an unapproved rebuild.

The trust file maps two independently administered signer IDs to raw Ed25519 public keys in hex. The approval is a JSON object with `purpose` equal to `uw-workbench-v1`, the exact measured `scope`, two distinct IDs in `owners`, and integer UTC Unix seconds in `expires`. Include any required additional fields before signing. Each signer signs the same ASCII bytes generated by Python `json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()` before adding `signatures`, an object mapping both IDs to their hex signatures. Inject the JSON contents as `WORKBENCH_TRUST` and `WORKBENCH_APPROVAL` for the exact operation. Never distribute signing keys. Use separate release, data and identity custodians, an independent admission policy and immutable change records. A party that controls both the keys and the release can replace both. Without those controls keep service stopped.

For the customer host use the extracted directory for both `KIT` and `RUNTIME`. The action is the exact workbench subcommand. Run `verify` on the stopped pair. Supply the verified digest, after reconciliation, in the top-level signed `snapshot` field of the separate `serve` approval. Only the private rehearsal skips customer launch approval. The rehearsal remains synthetic and local.

## Prepare customer resources

Skip this section for rehearsal. Use a dedicated customer-controlled Azure VM or equivalent POSIX host with a **system-assigned managed identity available through Azure instance metadata**. The launcher clears ambient credentials and proxy settings and explicitly passes the operation approval and public trust. Supply direct approved network paths. Restrict access to the host and its identity. Use encrypted disks and private endpoints with matching DNS. Keep stores and processors within approved jurisdictions.

- Provision a new empty database, for example on Azure Database for PostgreSQL Flexible Server, port 5432. Enable PostGIS 3 in public first. Use a trusted server name that matches the certificate. TLS uses verify-full. The login search path must resolve to public. Keep other schemas and applications out. Reserve at least 19 application connections plus installation, service lock, operations and job capacity. Size and test the server before use.
- Use separate login roles. Give the migration role CONNECT, USAGE and CREATE on public, and ownership of the Workbench objects it creates. The runtime login needs CONNECT and USAGE. Revoke CREATE on public from PUBLIC. Give runtime no memberships, CREATE, database ownership or elevated attributes. The installer grants table DML and migration revision read access. Restrict who may grant roles, connect or create objects. Do not connect to a shared workbench database.
- Provide an existing, empty, private container on Azure public cloud. Disable public access, protect storage network paths and scope the host identity to the container. It must read properties, list, read and create blobs and delete originals on authorised deletion. Validate retention, versioning, recovery and deletion policy. Preflight reads properties and contents. The install writes two exclusive markers. Separately exercise upload, download and authorised deletion on synthetic inputs before approval.
- Provision private, regular files under STATE from your secret manager, for example through a protected Key Vault provisioning step. Use the service account as owner, directory 0700 and files 0600. Use a trusted PEM CA bundle in `postgres.pem`, one printable ASCII password without spaces per file in `runtime.password` and `migrator.password`, and only for enabled AI the resource key in `foundry.key`. A final newline is accepted. Never paste secrets into setup, exports, commands or logs. Remove migration access after installation. Supply it again for preflight and upgrades. Rotate runtime secrets with a supervised restart.
- Configure a private authenticating reverse proxy. Terminate HTTPS, enforce organisation policy, MFA, approved interactive users and session expiry. Validate signature, issuer, audience, tenant, lifetime, caller and user claims on every request. Reject app-only and anonymous identities. Strip **all** incoming copies of `X-Workbench-Tenant` and `X-Workbench-Object`, then inject exactly one canonical tenant UUID from tid and user UUID from oid. Forward the application's `X-Workbench-Session` unchanged. Never trust an email or customer-supplied header for identity. Restrict origins, sizes and rates, prevent caching and disable header, body and query logging. Protect the entire site including health. No browser should connect directly to the backend.
- The customer server binds only `STATE/workbench.sock` with mode 0600. Use a trusted local gateway process in the same protected service boundary or a controlled socket relay with equivalent isolation. Any process that can reach this socket can impersonate a mapped person. Never expose the socket or directory to untrusted users. Verify the gateway refuses unauthenticated, wrong-tenant, unmapped, unapproved and spoofed identities. Confirm another employee cannot reuse a session. Disable access immediately at the gateway for departures. Entra lifecycle automation and gateway logout are customer responsibilities.

## Decide what leaves

With AI off there is no provider key or endpoint. Ordinary uploads still store files and surface work that needs review. Expect model-dependent tasks to be unavailable. The health route can identify an inactive route even when the model is `not_configured`. Synthetic outside-source stand-ins remain labelled synthetic. Live public lookups, mailbox polling, web search, suggestion email, sample inbox and automatic replay are off. No usage telemetry or outbound broker mail is configured. Installed premises links to external maps are disabled.

Foundry requires a signed `processing` field equal to `restricted-files-v1` on each launch approval. Only person-started file reviews can send instructions, approved skills, permitted case pages and tool results. Ordinary intake and background model calls stay off. A trusted gateway must supply a separate single-use `X-Workbench-Review` signed over `app.agent.review.scope` for each review. Confirm data rights, retention, quota controls and disposal before enabling any request. Verify the transcript and sources before accepting a completed review. The agent uses the existing bounded Foundry GPT runner. There is no fallback. Use the Azure OpenAI v1 resource endpoint, for example `https://example.openai.azure.com/openai/v1/`, deployment name, supported reasoning effort and positive input/output USD per million token rates. The rates apply to agent cost controls. Verify your deployment supports the required schema, documents, tools, continuation and usage reporting. Check residence, retention, filtering, price and networking with IT. Setup, preflight, health and startup never test a prompt. Do not enable a paid route without approval.

## Install once and verify

```sh
./workbench "$STATE" summary
./workbench "$STATE" preflight
./workbench "$STATE" install
./workbench "$STATE" verify
./workbench "$STATE" serve
```

Stop at the first failure. Preflight checks configuration and store suitability. For a fresh rehearsal it checks local tools before creation. Install creates the private cluster and originals directory only for rehearsal. It checks both database roles, PostgreSQL, PostGIS, schema ownership evidence and document markers, migrates in a transaction and creates one organisation with two accounts. It loads no submissions, business rules, production skills or model answers. The operator must arrange governed configuration before underwriting use. Never run the development seed or review scripts.

For rehearsal use the printed loopback URL. Read the private `underwriter.code` or `administrator.code` file in STATE. Each code works once within 15 minutes. Restart the foreground service for new codes. For the customer host open the protected gateway URL and continue with the mapped identity. Sessions stay in memory, expire after one hour and end on service restart. Reloading the page requires sign-in again.

Inspect `/api/health` through the protected path. Require database `ok`, storage `local` for rehearsal or `ok` for Blob, suggestion mail `not_configured` and the expected model state. Check every field. A top-level success alone is insufficient. With AI off require `not_configured`. Upload an invented email and attachment through the scanner for shared use or directly in rehearsal. Reopen and download it after restart. Verify a second user sees only permitted actions. An empty queue is expected.

To enrol additional customer users stop the service, put a private one-person JSON file named `person.json` under STATE and run `./workbench "$STATE" enrol`. For example, use an approved person's actual tenant-local object ID in place of this invented value.

```json
{"object_id":"22222222-2222-4222-8222-222222222222","email":"second@carrier.example","role":"underwriter"}
```

Remove the file after success. Use an existing role key. Assign separate people to `configuration_owner` and `configuration_approver` for governed configuration. The command logs creation and refuses an existing object ID or email. It cannot change or remove roles. Restrict enrolment to authorised operators and independently review assignments. Use the same exact file and a separate `revoke` approval to disable the account after removing gateway access. Enrolment and revocation require temporary migration authority while stopped. Remove the file and migration access immediately afterward. There is no directory sync.

## From a cleared application to a reviewed file

Ordinary inference stays off. Use this supported, narrow input when a broker supplies a structured application. Preserve the original message and scan it at the trusted ingress. Do not discard extra documents or recast an incomplete submission as a complete one. Do not transcribe or manufacture values to qualify a file.

1. Use an attached `.xlsx` with one sheet. Cells A1 and B1 must say `Field` and `Value`. Give one literal value per named field, with no duplicate names, blank rows, formulas or extra columns. Use the exact application field names from the governed schema. The required rows are `insured.legal_name`, `insured.street`, `insured.city`, `insured.state`, `insured.postal_code`, `submission.lines` and `submission.effective_date`. Use text for postal codes with leading zeroes. Use the supplied state code, the actual requested line (for example `property` or `commercial_auto`) and the actual ISO date. Additional simple application fields such as `insured.employees` go through the same type and evidence checks. Repeating sections are outside this format.
2. Have the configuration owner submit the applicable appetite rules, score settings and each agent's skill files. A different authorized approver must approve them. Confirm the current settings and allowed route. An authorized intake user uploads the separately cleared message, resolves the broker, office and insured, opens Review and chooses Application under **Read this document as**. Look for `application-cells` version 1 and verify each value against its source cell. Use **Check source coverage** on each attachment. `GET /api/documents/{id}/coverage` gives its identifier, one-based page or sheet and affected cell coordinates. Read means the supported text matches. An empty, skipped, failed, unsupported, partial or truncated component blocks file review. Refer unreadable, scanned, mixed or unsupported sources to a person. The text check cannot establish visual equivalence or accuracy.
3. Resolve attention items through ordinary clearance. A real current request inside the configured window with complete details and no blockers can progress automatically to triage. Otherwise follow the stated reasons. Use normal assignment or the eligible recipient's **Assign to me**. Check the file, current line and assigned person before proceeding. Blank or incomplete files, mixed or dropped lines and unresolved clearance cannot qualify for this review.
4. With the optional route independently authorized, the signing integration obtains `GET /api/submissions/{id}/agent/review-scope` as the current user. Check the exact returned object and case versions against the disclosure policy, destination and allowances. Sign that object unchanged as `scope` with two distinct signers, a unique receipt ID and short expiry. Inject the single-use `X-Workbench-Review` only for that person's explicit Run request at `POST /api/submissions/{id}/agent/runs`. Keep keys and credentials outside the browser. The scope endpoint cannot authorize dispatch.
5. In **Underwriter agent**, inspect the completed reading, both cited sources and each finding. Completion refreshes the submission version. **Accept reviewed evidence** is a separate named decision. An API client must send the version just reviewed in `X-Submission-Version` and `{"decision":"accept"}` to `POST /api/submissions/{id}/agent/runs/{run_id}/review`. On a conflict inspect changes before deciding again. Never retry acceptance automatically. The original live session, identity, roles, evidence and skills must still match. Restart, changed authority, a changed input or expiry (at most ten minutes from start) requires a fresh signed review. A failed review does not replace accepted evidence. No finding becomes an underwriting decision.

For a synthetic qualification of the customer profile use `python3 -I -u scripts/test-gateway.py "$ARCHIVE"` from a separate trusted source checkout with the approved offline dependencies, PostgreSQL 16+ and PostGIS 3, Node, pnpm and Playwright Chromium. This exercise uses local transport doubles and test signatures. It cannot authorize a customer gateway, storage account, identity or provider. Keep the default model setting off until IT records its own results.

## Data access and removal

Require authenticated private ingress, managed browsers and a file scanner outside the Workbench. Quarantine submissions there until the entire message and nested content pass. Strip caller-supplied approval headers. The approved ingress must supply `X-Workbench-Clearance` with a detached approval whose scope is `{"operation":"clear-email","organisation":"<uuid>","sha256":"<exact raw email digest>"}`. A missing or mismatched receipt refuses upload. A site without a trusted integration cannot enable ordinary browser intake. Require service-level process, filesystem, memory and egress isolation for the reader in addition to the child process limits. Retain no quarantine or request body in proxy logs.

Shared installations restrict ordinary case reads to assignments and unassigned cases opened by the uploader. Inbox visibility is limited to the uploader and readable links. The existing assignment permission permits oversight and the built-in export action. Validate reassignment, attachment, reporting and download access with the data owner. Protect downloads, clipboard, screenshots and exported files with device policy. A browser cannot revoke previously copied data. Remove upstream access first, drain work, disable the local mapping and confirm old sessions and direct requests fail.

Set any retention hold through a controlled database maintenance action before deletion. Check every linked email. A protected outcome or hold blocks removal. The deletion transaction records pending object, prefix and session removals. A 503 after commit can mean cleanup remains due. Stop admission, retry the separate `cleanup` action under its own approval until no pending entries remain, then verify the pair. Compare the receipt fingerprints and completion times with independent storage, quarantine and provider records. Reapply subsequent removals, holds and account revocations to isolated restores **before** reopening. Preserve a protected tombstone history outside the pair. An empty queue cannot prove expiry of prior versions, exports, logs, supplier copies or backups. Require dated evidence from each custodian.

For schema 0035 take a paired backup before upgrade. Older transcripts without an independently verifiable digest require offline reconciliation against a trusted inventory. Never approve a digest merely because bytes exist under a key. Downgrade can be refused when new receipts, holds or reviews exist. Restore the compatible pair, preserve and reconcile later controls, then verify and issue fresh approvals.

## Operate, recover and upgrade

- Supervise a single foreground service per installation. Intake, other background work and agent runs use pools of 2, 2 and 4 threads. There is no other worker host. If enabled in setup, schedule `./workbench "$STATE" tick` hourly under the same account, from the same release, with a non-overlapping scheduler. It uses the same profile and runs when due, initially at 06:00 America/New_York. The brief is in the application. Nothing schedules itself.
- Stop scheduling and drain active requests and background work. Send SIGINT or SIGTERM to the foreground process and wait for exit. For rehearsal run `./workbench "$STATE" stop` to stop the private database too. The customer stores stay under IT control. If a crash leaves a socket or code file, verify the process is gone, protect the state and remove only the stale socket or expired code file before restarting. Never delete a database lock or store marker. Check interrupted work in the application.
- A repeated install with the same approved profile and stores preserves existing data. The exclusive claim and completion markers distinguish interrupted setup from loss of a store. Correct a resource problem and retry the same install. After an interrupted local initdb, a foreign object, unknown revision, profile mismatch or missing store, stop and investigate. Never reset, invent a marker, bypass a checksum or reuse a half-installed store. Destination and AI changes require a separately reviewed migration. Secrets may rotate at their fixed paths.
- Take an encrypted, consistent backup while writes and scheduling are stopped. For rehearsal stop PostgreSQL and snapshot the entire state, including the cluster, originals, profile, receipts and optional reference. For customer use a database recovery point with the required roles, PostGIS and grants, a matching Blob copy or version set including both markers, and a protected copy of configuration and receipts. Record the release digest, time and locations. Protect credentials separately. Exclude transient sockets and codes. Keep deletion and retention obligations across backups.
- Rehearse restoration on an isolated host without production access. Restore the paired snapshot at the original paths and resource names in that isolated environment, matching database major version and PostGIS. Re-provision secrets, verify the old archive, run verify, then exercise sign-in and read a known original. Never point a rehearsal at customer data. Identity markers detect missing or foreign stores, not silent loss of individual records. Test content and reconcile counts and hashes.
- Before an upgrade take that backup, retain the old release, stop all processes, check new release notes and prepare the new version alongside the old. Run summary, preflight, install, verify and serve with the **same** STATE. Only recognised forward Alembic revisions are accepted. Recheck permissions, health and the known original before enabling traffic or scheduling. For rollback after a migration, restore both stores and configuration from the pre-upgrade recovery point and start the previous release. Do not downgrade in place. Account for any writes after that point before reverting.
- Installation failures suppress raw driver diagnostics. Check the selected release, owner, paths, free space, file modes, port conflicts, database TLS and grants, identity metadata access and container permissions. Keep diagnostics internal. Report only sanitised errors. Customer operational monitoring, security review, load testing, disaster recovery qualification and release signing remain outstanding before production.

### Retrying a committed removal on an existing non-installed service

If the API reported that records were removed but cleanup is pending, keep admission stopped. In the original service environment with the original database, store and runner configuration, an operator can run `uv run python -m app.intake.erasure --organisation ORG_UUID --email EMAIL_UUID` from the repository root. Use the identifier from the deletion audit event. Omit the email only to drain that organisation's backlog. The command accepts no storage key or session handle. It retries up to 500 committed targets at a time and returns nonzero while work remains. Repeat until the pending count is zero and verify the receipts and storage independently before resuming. Installed systems must use their own stopped cleanup commands and approvals.
