# Underwriting workbench

A workbench for commercial underwriting (general liability, commercial auto, workers compensation, excess and property): it takes a broker's submission in, clears it, triages it against the carrier's own appetite guide, assembles the risk, and hands it off ready for rating with a recommended endorsement set. It does not rate, quote or bind; existing software does. See the [build plan](docs/plan.md).

**Status:** milestones 0 (foundations), 1 (intake and extraction) and 1b (design refresh) are built. A broker's email, uploaded as an `.eml` file, becomes a structured submission: attachments stored unchanged, each document classified, read by an extraction provider, checked, and put in front of a person beside its source. Next: the foundation step, the whole-path contract, then clearance, triage, risk, hand-off and portfolio built in parallel lanes (plan section 11).

The built-in extraction calls Claude and needs your Anthropic API key. **It has not yet been run against the live API**, so there is no accuracy baseline: see [Extraction accuracy](#extraction-accuracy).

![Review screen: a loss run beside its extracted claims, with the source of the selected value highlighted](docs/screenshots/m1-review-claim.png)

The screenshots were taken from the running stack with a stand-in for the model that answers from the generator's answer key (the provider version reads `answer-key-stand-in`). They show the screens working, not Claude's reading.

## Read first

- [Build plan](docs/plan.md): scope, screens, architecture, data model and milestones.
- [Competitive research](docs/research.md): what three vendors in this category built, and what this project takes from each.
- [User manual](docs/manual/README.md): a walk-through for a new user, one slide deck for each role, every step taken from clicking through the running app.

## Run it

You need Docker.

```sh
docker compose up --build
```

Then open <http://localhost:5173> and choose a role. The first start creates the database, applies the migrations and seeds 50 submissions. Later starts keep the data.

To read emails and documents the API needs a language model. Put your own Anthropic API key in a file named `.env` in the repository root (it is git-ignored; never commit a key):

```sh
ANTHROPIC_API_KEY=sk-ant-...
```

Without a key everything still starts. Uploaded emails are stored with their attachments, then wait in the intake queue saying that no model is configured; "Try again" finishes them once a key is set.

The model can also be reached through Microsoft Foundry: Claude (`MODEL_ROUTE=foundry-claude`) or a GPT deployment (`MODEL_ROUTE=foundry-gpt`), with the Foundry resource's key in `FOUNDRY_API_KEY`, the resource's address and the deployment's name in `MODEL_NAME` (`.env.example` lists the lines; `docs/lanes/bg-foundry-route.md` says how each route works). The Anthropic route is the default. A route that lacks a setting has no model and says which setting; no route ever stands in for another. The Intake page names the model and its route.

| What | Where |
|---|---|
| Web app | <http://localhost:5173> |
| API, with interactive docs | <http://localhost:8000/docs> |
| PostgreSQL with PostGIS | `localhost:5432`, user, password and database all `workbench` |
| Azurite (local stand-in for Azure Blob Storage) | `localhost:10000` |

To stop: `docker compose down`. To delete the data as well: `docker compose down --volumes`.

If a port is taken, set `WEB_PORT`, `API_PORT`, `DB_PORT` or `BLOB_PORT` before starting.

### Choose a demo role

Choose one of the first four roles below, or open **More roles** for the other four. Selecting a role signs you in immediately. To switch roles, open your name in the top bar and sign out.

| Role | Demo account | Examples of work |
|---|---|---|
| Underwriter | Priya Venkataraman | Review submissions and decide whether to hand them off for rating |
| Underwriting manager | Constance Achterberg | Assign submissions and track the team's work |
| Head of the profit centre | Silas Thorvaldsen | Review the portfolio and approve or return proposed changes |
| Chief underwriting officer | Margarethe Oyelaran | Set portfolio targets and submit changes to the appetite guide |
| Underwriting assistant | Dexter Lindgren | Resolve intake and clearance issues and check extracted values |
| Pricing actuary | Ignatius Bello | Review losses and load development and trend factors |
| Administrator | Rowan Castellane | Manage outside senders and their connections |
| Technical lead | Wendeline Marchetti | Review suggestions and feedback |

Each role opens one existing demo account. Other underwriters still have their own assignments and activity history. The API enforces permissions. Production sign-in is planned through Microsoft Entra ID (plan section 12).

## Intake: from a broker's email to a reviewed submission

1. **Get some emails.** `make inbox` renders nine synthetic broker emails into `synth/out/inbox/`, for submissions that are not in the seeded book: complete packages, one whose loss runs arrive in a later reply, one email carrying two submissions, and one that is not a submission. `answer_key.json` beside them holds the right answer for every printed value.
2. **Upload them** on the Intake page (underwriter, assistant or manager). Each email and attachment is stored unchanged in Blob Storage. The page shows each email being worked and what it became.
3. **What the workbench does with each one:**
   - reads the email: new submission, follow-up or unrelated, and whether it carries several submissions. A reply in a thread it already knows is placed without the model;
   - classifies each attachment: application, statement of values, loss run or other;
   - hands each document to the extraction provider configured for its type;
   - checks what comes back (below) and writes proposed facts, each with its document, page or cell, quote, and the provider and version that read it.
4. **Review** on the submission's "Documents and extracted values" screen: the document on the left, values on the right. Click a value to highlight where it was read. Confirm it, or correct it with a reason; the value first proposed is kept. Values the checks flagged are marked and can be filtered.

Clicking an email's subject on the Intake page opens it: what it was read as and why, its attachments and how far each has got, and the submission it became. An email read as unrelated can be overruled there. Whoever uploaded an email, or a manager, can also delete it with a reason, for example one that carried real data: it goes with everything read from it, and what the activity history said about it is blanked, while the history keeps who did what and when.

Anything uncertain waits on the Intake page for a person, with the reason: an unsure reading, an unknown sender, a document that could not be classified, a provider that read nothing. Nothing is dropped silently.

Loss runs arrive as one claim per row: claim number, policy period, date of loss, date reported, line, status (open, closed, reopened), paid, reserved and description, with the carrier and valuation date.

![Intake page](docs/screenshots/m1-intake.png)

### Checks on every provider's output

Whichever provider read a document, its output goes through the same checks before anything is stored:

| Check | What happens when it fails |
|---|---|
| The field exists in the schema and the value is of its type | The value is rejected and reported on the run |
| The quoted text is on the stated page, or in the stated cell | The fact is marked "source not found" and its confidence capped |
| A quoted number actually shows the value | Flagged |
| No page, cell or quote given | Stored, marked unevidenced, reviewed more closely |
| Loss-run claims add up to the stated totals and count; every claim has a number, status and date | Reported on the run and on the claim |
| A statement of values adds up to its stated total | Reported on the run |
| Named insured, effective date, carrier and addresses agree across the documents and the email | Reported on the submission and flagged on the fact |
| A second, independent reading of the critical fields (named insured, dates, values, totals) agrees | The disagreement is flagged; the value is not changed |

### Extraction providers

Reading values out of a document goes through a provider: a plain Python function, one per slot.

| Slot | Documents | Setting |
|---|---|---|
| Submission documents | Application, statement of values | `EXTRACTION_PROVIDER_SUBMISSION_DOCUMENTS` |
| Loss runs | Loss runs, PDF or Excel | `EXTRACTION_PROVIDER_LOSS_RUNS` |

Each is `builtin` (the default) or `in-house`.

- **`builtin`** is the workbench's own attempt. PDFs go to Claude whole, and every value comes back with its page and a verbatim quote. Spreadsheets are read by code; the model only says which column holds which field, so no number is retyped by a model.
- **`in-house`** holds the place of your own, separately built extraction capability. It does not exist yet, so the placeholder returns no values: selecting it runs the whole path and shows that nothing was read. When the capability exists, the two functions in `api/app/extraction/placeholder.py` import it or wrap a call to it.

Switching a slot is that one setting and a restart. Every run records the provider, its version and its output as received, so both stay on the record.

### The central mailbox (continuous inbox)

Brokers' emails are sent, or forwarded, to one submissions mailbox, which intake checks continuously. Each email is read as a new submission, unrelated, or an update to an open submission: from the reply chain when there is one, and otherwise from its content, comparing the insured, the effective date or year, the broker and how close its date is to the submission's earlier emails. A forwarded email is read as the original (its broker, date and subject), and the Intake page shows who forwarded it.

- **On a review link:** `infra/azure/setup-mailbox.sh` connects a shared mailbox in your Microsoft 365 developer tenant (see "Review links" below). A scheduled check every 2 minutes takes in what has arrived, even while the link sleeps, and moves each message to a "Taken in" folder. The Intake page shows the mailbox and when it was last checked.
- **On your computer:** without a mailbox the stand-in is a folder: drop `.eml` files into `.local/mailbox/` and run `make poll` (once) or `cd api && uv run python -m app.intake.poll --every 60` (keeps checking). Set `INTAKE_MAILBOX`, `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID` and `GRAPH_CLIENT_SECRET` to read the real one instead.

## Extraction accuracy

The generator knows the right answer for every value it prints, so any provider can be scored field by field.

```sh
make eval-record   # call the model for every test-set document, save each response (needs your key)
make eval          # score from the saved responses: no key, no cost, same result every time
MODEL_ROUTE=foundry-gpt MODEL_NAME=gpt-5-mini make eval   # the GPT route's report, in evals/out/foundry-gpt
```

A report holds one route and says so in its first line, with the model, the effort and the mode; a recording made on one route is never replayed on another. Two routes are compared as two reports side by side, never as one figure. `infra/azure/record-accuracy.sh` records one route with its key read from Key Vault into that one command (`MODEL_ROUTE=foundry-gpt` reads `foundry-api-key`).

The test set is 72 documents from 24 synthetic submissions (2,710 labelled values), with every layout in rotation. The report (`evals/out/report.md`) gives accuracy per field for each provider and document type, by layout, how much evidence was verified, and the first mistakes. CI runs `make eval` on every push and puts the report in the run summary.

If accuracy falls on loss runs or applications, use the [PDF difficulty ranks](docs/pdf-difficulty.md) for a manual comparison alongside the report's layout breakdown.

**No baseline has been measured yet, on purpose.** Measuring and tuning extraction is saved for a later milestone, once the provider for each slot is settled (it may be a third-party one). Until then the report shows the built-in provider as "not measured" (it never guesses) and the placeholder at 0%. When the time comes, GitHub Actions → "Measure extraction accuracy" → Run workflow, naming the providers to measure: it takes your key from Key Vault, runs the test set (about $25–45 for the built-in provider's first full run, 30–60 minutes), commits the responses under `evals/recordings/`, and CI reports the same numbers from then on. `make eval-record` does the same on your computer with your key.

## Review links

`main` has a standing link on Azure, to open on a phone or laptop with nothing to install. A lane in progress is reviewed on the stack in its own Conductor workspace (the Run button), which starts in seconds; it gets an Azure link only when you ask for one, since a build takes about half an hour. Every link is behind a gate: you sign in with your Microsoft account first, and only the accounts named in `infra/azure/setup-review-gate.sh` get through.

- **What you see.** After the gate, choose a demo role without a second password. The workbench has 50 seeded synthetic submissions. The `main` link also takes in the sample broker emails on its first start and reads them with Claude, so the review screen has extracted documents to look at. Use synthetic data only.
- **It sleeps when nobody uses it.** The first visit after a quiet spell takes up to a minute while it wakes; after that it is quick.
- **Where the link appears.** Every push to `main` updates `uw-workbench-main`; a lane's branch (`m2a-clearance`, or `kai622-byte/m2a-clearance` with the owner's prefix) gets `uw-workbench-m2a` only when the workflow is run by hand on it (`gh workflow run review-link.yml --ref <branch>`, or "Run workflow" on the Actions tab). Deleting the branch removes its link, if it has one, database, document folder and any mailbox job. The link is shown in the GitHub Actions run summary ("Review link").
- **The model key** goes only to the links named in the `REVIEW_MODEL_KEY_LINKS` repository variable (`main` when unset; a lane is added when its work order says it calls the model). Test copies never get it.
- **A green build means a working link behind a working gate.** A new version is started beside the running one, reachable only from the build's own address; the build checks through the gate that it answers, that its database and document storage work and that a demo user can sign in, and that a request without a gate session is refused. Only then does it take the traffic and open to the internet. If a check fails, the previous version keeps running. Then the build starts a throwaway copy (same images, its own empty database, no gate, no API key, reachable only from the build), runs the browser tests in `web/e2e` against it, and deletes it. The tests never touch what you are reviewing.

### Setting it up, once

1. Use your Azure account, and set a budget alert first: Azure portal > Cost Management > Budgets, for example $30 a month.
2. Open Azure Cloud Shell (<https://shell.azure.com>, Bash) and paste:

   ```sh
   gh auth login --hostname github.com --git-protocol https --web
   gh api -H "Accept: application/vnd.github.raw" "repos/kai622-byte/UW-Workbench/contents/infra/azure/setup-review-links.sh?ref=m1-intake-extraction" | bash
   ```

   It takes about 15 minutes, mostly creating the database. Near the middle it asks for an Anthropic API key: use a separate key with a low monthly spending limit, because anyone with a link can make it read documents. Press Enter to skip; emails are then stored and wait for a person, and you can add a key later with the command the run summary shows.
3. Name who may open the links: `GATE_USERS="you@example.com" infra/azure/setup-review-gate.sh` (signed in to Azure and GitHub as the directory's owner). Run it again to change the list or renew its secret (`ROTATE_SECRET=1`, yearly).
4. That is all: the next push publishes the link.

The script is safe to run again: it reuses what exists. It handles a new Azure account, where the smallest database size is not offered in every region, and where a failed attempt can hold a server name for a while.

**Shared with Build-Mode-Messenger.** Your subscription may hold only one Container Apps environment (the space the apps run in), and Build-Mode-Messenger's already uses it. So this project's apps run in Messenger's environment, in East US 2. Everything else is this project's own, in `uw-workbench-review`: database, documents, secrets, images and the apps themselves. This project's GitHub Actions may only place apps in Messenger's environment and read it; it cannot change or delete the environment or anything of Messenger's. App logs go to Messenger's log workspace. If Azure later allows a second environment, running the setup again moves the links to their own, and their addresses change once.

### Connecting the central mailbox (optional)

After the setup above, run `infra/azure/setup-mailbox.sh` in Cloud Shell, the same way. It asks for your Microsoft 365 developer tenant (for example `contoso.onmicrosoft.com`), the mailbox address (default `submissions@` that tenant) and which milestone's link should watch it, and has you sign in to the tenant as its admin twice (once for Microsoft Entra, once for Exchange). It creates the shared mailbox (no licence needed), an app that can read and move mail in that one mailbox and nothing else, and saves the app's secret in Key Vault. The next publish starts the check every 2 minutes. The secret lasts 6 months; run the script again to renew it. **Send or forward synthetic emails only.**

### Emailing suggestions (optional)

A suggestion sent from the Suggest panel is always listed in the workbench. To have it emailed too, as written and with its screenshots, to the one inbox you name, run `infra/azure/setup-suggestion-mail.sh` once after the setup above, signed in to Azure and GitHub: from a checkout, or in Cloud Shell the way its first lines show. It asks for the inbox's address, the mail server (default `smtp.gmail.com`, port 587, which takes STARTTLS), the sender's user name, its From address (default the user name) and its password, hidden as you type. Before storing anything it sends a test message to the inbox with those values, verifying the server's certificate; if the server refuses, it prints the server's answer and stores nothing. Then it saves the inbox, the user name, the From address and the password in Key Vault (`suggestion-inbox`, `suggestion-smtp-username`, `suggestion-mail-from`, `suggestion-smtp-password`), and the host and port as the repository variables `SUGGESTION_SMTP_HOST` and `SUGGESTION_SMTP_PORT`. Every link that is not a test copy passes them to its API from its next build, and its build summary says whether suggestions on it are emailed or listed only; a test copy never gets them, and a link whose secrets are incomplete gets none of them.

- **The sender.** A Google account kept only for this is simplest: turn on 2-Step Verification and give the script an app password. An app password can read the whole mailbox it belongs to, so the script warns, and asks before going on, if the sender is the inbox itself.
- **The test message** may be filed as spam: look there, mark it as not spam and add a filter for the sender.
- Run the script again to change any of it; it replaces the four secrets and the two variables.

### What it costs

| Part | Cost |
|---|---|
| The apps (Azure Container Apps) | Nothing while asleep. Awake time comes out of Azure's monthly free allowance, which covers roughly 50 hours awake a month; beyond that about 11 cents an hour per awake link |
| Database (PostgreSQL, smallest size) | About $16 a month, from the first day: Azure's 12-month free allowance covers one such server, and Build-Mode-Messenger's already uses it |
| Image registry (Basic) | About $5 a month |
| Document storage, Key Vault, logs | A few cents a month |
| Mailbox check every 2 minutes, if connected | About $0–2 a month (a 2-minute check, mostly within the free allowance) |
| Anthropic, if a key is saved | Very roughly $5 to $10 once on the `main` link for the sample emails, and $0.50 to $1 per email you upload. Not yet measured |

So about $21 a month for Azure, whatever the number of links. Delete the resource group `uw-workbench-review` to stop all of it.

### How it is protected

- GitHub Actions signs in to Azure through a trust link (workload identity federation): no Azure password or key is stored in GitHub. It can change only the `uw-workbench-review` resource group; on Messenger's environment it may only place apps.
- The mailbox app can read and move mail in the one submissions mailbox only, and has no permission anywhere else in the tenant; its secret is in Key Vault and only the scheduled check receives it.
- The database password, the sign-in signing secret and the Anthropic key live in Azure Key Vault and reach the app as Container Apps secrets. They are never committed, and the build masks them in its logs.
- The suggestion inbox's address, the sender's user name and From address and its password live in Key Vault too, and reach only the API of links that are not test copies, as Container Apps secrets. The build masks each as it reads it, so no address shows in a build log or summary; none is written in the repository or a repository variable, which hold only the mail server's host and port.
- Documents are kept in Azure Blob Storage, which the app reaches as its own Azure identity. Storage keys are switched off, so none exists to leak.
- Every link is gated by Azure's sign-in layer in front of both containers, on every path: only people assigned to the gate's app registration can sign in to it, and the link accepts only the accounts named. The build itself is allowed through with its own token, to check the link. Inside the gate, the workbench's own session travels in the `X-Workbench-Session` header. Test copies have no gate but answer only the build's address.

Files: `infra/azure/setup-review-links.sh` (one-time setup), `infra/azure/setup-review-gate.sh` (the gate and who may pass it), `infra/azure/setup-mailbox.sh` (connect the central mailbox), `infra/azure/setup-suggestion-mail.sh` (email suggestions to one inbox), `infra/azure/deploy-review.sh` (publish one link), `infra/azure/recover-review.sh` (put a link back after a cancelled build), `infra/azure/remove-review.sh` (remove a lane's link or a throwaway copy), `infra/azure/review-lib.sh` (shared by those three), `.github/workflows/review-link.yml` (runs on pushes to `main`, by hand on a lane branch, and on branch deletion; skipped until setup has run), `web/Dockerfile.static` and `web/nginx.conf` (the web app as the link serves it).

## Seed data

Seeding is deterministic: the same seed and as-of date always give the same 50 submissions. The first start seeds as of today, so times in stage look current.

The generated data is also saved as JSON in `synth/out/ground_truth.json`.

```sh
make reseed                          # delete everything and seed again (code on your machine)
docker compose down --volumes        # same, for the Docker stack: the next start seeds again

uv run uw-synth --seed 7 --count 200 --out synth/out/sample.json   # just generate JSON
uv run uw-synth-docs --skip 50 --count 8 --out synth/out/inbox      # broker emails with documents
cd api && uv run python -m app.seed --reset --seed 7 --count 200 --as-of 2026-11-16
```

## Develop

You need [uv](https://docs.astral.sh/uv/), Node 22 and [pnpm](https://pnpm.io). Run `make` to list every command.

```sh
make install     # Python and web dependencies
make services    # PostgreSQL and Azurite in Docker
cp .env.example .env
make seed        # migrate, and seed if the database is empty
make api         # API with reload, http://localhost:8000/docs
make web         # web app, http://localhost:5173 (in a second terminal)
```

For local timing, run `make api-preview` and `make web-preview` in two terminals. They use the same database and ports as development. The API runs without reload and Vite builds and serves the production bundle, forwarding `/api` to `API_PORT`. Restart after changes to rebuild. Use `make api` and `make web` for live editing.

In a configured workspace with local PostgreSQL, stop the workspace stack with `bash scripts/conductor/down.sh`, then run `PREVIEW=1 bash scripts/conductor/up.sh` for a detached preview. Stop it the same way. Omit `PREVIEW=1` to return to development.

Without Docker, `scripts/local-postgres.sh start` runs a PostgreSQL 16 that is installed on the machine (it needs PostGIS). With `AZURE_STORAGE_CONNECTION_STRING` empty, files are kept in `.local/documents/` instead of Blob Storage.

### Conductor workspaces

`.conductor/settings.toml` gives every Conductor workspace its own databases and ports, so several can run and test at once. Its setup script (`scripts/conductor/setup.sh`, safe to run again) checks for uv, Node 22+, pnpm, PostgreSQL with PostGIS and the Playwright browser, and stops with a message naming what is missing. It installs the dependencies, starts the PostgreSQL server shared by all workspaces if it is not running (`~/.local/uw-pgdata`, port 5432), creates `uw_<workspace>_<checksum>_dev` and `uw_<workspace>_<checksum>_test` (the checksum is of the workspace folder, so two workspaces never share a database), writes `.env` (web app on `CONDUCTOR_PORT`, API on the next port; documents in `.local/documents`, no Azurite) and seeds the development database. Lines in `.env` it does not manage, such as `ANTHROPIC_API_KEY`, are kept. The Run button starts the API and the web app on those ports; archiving the workspace drops its two databases. `PG_BIN`, `UW_PGDATA` and `UW_PGPORT` point it at another PostgreSQL.

`orca.yaml` runs the same setup script when Orca creates a workspace (an agent started there waits for it), and the same archive script when Orca removes one. Orca gives no ports, so outside Conductor the setup script takes ten from the workspace folder's checksum, between 20000 and 29999, and writes them to `.env`; `bash scripts/conductor/run.sh` then starts the stack on them.

## Test

```sh
make check       # lint, type-check and test; CI also runs the browser tests (AGENTS.md, Commands)
make lint
make typecheck
make test
```

The Python tests need PostgreSQL running (`make services`). They use a separate `workbench_test` database and never touch development data. The run seeds it once and keeps it as a template database (`workbench_test_seeded`); `make test` runs the suite on four workers (pytest-xdist), each on its own copy (`workbench_test_gw0` to `_gw3`), and a run that finishes drops the template and the copies (archiving a Conductor workspace drops any a crashed run left). So the database role must be able to create databases, as the one `make services` and CI start with is. A plain `uv run pytest` runs on one process. GitHub Actions runs the same checks on every push and pull request.

No test calls the Anthropic API. Tests that run the pipeline end to end use a stand-in model that answers from the generator's answer key (`evals/uw_evals/answer_key_model.py`). That proves the workbench's own work: storage, routing, the provider interface, the checks, the facts. It says nothing about how well Claude reads a document, which only the accuracy report measures.

## Layout

```
api/        FastAPI service: models, migrations, sign-in, permissions, seeding
  app/intake/       email capture, reading, classification, checks, facts, mailbox
  app/extraction/   the provider interface, the two slots, built-in and placeholder
  app/llm.py        the only module that talks to a language model
web/        React application; e2e/ holds the browser tests run against review links
infra/      Azure review links: setup, deploy and remove scripts
synth/      Synthetic data generator and document renderer
evals/      Labelled test set, accuracy report, recorded model responses
docs/       The plan and the research
```

## Platform

The target platform is Azure: Container Apps, Azure Database for PostgreSQL, Blob Storage, Entra ID and Key Vault. Locally, Docker Compose stands in for each. Language-model calls use your own Anthropic API key (`ANTHROPIC_API_KEY` in `.env`) and the model `claude-opus-5-5`.

## The idea in three lines

- **Evidence.** Every value extracted from a submission links to the page it came from.
- **An appetite guide the carrier controls.** The chief underwriting officer uploads the appetite guide; a model drafts rules; only confirmed rules rank submissions.
- **The workbench never rates.** It stops at ready for rating. A premium appears only inside an outcome someone recorded.
