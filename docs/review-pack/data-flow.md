# Data flows

Two diagrams. The first is the workbench while it runs; the second is how code, secrets and images reach it. Every arrow has a number and a row below saying what crosses it, how the call is authenticated and where the code is. An arrow drawn dotted was not built when the diagram was drawn; its row says how it stands now.

What is drawn is what exists today: one review link on the owner's own Azure subscription, behind a gate, holding synthetic data. It is not the deployment at work. What differs at work is said in the last section.

## Separate installations

The [Apps](../databricks.md) and [host](../installation.md) paths use dedicated stores and separately approved identities. The trusted scanner sees the raw email, supplies a signed digest and owns quarantine disposal. The review integration approves a particular file generation. File reviews can disclose the approved skills, file text, tool answers and derived history to the selected processor. They require a fresh approval with each run. Keep provider processing, mailbox and real reference data off without separate authority. The optional brief job receives database privileges for its task and has no file or model grant. The Windows rehearsal uses only invented local data.

## What data there is

Every row below names its data by one of these classes. At home every one of them is synthetic: invented businesses and people, `.example` email addresses, tax identifiers that start `00-` (`AGENTS.md`, "Synthetic data"). The one exception is a handful of demonstration submissions that name real businesses with public details only, every figure, person and claim in them invented; a person renders and uploads them, and they are in no seeded book or inbox (`synth/uw_synth/inputs/real-business-cases.json`). The right-hand column is what the class becomes when the company's own submissions are loaded.

| Class | What it is | At work |
|---|---|---|
| Insured's business data | A business's legal name, addresses, tax identifier, industry, revenue, payroll, vehicles, premises and their values, limits requested | Confidential commercial data of the company's customers |
| Loss history | Policy periods, claims, dates of loss, amounts paid and reserved. A carrier's loss run can name a claimant and describe an injury | Can hold personal data of claimants, some of it about health |
| Broker contacts | A broker's people: names, email addresses, phone numbers, offices | Personal data of business contacts |
| Workbench users | Names, email addresses, roles, authority limits | Personal data of employees |
| The carrier's own documents | The appetite guide, the playbook, the profitability table, the endorsement rules, score settings | Proprietary to the company |
| The record of work | Facts with their provenance, rule results, scores, decisions, outcomes, and the activity log of who did what | The company's underwriting record |
| Secrets | The session secret, the database password, the model key, the gate's and the mailbox's client secrets, a sender's key, the suggestion mail's password (kept with the addresses it sends from and to) | Secrets |

## The running workbench

![The running workbench](data-flow.png)

Source: `docs/review-pack/data-flow.mmd`. The Excalidraw file beside it opens as one picture, because the converter cannot keep grouped boxes; change the source and render again.

