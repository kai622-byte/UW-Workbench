---
title: Update minimatch in the web lock file - Plan
type: chore
date: 2026-12-30
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Update minimatch in the web lock file - Plan

## Goal Capsule

- **Objective:** The check "Dependency audit" no longer names minimatch, and nobody who uses, builds or checks the workbench notices any other difference.
- **Means:** minimatch goes to 11.0.25 in `web/pnpm-lock.yaml`, with the two packages it needs, and nothing else moves (KTD1, KTD2).
- **Authority:** `AGENTS.md`, then this plan. The owner agreed to prepare this update.
- **Stop conditions:** Stop and report if the finished lock file does not have the SHA-256 in KTD3, if any file other than the lock file and this plan would change, or if a comparison in the Verification Contract differs.
- **Execution profile:** One pull request, one commit for the lock file. No code, no setting, no migration.

## Product Contract

### Summary

Three locked packages change version. All three are development tools: eslint uses them to find files by name. None of them is in the pages a browser receives or in the customer's package.

### Problem Frame

GHSA-p9q2-3w37-w9wr, published on 30 December 2026, says that a specially made pattern makes minimatch 11.0.0 to 11.0.24 very slow. `main` locks 11.0.13. The patterns here come only from our own `web/eslint.config.js`, so the practical risk is small, but the check names the package on every pull request.

### Requirements

- R1. The web part of the audit names no package.
- R2. Exactly three packages change version: minimatch, brace-expansion and `@isaacs/nonrecursive-glob-match`. No package is added or removed.
- R3. eslint reads the same files with the same settings and reports the same findings.
- R4. The built pages and the customer's web files are the same, byte for byte.
- R5. Types and web unit tests give the same result.
- R6. `web/package.json`, eslint and every other package and setting stay as they are.

### Acceptance Criteria

Each names its check in the Verification Contract.

- AC1. The audit's web part ends with "No known vulnerabilities found", and the rest of its output is the same as before. Covers R1. Check V2.
- AC2. The lock file has the SHA-256 in KTD3, 14 lines out and 14 in, and installs in an empty folder. Covers R2, R6. Checks V1, V3.
- AC3. The installed packages differ in three names, and their number is the same. Covers R2. Check V3.
- AC4. The eslint comparison shows no difference, with and without the planted faults. Covers R3. Check V4.
- AC5. `diff -r` finds no difference in the built pages and in the three customer builds. Covers R4. Check V5.
- AC6. Types pass, and the unit tests pass in the same number as before (1,660 in 72 files on `df4637f`). Covers R5. Check V6.

### Scope Boundaries

These stay where they are, also where a newer version exists: eslint 10.15.0, typescript-eslint 8.75.0, balanced-match 4.0.4, the three `@babel` packages named in KTD2, both `uv.lock` files, and pnpm 10.28.0. `docs/lanes/port-hardening.md` and `docs/plan.md` mention an earlier minimatch notice; they are history and stay.

## Planning Contract

### Key Technical Decisions

- KTD1. **The smallest versions that end the notice.** They were published on 25 December (minimatch, `@isaacs/nonrecursive-glob-match`) and 17 December (brace-expansion). Later ones bring nothing this notice needs, and minimatch 11.0.28 and 11.0.29 change how names with dots and partly matched folders are treated, which eslint relies on when it walks through the folders.

  | Package | From | To | Why |
  |---|---|---|---|
  | minimatch | 11.0.13 | 11.0.25 | First repaired version |
  | `@isaacs/nonrecursive-glob-match` | 1.1.0 | 1.1.13 | minimatch 11.0.25 asks for ^1.1.13 |
  | brace-expansion | 5.0.13 | 5.1.6 | minimatch 11.0.25 asks for ^5.1.6 |

  All three are already on `main` in the older version. They have the same maintainers as before (isaacs, juliangruber) and the same licences, run no script at install, and carry a verified registry signature and proof of origin. The repository sets no minimum age for a release, and neither does pnpm 10.28.0; pnpm 12.21.0, which writes the bill of materials, takes the new lock file.

- KTD2. **A temporary override in a scratch folder, not `pnpm update`.** `pnpm update minimatch`, also with `@11.0.25`, takes 11.0.31 and moves `@babel/code-frame`, `@babel/helper-validator-identifier` and `@babel/runtime` too. The override below exists only in the scratch folder. pnpm writes the lock file; nobody edits it by hand.

- KTD3. **The finished file is known in advance.** SHA-256 of `web/pnpm-lock.yaml`:
  - before: `7e027a33a707af62ee526296243ded1b3b273307752e6564724516442b0cb3e1`
  - after: `a3c3d283c33136f5f9b5acd01e3c326aea48c1b0af52adf087dcd3027d3a729c`

  The 14 changed lines, numbered as in the file: for each package its name and its hash (324 and 325, 1002 and 1003, 1471 and 1472); the three users of minimatch, which are `@eslint/config-array` (2077), `@typescript-eslint/typescript-estree` (2611) and eslint (2840); and the entries of the three packages themselves (2120, 2689, 3135, 3137, 3138).

### Where else the lock file counts

