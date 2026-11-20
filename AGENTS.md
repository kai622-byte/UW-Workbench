# Underwriting workbench: rules for coding agents

These rules apply to every coding agent working in this repository (Claude Code, GitHub Copilot, Codex). `CLAUDE.md` imports this file.

`docs/plan.md` governs the work. Before starting work, read sections 2, 6, 9b and 10, and the part of section 11 for the step you are in. A lane also reads its work order in `docs/lanes/` and the contract, `docs/contracts/whole-path.md`, which is the authority for records, fields, permissions and the rule format. If a choice changes the plan, update the plan in the same branch.

## What this product is

- The workbench covers submission ingestion, clearance, triage, risk analysis, the hand-off ready for rating, recorded outcomes and portfolio management, for general liability, commercial auto, workers compensation, excess and commercial property.
- It stops at **ready for rating**. Rating, quoting, binding, the quote letter, issuance, changes after binding, billing and claims are out of scope. So is referral for authority after rating: the carrier's underwriting guideline is a different document from the appetite guide that triage runs on, and the workbench does not load it.
- Renewals are in scope as submissions marked as renewals. Recommending the endorsement set for a new submission is in scope.

## Commands

```sh
docker compose up --build   # whole stack; web on :5173, API on :8000
make install                # uv sync --all-packages; cd web && pnpm install
bash scripts/conductor/setup.sh   # a Conductor workspace's own databases, ports and .env (run by Conductor)
make services               # only PostgreSQL and Azurite (scripts/local-postgres.sh start if no Docker)
make seed | make reseed     # migrate + seed if empty | wipe and seed again
make api | make web         # run API / web app on the host
make inbox                  # render sample broker emails to synth/out/inbox, to upload on the Intake page
make poll                   # check the mailbox once: INTAKE_MAILBOX through Graph, else .local/mailbox
make tick                   # run the scheduled work now for today (each person's brief)
make eval                   # accuracy per field from recorded model responses (CI runs this)
make eval-record            # same, calling the model for anything not recorded (needs ANTHROPIC_API_KEY)
make check                  # lint + typecheck + test for Python and web (what CI runs)
make fmt                    # ruff format and autofix
cd web && E2E_BASE_URL=http://localhost:8080 pnpm test:e2e   # browser tests against a running stack
cd api && uv run alembic revision --autogenerate -m "..."   # new migration (contract steps only); then read and edit it
cd api && uv run alembic check                              # models and migrations agree
```

Python tests need PostgreSQL with PostGIS. They use `TEST_DATABASE_URL`, from the environment, else `.env`, else the `workbench_test` database on localhost:5432. Each Conductor workspace has its own pair of databases on one shared server, and its own ports, written to `.env` by `scripts/conductor/setup.sh`; archiving the workspace drops them. No test calls a live model: install the answer-key stand-in with the `model` or `use_model` fixture (`api/tests/conftest.py`), or replay recordings.

## Data