| # | From, to | What crosses | How it is authenticated and protected | Where in the code |
|---|---|---|---|---|
| 1 | A person's browser to the gate | Everything a person reads and enters: all classes but secrets | HTTPS only. Azure's sign-in layer in front of the whole app lets in only the Microsoft accounts named for the gate, on every path, and sends anyone else to sign in | `infra/azure/deploy-review.sh` (`write_gate`), `infra/azure/setup-review-gate.sh` (`appRoleAssignmentRequired`) |
| 2 | An outside ingestion product to the gate | A submission as structured data in the published shape, with its documents when the product supplies them: insured's business data, loss history, broker contacts. At most 40 MB | The sender's key in `X-Workbench-Sender-Key`, stored only as a hash and compared in constant time. On a review link the gate stands in front of this route too, so only a caller the gate lets in reaches it; at home deliveries are posted to a local stack | `api/app/routers/ingestion.py` (`deliver`), `api/app/ingestion/keys.py` (`sender_for`), `docs/contracts/delivery.md` |
| 3 | The gate to the web container | As 1 and 2 | The gate's own session. The two containers share one app and one address | `web/nginx.conf` (`listen 8080`) |
| 4 | The web container to the API | As 1 and 2. An uploaded email is at most 40 MB; a suggestion's screenshots are at most 10 MB together | nginx forwards `/api/` inside the app. The API reads the session token from `X-Workbench-Session`, never from `Authorization`, checks its signature, audience and expiry, and checks the user is active and of the organisation the token names. Each route then checks a permission | `api/app/auth/deps.py` (`get_current_user`), `api/app/auth/tokens.py` (`read_token`), `api/app/auth/permissions.py` (`has_permission`) |
| 5 | The API to PostgreSQL | Every class but the original files. Secrets held here: a sender's key as a hash only | A connection string held as a secret of the app, TLS required. Every table carries its organisation and every query filters by it. The activity log refuses update, delete and truncate | `api/app/models/base.py` (`TenantMixin`), `api/migrations/versions/20261114_0001_core_schema.py` (`activity_event_append_only`) |
| 6 | The API to Blob Storage | The original files exactly as received: emails, attachments, deliveries, the uploaded appetite guide and playbook, files attached to the assistant's chat | The app's managed identity; no storage key exists. Written once and never overwritten; removed only when a person deletes the email they came with | `api/app/storage.py` (`BlobStore`), `api/app/intake/deletion.py` |
| 7 | A broker to the shared mailbox | A broker's email and its attachments | Ordinary email, from outside. Nothing here authenticates the sender; the workbench places an email with a known broker contact or holds it for a person | `api/app/intake/pipeline.py` (`unknown_sender`) |
| 8 | The mailbox job to Microsoft Graph | Emails read from the inbox, then moved once taken in | An app registration with a client secret, allowed to read and move mail in that one mailbox and nowhere else in the tenant | `api/app/intake/mailbox.py` (`with_client_secret`), `infra/azure/setup-mailbox.sh` |
| 9 | The scheduled jobs to the stores and the model | As 5, 6 and 10: the jobs are the API's own image, run on a schedule. The mailbox job takes in and reads emails, through the model. The tick writes each person's brief in words code gives it and calls no model | As 5, 6 and 10 | `api/app/intake/poll.py`, `api/app/tick/__init__.py` (`JOBS`), `infra/azure/deploy-review.sh` (`app.tick`) |
| 10 | The API to the model's provider | What each task sends, listed task by task in `docs/review-pack/model-inventory.md`. The widest: a whole PDF as the broker sent it (insured's business data; for a loss run, loss history), the text of an email, the pages of a submission's documents, and a submission's facts and claims for the summary. The carrier's appetite guide and playbook when one is uploaded | HTTPS, with the owner's API key. One module makes every call | `api/app/llm.py` (`AnthropicModelClient`) |
| 11 | The API to Microsoft Foundry | What 10 carries, only when `MODEL_ROUTE` names a Foundry route. With `AGENT_RUNNER` set to `foundry-gpt`, also what a run of an underwriter agent carries (13) | HTTPS, with the Foundry resource's own key. A route never falls back to another | `api/app/llm.py` (`FoundryGptClient`), `api/app/agent/foundry.py` (`FoundryRunner`), `docs/lanes/bg-foundry-route.md` |
| 12 | A person to Entra ID, for sign-in inside the app | Not built. Today a person past the gate picks a seeded user, with no password | Production readiness (plan section 12) | `api/app/routers/auth_demo.py` (`dev_login`) |
| 13 | The API to Anthropic's Managed Agents | A run of an underwriter agent: the submission's reference and lines to start, then everything a workbench tool returns: the documents' page text, the facts with their sources, the loss history, earlier submissions' values, outside findings, the playbook's flags, and the skill files the run reads (insured's business data, loss history, the carrier's own documents). Never a recorded outcome, and never the sanctions source. Every event of the run comes back and is stored | HTTPS, with the owner's API key, only on Anthropic's own route with a key set and the live mode. A person starts every run; each tool runs as that person, inside their organisation, with their permissions, checked at each call. A cap on each run's cost at list prices, set by the configuration owner. What the agent writes is checked by code against what the run was given and is never a fact | `api/app/llm.py` (`AgentPlatform`), `api/app/agent/tools/__init__.py` (`REGISTRY`), `api/app/agent/checks.py` (`check_side`), `api/app/agent/work.py` (`execute`) |
| 14 | Managed Agents to the web, on the provider's side | The words of each search the agent makes (the insured's name and what it searches for) and the addresses of the pages it reads. Only with the organisation's web switch on | Run by the provider, not by the workbench: no call leaves the API for it. What the pages said comes back in the run's events, where code checks each web finding against the page read | `api/app/agent/definition.py` (`platform_tools`), `api/app/outside/web.py` (`record`) |
| 15 | The API to the mail server named in settings | A person's suggestion about the workbench, exactly as typed, with the screenshots that person pasted (at most 4, PNG or JPEG, 10 MB together), and lines the workbench adds: the name and role of the person signed in, the screen's path, the copy's name, the time. A screenshot can hold any class the person had on screen. Sent only when that person presses Send, and only from a copy whose mail settings are set; with none set nothing leaves. No model reads it (plan section 14, point 74) | SMTP submission, upgraded with STARTTLS and the server's certificate verified, signed in with a user name and a password held as secrets of the API container. The recipient is the one inbox in the settings, and no request, record or screen can name another. Never from a test twin, a test or CI | `api/app/routers/suggestions.py` (`send_suggestion`), `api/app/suggestions/__init__.py` (`screenshots`), `api/app/suggestions/mail.py` (`_by_smtp`), `api/app/config.py` (`check_suggestion_mail`) |
| 16 | The mail server to the suggestion inbox | The message as the server accepted it. The sending account keeps a copy of what it sent | The mail provider's own delivery. The workbench does not see it: "emailed" means only that the server accepted the message | |

