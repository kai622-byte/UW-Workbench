# Part `port-docs`: rules a coding agent can hold, and the history in an archive

| | |
|---|---|
| Branch | `port-docs` for the first pull request, `port-docs-moves` for the second (Conductor may prefix them with the account's name) |
| Review link | None. It changes no product code and no screen |
| Model and effort | Part 1: Fable 5.2, high (it writes rules and the description of the architecture). Part 2: Opus 5.5, high (moves, references and tests) |
| Starts after | Part 0 of plan section 12, "Preparing the move to work" |
| Runs beside | `port-hardening` and `port-runbook` |
| Cut line | Its two parts are two pull requests in turn; Part 2 starts when Part 1 has merged |
| Agent time | About 3.5 hours for both parts with a Codex round each, from past actuals |

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes").

## Why

On 24 November 2026 `AGENTS.md` is 5,400 words and is read on every request. `docs/plan.md` is 30,000 words, and 21,000 of them (sections 11 and 14) are the record of how the workbench came to be: dated rulings, what each lane left, what was superseded. That record is worth keeping and is the wrong thing to hand an agent as its rules. The tools at work may be Copilot, Claude Code, Codex and Orca; the smallest of them reads far less than Claude does at home. So the rules become short and current, the description of the workbench becomes one document, and the history moves where it can be found and decides nothing.

## What the owner will judge

Part 1 is the one long read of the preparation: `docs/architecture.md` (the workbench as it stands) and the new `AGENTS.md` files, with the table in the pull request that says where every sentence of today's `AGENTS.md` went. The owner reads for a rule that is missing, weakened or changed. After Part 2: `make check` passes, `docs/` holds what governs and `docs/archive/` holds the rest, and nothing was deleted.

## Decisions

**D1. What governs, in this order.** The contracts (`docs/contracts/whole-path.md`, `depth.md`, `delivery.md`, `outcome-import.md`) for records, fields, permissions and the rule format: whole, unedited, where they are, because the code cites them by section. `docs/architecture.md` for what the workbench is and the design decisions. `docs/screens.md` for the screens. The `AGENTS.md` files restate these as rules and decide nothing. The archive records when and why and decides nothing; where it and `docs/architecture.md` differ, the difference is reported to the owner, not resolved by the agent.

**D2. `docs/architecture.md`.** Written from plan sections 1 to 10, 12 and 13, the contracts and the code as it is on `main`. It holds: what the workbench is and where it stops; who uses it; the life of a submission; the design decisions, **under their present numbers**, because the code's comments say "design decision 21"; the architecture and the data model in outline, pointing to the contracts for the detail; the model routes, the tasks and the underwriter agents; what is built, what is drawn as "Not available yet" and what is not built (production readiness); the questions still open. No dates and no "the owner, 22 November 2026", except where a date is itself the content. At most 6,000 words. One sentence near the top says that a comment in the code citing "plan section N" means `docs/archive/plan.md`. Every statement comes from a source; where two sources differ, the page lists the difference under "Where sources read differently" for the owner and does not choose.

**D3. The root `AGENTS.md`: at most 1,500 words.** What the product is and where it stops. The rules that hold everywhere (never rates, never sends, never declines, a model decides nothing, no faked features, synthetic only, missing is not zero, only `app/llm.py` imports a model SDK, Azure behind small modules). The commands. How work is done, for any tool: a branch, `make check`, a pull request, the screens checked in a real browser, no migration or permission outside a contract step, one owner per file. A table of where to read more: which document governs what, and which area file covers which folder.

**D4. Area files.** `api/AGENTS.md` (today's Data; Intake, ingestion and extraction; Rules, scores and outcomes; API; the model module, outside sources and the agents), `web/AGENTS.md` (today's Web, the design rules with it) and `synth/AGENTS.md` (today's Synthetic data). Each has a one-line `CLAUDE.md` beside it that imports it. Before relying on this, read each tool's current documentation for how it finds instruction files in a subfolder (Codex, Claude Code, Copilot's agent and its review, and Orca if it documents one) and put what each one reads in the pull request. If a tool the owner names reads only one file, say so and propose the smallest remedy; do not copy the rules into a second file by hand.

**D5. No rule is lost.** The pull request carries a table: every sentence of today's `AGENTS.md` and `CLAUDE.md`, and where it now is. The destinations are the root file, an area file, `docs/architecture.md` (an explanation, not a rule), the home `CLAUDE.md`, or "dropped", with the reason. The Codex round is given that table and the two versions and asked for anything missing or changed in meaning.

**D6. Home rules go to `CLAUDE.md`.** Conductor, the model for each kind of work, the Codex round, gstack, how the owner reviews a lane on a workspace's stack, and the whole of "Review links" move from `AGENTS.md` to the root `CLAUDE.md`, which still imports `AGENTS.md` first. The paragraph "Real businesses, in the demonstration cases only" moves there too, and to a `README.md` beside the cases file. `port-export` replaces the root `CLAUDE.md` in the work copy and leaves the cases file out.

**D7. The archive (Part 2).** Moved with `git mv`, so each file keeps its history:

| From | To |
|---|---|
| `docs/plan.md` | `docs/archive/plan.md`, whole |
| `AGENTS.md` as it was before Part 1 | `docs/archive/AGENTS-2026-11-24.md`, taken from the commit before Part 1 |
| Every work order in `docs/lanes/` but `TEMPLATE.md`, `README.md` and the `port-*` orders | `docs/archive/lanes/` |
| `docs/demos/`, `docs/research.md`, `docs/exposure-research.md`, `docs/playbook-research.md` | `docs/archive/` |

Each archived file gains three lines at its top: that it is archived, the day, and that `docs/architecture.md` is current. Nothing else in an archived file changes, with one exception: the owner's account name and the name of the owner's other project are replaced by neutral words wherever they occur in `docs/`, so that `port-export`'s check has no exemptions. `docs/lanes/README.md` becomes a short page: what a work order is, the template, and where the old orders are. `docs/screenshots/` stays or moves according to what refers to it. `docs/changes.md` is created with its heading and one line for this change.

**D8. References (Part 2).** `docs/review-pack/decisions.md` quotes its sources' headings, and `api/tests/test_review_pack.py` fails when a quoted heading is not in the file named. So its 94 rows naming `docs/plan.md` and its 4 naming a lane's order are repointed to the archive, and its 19 naming `AGENTS.md` to `docs/archive/AGENTS-2026-11-24.md`: the dated headings they quote are no longer in the short file. The other pages of the pack, `README.md`, and the 20 or so files outside `docs/` that name `docs/plan.md` or a lane's order by path are repointed the same way (`grep -rIE 'docs/plan\.md|docs/lanes/'`). A comment that says only "plan section 9b" is left alone: D2 says where that is. The test's own list of root files and prefixes changes only as far as the moves need.

## Parts

1. **The new documents (Fable 5.2).** D2 to D6. Nothing is moved yet, so every link still resolves. `/review`, then one Codex round on the table of D5. Pull request; the owner reads it.
2. **The moves (Opus 5.5).** D7 and D8, after Part 1 has merged. `make check` is the proof. `/review`, then one Codex round. Pull request.

## Left for later

- Splitting or shortening the contracts. They stay whole; an agent opens the section it needs.
- Rewriting the review pack's pages for what has been built since 23 November: `port-pack`. This part changes the pack only to repoint paths.
- Mentions of the cases that name real businesses in pages that travel, beyond D6: `port-pack` for the pack, `port-export` for the rest.
- The `port-*` orders move to the archive in `port-rehearsal`, when they are done.

## Files

| Owns in this part | What for |
|---|---|
| `AGENTS.md`, `CLAUDE.md`, `api/AGENTS.md`, `web/AGENTS.md`, `synth/AGENTS.md` and the `CLAUDE.md` beside each | D3 to D6 |
| `docs/architecture.md`, `docs/changes.md` | D2, D7 |
| `docs/archive/` and everything moved into it; `docs/lanes/README.md` | D7 |
| `README.md` | "Read first", the layout, and paths |
| `docs/review-pack/*.md` | Paths only (D8) |
| `api/tests/test_review_pack.py` | Its lists of paths, only as the moves need |
| Comments and messages outside `docs/` that name a moved file by path | D8. No behaviour changes |

Does not touch: product code beyond those comments, the contracts' text, `docs/screens.md`, the workflows other than a path in a comment.

## Tests it adds

- `api/tests/test_review_pack.py` passes with every row of the decision log resolving to its source in the archive.
- A test that the root `AGENTS.md` stays under its limit of words, and that each area file's `CLAUDE.md` is the one import line.
- A test that no file under `docs/` outside `docs/archive/` links to a path that does not exist.
- `make check`.

## Report at the end

Part 1: the table of D5, the word counts before and after, what each tool reads (D4), the differences found between sources (D2), what Codex found. Part 2: what moved, how many references were repointed and where, the test results, anything that could not be moved without changing its meaning.
