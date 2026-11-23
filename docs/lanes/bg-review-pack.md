# Lane `bg-review-pack`: the review pack IT reads the repository with

| | |
|---|---|
| Branch | `bg-review-pack` (Conductor may prefix it with `kai622-byte/`). No `m<digit>` prefix: it is a background lane (plan section 11, "Background lanes"), not a stage lane, so no push starts a review link |
| Review link | None. Nothing on screen changes; the owner judges the documents in the pull request and the checks in its CI run |
| Model and effort | Part 1 (the documents): Fable 5.2, high. Part 2 (the CI half, the inventory's generator and the tests): Opus 5.5, high. The agent tells the owner when to switch with `/model`, or runs part 2 in a subagent on `opus` if the owner allows it (`CLAUDE.md`, "Model per kind of work") |
| Starts after | Nothing. Asked for by the owner on 23 November 2026; runs beside `bg-foundry-route` |
| Its link gets the model key | No link, and the lane calls no model |
| Cut line if it must split | (1) the documents, with the page on the two CI checks marked "not built yet"; (2) the CI half, the generator and the tests, which remove that mark. Not expected: about three hours in all |

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes").

## The owner's decisions (23 November 2026)

- **Secret scanning is a CI check**, on pushes and pull requests, with the whole history scanned once. GitHub's own secret scanning for a private repository needs a paid GitHub product the owner does not have, and is not used. The check never prints a secret it finds.
- **The bill of materials** covers the Python workspace (`uv.lock`) and the web app (`web/pnpm-lock.yaml`), in one standard format, as a CI artifact. CI minutes matter (GitHub Actions billing failed once, on 17 November 2026): the jobs stay light.
- **The pack lives in `docs/review-pack/`.**

## What the owner will judge

The owner opens `docs/review-pack/README.md` in the pull request and reads the pack in the order it gives, as a person from IT security would on the day the repository is transferred (plan section 12). It is done when:

- every arrow in the two diagrams has a row saying what data crosses it, how the call is authenticated and where the code is;
- any threat the owner picks names what exists today, with a file and a symbol that are really there, and says plainly what is still open;
- the model inventory lists every model task with its prompt version, and a test fails if the code and the inventory part;
- the decision log sends the reader to the source of each decision and repeats none of them;
- the CI run on the pull request shows the secret scan and both bills of materials made, having added about ten seconds and no job to a push.

Nothing in the pack is the employer's, and it holds no review link's address and none of the owner's Azure endpoints.

## What is built

Each part is real or absent. A threat with no defence in the code is written as open, not softened.

### 1. The data-flow diagrams (part 1)

Two diagrams, drawn with the `/diagram` skill, each kept as its source, an editable file and a rendered image (`data-flow.mmd`, `.excalidraw`, `.svg`, `.png`; the same for `build-flow`), and one page, `data-flow.md`, with a numbered row for every arrow.

- **The running workbench:** the browser; Azure's sign-in layer (the gate) in front of a review link; the web container (nginx) and the API container in one app; PostgreSQL; Blob Storage; the mailbox through Microsoft Graph; an outside ingestion product at the delivery route (`X-Workbench-Sender-Key`, no session); the model routes. Anthropic's API is drawn as built. Microsoft Foundry is drawn as "in progress, lane `bg-foundry-route`", and sign-in with Entra ID inside the app as "production readiness, not built" (plan section 12): the diagram shows nothing as working that is not.
- **Build and deploy:** GitHub Actions; its sign-in to Azure without a stored password; Key Vault, read by `infra/azure/deploy-review.sh` at deploy time and not by the app while it runs; the container registry; the throwaway test twin; the accuracy workflow, which calls the model and saves recorded responses to a branch.
- **What crosses each arrow**, from a short list of data classes defined once: the insured's business data (names, addresses, tax identifiers, financial figures); loss history, which may name claimants; broker contacts; the workbench's own users; the carrier's appetite guide, playbook and tables; secrets; the activity log. Each row says what it is at home (synthetic, every time) and what it becomes at work. The rows that matter most are the ones into a model: the email's text, a whole PDF (`api/app/extraction/builtin/pdf.py`), a spreadsheet's headings, the facts and claims behind a summary.
- Found at planning, to state on the page once verified: the API reaches no outside address but Microsoft Graph, the model route and Azure's storage and sign-in services, and the web app reaches none at all.

### 2. The threat model (part 1)

**Method: STRIDE on each boundary the diagrams cross,** then a second pass for what a model adds, which STRIDE has no words for. STRIDE because the reader is the IT security team of a company on Microsoft's platform, whose own threat-modelling tool and guidance use it, and because it starts from the diagram the pack already has. The second pass is cross-referenced to OWASP's list of risks for applications built on language models, in the edition current when the page is written (checked then, not quoted from memory). No numeric risk score: each open item says instead whether it matters at home (synthetic data behind the gate) or only from the move to work (real data), and who would decide it.

Every threat is one row: the boundary, the threat, what exists today (file and symbol, and the test that proves it where there is one), what is open. The threats the page must cover, with what planning found on 23 November 2026. Part 1 verifies each line by reading the code; nothing below is a finding until then.

| Threat | Exists today (to verify) | Open (to verify) |
|---|---|---|
| Prompt injection through a submitted email or document | No model is given a tool or can act; answers are held to a schema (`app/llm.py`, `structured`); values are checked and stay proposed until a person confirms; a rule's plain words are written by code | No prompt tells the model that a document's text is not an instruction (none found). Free text a model writes reaches a person in the summary, a draft's opening and closing, a restated suggestion and the assistant's proposals |
| Crafted attachments | Size limits before a workbook is opened (`app/extraction/sheets.py`, `check_size`); one bad message does not stop the mailbox (`app/intake/poll.py`); 40 MB limits on upload and delivery; `api/tests/test_damaged_files.py` (#64) | PDFs are parsed on the server by `pypdf` (`app/intake/text.py`) and in the browser by pdf.js; no limit on pages or parse time was found |
| A model's output treated as fact | `checks.check_result` before `apply.apply`; the quote on its page, its numbers and dates; the judging pass (`judge.critical`); facts carry provenance and a status; a summary sentence is dropped when its citation does not resolve (`app/risk/summary.py`); a spotted flag that cites no source is dropped (`app/guide/spotting.py`) | A delivery's value without evidence is kept and marked, by design. The server may answer with another model after a refusal (`app/llm.py`, the fallback setting); the answering model is recorded |
| Tenant isolation | `organisation_id` on every table (`TenantMixin`, `api/tests/test_schema.py`); every query filters by it and another organisation's record answers 404; the token carries the organisation and is checked against the user (`app/auth/deps.py`) | Isolation is by each query's filter, not by the database (no row-level security). Cross-organisation tests exist per stage, not as one table over every route. A sender's key is looked up across organisations, by design |
| The session header | A signed token with an audience and an expiry, in `X-Workbench-Session` (`app/auth/tokens.py`); role checks in one place (`app/auth/permissions.py`); who may do what as one table (`api/tests/access/`) | Development sign-in only: past the gate, anyone may sign in as any seeded user, and `/auth/dev-users` lists them without a session. No refusal to start on the built-in default `session_secret` (`app/config.py`). Twelve hours, no way to end a session early. The browser keeps the token in `localStorage`, and nginx sends no content security policy. No limit on the rate of requests |
| The append-only activity log | A database trigger refuses update, delete and truncate (migration 0001); one narrow exception for a deleted email (migration 0003, `activity.redact`); tested in `test_schema.py` | A review link connects as the database server's administrator (`deploy-review.sh`), a role that could remove the trigger |
| Review-link exposure | The gate on every path, applied and checked by the build before the address restriction is lifted; the twin answers only its runner and gets no model key; the model key only on named links | `ALLOW_SET_DATE` is on for every link. The gate's secret lasts a year and the mailbox's six months, renewed by hand |
| Secrets | Key Vault, read at deploy through GitHub's short-lived sign-in; masked in the build log; `.env` is ignored by git; settings never echo a value in an error | No scan before this lane. The trial scan below found none in `main`'s history |
| The build itself (added at planning) | Lockfiles are enforced (`--frozen`, `--frozen-lockfile`) | Actions and base images are named by tag, not by digest; `ci.yml` sets no `permissions`; the accuracy workflow may write to a branch |

The page ends with the open items in the order the agent would close them, each naming the file it would change and whose that file is. **This lane closes none of them**: each is a change to a file another lane or a contract step owns, for the owner to order.

### 3. The model inventory (parts 1 and 2)

One row for each model task: the task's name, its prompt and prompt version, the model and the route, what is sent, what checks the answer, where the model and prompt version are recorded. Planning found eighteen task names in eight modules and no single list of them: `email.read`, `document.classify`, `judge.critical` (`app/intake/reading.py`); five `extract.*` tasks, one for each kind of document (`app/extraction/builtin/pdf.py`), and `spreadsheet.map` (`spreadsheet.py` beside it); `guide.draft`, `guide.ask`, `guide.reply`, `playbook.draft`, `playbook.spot` (`app/guide/prompts.py`; the playbook asks and replies under versions of its own); `triage.assistant` (`app/triage/assistant.py`); `suggestion.restate` (`app/suggestions/prompts.py`); `submission-summary` (`app/risk/prompts.py`); `draft.follow_up` (`app/risk/drafts.py`). The test, not this list, is what makes the inventory complete.

- **Generated where the code holds the fact.** `model-inventory.md` is written by a command (`uv run python -m uw_evals.model_inventory`) from two sources: the code's own constants for the task names, the prompt versions, the default model and the routes; and `model-inventory.toml`, written by hand in part 1, for what code cannot say (what is sent, what checks the answer, where it is recorded), each with its file and symbol.
- **A test fails when they part** (`api/tests/test_review_pack.py`): when the committed page differs from a fresh one, so a changed prompt version fails until the command is run again; when a call to `structured` anywhere under `api/app` belongs to no row; when a class in `app/llm.py` that answers model calls is not a named route. That last one is what brings the inventory up to date when `bg-foundry-route` merges: until then Foundry is a row marked "in progress", and whichever of the two lanes merges second rebases and runs the command.
- **The answer-key stand-in is for tests only**, and the page says so with its proof: the same test fails if anything under `api/app` imports `uw_evals`.
- The page also says what the code cannot: that what the model's provider does with what it is sent is a matter of the provider's terms and the company's agreement, to be settled at work (plan section 14, open question 6), and that `MODEL_MODE=record` writes every answer to disk and is for synthetic data only.

### 4. The decision log (part 1)

`decisions.md` is an index, not a second copy. One table for each source: the plan's design decisions (section 6), its contract decisions (section 10), its dated changes, open questions and numbered points (section 14), the decisions and amendments of the four contracts in `docs/contracts/`, the dated decisions in `AGENTS.md`, and this work order's. A row holds the reference as its source numbers it, a label of a few words, the date, whether it is decided, proposed or replaced, and the file and heading to read. It never restates what was decided, so it cannot disagree with its source.

- Where one decision is stated in several places, the row names the one that governs (plan section 10: the contract, where it is more precise) and lists the others.
- A decision later replaced keeps its row and points to what replaced it. A proposal is marked as one: points 14 to 22 of section 14 stand as a proposal, and only the answers the owner gave inside them are marked decided.
- If two sources are found to disagree, the log does not choose: the disagreement goes at the top of the page and into the report, for the owner.
- Built from `main` only. A ruling that sits in another workspace and has not reached `main` is left out.
- The test checks that every row's file exists and holds the reference or heading the row names.

### 5. The two CI checks (part 2)

Both are steps inside the two jobs `ci.yml` already has. A job is billed by the whole minute, so a new job would cost a minute on every push; these steps cost about ten seconds between them. No third-party action is added. `ci.yml` also gains `permissions: contents: read`.

**The bill of materials: CycloneDX 1.5, JSON.** Chosen over SPDX because the two package managers the repository already uses write it themselves from their lockfiles, so no scanner is added; because both can write the same version of it; and because it is the format security tooling for dependencies takes in. SPDX would need a third tool for `uv.lock`. Checked on 23 November 2026, on this repository's lockfiles:

- Python: `uv export --format cyclonedx1.5 --all-packages --frozen` (uv 0.13.7; the format is marked experimental, so the step checks what it wrote). Two files: the whole workspace with its development tools, and `--no-dev`, which is what `api/Dockerfile` installs.
- Web: `pnpm sbom --sbom-format cyclonedx --sbom-spec-version 1.5 --lockfile-only`. The command exists from pnpm 11 and the repository pins pnpm 10.28.0, so the step runs pnpm 12.21.0 by exact version for this one command, with pnpm's switch to the pinned version turned off; it read the lockfile in under a second and changed nothing. When the repository moves to pnpm 11 or later the step becomes the plain command.
- Every run makes and checks the files (the format, the version, and that no locked package is missing from the full file). Only a push to `main` uploads them, as `bill-of-materials-python` and `bill-of-materials-web`, so artifact storage stays small.
- The page says what the files do not hold: licences (neither tool writes them), the base images and their system packages, the Actions the workflows use, and the model.

**The secret scan: gitleaks 8.30.1**, the released binary fetched by exact version and checked against a SHA-256 written in the workflow. It is free, MIT-licensed and needs no account; the official action is not used (it needs a licence key for an organisation, and is one more third-party action). Its authors call gitleaks feature complete, with security fixes only from here on (its last release is of March 2026), and describe their successor, Betterleaks, as taking the same flags and configuration: the page says so, and a swap, if a rule is ever missing, is tried before it is trusted.

- **What runs.** Every push and pull request scans the whole history reachable from the commit under test (the `web` job's checkout fetches it; `main`'s 131 commits took under a second). A run started by hand scans every branch and tag, in a job that runs only then. The whole history is scanned once that way before the hand-over, and the result is written into the pack: the date, the commit, the version, the count for each rule, and no value.
- **How it never prints a secret.** `--redact` replaces the secret in gitleaks' output and its report (tried on this repository: the report read "REDACTED"). gitleaks runs quietly, so it prints no finding itself; its report goes to a file in the runner's temporary folder and is never uploaded. The script (`scripts/ci/secret-scan.sh`) prints its own line for each finding: the rule, the file, the line, the commit, and nothing of the match. And every run tests this: the script makes a throwaway repository, commits a key made up at that moment, scans it the same way, and fails the job if the key is not found or if its value appears anywhere in the output.
- **The configuration** (`.gitleaks.toml`) keeps gitleaks' own rules and adds one for the workbench's sender key (`wbk_`, then eight hex characters, then the secret). Planning's trial scan of `main` found three matches and no secret: the storage emulator's publicly documented development key in `.env.example` and `compose.yaml`, and a line of code in `api/app/rules/values.py`. Each is allowed by a narrow rule with its reason beside it, never by leaving a whole path out.
- **When it finds one.** The job fails. The page says what to do: the secret is treated as leaked and replaced first; history is rewritten only if the owner decides to; a match is allowed only when it is shown not to be a secret, with the reason in the configuration.
- **What it does not do**, said on the page: it finds a secret after the push, not before, and a branch that is not `main`, not named `m…` and has no pull request is not scanned until its pull request opens.

## Left out, and why

- **Production readiness** (plan section 12: sign-in with Entra ID in the app, managed identities, backup, handling of personal data). A lane of its own; the pack says where the workbench stands against it and builds none of it.
- **Closing the open threats.** The pack records them. Each fix belongs to a file this lane does not own.
- **A penetration test.** It needs the workbench deployed in the company's tenant and a tester independent of the people who built it.
- **A data protection impact assessment.** It turns on the company's real data, its processors and its legal basis, none of which exist at home, where every record is synthetic. The data-flow page is written to be its starting point.
- **The provider's own handling of data, and approval to use a model on insured and claimant data.** The company's agreement and IT's decision (plan section 13 and open question 6).
- **Watching the bill of materials against published vulnerabilities.** Not built by this lane. GitHub's Dependabot alerts do it at no cost in Actions minutes, as a repository setting: the owner had them switched on on 23 November 2026, and the pack says so.
- **Static analysis of the code** (GitHub's needs a paid product for a private repository), **a bill of materials of the built images**, **a licence review**, **pinning Actions and base images by digest** (it touches workflows and files this lane does not own; listed among the open items), and **a hook that scans before a commit**.

## Files

The lane owns these files and no others. Index files take one-line additions only.

| Owns | What for |
|---|---|
| `docs/review-pack/` | The pack: `README.md`, `data-flow.md` with the two diagrams' files, `threat-model.md`, `model-inventory.toml` and the generated `model-inventory.md`, `decisions.md`, `supply-chain.md` (the two checks, how to read them, the record of the whole-history scan) |
| `.github/workflows/ci.yml` | The steps of section 5, the job that runs only by hand, and `permissions` |
| `scripts/ci/secret-scan.sh` | The scan and its test of itself, so it runs the same on a laptop |
| `.gitleaks.toml` | The rules and the three allowed matches, each with its reason |
| `evals/uw_evals/model_inventory.py` | The command that writes the inventory |
| `api/tests/test_review_pack.py` | The tests below |

One-line additions: `.gstack/pregate.json` (the pack's files select its test), and `docs/lanes/README.md` and the plan, which name this work order (made with it).

Uses, does not change: everything under `api/app`, `web/src`, `synth` and `infra`. In particular `app/llm.py`, the settings, `.env.example` and `infra/azure/deploy-review.sh` are `bg-foundry-route`'s; the inventory reads `app/llm.py` and never edits it. `review-link.yml` and `accuracy-baseline.yml` are described, not changed.

## Contract it relies on

None of the contract's records. No migration, no permission, no enum, no route, no screen. The contracts, the plan and `AGENTS.md` are the decision log's sources and are not changed by it; if the pack finds one of them wrong, the report says so and the lane does not work around it.

## Tests it adds

In `api/tests/test_review_pack.py`, run by `make check` and CI:

- The committed inventory equals a fresh one; every call to `structured` under `api/app` belongs to a row; every route in `app/llm.py` is named; nothing under `api/app` imports the stand-in.
- Every file the pack cites exists and holds the symbol cited with it. The pack cites a file and a symbol, never a line number, so a reference cannot rot silently.
- Every row of the decision log resolves to its source.
- The pack holds no address: no Azure host name, no review link, no tenant or subscription identifier.

In CI: the secret scan's test of itself on every run, and the check of each bill of materials as it is made.

No browser test: no screen changes.

## Review

Codex reviews part 2 (the workflow, the script, the configuration, the generator and the tests), after `/review` on the diff before each round, three rounds at most, the rest reported. The documents are not Codex's to judge; their check is the tests above and the owner's reading. If Codex is unavailable the report says so.

## Report at the end

Where to start reading; the two diagrams shown inline; the open items of the threat model in order; the result of the whole-history scan (counts, no values); the two bills of materials under `.context/` with their component counts; the CI run's times before and after; test results; what Codex found and what was fixed; any disagreement found between two sources; what was not done.