Three things the diagram shows by what it leaves out, each checked in the code on 23 November 2026, the first corrected on 9 December 2026:

- **The API calls nothing else.** Its calls out are to the model's provider (arrows 10 and 13), to Microsoft Graph, to Azure's storage and sign-in services, and to the mail server named in settings when a person sends a suggestion from a copy with mail set up (arrow 15). Two more are made only when their settings are on, which they are not by default, in the seed or in any test, and are not drawn: the public hazard services (`api/app/outside/public_hazards.py`) and OFAC's list service (`api/app/outside/ofac.py`). With those settings off, the outside data behind the connector, the hazard and crime grades and the sanctions list are files loaded with the synthetic world, not calls.
- **The web app calls nothing but the API.** It loads no script, font, map tile or analytics from another address.
- **The app never reads Key Vault.** Secrets reach it as secrets of the container app, put there by the build (arrow 6 of the second diagram).

On a laptop the same code runs against stand-ins: a directory in place of Blob Storage (`api/app/storage.py`, `LocalStore`), a folder in place of the mailbox (`api/app/intake/mailbox.py`), no gate, the model key in the developer's own `.env` or no model at all, and no mail server: with no mail settings a suggestion is listed and not emailed, and its message is written to a folder only when the workspace names one (`api/app/suggestions/mail.py`, `_keep_in_outbox`).

## Build and deploy

![Build and deploy](build-flow.png)

Source: `docs/review-pack/build-flow.mmd`, with an editable Excalidraw file beside it.

