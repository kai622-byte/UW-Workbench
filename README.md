# Underwriting workbench

A workbench for commercial property and casualty underwriting: it takes a broker's submission, or a renewal, from the inbox to a bindable quote. It stops at bind and hands the bound quote to a policy admin system. It does not rate: premiums come from the carrier's rating system and are stored as received.

**Status:** milestones 0 (foundations) and 1 (intake and extraction) are built. A broker's email, uploaded as an `.eml` file, becomes a structured submission: attachments stored unchanged, each document classified, read by an extraction provider, checked, and put in front of a person beside its source. Clearance and triage (milestone 2) come next.

The built-in extraction calls Claude and needs your Anthropic API key. **It has not yet been run against the live API**, so there is no accuracy baseline: see [Extraction accuracy](#extraction-accuracy).

![Review screen: a loss run beside its extracted claims, with the source of the selected value highlighted](docs/screenshots/m1-review-claim.png)

The screenshots were taken from the running stack with a stand-in for the model that answers from the generator's answer key (the provider version reads `answer-key-stand-in`). They show the screens working, not Claude's reading.

## Read first

- [Build plan](docs/plan.md): scope, screens, architecture, data model and milestones.
- [Competitive research](docs/research.md): what Kalepa, Federato and hyperexponential built, and what this project takes from each.

## Run it

You need Docker.

```sh
docker compose up --build
```

Then open <http://localhost:5173> and pick a user to sign in as. The first start creates the database, applies the migrations and seeds 50 submissions. Later starts keep the data.

To read emails and documents the API needs a language model. Put your own Anthropic API key in a file named `.env` in the repository root (it is git-ignored; never commit a key):

```sh
ANTHROPIC_API_KEY=sk-ant-...
```

Without a key everything still starts. Uploaded emails are stored with their attachments, then wait in the intake queue saying that no model is configured; "Try again" finishes them once a key is set.

| What | Where |
|---|---|
| Web app | <http://localhost:5173> |
| API, with interactive docs | <http://localhost:8000/docs> |
| PostgreSQL with PostGIS | `localhost:5432`, user, password and database all `workbench` |
| Azurite (local stand-in for Azure Blob Storage) | `localhost:10000` |

To stop: `docker compose down`. To delete the data as well: `docker compose down --volumes`.

If a port is taken, set `WEB_PORT`, `API_PORT`, `DB_PORT` or `BLOB_PORT` before starting.

### Who you can sign in as

Sign-in is a development login with no password. It is replaced by Microsoft Entra ID sign-in (OpenID Connect) in milestone 8.

| User | Role | Can |
|---|---|---|
| Priya Venkataraman, Tobias Ferreira, Halima Osei | Underwriter | Read, assign work to themselves, add notes, upload and resolve emails, confirm or correct extracted values |
| Dexter Lindgren | Underwriting assistant | Read, add notes, upload and resolve emails, confirm or correct extracted values |
| Constance Achterberg | Underwriting manager | All of the assistant's, plus assign to any underwriter and list users |
| Ignatius Bello | Pricing actuary | Read |
| Rowan Castellane | Administrator | Read, list users |

The API enforces these, not the screens. The organisation, people, brokers and insureds are all invented.

## Intake: from a broker's email to a reviewed submission

1. **Get some emails.** `make inbox` renders nine synthetic broker emails into `synth/out/inbox/`, for submissions that are not in the seeded book: complete packages, one whose loss runs arrive in a later reply, one email carrying two submissions, and one that is not a submission. `answer_key.json` beside them holds the right answer for every printed value.
2. **Upload them** on the Intake page (underwriter, assistant or manager). Each email and attachment is stored unchanged in Blob Storage. The page shows each email being worked and what it became.
3. **What the workbench does with each one:**
   - reads the email: new submission, follow-up or unrelated, and whether it carries several submissions. A reply in a thread it already knows is placed without the model;
   - classifies each attachment: application, statement of values, loss run or other;
   - hands each document to the extraction provider configured for its type;
   - checks what comes back (below) and writes proposed facts, each with its document, page or cell, quote, and the provider and version that read it.
4. **Review** on the submission's "Documents and extracted values" screen: the document on the left, values on the right. Click a value to highlight where it was read. Confirm it, or correct it with a reason; the value first proposed is kept. Values the checks flagged are marked and can be filtered.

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

### Mailbox polling

A real Microsoft 365 mailbox is not connected. Polling is built against a small interface with a folder as the local stand-in: drop `.eml` files into `.local/mailbox/` and run `make poll`. The Microsoft Graph implementation is outlined in `api/app/intake/mailbox.py` and left for milestone 8.

## Extraction accuracy

The generator knows the right answer for every value it prints, so any provider can be scored field by field.

```sh
make eval-record   # call the model for every test-set document, save each response (needs your key)
make eval          # score from the saved responses: no key, no cost, same result every time
```

The test set is 72 documents from 24 synthetic submissions (2,710 labelled values), with every layout in rotation. The report (`evals/out/report.md`) gives accuracy per field for each provider and document type, by layout, how much evidence was verified, and the first mistakes. CI runs `make eval` on every push and puts the report in the run summary.

**No baseline has been measured yet.** Building this milestone had no API key, so no model responses are recorded. Until `make eval-record` is run, the report shows the built-in provider as "not measured" (it never guesses) and the placeholder at 0%. Recording the full set is roughly 150 model calls. Commit the files it writes under `evals/recordings/` and CI reports the same numbers from then on.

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

Without Docker, `scripts/local-postgres.sh start` runs a PostgreSQL 16 that is installed on the machine (it needs PostGIS). With `AZURE_STORAGE_CONNECTION_STRING` empty, files are kept in `.local/documents/` instead of Blob Storage.

## Test

```sh
make check       # lint, type-check and test, the same as CI
make lint
make typecheck
make test
```

The Python tests need PostgreSQL running (`make services`). They use a separate `workbench_test` database and never touch development data. GitHub Actions runs the same checks on every push and pull request.

No test calls the Anthropic API. Tests that run the pipeline end to end use a stand-in model that answers from the generator's answer key (`evals/uw_evals/answer_key_model.py`). That proves the workbench's own work: storage, routing, the provider interface, the checks, the facts. It says nothing about how well Claude reads a document, which only the accuracy report measures.

## Layout

```
api/        FastAPI service: models, migrations, sign-in, permissions, seeding
  app/intake/       email capture, reading, classification, checks, facts, mailbox
  app/extraction/   the provider interface, the two slots, built-in and placeholder
  app/llm.py        the only module that talks to a language model
web/        React application
synth/      Synthetic data generator and document renderer
evals/      Labelled test set, accuracy report, recorded model responses
docs/       The plan and the research
```

`rating-sim/` (a stand-in rating service for development) arrives with its milestone.

## Platform

The target platform is Azure: Container Apps, Azure Database for PostgreSQL, Blob Storage, Entra ID and Key Vault. Locally, Docker Compose stands in for each. Language-model calls use your own Anthropic API key (`ANTHROPIC_API_KEY` in `.env`) and the model `claude-opus-5-5`.

## The idea in three lines

- **Evidence.** Every value extracted from a submission links to the page it came from.
- **Portfolio steering.** Submissions are ranked, and quotes are checked, against the current book and its targets.
- **A traceable price.** The workbench never rates. Every premium comes from the carrier's rating system and is stored with the request, response and rater version behind it.
