# What the software depends on, and keeping secrets out of the repository

CI writes a bill of materials for both lockfiles and scans the history for secrets (`.github/workflows/ci.yml`). The separate Workbench security workflow checks the versions against current advisories and tests application controls (`.github/workflows/security.yml`).

## Private installation builds

The dependency check includes the separate Apps lock. The pull request test builds a temporary Apps kit and exercises a local PostGIS cluster with synthetic workspace, file and identity services. It has no deployment credentials and publishes no package. Scan the complete expanded payload and the reachable history separately, including migration files, manifests and operators. Verify every checksum warning against the actual corresponding bytes and inspect all code findings. Keep unfiltered scanner results in the protected release record. Do not add release-wide exceptions.

Require protected build inputs, independent archive and runtime approvals and verification after staging. The [Apps guide](../databricks.md) and [host guide](../installation.md) describe the detached proof. For [Windows](../windows.md), qualify native signing, provenance and offline installation independently. A change to main can trigger the existing Azure review deployment. Require the release owner's explicit approval of those effects and a tested database rollback before integration.

## Three security checks

1. **Continuous monitoring.** GitHub Dependabot watches the default branch for newly published advisories. Check Security → Dependabot alerts in the repository. When moving to a new repository, enable the dependency graph and alerts there too. Confirm remediation on the default branch and let GitHub close fixed alerts.
2. **Every pull request.** `make audit` runs `scripts/ci/dependency-audit.sh`. It checks the Python workspace with `uv audit --locked` and the frozen web lockfile with `pnpm audit`, including development tools and low-severity findings. Both package managers need network access to check public package metadata. An advisory or a failed check makes the job fail.
3. **Weekly and before release.** Every Monday at 11:17 UTC, on pull requests and before publishing a review link, the workflow runs the dependency audit and the application security review. The publication job in `.github/workflows/review-link.yml` requires both to succeed before Azure sign-in. Removing a link can still proceed. For a release outside that workflow, run Workbench security on the candidate ref in Actions and verify both jobs passed for its commit before publishing.

Run `make cso` locally with Docker, uv, the repository's pnpm version and the PostgreSQL test database. The project command `/cso` in Claude Code also asks for a review against the threat model. Scheduled runs execute the automated checks and use no model. The scanners in `scripts/ci/cso.sh` read an isolated copy of the tracked working files, including staged additions. They run without network access after their images are downloaded by digest. Gitleaks checks the snapshot, Ruff checks selected Python security rules and actionlint checks the workflows. The security tests exercise sign-in, route permissions, ownership, organisation boundaries, the activity log, model boundaries and the agent contract.

Treat a missing check as incomplete. Resolve any prerequisite or advisory service failure and rerun on the same commit. Only a successful run covers both jobs. The security workflow has read access to the repository and receives no deployment secrets.

## The bill of materials

A list of every package the workbench depends on, with its exact version, where it was fetched from and the hash of what was fetched.

**Format: CycloneDX 1.5, as JSON.** The repository's own two package managers write it from their lockfiles, so no extra scanner is trusted with the list; both can write the same version of the format; and it is the format tools that watch dependencies for vulnerabilities take in. SPDX would have needed a third tool to read the Python lockfile.

| File | From | Written by | Holds |
|---|---|---|---|
| `python-workspace.cdx.json` | `uv.lock` | `uv export --format cyclonedx1.5 --all-packages --frozen` | The API, the synthetic generator and the evaluation package, with the development tools |
| `python-api-image.cdx.json` | `uv.lock` | The same with `--no-dev` | What `api/Dockerfile` installs: what runs |
| `web.cdx.json` | `web/pnpm-lock.yaml` | `pnpm sbom --sbom-format cyclonedx --sbom-spec-version 1.5 --lockfile-only` | The web app's packages. Those used only to build and test carry `scope: excluded`; the browser receives the built bundle, not the packages |

