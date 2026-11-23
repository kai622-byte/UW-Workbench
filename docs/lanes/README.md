# Lane work orders

`m2-contract.md` is the order for the contract's own code, the one change that may write a migration and permissions. Otherwise: one file per lane, written in a contract step (plan section 11, Step 2) from `TEMPLATE.md`, named after the lane's branch (`m2a-clearance.md`). The agent that runs the lane reads its work order, `AGENTS.md`, the plan sections `AGENTS.md` names, and the data dictionary in `docs/contracts/whole-path.md`.

The depth pass (plan Step 5) has the same shape: `m5-contract.md` for the depth contract's code, then one work order per stage (`m5c-triage`, `m5h-playbook`, `m5a-clearance`, `m5d-risk`, `m5i-property`, `m5e-handoff`, `m5g-portfolio`), each a depth lane that owns the files its thin-slice lane owned and reads `docs/contracts/depth.md` as well. They start once all three parts of the contract's code have merged, at most three open, in that order; `m5g-portfolio` is last.

`m5f-ingestion.md` is a small lane on the built-in reader, not a stage's: a spreadsheet loss run's policy periods and earlier years. It may run beside the depth lanes as one of the three open. Deferred by the owner on 21 November 2026 (most loss runs are PDF files); not started.

`m5j-brief.md` is a small lane on time and the brief, not a stage's: where the files stand, and paced follow-ups (depth contract section 15, approved by the owner on 22 November 2026). Its first part is contract code with one migration, merged before the lane starts.

`standing-switch.md` is contract code, not a lane: the switch for file status and follow-ups (depth contract section 18, the owner, 23 November 2026), a migration and the code that reads it in one pull request.

`bg-review-pack.md` is a background lane (plan section 11, "Background lanes"), not a stage's: the review pack IT reads the repository with, asked for by the owner on 23 November 2026. Its branch has no `m<digit>` prefix, so it gets no review link; it changes no product code, and its documents are written on the planning model and its CI half on the coding model.

`bg-foundry-route.md` is a background lane (plan section 11, "Background lanes"), not a stage's: the second model route, Claude and a GPT model through Microsoft Foundry, asked for by the owner on 23 November 2026. It has no contract step; its work order declares its settings and its one dependency, and waits for the owner's approval before any code.

A work order is changed only on `main`, by the owner or a contract step. A lane that finds its work order wrong or the contract missing something says so in its report and does not work around it.

`m5k-hazards.md` is a small lane on the property stage's outside source: hazard grades from public sources, with the flood zone, elevation and seismic values beside them (depth contract section 16, approved by the owner in outline on 22 and 23 November 2026). No contract code: it adds no record, permission or migration. The owner answered the four points at the end of that section on 23 November 2026. The underwriter agents (depth contract section 17, approved the same day) get their work order, `m5l-agent.md`, with their contract's code, after its trial.

`agent-contract.md` is contract code, not a lane: the underwriter agents' records, vocabularies, permission and one migration, with the mark for a simulated submission (depth contract section 17); its second part is the casualty pack's four test cases as fixtures. `m5l-agent.md` is the lane that follows it: the skill files and the agent's settings, then the run, as two pull requests in turn. They are two files because three sessions build from them, each reading its own order, and nothing of the agents is built before the contract's code has merged.

`m5m-key-figures.md` is a small lane on the submission file's overview, not a stage's: a submission's key figures in a card of their own, the numbers set apart in the summary's sentences, and a summary that says less (depth contract section 19, approved by the owner on 23 November 2026). No contract code: it adds no record, permission or migration. Two pull requests in turn; the second makes new recordings of the summary and needs the model's key once.
