# Underwriting workbench

A workbench for commercial property and casualty underwriting: it takes a broker's submission, or a renewal, from the inbox to a bindable quote. It stops at bind and hands the bound quote to a policy admin system. It does not rate: premiums come from the carrier's rating system and are stored as received.

**Status:** milestone 0 (foundations) is built. The stack runs, the database is seeded with 50 synthetic submissions, and the work queue lists them. Intake and extraction (milestone 1) come next.

![Work queue](docs/screenshots/m0-work-queue.png)

## Read first

- [Build plan](docs/plan.md): scope, screens, architecture, data model and milestones.
- [Competitive research](docs/research.md): what Kalepa, Federato and hyperexponential built, and what this project takes from each.

## Run it

You need Docker.

```sh
docker compose up --build
```

Then open <http://localhost:5173> and pick a user to sign in as. The first start creates the database, applies the migrations and seeds 50 submissions. Later starts keep the data.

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
| Priya Venkataraman, Tobias Ferreira, Halima Osei | Underwriter | Read, assign work to themselves, add notes |
| Dexter Lindgren | Underwriting assistant | Read, add notes |
| Constance Achterberg | Underwriting manager | Read, assign to any underwriter, add notes, list users |
| Ignatius Bello | Pricing actuary | Read |
| Rowan Castellane | Administrator | Read, list users |

The API enforces these, not the screens. The organisation, people, brokers and insureds are all invented.

## Seed data

Seeding is deterministic: the same seed and as-of date always give the same 50 submissions. The first start seeds as of today, so times in stage look current.

The generated data is also saved as JSON in `synth/out/ground_truth.json`. That file is the answer key the extraction tests in milestone 1 will be scored against.

```sh
make reseed                          # delete everything and seed again (code on your machine)
docker compose down --volumes        # same, for the Docker stack: the next start seeds again

uv run uw-synth --seed 7 --count 200 --out synth/out/sample.json   # just generate JSON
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

Without Docker, `scripts/local-postgres.sh start` runs a PostgreSQL 16 that is installed on the machine (it needs PostGIS). Leave `AZURE_STORAGE_CONNECTION_STRING` empty to run without document storage.

## Test

```sh
make check       # lint, type-check and test, the same as CI
make lint
make typecheck
make test
```

The Python tests need PostgreSQL running (`make services`). They use a separate `workbench_test` database and never touch development data. GitHub Actions runs the same checks on every push and pull request.

## Dependency graph

```sh
make deps        # prints a report and writes .local/depgraph.html
```

Open `.local/depgraph.html` in a browser for an interactive map of how the Python and TypeScript modules import each other: hover a module to see what it depends on (blue) and what depends on it (orange), click to pin, search, and show or hide tests and type-only imports. The same analysis fails the test run on an import cycle or on a breach of the layering rules listed in `tools/depgraph/analyze.py` (for example, a database model importing a route, or a UI primitive importing a page).

## Layout

```
api/        FastAPI service: models, migrations, sign-in, permissions, seeding
web/        React application
synth/      Synthetic data generator
tools/      Developer tools (the dependency graph analyzer)
docs/       The plan and the research
```

`evals/` and `rating-sim/` (a stand-in rating service for development) arrive with their milestones.

## Platform

The target platform is Azure: Container Apps, Azure Database for PostgreSQL, Blob Storage, Entra ID and Key Vault. Locally, Docker Compose stands in for each. Language-model calls start in milestone 1 and use your own Anthropic API key (`ANTHROPIC_API_KEY` in `.env`).

## The idea in three lines

- **Evidence.** Every value extracted from a submission links to the page it came from.
- **Portfolio steering.** Submissions are ranked, and quotes are checked, against the current book and its targets.
- **A traceable price.** The workbench never rates. Every premium comes from the carrier's rating system and is stored with the request, response and rater version behind it.
