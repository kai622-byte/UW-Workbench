# UW Workbench on Azure Databricks Apps

**Private preview for local synthetic validation.** IT approval is still required for any workspace trial, even with synthetic data. No carrier data, live submission service, real credentials or production approval are included. This option runs the existing browser and API in one App. The development stack, private host installer and Windows rehearsal retain their own launchers.

## What to stage

| Location in the kit | Who needs it |
| --- | --- |
| `app_source/` | The only directory uploaded for Apps. Includes the compiled UI, API, historical migrations for revision checks, runtime manifest, `app.yaml` and locked uv project. |
| `maintenance.py` and `maintenance_actions.py` | IT's private maintenance environment, beside a clean copy of `app_source/`. |
| `resources.json` and `profile.example.json` | IT templates. Replace every example identifier from independently verified resource inventory. Keep the resulting profile outside the release. |
| `job.json`, `lakeflow.py` and `brief.py` | Optional isolated job, with its own copy of `app_source/`. Keep the job paused by default. |
| `offline/intelligence-demo.json` | Synthetic offline example only. Exclude this directory from Apps and job compute. |
| `manifest.json` | Hashes of all other kit files and source commit. |

To rebuild from a clean commit, use Python 3.13+, Node 24.22.3, pnpm 10.28.0 and uv 0.13.7. Populate approved caches beforehand. Run `python3 -I scripts/build-databricks.py "$OUT"` with an owner-only output directory outside the checkout. A second build in another directory should have the same digest. The builder reads committed inputs, enforces the workspace dependency versions and scans the payload. Compare the archive digest through an independent trusted channel. A checksum alone cannot authenticate the publisher. Require a signed release, dependency review and approved mirrors before hosting.

In a private empty directory, verify the archive filename and digest before extraction. Use the exact release name in place of `<kit>`. Start with a fresh POSIX Python environment for every release.

```sh
umask 077
shasum -a 256 -c <kit>.tar.gz.sha256
tar -xzf <kit>.tar.gz
cd <kit>
(cd app_source && uv sync --frozen --no-dev --no-build)
PYTHON="$PWD/app_source/.venv/bin/python"
```

Keep this maintenance copy separate from the immutable upload. Never sync a virtual environment, cache, secret file or the outer kit. The [Apps uv environment](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/dependencies) must be able to resolve the pinned interpreter and install the lockfile. `requirements.txt` would change the installation path. The [runtime command](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/app-runtime) starts one process on the injected port. No Unix socket, host user ID, desktop installer, host-side lock file or persistent working directory is assumed. Verify the site's uv and wheel compatibility on Linux before activation.

## Provision and pin the boundaries