**Where to get them.** Every run writes and checks the three files. A push to `main` keeps them with the run, as the artifacts `bill-of-materials-python` and `bill-of-materials-web` (on GitHub: Actions, the latest CI run on `main`, Artifacts). The run's summary gives the count of components in each.

**What each run checks.** That each file says it is CycloneDX 1.5; that no package locked in `uv.lock` or `web/pnpm-lock.yaml` is missing from its file; that the API image's file is a part of the whole and holds no development tool; and that writing the web file changed neither `web/package.json` nor the lockfile.

**Two things about the tools**, each checked on this repository on 23 November 2026:

- uv marks its CycloneDX export experimental. That is why the step reads back what it wrote, and it is the first place to look if a later version of uv fails the step.
- `pnpm sbom` exists from pnpm 11, and the repository pins pnpm 10.28.0 (`web/package.json`, `packageManager`). The step runs pnpm 12.21.0, by exact version, for this one command only, reading the lockfile and installing nothing. It is fetched from the npm registry by version; unlike gitleaks, the workflow holds no hash of its own for it. When the repository moves to pnpm 11 or later the step becomes the plain command.

**What the files do not hold.** Licences: neither tool writes them, so a licence review needs another source. The base images and the system packages in them (`api/Dockerfile`, `web/Dockerfile.static`). The actions the workflows use. The Azure services. The model.

The audit and Dependabot check the dependencies in the lockfiles directly. At work, the files above can also be loaded into the company's dependency inventory.

## The secret scan

GitHub's own secret scanning for a private repository needs a paid product the owner does not have, so the scan is a step in CI (the owner, 23 November 2026).

**The tool: gitleaks 8.30.1.** Free, MIT-licensed, and needing no account. CI fetches the released binary by exact version and refuses it unless its SHA-256 is the one written in the workflow (`.github/workflows/ci.yml`, `GITLEAKS_SHA256`). The project's own GitHub action is not used: it is one more third-party action, and it asks an organisation for a licence key. The authors of gitleaks call it feature complete, with security fixes only from now on (its last release is of March 2026), and describe their successor, Betterleaks, as taking the same flags and configuration. If a rule is ever missing, that is the swap to try, and to test before trusting.

**What is scanned, and when.**

| When | What | Command |
|---|---|---|
| Every push to `main` or a lane branch, and every pull request | The whole history reachable from the commit under test | `bash scripts/ci/secret-scan.sh` |
| By hand: `gh workflow run ci.yml` | Every branch, every tag and the head of every pull request on GitHub, in a job that runs only then. The pull-request heads matter: a lane merged as one commit leaves its own commits behind, and GitHub still serves them | `bash scripts/ci/secret-scan.sh --all` |
| On a laptop | Either, with gitleaks and jq installed | The same commands |

A merge commit is read too: the scan asks git to show what a merge changed beyond its parents, so a secret typed while resolving a conflict is found.

**The rules** (`.gitleaks.toml`). All of gitleaks' own rules, and one added for the workbench's own secret: a sender's key for the delivery route (`api/app/ingestion/keys.py`, `new_key`); a test holds the rule to the key's real format (`api/tests/test_review_pack.py`, `new_key`). Three matches in the history are not secrets, and each is allowed by the narrowest rule that covers it, with its reason in the file: the storage emulator's development key, which Microsoft publishes and which opens nothing but an emulator on a developer's machine, on its one line in `.env.example` and in `compose.yaml`; and a line of the rule evaluator that compares a variable named `key` with a field's name (`api/app/rules/values.py`). None of these allowances leaves out a file, so a real secret added beside an allowed match is still found, and each run tests that.