- Every table has a non-null `organisation_id` (`TenantMixin`), and every query filters by the signed-in user's organisation. A record in another organisation answers 404. `test_schema.py` fails if a table lacks the column.
- Fixed vocabularies are `StrEnum`s in `app/enums.py`, stored as text with a CHECK constraint (`text_enum`), never native PostgreSQL enums.
- Facts (`app/models/fact.py`) carry provenance. The typed tables hold the current value; the fact for (subject_type, subject_id, field) says where it came from (a document, an outside delivery, a data source or a person) and whether it is proposed, confirmed or overridden. Anything that writes a value writes the fact too.
- **The hand-off is a logged decision by a person**, with the endorsement set. The workbench prepares no rating inputs: it holds the fields clearance and the appetite guide read (the triage fields in the contract), not the variables the rating system needs. Do not add fields, records or readers for rating variables. Exposure measures by line, held to show the exposure (plan design decision 20), come only with the depth contract step; a lane adds none. Rules read proposed and confirmed facts and say which.
- State changes are logged through `app.activity.record`. `activity_event` is append-only, enforced by a database trigger; never update or delete rows, and never bypass it. The one exception is `app.activity.redact`, used only by `app/intake/deletion.py` when a person deletes a received email: it blanks summary and details (marked redacted) and nothing else, and the trigger refuses anything more (migration 0003).
- **Migrations are written only in a contract step**, never in a lane. Autogenerate, then review by hand. One migration per change, numbered in sequence. CI fails if Alembic has two heads. A lane that finds the schema missing something asks for a contract amendment on `main`.
- Money is `Numeric(16, 2)` and `Decimal`, serialised as strings in JSON.
- Original files (emails, attachments, deliveries) are written once through `app.storage.get_store()` and never changed. They are removed only by deleting the email (`app/intake/deletion.py`), which takes with it everything read from them.
- Missing is not zero. A value that was not supplied is missing, and a rule or total that needs it is "could not be evaluated", never computed as if it were zero.

## Intake, ingestion and extraction

- Ingestion is replaceable (plan section 9a). The built-in reader is one choice; an outside product may deliver a submission as structured data to the delivery route. Both land through the same writer and the same field schema, and both go through the checks.
- `app/extraction/fields.py` is the schema extraction and deliveries fill: every field path, its type and how a value is read as that type. Prompts, checks, fact writing, the review screen and the accuracy report all read it. A new field is added there first, and to the renderer's labels in `synth/uw_synth/documents`.
- Pipeline code gets a provider from `registry.provider_for(slot)` and nowhere else. `app/intake/extraction_runs.py` is the only caller. Never call the built-in provider directly, and never skip the checks.
- Every provider result goes through `checks.check_result` before `apply.apply`. A failed check becomes a finding on the run and a flag on the fact; it never drops a value silently and never changes one. Record the provider (or delivering product) and version on every fact; a value without evidence is marked unevidenced.
- `process_email` is safe to run again: each step does only what is missing. Keep it that way; retries, late documents and a person's corrections rely on it.
- An endpoint commits before it schedules background work (`app/intake/jobs.py`), which runs in its own session.
- Uncertain things go to a person with a reason (`attention` on the email or submission). Do not add a fallback that guesses.

## Rules, scores and outcomes

- The appetite guide is data. Rules come from the CUO's published appetite guide version or a rules file, in the rule format of plan section 10. A rule holds no code and no expressions. Rule evaluation has one owner (`m2b-rules`); everything else calls it.
- A rule has four results: fired, did not fire, could not be evaluated (with its missing fields), not applicable. Follow section 5 of the contract exactly.
- The workbench suggests a decline and never declines. Only a person ends a submission.
- The appetite guide clarification chat proposes rules and notes; it never applies one. Every rule, whether drafted, clarified or loaded, is decided by the CUO and applies only from an approved version. Store the thread with the version, and let each rule cite the passage and the message behind it.
- A version of the appetite rules, the endorsement rules or the score settings applies only after the CUO submits it and the head of the profit centre approves it. The person who submitted cannot approve, and a model never submits or approves. Approval has one owner (`m2b-rules`); other lanes call it.
- A rule shown to a person in plain words is worded by code from the rule itself, never by a model.
- Prefer and flag points count once per appetite guide passage, however many of its rules fire.
- When a fact that a completed decision rested on changes, raise an attention item naming the decision. Never reverse a decision automatically.
- The priority score and the hit ratio follow plan section 9b. Every score lists its factors, weights, counts and the factors left out.
- A premium may be stored only inside a recorded outcome, exactly as the existing system reported it, entered by a named person or an import. An indicated figure is held the same way (the owner, 19 November 2026): the underwriter types the figure they got from the rating system into a recorded outcome of the kind "indicated"; the workbench never calculates, checks or adjusts it, and no rule or score reads it. From the depth contract step an outcome also takes the premium of each line, as reported, which the system of record's figure later replaces. The one other premium held is the premium of a policy under an excess submission, exactly as the submission reports it (the owner, 18 November 2026): it is shown with its source and is never calculated with, tested by a rule or read by a score. It comes with the depth contract step; a lane adds none.

