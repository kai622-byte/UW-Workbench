# Part `port-export`: the work copy, made by a script from home

| | |
|---|---|
| Branch | `port-export` (Conductor may prefix it with the account's name) |
| Review link | None. It changes no screen |
| Model and effort | Opus 5.5, high |
| Starts after | `port-docs`, both parts merged. It merges after `port-pack`, so that the pack cites nothing the copy leaves out |
| Runs beside | `port-pack` |
| Cut line if it must split | (1) the script, its lists and its check; (2) the switch, the actions by commit and the names in the scripts |
| Agent time | About 2 hours with one Codex round, from past actuals |

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes").

## Why

The owner keeps the home repository as it is: its history, its review links, Conductor and gstack, the demonstration cases that name real businesses (the owner, 24 November 2026). The employer gets a copy without the few things that are personal or must not travel. Doing that by hand, or in a second repository kept beside the first, would let the two drift apart. A script that makes the copy from a commit of home `main` can be run again whenever home changes, and a check can prove the copy is whole.

## What the owner will judge

One command, `bash scripts/export-work.sh <an empty folder>`, ends by saying which commit it copied, what it left out and that its check found nothing. In that folder: no cases file, no gstack files, a `CLAUDE.md` of one line, a `PROVENANCE.md`, and `make check` passes. At home nothing has changed: the Run button works, and the `main` link rebuilt on the merge because `REVIEW_LINKS` is `on`.

## Decisions

**D1. The script.** `scripts/export-work.sh <target> [--commit <sha>]`. It copies the files of one commit with `git archive`, so nothing untracked and nothing of `.git` can come along. Without `--commit` it takes `origin/main` after a fetch and refuses if the working tree is dirty, so a hand-over is always a commit that is on home `main`. It refuses a target that is not empty. It never pushes, never creates a repository and never runs `git` in the target: the hand-over is the owner's.

**D2. What is left out** (`scripts/export/exclude.txt`, one path a line, each with its reason in a comment):

| Left out | Why |
|---|---|
| `synth/uw_synth/inputs/real-business-cases.json`, the `README.md` beside it, `synth/tests/test_real_business_cases.py` | The owner, 24 November 2026: the cases that name real businesses do not go to work |
| `.gstack/`, `scripts/gstack/` | The owner's own tool |
| `scripts/export-work.sh`, `scripts/export/` | The copy is not exported again, and the check's list names what it looks for |

**D3. What is replaced** (`scripts/export/overlay/`, copied over the result): the root `CLAUDE.md`, by one that only imports `AGENTS.md`. Nothing else. If a second file seems to need replacing, stop and report: a growing overlay means the home file should be split instead.

**D4. `PROVENANCE.md`,** written by the script into the copy: the home commit and its date; the list of D2 with its reasons; and three sentences on how the code was made (coding agents, Claude Opus 5.5 for code and Claude Fable 5.2 for plans, under the owner's direction; a second model reviewed each lane; the owner judged each lane on a running stack). This stands in the copy for the co-author lines of the home history, which does not travel.

**D5. The check,** run by the script on the result, failing with the file and the line: the owner's account name; the name of the owner's other project and of the owner's Foundry resource; every business name in the cases file, read from the file at the time, so the list is never written down twice; an address at `azurecontainerapps.io`, `vault.azure.net`, `database.azure.com`, `azurecr.io`, `blob.core.windows.net` or `onmicrosoft.com`, the placeholder `contoso.onmicrosoft.com` excepted; an email address outside `.example`, `noreply` and the placeholder domains the tests use. No folder is exempt. A legitimate match is fixed at home, not excused in the list.

**D6. The copy must be whole.** With the cases file absent, `make real-inbox` and `python -m uw_synth.cases` say that this copy holds no such cases and end without error; nothing else may depend on the file. `.github/workflows/work-copy.yml` runs the export of the commit under test and then lint, type-check and the tests for Python and web inside the result. It runs on pushes to `main`, by hand, and on pull requests that change the script, its lists or a path they name. It never runs in the copy, which does not hold it.

**D7. The switch for review links.** Every job of `.github/workflows/review-link.yml` runs only if the repository variable `REVIEW_LINKS` is `on`. Home sets it; a new repository has it unset, so a push to `main` or a deleted branch starts nothing there. **The owner sets the variable at home before this part merges** (`gh variable set REVIEW_LINKS --body on`, by the agent on the owner's say-so), or the home links stop rebuilding and a deleted branch stops removing its link. `accuracy-baseline.yml` starts only by hand and is left as it is. The page on review links says what IT would set to have links in the company's subscription: this variable and the Azure variables the workflow reads.

**D8. Actions by commit** (the threat model's point 5, first half). Every `uses:` in the three workflows and the new one names its action by commit, with the tag in a comment. `port-hardening` does the images.

**D9. The owner's names out of what travels.** `infra/azure/*.sh`, the workflows and `README.md` name the home repository by its owner's account and a Container Apps environment by the owner's other project. Replace each with what the script can work out (`gh repo view`, `GITHUB_REPOSITORY`) or with the variable that already holds it, and in comments with a neutral example. The branch prefix Conductor adds is handled as "any prefix ending in a slash", if it is not already. `port-docs` has done the same in `docs/`.

## Parts

1. D1 to D6. `/review`, fixes.
2. D7 to D9. `/review`, fixes, then one Codex round over the whole diff. Rebase on `port-pack` once it has merged; the workflow of D6 must pass on the rebased branch before the merge.

## Left for later

- Creating the work repository and pushing: the owner, after `port-rehearsal` and the employer's statement on ownership.
- How a fix made at home after the hand-over reaches work. Decided when it first happens: the script gives a tree to compare.
- Keeping the pinned commits and digests fresh: IT's choice of tool at work.
- `.conductor/` and `scripts/conductor/` travel as they are. They hold nothing personal, and they are the Run environment the owner wants to keep.

## Files

| Owns in this part | What for |
|---|---|
| `scripts/export-work.sh`, `scripts/export/` | D1 to D5 |
| `.github/workflows/work-copy.yml` | D6 |
| `.github/workflows/review-link.yml`, `ci.yml`, `accuracy-baseline.yml` | D7, D8 |
| `infra/azure/*.sh` | D9: names only, no behaviour |
| `Makefile` (the `real-inbox` line), `synth/uw_synth/cases.py` | D6 |
| `README.md` | The lines D9 names, and a short section on making the work copy |

Does not touch: `docs/review-pack/` (`port-pack`), the `AGENTS.md` files (`port-docs`), product code under `api/` and `web/`.

## Tests it adds

- The script refuses a dirty tree, a target that is not empty, and a commit that does not exist.
- The check fails on each kind of thing D5 names, planted in a temporary tree, and passes on a clean one.
- With the cases file absent, `make real-inbox` ends without error and says why.
- `shellcheck` on the new scripts, as `scripts/gstack/health.sh shell` runs it.
- The workflow of D6 green on the pull request: the copy passes its own lint, type-check and tests.

## Report at the end

The script's output on a real run; the list of what the check found on the first run and how each was fixed at home; the size and the number of files of the copy; confirmation that `REVIEW_LINKS` was set before the merge and that the `main` link rebuilt after it; what Codex found; what was not done.
