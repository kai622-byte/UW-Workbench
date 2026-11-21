# Lane `<m2x-name>`: <one line on what it builds>

| | |
|---|---|
| Branch | `<m2x-name>` (Conductor may prefix it with `kai622-byte/`) |
| Review link | Reviewed on the stack in this workspace (the Run button). `uw-workbench-<m2x>` only if the owner asks for it (the workflow run by hand on the branch); removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | <the contract / another lane> |
| Its link gets the model key | <no / yes, because …> (the owner adds the lane code to the `REVIEW_MODEL_KEY_LINKS` repository variable; never the sample inbox) |
| Cut line if it must split | <(1) … (2) …, or "none needed"> |

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes").

## What the owner will judge

<Two to five sentences, as an underwriter would see it: what they open on the link, what they click, and what must be true. This is the definition of done.>

## The thin slice

<What is built, end to end. Each part is real or absent: no placeholder scores, reasons or counts.>

## Left for depth

<What is deliberately not built now.>

## Files

The lane owns these files and no others. Index files take one-line additions only.

| Owns | What for |
|---|---|
| `api/app/workflow/<stage>.py` | Its actions, listed with one line in `STAGE_FILES` (`api/app/workflow/__init__.py`) |
| `api/app/routers/<stage>.py` | Its routes, included with one line in `api/app/main.py` |
| `api/app/seed/<stage>.py` | Its seed step, running its own stage code on the seeded book, listed with one line in `STEPS` (`api/app/seed/__init__.py`) |
| `api/tests/access/rows_<stage>.py` | Who may call each of its routes, and the action the screens offer for it |
| `api/tests/test_<stage>*.py` | Its tests |
| `web/src/lib/api/<stage>.ts` | Its types and calls, one line in each list of `web/src/lib/api/index.ts` |
| `web/src/pages/submission/<stage>.tsx` | Its topics in the submission file, one line each in `TOPICS`, and its cards on the overview in `OVERVIEW_CARDS` (`web/src/pages/submission/index.tsx`) |
| `web/src/pages/<Screen>.tsx` | Its own screens, one route line in `web/src/App.tsx` |

Uses, does not change: `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations (contract steps only; ask for a contract amendment on `main`).

## Contract it relies on

<The records, fields, permissions, stage moves and actions from `docs/contracts/whole-path.md` this lane uses, by name.>

## Tests it adds

- Its rows file for who may do what.
- <The behaviour that matters, each as a test.>
- Browser test in `web/e2e` for the path the owner will click, run against the workspace's own stack before the hand-over, and against the twin of `main`'s link after merging (no model key).

## Report at the end

The local address and what to click (which development user, which submission); screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
