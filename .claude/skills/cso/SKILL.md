---
name: cso
description: Review the workbench's security and report evidence and gaps before a release.
disable-model-invocation: true
---

Run `make cso` from the repository root. It needs Docker and the workspace's PostgreSQL test database. See `docs/review-pack/supply-chain.md` for the automated checks. Give the commit checked and flag any local changes or untracked files excluded from the review.

Read `docs/review-pack/threat-model.md` and compare the changed application boundaries against it. Review session handling, role grants, organisation filters, the append-only log, file handling and what leaves the workbench through connectors, models and mail. Check the deployment permissions and whether the checks protect the release path.

Report each finding with its location, evidence, practical impact and recommended fix. Distinguish development tools from shipped dependencies. Report incomplete coverage first if a check could not run. Never call a partial result clean.

Keep the review read-only apart from test data and temporary files. Do not call a live service with submission data, expose secrets, dismiss alerts, publish a deployment, or attempt exploitation.
