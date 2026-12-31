# Underwriter agents on Microsoft Foundry and offline UW Intelligence

The agents of the **AI check** can use a customer’s Azure OpenAI Responses deployment for Property and Casualty. The default remains Managed Agents. The two paths share the approved skills, instructions, tools and evidence checks in [depth contract §17](contracts/depth.md).

UW Intelligence is a separate, offline reference exercise. No live runner reads a release. Enabling a Microsoft deployment does not enable the library. The [architecture proposal](plans/enterprise-connectors.md) records the earlier v1 experiment. Use the v2 format below for the [current implementation](plans/2026-12-15-0930-feat-foundry-runner-uw-intelligence-plan.md).

## Build and rehearse the private installation

For a customer host or a private rehearsal, follow the [installation guide](installation.md). These installations start with AI off. The customer profile can opt in to a single Foundry GPT deployment for both agents and ordinary model tasks. The existing development defaults below apply to source checkouts.

For maintainers, use a clean committed tree with Git, Python 3.14 or newer, uv 0.13.7, Node 24.22.3 and pnpm 10.28.0. Prepare the locked web dependencies with pnpm install --frozen-lockfile in web, and provision the Python 3.14 wheel cache and Playwright Chromium from approved sources. Put matching PostgreSQL and PostGIS tools on PATH. From the repository root, choose a new private destination outside Git for each build.

```sh
umask 077
OUT=$(mktemp -d "$HOME/uw-release.XXXXXXXX")
make install-package OUT="$OUT"
python3 -I scripts/test-install.py "$OUT"/uw-workbench-*.tar.gz
```

The build reads HEAD and uses offline caches. The test extracts the archive independently, checks its manifest, exercises both wizard choices in Chromium, installs only the local rehearsal and verifies original bytes after a full service and database restart. It leaves a private temporary directory with synthetic stores and screenshots at the path it prints. It contacts no provider. Inspect the payload and compare independent rebuild digests before any authorised release.

## Reproduce the pilot without credentials

Run from the Workbench root with the workspace dependencies installed. The package commands need no database. Choose a new output path each time. Build refuses to overwrite a file.

```sh
umask 077
release_dir=$(mktemp -d)
fixtures=api/tests/fixtures
uv run --frozen python -m app.agent.package build \
  "$fixtures/intelligence-catalog.json" \
  "$fixtures/intelligence-selection.json" \
  "$release_dir/intelligence-demo.json"
uv run --frozen python -m app.agent.package verify \
  "$release_dir/intelligence-demo.json" \
  a037d70162317796cc821cd75c0cf219d858fc681878f49ec819cc1139de4c63
cmp "$release_dir/intelligence-demo.json" "$fixtures/intelligence-demo.json"
```

Build prints the SHA-256 of the output bytes. Verify checks the independently supplied digest and should report five synthetic references. A failed command returns nonzero. The example digest above applies only to these invented inputs.

Use a workspace test PostgreSQL database with PostGIS for the next commands. The tests use synthetic submissions, an HTTP transport double for the installed SDK and a stand-in for the separate playbook reading. They require no service keys.

```sh
uv run --frozen pytest api/tests/test_agent_foundry.py \
  api/tests/test_intelligence_package.py api/tests/test_intelligence.py
uv run --frozen pytest api/tests/test_agent_foundry.py -k offline_rehearsal
```

1. The mixed-file test posts to the real AI check endpoint as Priya and asks for both agents. It starts two independent reviews. Each makes four Responses requests, receives approved skill content and document pages through local functions, and finishes after a playbook request. Check the matched call IDs and the stored answers in `test_run_action_both_agents`.
2. Both agents record a supported comparison and an invented quote. Only the supported one verifies. No fact or stage changes. This tests execution and evidence checks. It provides no measure of underwriting accuracy.
3. The offline rehearsal binds a release when each run is prepared and observes the existing skill request. It resolves Property repairs and Casualty fleet guidance beside the tool, then repeats with the package absent. Neither the model request nor the case evidence or model transcript contains the reference. Both normal reviews can finish in either case.
4. The lookup suite also checks general liability event operations, workers compensation temporary crew and excess underlying limits. It runs on the existing replay path, independently of Foundry.

## Configure a Microsoft pilot

Keep the following settings on the API process. These settings apply to the whole installation. Compose passes them through to the API. Use an approved secret injection mechanism for `FOUNDRY_API_KEY`, such as the existing Key Vault integration. Never put the key into a command, file, issue or log. An Anthropic key and a hosted agent are unnecessary for this path.