## API

- The web app talks only to the API (`web/src/lib/api/` is the single client: `client.ts`, then one file per stage joined in `index.ts`). No business rules in the web app.
- The session token travels in the `X-Workbench-Session` header. `Authorization` belongs to Azure's sign-in layer in front of the review links; the API never reads it.
- Role checks live in `app/auth/permissions.py` and are applied with `Depends(require(Permission.X))`. Permissions and their grants are declared in contract steps, from the stage and action table; a lane uses them and does not add its own. Never compare roles ad hoc. A role's title is data on its record and may change: show `role.name` from the API, and never write a title ("CUO", "Head of the profit centre", "Underwriting manager") into a screen, message, export or test of behaviour. The documents say "CUO" for the configuration owner and "head of the profit centre" for the configuration approver.
- Who may do what is one table, `api/tests/access/`, with a rows file per stage (`rows_<stage>.py`). Every route and every action in `allowed_actions` must have a row; a lane adds its stage's rows file.
- Each submission response lists `allowed_actions`, computed in `app/workflow/` from stage and permissions: one file per stage, listed in `STAGE_FILES`. A new action is added in its stage's file, enforced in its endpoint with `workflow.ensure_allowed`, and the screen shows it only if the API says it is allowed.
- Sign-in specifics stay in `app/routers/auth.py`. Everything else works from the session token and `CurrentUser`.

## Web

