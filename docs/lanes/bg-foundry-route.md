# Lane `bg-foundry-route`: the second model route, Claude and a GPT model through Microsoft Foundry

| | |
|---|---|
| Branch | `bg-foundry-route` (Conductor prefixes it with `kai622-byte/`). No `m<digit>` prefix: it is a background lane, not a stage's, and gets no review link by its name |
| Review link | Reviewed on the stack in this workspace. The owner asked on 23 November 2026 for one link on the GPT route after Part 3, to try D11 for real; it is started by hand on this branch once, and removed when the branch is deleted |
| Model and effort | Opus 5.5, high, for the code. This work order was written on Fable 5.2 |
| Starts after | The owner's approval of this work order, given on 23 November 2026 with the answers in "Answered by the owner". `main` at e3b11f2 or later |
| Its link gets the model key | `main` and every other link stay on the Anthropic route, the default (the owner, 23 November 2026; D1, D11). This lane's own link, asked for by the owner, gets the Foundry key and no Anthropic key: its name is added to `REVIEW_MODEL_KEY_LINKS` and `REVIEW_FOUNDRY_LINKS` |
| Cut line if it must split | (1) Parts 1 and 2: the routes in `app/llm.py`, their tests, accuracy per route. (2) Part 3: the review links |

A background lane (plan section 11, "Background lanes"; section 7, the "Model" row; section 9, implementation notes). The owner asked for it on 23 November 2026. Read `AGENTS.md`, plan sections 2, 6, 7, 9, 10 and 11, and `api/app/llm.py` whole. There is no contract step behind this lane: this work order is where its settings and its one dependency are declared, and the owner's approval of it stands for the contract's.

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes"). Estimate from actuals: a whole lane took one and a half to two hours of agent time, Codex rounds included.

## What the owner gave (23 November 2026)

- One Foundry resource of the owner's own (an AIServices resource in Canada East) with one chat deployment, `gpt-5-mini` (model gpt-5-mini, version 2025-08-07, GlobalStandard), and an embedding deployment this lane does not use. Its addresses are the owner's and are **not written in this repository**: not as a default, not in a test, not in this file. They are set in the workspace's `.env` (which git ignores) and, for a link, in repository variables.
- **No Claude deployment.** Microsoft's own table shows no Claude model in Canada East, and Claude in Foundry needs a paid subscription with pay-as-you-go billing. So Claude through Foundry is built here and tested against a stand-in, and first runs live at work (plan section 9 says the same).
- The key is the Key Vault secret `foundry-api-key`, in the vault the repository variable `AZURE_KEY_VAULT` names (the secret is there; only its name was read). It is never written to a file. A live call at home needs the owner's say-so each time: one run, the key read from Key Vault into that one process's environment.
- **Decided by the owner on 23 November 2026** (asked which GPT deployment is the default, the owner answered "GPTDefault", then settled it): **Anthropic stays the default route.** The Foundry routes are chosen by setting only and are off by default. `gpt-5-mini` is the GPT deployment to use when the GPT route is chosen: it is named in the setting (`MODEL_NAME=gpt-5-mini` in `.env`, `REVIEW_FOUNDRY_MODEL` for a link), and the code holds no deployment name of its own, since a deployment's name belongs to the resource it is on.
- The Foundry project address (`.../api/projects/<project>`) is not used: it serves Foundry's agent and project services, and neither route here needs it.

## What the owner will judge

1. **With nothing set, nothing changes.** The stack runs on the Anthropic route as today, `make check` is green, and `make eval` gives the report `main` gives: no recording is orphaned.
2. **The GPT route reads a submission.** With the route set in this workspace's `.env` and the key given for that one run, the Intake page says "Model gpt-5-mini, route foundry-gpt". Upload a sample broker email (`make inbox`): the email is read, each document classified and its values extracted with page and quote, and every fact names `builtin 1.0.0+gpt-5-mini` as its source. Whatever the model could not do is a finding with its reason, never a missing value passed off as read.
3. **Accuracy per route.** One report for the GPT route beside the Anthropic one, per field, each naming its route, model and effort. No figure mixes two routes.
4. **Claude through Foundry** is judged by its tests alone, with the list of what its first live run at work must confirm (section "First run at work").

## Decisions

**D1. Settings.** All in `app/config.py`, each with an off default, so an unset environment is today's behaviour.

