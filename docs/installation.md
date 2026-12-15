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

## Prepare customer resources

Skip this section for rehearsal. Use a dedicated customer-controlled Azure VM or equivalent POSIX host with a **system-assigned managed identity available through Azure instance metadata**. The launcher clears inherited settings, including service credentials and proxy variables. Supply direct approved network paths. Restrict access to the host and its identity. Use encrypted disks and private endpoints with matching DNS. Keep stores and processors within approved jurisdictions.

- Provision a new empty database, for example on Azure Database for PostgreSQL Flexible Server, port 5432. Enable PostGIS 3 in public first. Use a trusted server name that matches the certificate. TLS uses verify-full. The login search path must resolve to public. Keep other schemas and applications out. Reserve at least 19 application connections plus installation, service lock, operations and job capacity. Size and test the server before use.
- Use separate login roles. Give the migration role CONNECT, USAGE and CREATE on public, and ownership of the Workbench objects it creates. The runtime login needs CONNECT and USAGE. Revoke CREATE on public from PUBLIC. Give runtime no memberships, CREATE, database ownership or elevated attributes. The installer grants table DML and migration revision read access. Restrict who may grant roles, connect or create objects. Do not connect to a shared workbench database.
- Provide an existing, empty, private container on Azure public cloud. Disable public access, protect storage network paths and scope the host identity to the container. It must read properties, list, read and create blobs and delete originals on authorised deletion. Validate retention, versioning, recovery and deletion policy. Preflight reads properties and contents. The install writes two exclusive markers. Separately exercise upload, download and authorised deletion on synthetic inputs before approval.
- Provision private, regular files under STATE from your secret manager, for example through a protected Key Vault provisioning step. Use the service account as owner, directory 0700 and files 0600. Use a trusted PEM CA bundle in `postgres.pem`, one printable ASCII password without spaces per file in `runtime.password` and `migrator.password`, and only for enabled AI the resource key in `foundry.key`. A final newline is accepted. Never paste secrets into setup, exports, commands or logs. Remove migration access after installation. Supply it again for preflight and upgrades. Rotate runtime secrets with a supervised restart.
- Configure a private authenticating reverse proxy. Terminate HTTPS, enforce organisation policy, MFA, approved interactive users and session expiry. Validate signature, issuer, audience, tenant, lifetime, caller and user claims on every request. Reject app-only and anonymous identities. Strip **all** incoming copies of `X-Workbench-Tenant` and `X-Workbench-Object`, then inject exactly one canonical tenant UUID from tid and user UUID from oid. Forward the application's `X-Workbench-Session` unchanged. Never trust an email or customer-supplied header for identity. Restrict origins, sizes and rates, prevent caching and disable header, body and query logging. Protect the entire site including health. No browser should connect directly to the backend.
- The customer server binds only `STATE/workbench.sock` with mode 0600. Use a trusted local gateway process in the same protected service boundary or a controlled socket relay with equivalent isolation. Any process that can reach this socket can impersonate a mapped person. Never expose the socket or directory to untrusted users. Verify the gateway refuses unauthenticated, wrong-tenant, unmapped, unapproved and spoofed identities. Confirm another employee cannot reuse a session. Disable access immediately at the gateway for departures. Entra lifecycle automation and gateway logout are customer responsibilities.

## Decide what leaves

With AI off there is no provider key or endpoint. Ordinary uploads still store files and surface work that needs review. Expect model-dependent tasks to be unavailable. The health route can identify an inactive route even when the model is `not_configured`. Synthetic outside-source stand-ins remain labelled synthetic. Live public lookups, mailbox polling, web search, suggestion email, sample inbox and automatic replay are off. No usage telemetry or outbound broker mail is configured. Browser links to external sites, such as a premises address opened in Maps, are voluntary navigation and may disclose the linked address.

