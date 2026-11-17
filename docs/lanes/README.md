# Lane work orders

`m2-contract.md` is the order for the contract's own code, the one change that may write a migration and permissions. Otherwise: one file per lane, written in a contract step (plan section 11, Step 2) from `TEMPLATE.md`, named after the lane's branch (`m2a-clearance.md`). The agent that runs the lane reads its work order, `AGENTS.md`, the plan sections `AGENTS.md` names, and the data dictionary in `docs/contracts/whole-path.md`.

A work order is changed only on `main`, by the owner or a contract step. A lane that finds its work order wrong or the contract missing something says so in its report and does not work around it.
