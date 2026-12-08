@AGENTS.md

# Notes for Claude Code

The repository rules are in `AGENTS.md` above; they apply in full. This file adds only what is specific to Claude Code and Conductor.

<!-- gstack:verify: bash scripts/gstack/checks.sh -->

- **Model per kind of work** (the owner's rule): planning and architecture (plan and design reviews, plan rewrites, the contract's data dictionary and decisions, lane work orders) on Fable 5.2 at high or extra-high effort; coding on Opus 5.5 at high effort. If you are asked to plan while running on Opus, or to code while on Fable, say so and suggest `/model` before starting. A subagent for implementation uses model `opus`; one for planning uses `fable`.
- **Conductor workspaces start from `main`.** Run `git fetch` and compare with `origin/main` before relying on what the working tree shows.
- **Owner inputs to ask for, not invent:** at the start of the contract step, ask the owner to upload the invented appetite guide (PDF and Excel), its expected rules file, the industry types with their SIC codes, and the endorsement sets. Rating variables are not needed (plan section 2).
- **Second-model review:** each lane's code is reviewed by Codex before the owner judges the link. If Codex is unavailable, say so; a fresh Claude session in another workspace is the weaker fallback.
- **Review before each Codex round:** run `/review` on the lane diff and fix what it finds first, so Codex spends its round on what a first pass misses.
- **To start the stack from an agent,** run `bash scripts/conductor/up.sh`: it returns once the API and web app answer, and `bash scripts/conductor/down.sh` stops them. Never run `run.sh` (the Run button) as a background task and wait on it: it runs until stopped.
- Screenshots for the owner go under `.context/` in the workspace and are shown inline in the final report.
- **gstack's `/verify`** runs `scripts/gstack/checks.sh` (lint and type-check, as `make check` does) and the tests gstack selects through `.gstack/pregate.json`, with `scripts/gstack/run-tests.sh`: pytest, vitest, and the browser tests against this workspace's running stack (start it with the Run button first; with no stack, the browser tests are reported as an environment problem, not a failure). The runner leaves out the recorded-summary spec (`web/recorded-e2e/summary.spec.ts`), which needs a stack seeded as of 16 November 2026 and runs in CI; it names the spec last, and fails when nothing else was selected. `make check` stays the full gate CI runs.

## Health Stack

What gstack's `/health` runs, one dimension per row, from the repository root (`scripts/gstack/health.sh` says what each runs). `gbrain` is left out: it is not used here. The `/verify` line above takes precedence over this section, so it does not change what `/verify` runs. Keep this section last in the file, and write any note in it as plain text, never as a `- name: text` bullet, which gstack would read as a command.

- typecheck: bash scripts/gstack/health.sh typecheck
- lint: bash scripts/gstack/health.sh lint
- test: bash scripts/gstack/health.sh test
- deadcode: bash scripts/gstack/health.sh deadcode
- shell: bash scripts/gstack/health.sh shell