**What gitleaks itself does not read.** Its own rules come with a list of kinds of file it skips, and this scan keeps that list. In this repository it skips 89 tracked files: 78 images (the pack's own diagrams among them), 9 PDF and Excel files (the invented appetite guide and workbooks under `synth/`), `web/pnpm-lock.yaml`, and `.gitleaks.toml` itself. `uv.lock` is read. A key pasted into one of those files would not be found. The whole list is in gitleaks' default configuration: images, fonts, office documents and PDFs, the lockfiles and vendored folders of several package managers, and its own configuration file.

**A finding cannot be waived quietly.** gitleaks would by default honour a comment on the line (`gitleaks:allow`) or a file of ignored findings (`.gitleaksignore`). The scan switches the first off and refuses to run if the second exists, so the only way to allow a match is a rule in `.gitleaks.toml`, which shows in the pull request.

**How the scan never prints a secret it finds.** A log of a build is read by more people, and kept longer, than the secret should be.

1. gitleaks runs with `--redact`, which replaces the secret in everything it writes, its report included.
2. It runs quietly, so it prints no finding itself. Its report goes to a temporary folder that is removed when the script ends, and is never kept as an artifact.
3. The script prints its own line for each finding: the rule, the file, the line and the short commit. Nothing of the match, the author or the commit message.
4. **Every run proves it first** (`scripts/ci/secret-scan.sh`, `self_test`). The script makes a throwaway repository and commits secrets made up at that moment: a sender's key in the workbench's own format, the same on a line marked to be ignored, one added only in a merge, a token in the format of one of gitleaks' own rules, and a key on the line beside an allowed one. It scans them the same way. The run fails if any is not found, or if any of them, or the first or last twelve characters of one, appears anywhere in what gitleaks printed, in the lines the script prints, or in the report. So "it finds a secret and does not show it" is tested with the very binary and configuration of that run, not assumed.

**When the scan itself fails.** gitleaks reports a git error in its log and still ends as if nothing was found. The script reads the log and treats any error as a failed scan: it ends with code 2 and says the result cannot be trusted. The same code covers a missing tool, a copy of the repository without its history, and a `.gitleaksignore` file. Code 1 means a secret was found; 0 means none.

**When it finds one.** The job fails and names the rule, the file, the line and the commit.

1. Treat the secret as leaked. It has been pushed, and whoever can read the repository could read it. Replace it where it is issued, first.
2. Tell the owner.
3. History is rewritten only if the owner decides to: replacing the secret is what makes it harmless, and a rewrite disturbs every open branch.
4. Only a match that is shown not to be a secret is allowed, by a narrow rule in `.gitleaks.toml` with the reason beside it.

**What the scan does not do.**

- It finds a secret after the push, not before. Nothing stops the commit on the laptop.
- A branch that is not `main`, is not named like a lane and has no pull request is not scanned until its pull request opens. The repository's rule is to open one on the first push (`AGENTS.md`, "Working in lanes").
- It knows the shapes of keys its rules describe. A password in plain words is not one of them, and nor is a password written inside a database address.
- It does not read the kinds of file listed above.

## The record of the whole-history scan

The owner asked for the whole history to be scanned once.

| | |
|---|---|
| Date | 23 November 2026 |
| What | Every branch, every tag and the head of every pull request: `bash scripts/ci/secret-scan.sh --all`, run twice. Once on GitHub's runner, by the job started by hand, over everything GitHub serves for the repository. Once on the owner's computer, over the same and the branches of the workspaces that were never pushed |
| Size | On GitHub: 435 commits, every branch, tag and pull-request head GitHub held, in 12 seconds. On the owner's computer: 1,652 commits, from 48 branches, 1 tag and 106 pull-request heads fetched from GitHub and the local branches besides. Merge commits were read |
| Tool | gitleaks 8.30.1, with `.gitleaks.toml` as committed with this page |
| Result | No secrets found |
| Before the three matches were allowed | The same three matches and no others, all of the rule `generic-api-key`, repeated on every branch that holds those files |
| The scan's test of itself | Passed: every secret made up for the run was found, and none, nor part of one, appeared in the output |
| Not read | The 89 tracked files of the kinds gitleaks skips (above) |

To repeat it: `gh workflow run ci.yml`, then read the job "Secret scan of every branch and tag".
