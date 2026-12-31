---
title: Keep the lesson about the PostgreSQL test clock in the repository - Plan
type: docs
date: 2026-12-30
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Keep the lesson about the PostgreSQL test clock in the repository - Plan

## Goal Capsule

- **Objective:** Whoever next sees the tests and their database disagree by an hour finds the cause, the repair and the way to check it in `docs/solutions/`.
- **Means:** The finished note, approved by the owner, is committed byte for byte (KTD1).
- **Authority:** `AGENTS.md`, then this plan. The base is commit `df4637faab106a141ad6bb8f716628795a3f0c46`.
- **Stop conditions:** Stop and report when a check gives another result, or when the note seems to need another word or the commit a third file.
- **Execution profile:** One local commit. No upload, pull request, merge or release belongs to this plan.

## Product Contract

### Summary

The note becomes `docs/solutions/test-failures/postgres-test-clock-drifts-across-daylight-saving.md`, and this plan is committed with it.

### Problem Frame

`scripts/ci/another-day.sh` runs the tests as of another day. It first moved the database's clock by days, so on a server in New York time the clock was an hour off when the run crossed a change to or from daylight saving time. Pull request 189 repaired that, and `docs/solutions/` has no note about it.

### Requirements

- R1. The note in the commit is the approved text: Git blob `adf8be502b14787f95ac5db6f4a59aec52c576c4`.
- R2. Against the base, the commit adds exactly two files, the note and this plan as approved, and changes or removes none.
- R3. Every relative link in the note leads to a file that exists at that commit.
- R4. Author and committer both have the GitHub noreply address that the base names as its author, and the commit stays on this computer.

## Planning Contract

- KTD1. **The note is written out of its Git blob,** which is already in this repository's object store, so nothing is retyped or pasted. Governs R1.
- KTD2. **The address is given for this one commit.** This checkout has none configured, and its configuration stays as it is. Governs R4.

Checked at the base:

- The note agrees with the four files it links to, and PostgreSQL in New York time gives the four results in its table.
- No rule or test of the repository asks for an index entry, a heading or a field in a solution note.
- The secret scan runs on GitHub. It needs `gitleaks`, which is not installed here, so it would first read this commit at an upload.

## Implementation Units

### U1. Commit the note and this plan

- **Goal:** R1 to R4 hold in one commit on the base (KTD1, KTD2).
- **Dependencies:** The approved plan and its SHA-256, from the coordinator.
- **Files:** the two paths at the top of the Verification Contract, both new.
- **Approach:** Write the note from the blob, put the approved plan back at its path, and commit both with the installed commit checks on.
- **Test expectation:** none -- no code changes.
- **Verification:** the Verification Contract.

## Verification Contract

The coder runs these on the commit, except `make check`, which is the coordinator's one recorded run.

```sh
note=docs/solutions/test-failures/postgres-test-clock-drifts-across-daylight-saving.md
plan=docs/plans/2026-12-30-0938-docs-postgres-test-clock-note-plan.md
git ls-tree HEAD "$note"                          # R1: 100644 blob adf8be502b14787f95ac5db6f4a59aec52c576c4
git diff --name-status --no-renames df4637f HEAD  # R2: two lines, both A: the plan and the note
git show "HEAD:$plan" | shasum -a 256             # R2: the SHA-256 of the approved plan
(cd "$(dirname "$note")" && grep -oE '\]\(\.\./[^)]+\)' "$(basename "$note")" | sed -E 's/^\]\(|\)$//g' | xargs ls)  # R3: four paths, no error
git show -s --format=%ae df4637f HEAD && git show -s --format=%ce HEAD  # R4: the same noreply address three times
git branch -r --contains HEAD                     # R4: prints nothing
uv run pytest api/tests/test_another_day.py       # passes; needs the workspace's PostgreSQL
make check                                        # passes
```

## Definition of Done

- Every check gives the result beside it, on the same commit.
- This work leaves no scratch file or abandoned attempt in the commit or the checkout.
- To undo: `git revert --no-edit <commit>`, with the address of R4, takes both files out again; nothing depends on them.