- `docs/screens.md` is the wireframe: where each thing goes, the words on screen, and which lane builds it. Use its words (Attractive, Caution, Adverse, Note, likelihood to bind, reasons, conflicts, submission file, topics) and no vendor's.
- A table is the shared table component (`web/src/components/DataTable.tsx`): search, sort and filters through the API, column chooser, paging, export, saved views. Do not build another.
- A submission's content is a topic in the submission file, registered in `TOPICS` with whether it has data and whether it needs attention; an overview card goes in `OVERVIEW_CARDS`.
- Text a model wrote for a person to read sits inside `WrittenByAI`. A missing value is shown as "unknown" and counted, never blank and never zero.
- Server state through TanStack Query; tables through TanStack Table **v9** (`useTable`, `tableFeatures`; read `web/node_modules/@tanstack/react-table/skills/` before changing table code, the v8 API no longer applies).
- Sorting and filtering are done by the API. Queue state lives in the URL.
- UI primitives are shadcn-style components in `web/src/components/ui`, written by hand. Colours come only from the tokens in `src/index.css`, which holds the light and dark palettes (`<html data-theme>`, set from the person's choice by `src/lib/theme.tsx`).
- Design rules (plan M1b): two palettes a person may choose: Ciel (céruléen and sky, the owner, 18 November 2026), the default since 20 November 2026, and monochrome. Ciel tints the page, the side menu (`--rail`), the selected item, field edges and the dark button and leaves the marks and charts as they are; everything else is monochrome; add no other palette without the owner; three text shades set well apart (`text-foreground`, `text-muted-foreground`, `text-faint`), and a fourth, `disabled`, only through a disabled state (`disabled:text-disabled`) for a control that cannot be used now, never for a value and never as opacity; one font weight, never bold or medium: hierarchy comes from size and shade only; panels in the page colour with hairline borders (`border`, at most 1.45:1 against the page; only form fields get a firmer `input` edge); a text button without a fill (`ghost`) has the hairline, an icon button none, no shadows or gradients; one dark (`default`) button per screen; links underlined with the `link` class, not coloured; the selected item is a grey fill (`bg-accent`).
- Colour means "look here" and is drawn only by the marks in `components/ui/marks.tsx` (`MarkIcon`, `Marked`, `Tag`, `Notice`, `NoticeList`, `Working`), always with words beside it: ochre dot waits on the reader, ultramarine ring in progress, sienna diamond held, vermilion triangle failed, grey tick done. A `Notice` that waits, is held or failed sits on a pale wash of its pigment with a rule of the full pigment at its left (`plain` leaves it out where the notice is inside a row). A count that waits on the reader (a queue tab, a menu item) carries the ochre dot when above zero (`TabNav`, `AppShell`). Routine states (a value still proposed) are plain words, so ochre keeps its meaning. Which mark a status gets is in `src/lib/status.ts`. Errors are a `Notice kind="failed"`, not red text.
- The one other colour is in charts (the owner's call, 17 November 2026): `components/ui/chart.tsx` alone uses the chart tokens (`--chart-1` to `--chart-5`, hues after Le Corbusier's Polychromie architecturale, none a mark's pigment) to tell categories apart, assigned in a fixed order, never cycled, with a legend or names beside them; "unknown" is grey. Chart colour never means "look here". Check a new chart hue for colour-blind separation and 3:1 contrast in both themes.
- Motion: `Working` (three rising dots) beside work in progress, `animate-enter` for new rows and opened panels; nothing moves under `prefers-reduced-motion`.
- `src/design-rules.test.ts` enforces this in `make check` on every source file: no colour, shadow or gradient outside the theme, no mark colour outside the marks, no bold, WCAG AA contrast for text (4.5:1) and marks and field borders (3:1) in both themes, text on the notice washes, the disabled shade only in a disabled state, and hairlines kept light. A new token goes in both palettes.
- TypeScript is pinned to 6.x until typescript-eslint supports 7.

## Synthetic data

- Synthetic only. Invented businesses and people, `.example` email domains, `00-` tax IDs, 555-01xx phone numbers. Class codes for every line are our own, not bureau codes. The one exception (the owner, 18 November 2026): the owner holds a personal licence for the bureaus' class tables and may supply them as files in `synth/uw_synth/inputs/`; use them only from those files, and never write a bureau's codes or wording from memory. The appetite guide and the endorsement recommendations are the owner's invented workbooks in `synth/uw_synth/inputs/`; the rules files beside them are derived from those by `derive.py`, never edited by hand; the profitability table is generated. Endorsements are known by number: their titles are proprietary and are never added here. Nothing proprietary to the owner's employer goes in the repository.
- `uw_synth.generate(seed, as_of, count)` must stay deterministic: no clock, no global random state. `synth/` describes the outside world; `api/app/seed/` adds workbench state, one step per stage listed in `STEPS`.
- The seeded open book stops at "extracted". Each stage's seed step runs that stage's own code on the seeded book; never write stage records by hand in the seed. The closed history stands in for an outcome import and is labelled synthetic.
- Anything synthetic that stands in for the outside world (an outside data source, the closed history) is labelled synthetic on screen.
- Do not reproduce ACORD forms or any vendor's screens, names or wording.

## General

- No rule acts by itself: a rule gives a tier, points and a message. Declining, changing a status and referring are a person's.
- **The workbench never sends anything to a broker**, even with a person pressing send. No send button, no send mechanism, no permission to send mail. It drafts text for a person to copy into their own mail.
- **Unattended work** (scheduled, or started by a change) has two outputs: it updates the submission file and it writes a daily brief per person. The brief is the only notification channel; add no other alert, email or pop-up. Unattended work never declines, moves a stage, confirms a fact, writes free-form email to a broker, adjusts rule points or weights, or writes web research on an insured into facts. It is depth work (plan Step 5, "Time and the brief"): build none of it before the demo.
- A summary written by a model cites the facts behind every sentence; code drops a sentence whose citation does not resolve or whose figure differs from its source. A model is never asked for a recommendation or a decision.
- Do not fake features. A score, tier, reason or count appears only when the code that produces it is real. Leave a stage out until its lane has merged. The one exception is a control the owner has named as a future feature (plan Step 5: adding attachments to a draft, the indication template, the indication-sent mark): it is drawn disabled, says "Not available yet", does nothing and shows no result.
- **The workbench never rates.** No rate tables, factors, pricing models or premium estimates, and no rating adapter. The profitability table holds a tier label and a note per line, state and industry type; it is a lookup for triage and never feeds, adjusts or estimates a premium. The loss development and trend factors of the depth pass are loaded by the pricing actuary to show losses developed and trended, and are held to the same rule.
- **Only `app/llm.py` imports a model SDK.** Today that is the Anthropic SDK with the owner's key from `ANTHROPIC_API_KEY`; later also Microsoft Foundry. Never commit a key. Each model task has a prompt version beside its prompt; change the wording, change the version. The answer-key stand-in (`evals/uw_evals/answer_key_model.py`) is for tests only: never wire it into the product, and never report its results as accuracy.
- **Azure is the platform.** Blob Storage, Azure Database for PostgreSQL, Entra ID, Key Vault, Container Apps, Microsoft Foundry. Do not add AWS or other cloud SDKs. Keep every Azure service behind a small module with a local stand-in, so the stack runs offline.
- Verify user-facing changes in a real browser against the stack running in your own workspace (Playwright is available), not only with unit tests. Review links are gated for the owner; agents cannot sign in through the gate.

## Working in lanes

- Work from `main`. A lane's branch is named in its work order (`m2a-clearance` …); Conductor may prefix it with `kai622-byte/`.
- **Before starting a lane, report first:** an estimate of agent time until you next need the owner (count the parts, the review-link builds and the Codex rounds the work order implies), and every point where you will stop for the owner. Ask in that same first message for everything you will need from the owner, so the rest runs without interruption.
- One owner per file. Index files take one-line additions only. Never two lanes on the same stage at once.
- No migrations and no permission changes in a lane. A new dependency known in advance comes with the contract; one needed later is added after rebasing, and the lockfile is regenerated, never merged by hand.
- Open a pull request on the first push, so CI runs. Rebase on `main` before each push. A lane open longer than about three days splits at the cut line in its work order, and the halves run one after the other.
- Report at the end: the review link, what to click, screenshots, test results, and what was not done.

## Review links

- `.github/workflows/review-link.yml` publishes a standing link for `main` and one per lane branch (`m2a-clearance` or `kai622-byte/m2a-clearance` gives `uw-workbench-m2a`) through `infra/azure/deploy-review.sh`; deleting the branch removes the link, its twin, databases, document folders and mailbox job (`remove-review.sh`). Browser tests (`web/e2e`) run against a throwaway twin (`-verify`) that answers only the runner's address and never gets a model key. Post the link from the run summary to the owner.
- Every link is gated: Azure's sign-in layer in front of both containers lets in only the Microsoft accounts named with `infra/azure/setup-review-gate.sh`, on every path. The build checks a link through the gate with its own token. Do not publish a link's address anywhere public.
- Only the `main` link takes in the sample inbox. A link gets the model key only if its name is in the `REVIEW_MODEL_KEY_LINKS` repository variable (`main` when unset); a lane is added when its work order says the lane calls the model.
- Anything a link needs at start-up is a setting with an off default (`INTAKE_RESUME_ON_START`, `SAMPLE_INBOX_ON_FIRST_START`), switched on in `deploy-review.sh`. Secrets come only from Key Vault through that script; never put one in the workflow or a repository variable. Every push replaces the whole app definition, so any setting a link must keep (the gate included) lives in the spec the script writes.
- The central mailbox (`infra/azure/setup-mailbox.sh`) is watched by a scheduled job from one link only (`INTAKE_MAILBOX_MILESTONE`); synthetic email only.