| # | From, to | What crosses | How it is authenticated and protected | Where in the code |
|---|---|---|---|---|
| 1 | A developer or a coding agent to GitHub | Source code, the synthetic world, recorded model responses of synthetic documents | The person's GitHub account. The repository is private | |
| 2 | The repository to CI | The source. CI is given no secret and does not sign in to Azure; model calls are replayed from recordings | Runs on every pull request and on pushes to `main` and lane branches | `.github/workflows/ci.yml` |
| 3 | CI to the run's artifacts | The accuracy report, the test parts' records, and from a push to `main` the bills of materials | Kept by GitHub with the run | `.github/workflows/ci.yml` |
| 4 | The repository to the review-link build | The source at one commit | Runs on a push to `main`, or by hand on a lane's branch | `.github/workflows/review-link.yml` |
| 5 | The build to Entra ID | A request for a token | GitHub's short-lived identity token, exchanged for an Azure sign-in. No password or key for Azure is stored in GitHub | `.github/workflows/review-link.yml` (`id-token: write`) |
| 6 | The build to Key Vault | Secrets, read at deploy time: the database password, the session secret, the gate's client secret, the model key, the mailbox's client secret, and, for a link that is not a test twin once the owner has stored them, the suggestion mail's password and the addresses it sends from and to | The build's Azure sign-in. Each value is masked in the build's log as it is read | `infra/azure/deploy-review.sh` (`kv_secret`) |
| 7 | The build to the container registry | The two images, built from the commit | The build's Azure sign-in | `infra/azure/deploy-review.sh` (`docker push`) |
| 8 | The build to the review link | The app's definition, which holds the secrets it needs, and the gate's settings | The definition is written only in the runner's temporary folder. While a new version is checked the app answers only the runner's address; the gate is applied and confirmed before that restriction is lifted | `infra/azure/deploy-review.sh` (`ipSecurityRestrictions`, `put_gate`) |
| 9 | The registry to the review link | The images | Pulled with the app's managed identity | `infra/azure/deploy-review.sh` (`registries`) |
| 10 | The build to a throwaway test twin | The same images with an empty database of its own | No gate; it answers only the runner's address, never gets a model key, and is deleted when the browser tests end | `.github/workflows/review-link.yml` (`Delete the twin`), `infra/azure/remove-review.sh` |
| 11 | The repository to the accuracy run, and back | The source out; recorded model responses of the synthetic test set back, committed to the branch it ran on | Started by hand only. It is the one workflow allowed to write to the repository | `.github/workflows/accuracy-baseline.yml` (`contents: write`) |
| 12 | The accuracy run to Key Vault | The model key | The run's Azure sign-in; the key is kept in that process only and masked in the log | `infra/azure/record-accuracy.sh` |
| 13 | The accuracy run to the model's provider | The synthetic test set: invented documents with known right answers | The owner's API key | `infra/azure/record-accuracy.sh` (`MODEL_MODE=record`) |
| 14 | A developer's laptop to the model's provider | Whatever the developer's local stack reads: synthetic emails and documents | The developer's own key, in a file git ignores | `.env.example` (`ANTHROPIC_API_KEY`) |

## What differs at work

This pack describes the build at home. Moving to the company's tenant (plan section 12) changes these arrows, and none of the changes is built:

- **Arrow 1 and 12.** The gate is a stand-in for sign-in. At work people sign in with Entra ID inside the app, and the development sign-in is switched off.
- **Arrow 2.** An ingestion product, if one is chosen, delivers from wherever it runs; the route then needs an edge of its own, which the gate is not.
- **Arrow 7.** Real broker mail arrives. At home only synthetic email is ever sent to the mailbox.
- **Arrows 10, 11, 13 and 14.** Insured and claimant data would go to a model, and with arrow 14 the insured's name to a web search. Which route, under which agreement, is IT's decision (plan section 14, open question 6); Managed Agents is not offered on Foundry, so at work the agents need IT security's approval or the second implementation of the loop (depth contract 17, A18, A21).
- **Arrow 5.** The link connects to the database as the server's administrator; `docs/review-pack/threat-model.md` lists it as open.
- **Arrows 15 and 16.** A screenshot pasted into a suggestion could show a real submission, and it would leave through the mail server to the inbox. The mail settings stay empty until IT security approves them; with them empty nothing is emailed and no screenshot is written anywhere.

## Approved and not yet drawn

Decided by the owner and not in the diagrams: hazard grades fetched from public sources with the location of an insured's premises (`docs/lanes/m5k-hazards.md`), a new arrow out of the API. The underwriter agents on Anthropic's Managed Agents, with a web search run on the provider's side (plan section 14, points 23 to 33), are in the code and drawn as arrows 13 and 14. The threat model says what each changes.
