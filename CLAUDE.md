@AGENTS.md

# Notes for Claude Code

The repository rules are in `AGENTS.md` above; they apply in full. This file adds only what is specific to Claude Code and Conductor.

<!-- gstack:verify: bash scripts/gstack/checks.sh -->

- **Model per kind of work** (the owner's rule): planning and architecture (plan and design reviews, plan rewrites, the contract's data dictionary and decisions, lane work orders) on Fable 5.2 at high or extra-high effort; coding on Opus 5.5 at high effort. If you are asked to plan while running on Opus, or to code while on Fable, say so and suggest `/model` before starting. A subagent for implementation uses model `opus`; one for planning uses `fable`.
- **Conductor workspaces start from `main`.** Run `git fetch` and compare with `origin/main` before relying on what the working tree shows.
- **Owner inputs to ask for, not invent:** at the start of the contract step, ask the owner to upload the invented appetite guide (PDF and Excel), its expected rules file, the industry types with their SIC codes, and the endorsement sets. Rating variables are not needed (plan section 2).
- **Second-model review:** each lane's code is reviewed by Codex before the owner judges the link. If Codex is unavailable, say so; a fresh Claude session in another workspace is the weaker fallback.
- **Review before each Codex round:** run `/review` on the lane diff and fix what it finds first, so Codex spends its round on what a first pass misses.
- Screenshots for the owner go under `.context/` in the workspace and are shown inline in the final report.
- **gstack's `/verify`** runs `scripts/gstack/checks.sh` (lint and type-check, as `make check` does) and the tests gstack selects through `.gstack/pregate.json`, with `scripts/gstack/run-tests.sh`: pytest, vitest, and the browser tests against this workspace's running stack (start it with the Run button first; with no stack, the browser tests are reported as an environment problem, not a failure). `make check` stays the full gate CI runs.