1. IT reserves a single private Azure workspace App and a dedicated organisation UUID. Use one running instance. Separate source writers, App managers, database administrators and approved users. End users receive **CAN USE** only. Deny public and direct container ingress. Enforce conditional access and restrict egress to approved dependencies, the workspace control plane and the selected database. Block document parsers from outside networks. Do not pass developer settings, access tokens or local storage overrides.
2. Use `resources.json` as an [Apps API](https://docs.databricks.com/api/workspace/apps/create) App object, with compute stopped. Bind one dedicated profile secret, one Lakebase Autoscaling database and one Unity Catalog volume. The separate `app.yaml` resolves the keys through [valueFrom](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/environment-variables). Scope-level secret access can include other keys. Use a scope containing only this non-credential profile, writable only by the release authority. Store the exact JSON from the profile template after replacement. Never put operator or job credentials in the App.
3. Enable [user authorization](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/auth), forwarded access tokens and `iam.current-user:read`. Inspect effective scopes and grant user consent. Verify the [forwarded headers](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/http-headers) cannot be injected or duplicated by a browser. Pin the exact HTTPS App origin without a trailing slash and the per-workspace `https://adb-<id>.<number>.azuredatabricks.net` URL. This release accepts Azure App hosts beginning `<app>-<workspace-id>` under `azure.databricksapps.com` only. Pin the injected App name, workspace ID and client UUID as `app`, `workspace` and `runtime`. Check [system variables](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/system-env) against the private inventory.
4. On every API request the forwarded user token goes only to [SCIM Me](https://docs.databricks.com/api/scim/v1/me) at the pinned workspace. An active human User schema with a numeric ID is required. The API matches that ID and workspace with one active user and one organisation role. Email and forwarded names grant nothing. Mutations require the exact Origin. Memory-only 30-minute sessions bind to the same person and expire on process replacement. Workspace and role revocation must be exercised in the actual proxy. Deny access at the platform immediately on offboarding, then revoke the Workbench account in maintenance.
5. Reserve a dedicated direct PostgreSQL 16+ database with [PostGIS 3+ in public](https://learn.microsoft.com/en-us/azure/databricks/oltp/projects/extensions). Use direct endpoint metadata, with `pg_host` matching `status.hosts.host` from [Get endpoint](https://docs.databricks.com/api/postgres/v1/get-endpoint). Set `endpoint` to the full projects/branches/endpoints resource name. Require port 5432 and one simple lowercase database name. Grant the principals only the platform rights required to read this endpoint, [generate credentials](https://docs.databricks.com/api/postgres/v1/generate-database-credential) and connect. Configure OAuth Postgres roles named by their application UUIDs. Never give the app a database password. The server refreshes workspace OAuth before expiry and requests a new database token on each physical connection. Libpq uses `verify-full` and system trust. Reject transaction poolers, alternate hosts, arbitrary libpq settings and untrusted certificates.
6. **Remove effective CREATE before first startup and after every binding change.** [Adding Lakebase](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/lakebase) can grant CONNECT and CREATE automatically. Use a DBA to set the equivalent of the following on the dedicated database. Substitute quoted principal IDs. The database owner retains extension management. The separate `migrator` needs CREATE in public and ownership of Workbench objects for upgrades. The app and optional job need CONNECT and public USAGE without ownership, role memberships, elevated attributes, grant options, broad default grants or CREATE in any schema. If managed privileges cannot be narrowed, stop. Never start with a temporary exception.

```sql
REVOKE CREATE ON DATABASE workbench FROM PUBLIC, "<runtime-uuid>";
REVOKE CREATE ON SCHEMA public FROM PUBLIC, "<runtime-uuid>";
GRANT CONNECT ON DATABASE workbench TO "<runtime-uuid>", "<migrator-uuid>";
GRANT USAGE ON SCHEMA public TO "<runtime-uuid>";
GRANT USAGE, CREATE ON SCHEMA public TO "<migrator-uuid>";
```

7. Use an empty, private [Unity Catalog volume](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/uc-volumes). Pin both its `/Volumes/catalog/schema/volume` path and its registered volume UUID. Require USE CATALOG and USE SCHEMA plus READ VOLUME and WRITE VOLUME for Apps and temporary maintenance. Check inherited grants, storage credentials, workspace bindings and direct storage access. No end-user or job grants. The adapter rechecks the registered volume ID before file operations and uses the workspace [Files API](https://docs.databricks.com/api/files/v2/upload-file), disables overwrite and compares bytes on conflicts. Writes require installation-prefixed keys. Email cleanup enumerates the specific email subtree. WRITE VOLUME is powerful enough to modify originals outside the application. Require separate recoverable backups and access auditing.

## Preflight, install and enrol

Use an isolated operator identity with an approved short-lived credential supplied through the environment. Set `UW_PROFILE` to the protected profile JSON, `DATABRICKS_HOST` to its workspace URL, `DATABRICKS_CLIENT_ID` to its migrator UUID and `DATABRICKS_CLIENT_SECRET` from the operator secret store. Disable tracing and command logging. Do not pass secrets as arguments. Keep the app stopped and jobs paused.

```sh
"$PYTHON" -I maintenance.py check
"$PYTHON" -I maintenance.py install
"$PYTHON" -I maintenance.py check
"$PYTHON" -I maintenance.py enrol < approved-person.json
```

The operator checks the store pair, database rights and known migration history. First install reserves the empty volume, migrates in a transaction, creates the organisation and roles without people, applies grants and completes the volume marker. Repeating install verifies or upgrades without resetting any account. An interrupted initial install can resume only on a matching reserved volume without existing users. A missing half, unknown revision, wrong marker or wrong volume requires investigation. Never edit markers to make a check pass.

Each approved-person input has one numeric workspace SCIM ID as a string, a lowercase email and a role key. For example, `{"user":"456","email":"reader@carrier.example","role":"underwriter"}` is synthetic. Enrol a distinct person per identity. Use existing Workbench role keys, including separate `configuration_owner` and `configuration_approver` when approved. There is no default administrator. Use `maintenance.py revoke` with the same input to disable access. Enrolment refuses duplicates. Role changes and reactivation require a separate reviewed process. Operator actions are logged under the migration principal. Keep a named-human change record in IT's system.

Remove the operator's temporary access and credentials. In the restricted workspace, upload **only a fresh copy of app_source**. For the first deployment change the final command argument in the private staged copy from `serve` to `check`. The one-shot preflight exits after printing `App preflight passed.` and may appear stopped in Apps. Require that explicit success marker. Inspect exit and logs. Restore the reviewed `serve` command, verify the source digest and deploy the same version. Startup performs the same verification. It never migrates, seeds, enrols, schedules work or replays intake. The browser flow is **Continue → Intake** as an enrolled underwriter. Try a denied user first. Use an invented email with an attachment. With AI off, classify it manually, add a synthetic broker if needed, save and download. Stop and start compute, sign in again and compare the downloaded bytes.

One direct connection holds a shared maintenance lock and an exclusive server lock. The heartbeat checks the original backend and both locks every five seconds. Failure or a stalled probe exits the process. Stop before replacement, including upgrades and scale changes. Probe detection is bounded but cannot provide instantaneous fencing during a network partition. Drain prior to maintenance and verify termination independently. Existing pools allow 19 ordinary connections plus the lease. Test capacity, reconnects and revocation during credential rollover.

## Optional services

**Daily brief.** Leave `job` absent for the default installation. For a trial add the third service principal UUID as `job` to the profile, grant only the same basic connection and schema usage as the app, remove CREATE and run install during maintenance. The grant list limits writes to brief and tick records. Grant no Files, model or App management rights. Use [Lakeflow Jobs Run as](https://learn.microsoft.com/en-us/azure/databricks/jobs/how-to/run-jobs-with-service-principals) with that principal and an isolated dedicated classic cluster. Review `job.json`, replace its example principal and compute ID, and restrict its workspace folder to the job identity and release operators. Update both paths if relocating. Provision `/local_disk0/uw-workbench/bin/python` as an isolated Python 3.13.18 environment synced from the same frozen project. Stage only `lakeflow.py`, `brief.py` and clean `app_source/` beside each other. The wrapper invokes the locked interpreter. Generic serverless Python and shared interactive clusters are excluded.

Set protected cluster variables `DATABRICKS_WORKSPACE_ID`, `DATABRICKS_HOST`, `UW_PROFILE`, `UW_JOB=briefs-v1` and job-only OAuth client ID and secret in `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` using private secret references. Ensure no other user can read the environment or modify code. Confirm the effective job identity and execute one manual test before enabling the paused schedule. Every hourly check uses the organisation's local brief hour, initially 06:00 America/New_York. A shared maintenance lock and an exclusive job transaction lock protect the due check, weekday briefs and dated tick record. Failure rolls back the transaction. Replays skip a recorded day. Standing work, follow-ups, mail, model jobs, live lookups and the full tick are excluded. To disable, pause and drain, remove the job's access and credentials, then remove the profile field and preflight again.

**Person-started file reviews.** Leave `ai` absent and bind no model by default. A separate IT decision is required before any networked synthetic test. Only the [OpenAI Responses passthrough](https://learn.microsoft.com/en-us/azure/databricks/machine-learning/model-serving/query-openai-responses) with an external Azure OpenAI deployment is supported. Pay-per-token endpoints reject `store`. Custom chat, split routes, fallback, guardrails that alter payloads, inference capture, tools hosted by the model and previous-response sessions are unsupported. Verify the actual Azure deployment, approval, API version, region, logging, caching and retention at every hop. Metadata alone cannot establish them.

In a private copy add an App resource `{"name":"review","serving_endpoint":{"name":"approved-review","permission":"CAN_QUERY"}}` and the `app.yaml` env entry `{name: UW_MODEL, valueFrom: review}`. Add the following object as `ai` to the private profile after replacing example values. The rates are illustrative test inputs and require independently verified upper bounds in USD per million tokens.

```json
{
  "name": "approved-review",
  "endpoint_id": "example-id",
  "config_version": 1,
  "model": "gpt-5-2025-08-07",
  "azure_host": "example.openai.azure.com",
  "deployment": "approved-gpt",
  "effort": "high",
  "input_rate": "2",
  "output_rate": "5"
}
```

Recheck permissions, hashes and preflight. The app verifies one ready external deployment and configuration before each turn. The [GPT-5 snapshot](https://developers.openai.com/api/docs/models/gpt-5) must support stateless encrypted reasoning, `store=false`, the exact returned model ID and complete usage. The Workbench reserves a conservative per-turn allowance of 400,000 input and 16,000 output tokens against the run cap at the supplied rates. There is no transport retry. Provider fees, concurrent runs, in-flight work after cancellation and missing usage need separate platform spend and time controls. No physical cancellation of a dispatched provider request is promised.

Approve versioned skill files through the usual two-person workflow. The existing human Run action covers one active Property or Casualty line. Mixed and dropped lines are refused. File reviews read existing playbook flags only. They cannot launch a separate reading, use web or earlier-submission tools, or request a recommendation. Ordinary ingestion AI and managed models remain disabled. Completion requires reading the approved recording method and every document page, including the original email when present. An unreadable page, refused tool or failed event write prevents retirement of earlier findings. Raw responses, checked and unchecked evidence and served text are sensitive. Verify deletion, backup expiry and access before any trial. To turn reviews off, drain work, remove the binding, grant, env entry and profile option, then repeat preflight.

**UW Intelligence.** Offline only. Use `(cd app_source/api && ../.venv/bin/python -m app.agent.package verify ../../offline/intelligence-demo.json "$EXPECTED_SHA256")` with a reviewed independent digest on an isolated host. No private corpus, online reference service or live retrieval tool is distributed.

## Reproducing the local evidence

On a private POSIX test machine with the approved Python and pnpm caches, PostgreSQL 16+ tools, PostGIS and Chromium for Playwright, run the following from the source checkout. The SDK check needs a separate test environment with `databricks-sdk==0.176.0` and `PyYAML==6.0.5`. Neither library is an Apps dependency.

```sh
"$SDK_PYTHON" -I scripts/check-databricks.py
python3 -I -u scripts/test-databricks.py "$ARCHIVE"
uv run --frozen pytest api/tests/test_databricks.py api/tests/test_agent_foundry.py
```

The browser test creates a private temporary cluster and stops it. It leaves the extracted source, synthetic state and screenshots in the directory it prints. The HTTP and libpq replacements exist only in the test process. They check request shapes and connection options. PostgreSQL runs through a local socket, so this test cannot establish TLS, cloud IAM or the real proxy. Run the repository tests with a dedicated `TEST_DATABASE_URL` that may be emptied.

## Rollback and IT acceptance

Pause Jobs, block new requests, drain all sessions, stop compute and confirm the locks are free. Take a coordinated backup of the database and complete volume with version IDs, original hashes and deletion ledger. Preserve audit history. If the schema and pair are unchanged, restore the preceding approved immutable build, bindings and profile and repeat preflight. After a schema change, restore both snapshots into an isolated recovery environment and prove the pins, original bytes, account revocations and deletions before any cutover. New resource identifiers require reviewed recovery and re-pairing. This preview has no automatic rebind, downgrade or replay. Do not bypass identity or grants to recover service.

IT must separately verify private networking and header replacement, least privilege and revocation, Linux runtime, direct verified TLS, token rotation, proxy limits, exclusive replacement after backend loss, backup reconciliation, parser isolation, export safety, concurrent access and deletion. Require release signing, independent code and security review, named approvals, operational monitoring and a restore drill. Optional jobs and model access require their own acceptance. The first local proof exercises software against doubles and cannot clear any of these workspace gates.