| Setting | Required value |
| --- | --- |
| `AGENT_RUNNER` | `foundry-gpt` to opt in. Default `managed`. |
| `MODEL_ROUTE`, `MODEL_MODE` | `foundry-gpt` and `live`. These also select the route for ordinary tasks, including the playbook reading. |
| `FOUNDRY_OPENAI_BASE_URL` | `https://<resource>.openai.azure.com/openai/v1/` or `https://<resource>.services.ai.azure.com/openai/v1/`. Use the lowercase resource host. No project path, deployment path, query, custom port or redirect. |
| `MODEL_NAME`, `MODEL_EFFORT` | Exact deployment name and a reasoning effort the deployment accepts. Default effort is `high`. This runner refuses `max`. |
| `AGENT_INPUT_USD_PER_MILLION`, `AGENT_OUTPUT_USD_PER_MILLION` | Two positive decimal USD rates per million tokens, each with up to six digits before and six after the decimal point. No default rates. |

This pilot uses key authentication through the OpenAI SDK. Entra token acquisition, alternate gateways, sovereign cloud hostnames, `foundry-claude`, hosted Foundry agents and built-in web tools are outside this path. Missing credentials, web enabled, invalid rates, incompatible model mode or endpoint cause a refusal. A deployment that rejects the request fails the run. There is no automatic provider change.

