# Curriculum

Sixteen lessons in five parts. Each lesson is one session of about 45 to 60 minutes; take
two sessions for a lesson whenever you want. Lessons build on each other, so go in order.

Every lesson has the same shape: **Goals**, **Concepts**, **Read these files**,
**Exercises** and a **Checkpoint** (questions you answer in your own words before moving on).

## Part A: Reading code (Python basics)

| # | Lesson | Concepts | Files from the repo |
|---|---|---|---|
| 1 | [The map: what this project is and how it's laid out](lessons/01-the-map.md) | What a program is; front end, back end, database; files, folders, the terminal; reading code like prose | `README.md`, the top-level folders, `api/app/money_words.py` |
| 2 | Values, variables and functions | Numbers, text (strings), `Decimal` for money, variables, defining and calling a function, return values, `None` | `api/app/money_words.py` |
| 3 | Decisions, loops and collections | `if`/`else`, comparisons, lists, tuples, dictionaries, `for` loops, `sum`, `zip`, regular expressions (a first taste) | `api/app/vin.py` |
| 4 | Tests: how code proves it works | `assert`, pytest, a test file's shape, red/green, why this repo has thousands of tests | `api/tests/test_money_words.py`; you write the missing tests for `vin.py` |

## Part B: Organising code and working with Git

| # | Lesson | Concepts | Files from the repo |
|---|---|---|---|
| 5 | Modelling the world with classes | Classes and objects, dataclasses and Pydantic models, enums (fixed vocabularies), type hints | `api/app/enums.py`, `synth/uw_synth/models.py` |
| 6 | Git and GitHub | Commits, branches, diffs, pull requests, reviewing a change; reading this repo's history | `git log`, a merged pull request on GitHub; you open your own first PR |
| 7 | Modules, packages and tools | `import`, packages, `pyproject.toml`, dependencies, `uv`, the `Makefile`, linting and formatting | `pyproject.toml`, `api/pyproject.toml`, `Makefile` |

## Part C: The back end (the API and the database)

| # | Lesson | Concepts | Files from the repo |
|---|---|---|---|
| 8 | How the web talks: HTTP, JSON and APIs | Requests and responses, URLs, methods (GET, POST), status codes, JSON; FastAPI routes | `api/app/main.py`, a router in `api/app/routers/`; the live docs at `/docs` |
| 9 | Databases | Tables, rows, columns, SQL, primary and foreign keys; SQLAlchemy models; migrations | `api/app/models/submission.py`, `api/migrations/`, `compose.yaml` |
| 10 | Who may do what | Sign-in, sessions, roles and permissions, organisations kept apart | `api/app/auth/permissions.py`, `api/tests/access/` |

## Part D: The front end (what people see)

| # | Lesson | Concepts | Files from the repo |
|---|---|---|---|
| 11 | HTML, CSS and TypeScript | The page's structure and style, JavaScript and what TypeScript adds, a TypeScript function and its test | `web/index.html`, `web/src/lib/format.ts`, `web/src/lib/format.test.ts` |
| 12 | React components | Components, props, state, JSX, Tailwind classes; the design rules | `web/src/components/StageBadge.tsx`, `web/src/components/ui/`, `web/src/design-rules.test.ts` |
| 13 | The screen talks to the API | `fetch`, async code, TanStack Query, the API client, loading and error states | `web/src/lib/api/client.ts`, a page in `web/src/pages/` |

## Part E: The whole system

| # | Lesson | Concepts | Files from the repo |
|---|---|---|---|
| 14 | Running the whole stack | Docker and containers, `docker compose`, environment variables and `.env`, secrets | `compose.yaml`, `.env.example`, `README.md` "Run it" |
| 15 | Following one feature end to end | Tracing a broker's email from upload to extracted values on screen; background jobs; where an AI model is called | `api/app/intake/`, `api/app/extraction/`, `api/app/llm.py`, the Intake page |
| 16 | Working with AI coding agents, and a capstone | How `AGENTS.md`, the plan and the lane work orders steer agents; reviewing agent code; CI; a small change of your own from idea to merged PR | `AGENTS.md`, `docs/plan.md`, `docs/lanes/`, `.github/workflows/ci.yml` |

## After the course

Ideas to keep going: add a small feature to the workbench end to end; read one lane work
order and its pull request side by side; learn SQL properly on the seeded database; build a
tiny project of your own from scratch.