| Setting | Default | Meaning |
|---|---|---|
| `MODEL_ROUTE` | `anthropic` | `anthropic`, `foundry-claude` or `foundry-gpt`. Anthropic is the default route (the owner, 23 November 2026); a Foundry route runs only where this setting names it. Any other word stops the API at start; it never picks a route for you |
| `FOUNDRY_API_KEY` | empty | The key of the Foundry resource, for either Foundry route. Never committed, never in `.env.example` with a value |
| `FOUNDRY_OPENAI_BASE_URL` | empty | The resource's OpenAI v1 address (`https://<resource>.openai.azure.com/openai/v1`), for `foundry-gpt` |
| `FOUNDRY_ANTHROPIC_BASE_URL` | empty | The resource's Anthropic address (`https://<resource>.services.ai.azure.com/anthropic`), for `foundry-claude` |
| `MODEL_NAME` | `claude-opus-5-5` (as today) | What the route calls: an Anthropic model on `anthropic`, a **deployment name** on a Foundry route. On `foundry-gpt` it must be set outright (`"model_name" in settings.model_fields_set`), to `gpt-5-mini` on the owner's resource: the code holds no default GPT deployment, and `.env.example` shows the line commented out |
| `MODEL_EFFORT`, `MODEL_MODE`, `MODEL_RECORDINGS_DIR`, `ANTHROPIC_API_KEY` | as today | Unchanged |

`MODEL_NAME` stays the one name because seven files outside this lane read `settings.model_name`; a name per route would make each of them wrong.

**D2. How `get_client()` picks.** By `MODEL_ROUTE` alone, then `MODEL_MODE` as today (live, record, replay).