Before enabling a customer deployment, have IT verify the resource, geography, data retention, access controls, filters, context window, reasoning effort, tool schema support, encrypted reasoning continuation and token accounting. Qualify the ordinary model tasks on the same deployment. See Microsoft’s [Responses guide](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/responses), [v1 API reference](https://learn.microsoft.com/en-us/rest/api/aifoundry/azureopenai/responses) and [supported schema types](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/structured-outputs). The local tests exercise the protocol without qualifying a live resource.

### Start and inspect a run

1. In **Skill files**, retain an approved version for both agents. The person who submits a new version cannot approve it. Under **The agent’s settings**, turn off **The web search** and set **The cap on a run**. The switch belongs to the organisation. It defaults to on.
2. After the deployment has been authorised and the API restarted, a person with `agent:run` opens a file in review, then **AI check** under **More topics** if needed, and selects **Run the AI check (paid)**. It runs both agents for a mixed file. Each agent has its own cap. The API commits before scheduling and refuses a second check while one is running.
3. Inspect the steps and findings. A person checks sources and decides what to do. A failed or capped review leaves earlier findings current. Only a finished run supersedes them. A playbook refusal remains visible in its step. The three deferred agent steps remain unavailable.
4. For investigation use the existing activity log, definition and protected write-once run record. The definition stores the deployment in `remote_agent_id`, protocol number 1 in `remote_agent_version` and resource host in `remote_environment_id`. The `foundry-` definition version identifies Workbench instructions and schemas. These values never identify a hosted agent. Responses creates no remote session to delete.

### Spend, privacy and failure limits

- Workbench sends the system instructions, permitted function definitions and a first message containing the reference and relevant lines. Later requests replay previous output items, encrypted reasoning and tool answers, including any skill and case text read. Each result matches a `call_id`. The requests use `store=false` and omit `previous_response_id`. The provider still processes that text. Treat the stored event record as confidential case material.
- Each turn checks current user, organisation, submission, stage and lines before sending and again on return. Each tool rechecks its own authority. Unknown tools, duplicate IDs, invalid arguments, incomplete output and refusals stop unsafe continuation. A prose-only reply cannot finish a fresh review. No SDK retries or redirects occur on agent turns.
- IT supplies conservative list rates covering the deployment’s actual billing terms. The local estimate charges every reported input token, including repeated and cached input, and every reported output token. Sum exact USD amounts and round upward to cents for the stored cost. Missing or inconsistent usage fails the run with unknown total, even after earlier successful turns. No price is inferred from a deployment name.
- The displayed cost is an estimate based on the configured rates. The current request can cross the cap. Workbench stops before another request. The check against the playbook and the summary, which follow the agents, use model calls of their own outside this cap. Each run has a ten-minute deadline, at most 64 Responses requests, 256 tool calls and 16,000 output tokens per request. The SDK timeout is at most 60 seconds per operation and shrinks with remaining time. A request already sent cannot be recalled. No automatic resume follows interruption.
- To roll back, stop new runs, let active work finish, restore the prior runner and matching model route, then restart the API. Restore the previous web setting if appropriate. Deletion still removes local records. If old Managed Agents sessions need deletion while the Foundry runner is selected, deletion logs the failed remote cleanup. Plan that cleanup with the original provider.

## Curate a reference release

The read-only source review at UW Intelligence revision `a7ed88e` found research catalogs, offline guides and draft skills. It identified no approved live release. The builder consumes a local, authorised copy of either `intelligence/catalog.json` or `intelligence/phase1/knowledge.json` and a separate reviewed selection. It downloads nothing. Keep private inputs and outputs outside this repository.

Use [the synthetic selection](../api/tests/fixtures/intelligence-selection.json) as the shape. The selection is the only source of note text.

| Input | What to verify |
| --- | --- |
| Catalog | Exact SHA-256 of the file bytes and catalog version. `workbench_lines` maps property to P, general liability to G, commercial auto to A, workers compensation to W and excess to X as in [the fixture](../api/tests/fixtures/intelligence-catalog.json). Every selected criterion ID must exist once, agree with its line and name the source in both its source list and the source dictionary. Unmapped rows are never exported. |
| Selection | Schema `uw-intelligence-selection-v1`, release ID, catalog identity, kind, organisation, reviewer, approval record and date, and review-by date. Use one unambiguous note per exact line and topic, at most 500 notes of up to 500 characters each. Name the criterion ID, source ID and a locator within that edition. |
| Editions | Exactly one edition per selected source, with the rights holder, clearance record, use `offline-reference`, explicit limits and permission expiry. Only use wording and locators covered by those records. |
| Approval | The sample uses `synthetic`, null organisation and `simulated` for both approval and rights. A `reviewed` release requires the carrier organisation UUID, `approved` review and `cleared` rights. Independently inspect the underlying carrier approval and owner permission for the exact excerpts. The program cannot grant rights, verify a signature or discover a subsequent revocation by itself. |

Repeat the build command with the authorised local inputs and an unused private output path. Have the reviewer reproduce the build, check the resulting bytes and distribute the trusted SHA-256 separately from the package. Verify against that digest before use. The v2 output includes the approved words, catalog identity, criterion, source edition, locator, rights and release review. The compiler sorts by line and topic. It rejects duplicate keys, invalid metadata, oversized input and unapproved or expired material. The catalog limit is 16 MiB. Selections and packages are each limited to 1 MiB. Dates are inclusive in UTC.

### Offline access

Set `INTELLIGENCE_DEMO_ENABLED=true`, `INTELLIGENCE_DEMO_ORGANISATION_ID` to the exact test tenant UUID, `INTELLIGENCE_DEMO_BUNDLE` to an absolute local file and `INTELLIGENCE_DEMO_BUNDLE_SHA256` to the trusted digest **only in the offline harness**. The tests set and restore these. The demo defaults to disabled and synthetic only. A separately authorised offline exercise with reviewed material must explicitly construct `Rehearsal("reviewed")` and match the carrier UUID in the package.

Create one `Rehearsal` for the exercise. At each run’s preparation call `pin = rehearsal.prepare(ctx)` once with the server’s tool context. Pass that pin to `lookup(ctx, line, topic, pin=pin)` in a fresh tool transaction. Identity is held in memory for the exercise. No active run resumes after restart. A changed release requires a new run. Every read revalidates permissions, case, scope, digest and dates. No case information goes to the source repository.

| Result | Meaning |
| --- | --- |
| `disabled` | The local switch is off. |
| `unavailable` | Missing configuration or unreadable file. |
| `denied` | Access, tenant, line, run, release kind, approval or rights do not allow use. |
| `invalid` | Malformed input, unknown schema, bad integrity or ambiguous topics. |
| `stale` | Review or permission expired, or another valid release replaced the pinned one. |
| `no_match` | An authorised, valid release lacks that exact line and topic. |
| `found` | One cited note. Its provenance is reference guidance only. |

Withdraw access by disabling the harness or removing the release and its trusted digest. Restart after environment changes. Do not reissue a changed package under an old approval. A missing release never blocks a normal agent review.

## Proposed §17 amendment for live use

**Pending owner, rights-holder and carrier approval.** The current A4 registry remains closed. This proposal adds no live tool, migration or permission.

1. Amend A4 and the tool table to allow one optional step 2 function `lookup_intelligence(line, topic)` for both agents. Accept only an active requested line of that agent and a controlled topic identifier. Derive the tenant, actor, submission, approved skill version and run from the server. Require current `agent:run` and `submission:read` on every invocation. Accept no case text, URLs, paths or release selectors from the model. Only offer the function under an explicitly enabled organisation policy.
2. Amend A9–A11 and A19 to record the verified release ID, SHA-256, rights and approval references, review date and provider with the run at start, including absence. Persist immutable, tenant-scoped release history and audited revocation. Reject changed or revoked releases during use. Add contract-owned storage, access tests, retention and deletion rules before implementation.
3. Amend A12, A13 and A21 for the seven outcomes above. Only `found` may return bounded reference text and provenance, and only if separate rights allow that provider to process it. Show it as reference guidance with edition and locator, apart from case evidence. Keep retained citations resolvable and mark superseded or withdrawn references. A reference can never verify a quote, become a fact, affect a tier, score or price, or direct a decision. Keep the current two-person skill approval route for methods used as skills.
4. Obtain deployment security review, signed releases and a revocation process, approve the UI and access matrix, version the tool definitions and instructions, and run representative accuracy and false-alarm evaluations before any live exposure. No such approval is implied by this pilot.