Enabling Foundry routes **ordinary model work and both underwriter agents** to the selected customer deployment. Intake and background work can send mail, original documents, extracted values and prompts. Person-started agent work can also send instructions, approved skills, case evidence and tool results. The agent uses the existing bounded Foundry GPT runner. There is no fallback. Use the Azure OpenAI v1 resource endpoint, for example `https://example.openai.azure.com/openai/v1/`, deployment name, supported reasoning effort and positive input/output USD per million token rates. The rates apply to agent cost controls. Verify your deployment supports the required schema, documents, tools, continuation and usage reporting. Check residence, retention, filtering, price and networking with IT. Setup, preflight, health and startup never test a prompt. Do not enable a paid route without approval.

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

Inspect `/api/health` through the protected path. Require database `ok`, storage `local` for rehearsal or `ok` for Blob, suggestion mail `not_configured` and the expected model state. Check every field. A top-level success alone is insufficient. With AI off require `not_configured`. Upload an invented email and attachment through Intake. Reopen and download it after restart. Verify a second user sees only permitted actions. An empty queue is expected.

To enrol additional customer users stop the service, put a private one-person JSON file named `person.json` under STATE and run `./workbench "$STATE" enrol`. For example, use an approved person's actual tenant-local object ID in place of this invented value.

```json
{"object_id":"22222222-2222-4222-8222-222222222222","email":"second@carrier.example","role":"underwriter"}
```

Remove the file after success. Use an existing role key. Assign separate people to `configuration_owner` and `configuration_approver` for governed configuration. The command logs creation and refuses an existing object ID or email. It cannot change or remove roles. Restrict enrolment to authorised operators and independently review assignments. There is no directory sync.

## Operate, recover and upgrade

- Supervise a single foreground service per installation. Intake, other background work and agent runs use pools of 2, 2 and 4 threads. There is no other worker host. If enabled in setup, schedule `./workbench "$STATE" tick` hourly under the same account, from the same release, with a non-overlapping scheduler. It uses the same profile and runs when due, initially at 06:00 America/New_York. The brief is in the application. Nothing schedules itself.
- Stop scheduling and drain active requests and background work. Send SIGINT or SIGTERM to the foreground process and wait for exit. For rehearsal run `./workbench "$STATE" stop` to stop the private database too. The customer stores stay under IT control. If a crash leaves a socket or code file, verify the process is gone, protect the state and remove only the stale socket or expired code file before restarting. Never delete a database lock or store marker. Check interrupted work in the application.
- A repeated install with the same approved profile and stores preserves existing data. The exclusive claim and completion markers distinguish interrupted setup from loss of a store. Correct a resource problem and retry the same install. After an interrupted local initdb, a foreign object, unknown revision, profile mismatch or missing store, stop and investigate. Never reset, invent a marker, bypass a checksum or reuse a half-installed store. Destination and AI changes require a separately reviewed migration. Secrets may rotate at their fixed paths.
- Take an encrypted, consistent backup while writes and scheduling are stopped. For rehearsal stop PostgreSQL and snapshot the entire state, including the cluster, originals, profile, receipts and optional reference. For customer use a database recovery point with the required roles, PostGIS and grants, a matching Blob copy or version set including both markers, and a protected copy of configuration and receipts. Record the release digest, time and locations. Protect credentials separately. Exclude transient sockets and codes. Keep deletion and retention obligations across backups.
- Rehearse restoration on an isolated host without production access. Restore the paired snapshot at the original paths and resource names in that isolated environment, matching database major version and PostGIS. Re-provision secrets, verify the old archive, run verify, then exercise sign-in and read a known original. Never point a rehearsal at customer data. Identity markers detect missing or foreign stores, not silent loss of individual records. Test content and reconcile counts and hashes.
- Before an upgrade take that backup, retain the old release, stop all processes, check new release notes and prepare the new version alongside the old. Run summary, preflight, install, verify and serve with the **same** STATE. Only recognised forward Alembic revisions are accepted. Recheck permissions, health and the known original before enabling traffic or scheduling. For rollback after a migration, restore both stores and configuration from the pre-upgrade recovery point and start the previous release. Do not downgrade in place. Account for any writes after that point before reverting.
- Installation failures suppress raw driver diagnostics. Check the selected release, owner, paths, free space, file modes, port conflicts, database TLS and grants, identity metadata access and container permissions. Keep diagnostics internal. Report only sanitised errors. Customer operational monitoring, security review, load testing, disaster recovery qualification and release signing remain outstanding before production.