| Route | Client | It needs |
|---|---|---|
| `anthropic` | `anthropic.Anthropic` (today's `AnthropicModelClient`, request unchanged) | `ANTHROPIC_API_KEY` |
| `foundry-claude` | `anthropic.AnthropicFoundry(api_key=, base_url=)` | `FOUNDRY_API_KEY`, `FOUNDRY_ANTHROPIC_BASE_URL` |
| `foundry-gpt` | `openai.OpenAI(base_url=, api_key=)`, the Responses API | `FOUNDRY_API_KEY`, `FOUNDRY_OPENAI_BASE_URL`, `MODEL_NAME` set outright |

A route that lacks something gets `NoModelClient`, whose message names the route and the missing settings (their names, never a value). **There is no fallback between routes**: with `MODEL_ROUTE=foundry-gpt` and only an Anthropic key, there is no model, and emails wait as they do today with no key. Key authentication only; signing in with the app's managed identity is left for later.

**D3. How `status()` reports.** Its three answers stay, because the web app and `app/risk/shapes.py` read them: `replay` when `MODEL_MODE=replay` whatever the route; `configured` when the chosen route has everything D2 lists; `not_configured` otherwise. A new `llm.route()` gives the route's name. `GET /api/health` and the intake configuration gain `model_route`, and the Intake page's line reads "Model <name>, route <route>".

**D4. The SDKs and the one new dependency.** Checked on 23 November 2026 against the installed package, PyPI and both vendors' documentation, not from memory.

- Claude through Foundry needs **nothing new**: `AnthropicFoundry` is in the `anthropic` package already installed (2.8.0, `anthropic/lib/foundry.py`), with no extra.
- GPT needs **`openai`** (3.57.0 on PyPI, Apache-2.0, Python 3.10 or later, built on the same `httpx2` as `anthropic`). Microsoft's v1 address takes the plain `OpenAI` client, not `AzureOpenAI`, needs no `api-version`, and takes the deployment name as `model`. Microsoft recommends the Responses API for its OpenAI models, lists Canada East for it, and lists gpt-5-mini 2025-08-07 for the Responses API, structured outputs, streaming and image input.
- **How it is added.** A dependency known in advance comes with the contract; this work order is that. The first commit of Part 1, after rebasing on `main`, adds `openai>=3.57,<4` to `api/pyproject.toml` and regenerates `uv.lock` with `uv lock`, in a commit of its own. The lockfile is never merged by hand: if `main`'s lockfile moves, rebase and regenerate. The plan records it (sections 7 and 9).
- Only `app/llm.py` imports either SDK. Part 1 starts by reading the installed `openai` package's Responses types; where they differ from the shapes below, the installed package governs and the report says so.

**D5. Structured output on GPT.** The schema goes as a strict JSON schema: `text.format = {type: "json_schema", name, schema, strict: true}`, the name made from the task. Strict mode asks more than our callers promise: the root is an object; every object lists every property as required and sets `additionalProperties: false`; an optional value is a union with `null`; none of `minimum`, `maximum`, `multipleOf`, `minLength`, `maxLength`, `pattern`, `format`, `minItems`, `maxItems`, `uniqueItems`, `patternProperties`, `propertyNames` and their like; and, on Azure, at most 100 properties and five levels of nesting.

- Measured on 23 November 2026: **14 of the 15 schemas the product sends already fit as written** (deepest three levels, largest 28 properties, none of the refused keywords, no `$ref`).
- The one that does not is the triage assistant's (`app/triage/assistant.py`, `settings.tier_points`): a map with open keys, which strict mode cannot say. Anthropic's own documentation refuses the same shape with a 400, so it most likely fails on today's route too. Not checked live. **Fixed in this lane** (the owner, 23 November 2026): one small commit in `app/triage/assistant.py` makes tier points a list of tier and points and raises its prompt version; no recording exists for that task, so none is orphaned.
- **When a schema does not fit, the call is refused before it is sent**: `llm.schema_misfits(schema)` lists the reasons, and the GPT client raises `ModelError` naming the task, the route and each reason. Every caller already turns a `ModelError` into its own finding or failure line. Nothing rewrites a schema, loosens `strict`, drops to free-form JSON or tries another route.
- A test walks every schema the product sends and fails when one stops fitting, with the known misfit listed by name, so a new schema that GPT cannot take fails in CI and not at work.
- On the two Claude routes the schema goes as today and the API's own 400 is the refusal; the same test reports them against Anthropic's documented rules.

**D6. A PDF on GPT.** `Part.kind == "pdf"` becomes an `input_file` part with the bytes as a base64 data address and a neutral file name (the real name is already in the text part), in the same order as today: the document, then the text. The model is given each page's text and image. Limits: 50 MB a file and 50 MB a request, checked before sending. When GPT cannot take a PDF (too large, refused by the API as unreadable, a deployment without image input), that is a `ModelError` with the API's reason, and the document waits for a person as it does today. **The text of a PDF is never sent in its place**: that would be a different reading passed off as the same one.

**D7. The GPT request, and what comes back.**

- Sent: `model` (the deployment), `instructions` (our `system`), the parts, `text.format` (D5), `reasoning.effort`, `max_output_tokens`, `store: false`, and `prompt_cache_key` made from the task and prompt version. Streamed, for the reason the Anthropic call is. Never `temperature` or `top_p`.
- **`store: false` on every call**: without it the service keeps each response for 30 days. A test asserts it.
- Came back as a refusal part: `ModelError` "declined". Came back incomplete at the token limit: "cut off". Stopped by the content filter: "declined", with the filter's reason. No text, or not JSON: as today.
- A rejected key, no permission, an address that cannot be reached, or a deployment that does not exist: `ModelUnavailable`, so work waits and nothing is marked failed for a wrong setting. Any other error: `ModelError` with the status and message. No retries of our own beyond the SDK's.

**D8. Effort, tokens and usage.**

- `MODEL_EFFORT` is passed as it is. By Microsoft's page gpt-5-mini takes `minimal`, `low`, `medium` and `high`; `xhigh` and `max` belong to later models and the API refuses them, which arrives as a `ModelError` saying so. The value is not clamped. `.env.example` says which values this deployment takes.
- `max_output_tokens` on GPT covers reasoning and the answer together, and a small answer can be cut off before a word of it is written. The caller's `max_tokens` keeps meaning "room for the answer": the GPT client adds one fixed reserve for reasoning (25,000 tokens, Microsoft's own guidance, one named constant), and the "cut off" message gives both numbers. The first recording run counts cut-off answers per task; the report gives the count.
- `Reply.usage` keeps its four keys with one meaning on every route: `input_tokens` is input not read from the cache (GPT's figure includes cached tokens, so they are subtracted), `cache_read_input_tokens` is GPT's `cached_tokens`, `cache_creation_input_tokens` is 0, `output_tokens` as reported. GPT adds `reasoning_tokens`. `Reply.model` is the model that answered, as reported, which on Foundry differs from the deployment's name.

**D9. Claude through Foundry.** The same request as the Anthropic route, with two things left out: the `fallbacks` setting and its beta flag, which Foundry does not offer. A request a safety classifier declines is therefore a `ModelError` on this route, and the document waits for a person; no other model is tried. One request builder serves both Claude routes, so they cannot drift.

**D10. Recordings and accuracy, per route.**

- `request_key` gains the route and the effort. For the Anthropic route at effort `high` it hashes exactly as it does today, so all 149 recordings stay valid (a test recomputes the key of a recording already in the repository). For anything else the route and effort are part of the hash. Without this, a Foundry deployment named `claude-opus-5-5`, Foundry's default name, would replay the Anthropic route's recordings as its own.
- `RecordedModelClient` reads the route and effort from the settings unless given them, so the callers outside this lane that build one (two in the product, one test) need no change. A recording saved on a Foundry route also names its route and effort.
- `make eval` and `make eval-record` run one route: the one the environment names. `make eval` with nothing set is today's command and CI's. `MODEL_ROUTE=foundry-gpt MODEL_NAME=gpt-5-mini make eval` replays that route's recordings into `evals/out/foundry-gpt/`.
- **A report holds one route** and says so in its first line: route, model or deployment, effort, mode. Comparing two routes is two reports side by side. No table adds or averages across routes.
- A live recording at home is `infra/azure/record-accuracy.sh` run by the agent on the owner's say-so: it reads `foundry-api-key` for a Foundry route and sets it for its child process alone. It prints the masking line only inside GitHub Actions, since on a terminal that line would print the key.
- The answer-key stand-in stays in tests. Its answers are never in a report.

**D11. Review links.** `deploy-review.sh` passes the Foundry settings only to links named in a new repository variable, `REVIEW_FOUNDRY_LINKS`, empty by default. With it empty the script writes the app definition it writes today.

- A link named there, also named in `REVIEW_MODEL_KEY_LINKS`, and not a test twin, gets `MODEL_ROUTE` (`REVIEW_FOUNDRY_ROUTE`), `MODEL_NAME` (`REVIEW_FOUNDRY_MODEL`), its route's address (`FOUNDRY_OPENAI_BASE_URL` or `FOUNDRY_ANTHROPIC_BASE_URL`, repository variables) and `FOUNDRY_API_KEY` from Key Vault through `kv_secret`, masked, as a secret of the app. It gets no Anthropic key: one route, one key.
- Every build replaces the whole app definition, so all of it is in the spec the script writes, for the app and for the mailbox job alike.
- A link asked to run on Foundry with a variable or the secret missing fails its build with the reason. It is never published on another route.
- **A background lane's link has a name.** Today only `main` and a lane code (`m2a`) name a link, so a `bg-` branch has none. A branch `bg-<word>-...`, with or without Conductor's prefix, gives the link `bg<word>`: this lane's is `bgfoundry` (`uw-workbench-bgfoundry`). The rule is one pattern in `review-link.yml`, `deploy-review.sh` and `remove-review.sh`. As for a lane, the link is built only when the workflow is run by hand on the branch, never on a push, and deleting the branch removes it with its twin, database and documents.
- `review-link.yml` passes the new variables through. Part 3 is checked by `shellcheck` and by reading, and then by the one link the owner asked for on 23 November 2026: the workflow run by hand on this branch, once, on the GPT route. No other link is started.

**D12. Prompts.** One wording per task for every route. No prompt changes in this lane, so no prompt version changes. Whether GPT needs wording of its own is decided from the measured report, not guessed: if it does, that wording is a new prompt with its own version beside it, and D10 keeps its recordings apart.

**D13. What does not change.** No migration, no permission, no enum, no new action or route. No test calls a live model: `api/tests/conftest.py` blanks the new settings as it blanks `ANTHROPIC_API_KEY`, so a workspace `.env` naming a Foundry route cannot reach a test.

## Parts

Each part ends with `/review` on its diff, fixes, then a Codex round.

1. **The routes.** The dependency commit; D1 to D9 and the hashing of D10; the tests; the route on the health answer and the Intake page. Codex round 1.
2. **Accuracy per route.** The rest of D10; the documents (`.env.example`, `README.md`, `AGENTS.md`, `evals/recordings/README.md`). Then, on the owner's say-so (given on 23 November 2026, for one run), one recording run on the GPT route (about 150 calls on synthetic documents), its recordings committed, and the report. One raw answer from that run is kept as a test fixture so the parser is tested on a real shape.
3. **Review links.** D11. Codex round 2 covers Parts 2 and 3; a third round only if the second finds something of substance.

## Left for later

- Signing in to Foundry with the app's managed identity in place of a key (both SDKs take a token provider, and `azure-identity` is installed).
- CI replaying a second route (`.github/workflows/ci.yml` is `bg-review-pack`'s while it is open) and a route input on the "Measure extraction accuracy" workflow.
- A model per step, and wording per route: both wait for measured accuracy and cost.
- A client-side fallback when Claude through Foundry declines a request.
- Recorded summaries and playbook flags for the seeded book on a route other than Anthropic: the seed replays only what is recorded for the route in use, and shows none otherwise.

## First run at work

Claude through Foundry has never answered this code. Its first live run must confirm, and the runbook lane carries this list: the deployment's name; that `output_config.format`, adaptive thinking and `effort` are accepted together; that a PDF `document` part is accepted; that `cache_control` is accepted; that the stream completes; and what `model` the answer reports. Record it then (`MODEL_ROUTE=foundry-claude make eval-record`) before trusting it.

## Files

| Owns | What for |
|---|---|
| `api/app/llm.py` | The three routes, `route()`, `schema_misfits`, the hashing |
| `api/app/config.py` (the language model block) | D1 |
| `api/tests/test_llm_routes.py` | Its tests |
| `.env.example`, `compose.yaml` (the model lines) | The new settings, empty |
| `infra/azure/deploy-review.sh`, `infra/azure/record-accuracy.sh` | D11, D10 |
| `infra/azure/remove-review.sh` (the name pattern only) | D11 |
| `docs/lanes/bg-foundry-route.md`, `evals/recordings/README.md` | This file; how recordings are kept per route |

One-line additions to files it does not own, approved with this work order: `api/pyproject.toml` and `uv.lock` (D4); `api/app/schemas.py` (`model_route` on `Health` and `IntakeConfig`), `api/app/main.py`, `api/app/intake/shapes.py`, `web/src/lib/api/intake.ts`, `web/src/pages/Intake.tsx` and its test (D3); `api/tests/conftest.py` and `evals/tests/test_scoring.py` (D13); `evals/uw_evals/report.py`, `drafting.py`, `playbook.py` and `Makefile` (the route in each report's first line, the output folder); `.github/workflows/review-link.yml` (D11); `AGENTS.md`, `README.md`, `docs/plan.md`.

Keeps off: `.github/workflows/ci.yml` and `docs/review-pack/` (`bg-review-pack`, open beside this lane; its model inventory names this route as in progress). Every prompt and every caller of `llm`, but for the one fix the owner approved: `api/app/triage/assistant.py` and its tests (D5).

## Tests it adds

None calls a live model. The SDKs are replaced at their HTTP transport where they allow it, so the real address, headers and body are asserted; otherwise at the SDK method, as the Anthropic test does today.

- Each route is chosen by `MODEL_ROUTE` alone; a route missing a setting is `not_configured` and its message names the setting; an Anthropic key is never used on a Foundry route, nor a Foundry key on the Anthropic one; `foundry-gpt` with `MODEL_NAME` left unset is not configured.
- The GPT request: the strict format, `store: false`, effort, the reserve, the PDF part and its order, no `temperature`.
- The GPT answers: a refusal, a cut-off, a filtered answer, no text and bad JSON are each a `ModelError`; a rejected key, a missing deployment and no connection are each `ModelUnavailable`.
- A schema that does not fit is refused with its reasons and nothing is sent; every schema the product sends is checked against each route's rules.
- A PDF over the limit is refused before sending; no text is sent in its place.
- Usage has one meaning across routes.
- The Claude-through-Foundry request has no `fallbacks` and no beta flag, and is otherwise the Anthropic one.
- `request_key`: unchanged for the Anthropic route at `high` (against a recording in the repository); different for each route and each effort. A recording made on one route is not replayed on another.
- `make eval` on the Anthropic route measures every document `main` measures.
- The Intake page shows the route. A browser test covers that line against the workspace's stack.

## Report at the end

The local address and what to click (the administrator, the Intake page, one uploaded sample email); screenshots under `.context/`; `make check`, the browser tests and both accuracy reports; what Codex found and what was fixed; the count of cut-off and refused answers on the GPT route; what was not run live (all of Claude through Foundry, and Part 3) and what was not done.

## Answered by the owner (23 November 2026)

1. **`openai` as a dependency** (D4): approved.
2. **One live run on the GPT route**: say-so given. It covers the recording run on synthetic documents, then the stack left running on that route for the owner to click. The key is read from Key Vault into that process only.
3. **The triage assistant's schema** (D5): fixed in this lane.
4. **A link on the GPT route** after Part 3: yes, one, to try D11 for real.

## Notes from the build (23 November 2026)

Where the code departs from the decisions above, or adds to them, and why. The decisions themselves are unchanged.

- **D8, usage.** The installed `openai` package (3.57.0) and the live answer both report `input_tokens_details.cache_write_tokens`. It is kept as `cache_creation_input_tokens` instead of 0, and `input_tokens` leaves out both what was read from and what was written to the cache, as on the Anthropic route.
- **D8, effort.** `MODEL_EFFORT` also takes `minimal`, which gpt-5-mini accepts (found by Codex, round 1). It is passed as it is; a value a route refuses is the API's error.
- **D7, the stream.** The GPT answer is read from the raw event stream (`responses.create(stream=True)`), not through the SDK's stream helper, whose own checks turned an error sent before the answer started into "could not be read" and lost the server's code and message. When the finished response leaves out its output, the items the stream already sent stand in.
- **D7, errors.** As D7 says, a rate limit or a server error is a `ModelError` (the document is marked failed), not `ModelUnavailable`; the SDK's own retries come first. The adversarial review suggested treating them as unavailable so work waits; that is the owner's call.
- **D9.** On `foundry-claude`, a deployment that does not exist (404) is `ModelUnavailable`, as on the GPT route, so a wrong setting does not mark documents failed. The Anthropic route's errors are as before.
- **D1, `MODEL_NAME` on foundry-gpt.** Besides being set outright, it must not be the Anthropic route's default model (`claude-opus-5-5`), which a line copied from `.env.example` or `compose.yaml` would set. The `.env.example` line is now a comment.
- **D5, the triage assistant.** Besides a tier given twice or one the settings do not hold, a list that leaves out a tier the settings hold is refused: the list replaces the tiers, so a tier left out would lose its points.
- **D10, the report.** Besides the first line, the report lists the answers the model gave that could not be used (refused, cut off, failed) per extraction task and per intake step, and an intake step's failed answer no longer stops the run.
- **D11.** A link named in `REVIEW_FOUNDRY_LINKS` but not in `REVIEW_MODEL_KEY_LINKS` is not built, so it is never published on another route. Until this lane merges, deleting the branch does not remove the `bgfoundry` link: the delete event runs `review-link.yml` from `main`, which does not yet know the `bg` pattern. Remove it with `infra/azure/remove-review.sh bgfoundry` if the branch is deleted unmerged.
- **D10, recordings of answers that could not be used** (found by Codex, round 2). A refused or cut-off answer (`ModelError`) is saved as a recording with its reason and raised again on replay, so a report replays as it was measured; delete its file to ask again. No model being reachable (`ModelUnavailable`) is never saved. This came after the first GPT recording pass had started, so that pass's unusable answers, if any, were not saved: its record-mode report is the measured one, and a replay shows them as not measured.
- **D11, names.** The background lane's word is at most 8 letters and digits (`bg-[a-z0-9]{1,8}`), so `uw-workbench-<link>-verify` and `uw-workbench-<link>-mailbox` stay within Azure's 32 characters; a longer word gives no link. Two background branches with the same word (`bg-fix-a`, `bg-fix-b`) would share a link, and deleting either would remove it: choose the word to be unique among open background lanes. The Foundry settings and the key are checked before the images are built and the database created (the key's check found by Codex, round 3); the Anthropic key is not read for a link on Foundry; `main` would take in the sample inbox with either key.
- **Files outside the table.** `api/tests/test_auth.py` gains `model_route` in the health answer it asserts (D3). `web/e2e/model-route.spec.ts` is the browser test of the Intake line. `api/tests/fixtures/foundry_gpt_answer.sse` is the raw answer kept from the live run.