- **"Restricted Apps package"** installs from the lock file and builds the web files; its list of files and the licence list `third-party.md` name none of the three packages, before or after.
- **The bill of materials** (job "Web app") is written from the lock file on each run: 373 components before and after, the three marked as development only.
- `web/Dockerfile` and `web/Dockerfile.static` install from it. No other lock file, licence list or document in the repository names a current version of minimatch.

## Implementation Units

### U1. Write the new lock file

- **Goal:** R1, R2, R6.
- **Files:** `web/pnpm-lock.yaml`.
- **Approach:** Keep a copy of the repository as it is on `main` for the comparisons. Then, from the repository root:

  ```sh
  R=$(git rev-parse --show-toplevel); T=$(mktemp -d)
  cp "$R/web/package.json" "$R/web/pnpm-lock.yaml" "$T/" && cd "$T"
  node -e 'const fs=require("fs"),p=JSON.parse(fs.readFileSync("package.json"));p.pnpm={overrides:{minimatch:"11.0.25","@isaacs/nonrecursive-glob-match":"1.1.13","brace-expansion":"5.1.6"}};fs.writeFileSync("package.json",JSON.stringify(p))'
  pnpm install --lockfile-only --ignore-scripts
  cp "$R/web/package.json" .
  pnpm install --lockfile-only --ignore-scripts   # takes the override out again; the versions stay
  cp pnpm-lock.yaml "$R/web/pnpm-lock.yaml"
  ```

- **Test expectation:** none in the repository; a version in a lock file needs no new test. V1 to V6 are the proof.
- **Verification:** V1, V2, V3.

### U2. Show that nothing else changed

- **Goal:** R3, R4, R5.
- **Dependencies:** U1.
- **Files:** none in the repository. Work in two copies outside it, one with each lock file.
- **Approach:** Run V4 to V6 in both copies and compare. Try the slips. Remove the copies.
- **Verification:** V4, V5, V6 and the table of slips.

## Verification Contract

| | Check | Expected |
|---|---|---|
| V1 | `shasum -a 256 web/pnpm-lock.yaml`; `git diff --numstat origin/main` | The SHA-256 in KTD3; 14 and 14 for the lock file, and otherwise only this plan |
| V2 | `make audit` before and after, as on GitHub | Before: minimatch, by the path `.>eslint>minimatch`. After: the web part names nothing. Compare the output, not only the exit code |
| V3 | `pnpm install --frozen-lockfile` in a folder without `node_modules`, then compare the names in `node_modules/.pnpm` | Succeeds; three names differ |
| V4 | For every file under `web/`: eslint's `isPathIgnored`, a hash of `calculateConfigForFile`, and all messages of `lintFiles(["."])`. Once as it is, once with planted faults; also `pnpm lint` | The two outputs are equal. As it is: 289 files read, 0 errors, 88 warnings |
| V5 | `pnpm build`; and the three builds of `build_web` in `scripts/build-install.py` (web, setup, databricks), with `third-party.md` | `diff -r` is empty |
| V6 | `pnpm typecheck`, `pnpm test` | Same result in both copies |

**Planted faults for V4:** one `planted.tsx` with an unused variable, an `any`, a conditional hook and an exported constant beside a component. Put it in `dist/` (skipped), `src/components/ui/` and a folder below it (one rule off), `src/`, `src/components/`, `src/lib/`, `src/pages/`, `src/test/`, `e2e/`, `recorded-e2e/`, `bombadil/` and `web/` itself, there also with a leading dot. Add the same lines to `src/lib/auth.tsx` and `src/lib/theme.tsx` (one rule off), and put a `.js` file in `web/` and in `dist/`.

**Slips to try,** each in a fresh folder and put right afterwards:

| Slip | Turns red | Stays green |
|---|---|---|
| 11.0.13 back at one of the three users (line 2077, 2611 or 2840) | V1; V3 with `ERR_PNPM_LOCKFILE_MISSING_DEPENDENCY` | **The audit** |
| The old packages complete again beside the new, for one user | V1; the audit names minimatch | The install |
| One letter of a hash changed | V1; V3 with `ERR_PNPM_TARBALL_INTEGRITY` | The audit |
| The override left in `web/package.json` | V1; V3 with `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH` | |
| `pnpm update minimatch` used instead | V1 (26 lines instead of 14); V3 (six names) | The audit |
| In `web/eslint.config.js`, `src/components/ui/**` made `src/components/ui/*` | V4, at the folder below `ui` | |

On GitHub the first, third and fourth slip stop every job that installs the web packages, "Web app" among them.

## Definition of Done

- AC1 to AC6 are met on the final commit, and each slip turned red where the table says.
- The pull request changes `web/pnpm-lock.yaml` and adds this plan, nothing else.
- On GitHub "Web app", the browser tests and "Restricted Apps package" are green, and "Dependency audit" no longer names minimatch.
- After the merge GitHub closes its own alert on minimatch. Nobody dismisses it by hand.
- Scratch copies are removed.

**Undo:** `git revert` the commit. The lock file then has the "before" SHA-256 again, and the notice returns. No data is touched. After the merge, and after an undo, each working folder needs `pnpm install --frozen-lockfile` in `web/` once.
