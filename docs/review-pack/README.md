# Review pack

For the IT and security people who review this repository before it is moved to the company (plan section 12, "The move to work"). It says what the underwriting workbench is made of, where data goes, what could go wrong and what is still open, which models it uses and for what, and where the decisions are written down.

It describes the workbench as it stands on `main` on 23 November 2026. That is a build at home: it runs on the owner's own Azure subscription and holds only synthetic data. It is not a description of a production deployment, and production readiness has not started.

## Five things to know before reading

1. **The data is synthetic.** Every person, broker, figure, policy, document and claim in the repository and on every review link is invented by a generator (`synth/`), and so is every business in the seeded book. One exception, which the repository's rules set out (`AGENTS.md`, "Real businesses, in the demonstration cases only"): a few demonstration submissions name real businesses, with only what the business or a public record gives (its name, what it does, the addresses of known locations, the makes and models of vehicles) and its source beside it (`synth/uw_synth/inputs/real-business-cases.json`). Everything else in them is invented, every email and document rendered from them says it is simulated, and they never join the seeded book, the sample inbox or the mailbox. Nothing of the owner's employer is in the repository, and this pack holds no address of any deployment.
2. **The workbench stops at "ready for rating".** It takes in submissions, clears them, ranks them against an appetite guide, shows the risk and logs a person's decision to hand off. It never rates, quotes, binds, declines by itself or sends anything to a broker (plan section 2).
3. **A model works at the edges.** It reads emails and documents, drafts rules for a person to decide, and writes text that code checks. Clearance, rules, scores, permissions and approvals are ordinary tested code that calls no model (plan section 6, design decision 3). A model has tools in one place: the underwriter agents (design decision 21), which a person starts. No tool confirms a value, moves or declines a submission, or writes to a broker; rows 13 and 14 of the data-flow page describe them.
4. **Access today is a gate and a development sign-in.** A review link admits only named Microsoft accounts. Past the gate a person picks one of the invented users, with no password. Sign-in with Entra ID inside the app is not built.
5. **The pack is honest about what is open.** The threat model lists fourteen open points in the order to close them. None is closed yet.

## What is in it, in reading order

| Page | What it answers | Kept true by |
|---|---|---|
| `docs/review-pack/data-flow.md` | Where does data go, and what crosses each boundary? Two diagrams, a row for every arrow | A test that every file and symbol it cites exists. The diagrams are redrawn by hand when the system changes |
| `docs/review-pack/threat-model.md` | What could go wrong, what exists against it, what is open? | The same test. It is a review dated 23 November 2026; an open point closed later needs its row changed |
| `docs/review-pack/model-inventory.md` | Which model tasks are there, what is sent, what checks the answer, where is it recorded? | Generated from the code's own task names and prompt versions. A test fails when a model call has no row or a prompt version changes |
| `docs/review-pack/supply-chain.md` | What does the software depend on, and how are secrets kept out of the repository? The two checks in CI, and the record of the whole-history scan | The checks run on every push and pull request |
| `docs/review-pack/decisions.md` | Where was each decision made, and when? An index that points to the sources | A test that every heading it quotes still occurs in its source |

Start with the data-flow page: the others refer to its arrows.

## How the pack is kept from drifting

A document about a system goes stale the day after it is written. Three devices hold this one to the code, all in `api/tests/test_review_pack.py`, which runs in CI:

- **A file and a symbol, never a line number.** Every claim about the code names a file and something in it. The test fails when the file is gone or no longer holds that text.
- **The inventory is generated.** `uv run python -m uw_evals.model_inventory` writes the page from the code and from notes in `docs/review-pack/model-inventory.toml`. Change the notes, never the page.
- **The decision log quotes and does not paraphrase.** Its second column is the source's own heading, so the log cannot say something its source does not.

What no test can hold: whether a threat was missed, whether a diagram still matches the system, and whether the decision log has a row for a decision made since. The test proves each row of the log is true to its source, not that every decision has a row. Those need a person, and the dates on the pages say when one last looked.

## What is left out, and why

| Left out | Why |
|---|---|
| Production readiness: sign-in with Entra ID in the app, managed identities throughout, backup, the handling of personal data | Planned work of its own (plan section 12). The pack says where the workbench stands against it and builds none of it |
| Closing the open points of the threat model | Each is a change to product code this pack does not own. They are listed in order for the owner to schedule |
| A penetration test | It needs the workbench deployed in the company's tenant, and a tester independent of the people who built it. This pack is a review of design and code, and attacked nothing |
| A data protection impact assessment | It turns on the company's real data, its processors and its legal basis. None exists at home, where no record is about a real person. The data-flow page is written to be its starting point |
| Approval to use a model on insured and claimant data, and the provider's own handling of it | The company's agreement with the provider and IT's decision (plan section 14, open question 6). The inventory says exactly what would be sent |
| Static analysis of the code, a bill of materials of the built images, a licence review | GitHub's code scanning needs a paid product for a private repository. The images and licences are named as gaps on the supply-chain page |
| Naming actions by commit and base images by digest | It touches every workflow and both image definitions; it is open point 5 of the threat model |
| The security of GitHub, Azure, Microsoft 365 and the model's provider themselves | Outside this repository |

## For whoever maintains it

- After changing a prompt, a model task or `api/app/llm.py`: run `uv run python -m uw_evals.model_inventory` and commit the page.
- After moving or renaming code the pack cites: the test names the citation; correct the page.
- After a decision: it is written in the plan, a contract or `AGENTS.md` first, then given a row in the log.
- After the system changes shape (a new store, a new outside service, a new route for a model): change the diagram's source, render it again, and add the arrow's row. Then ask what the threat model says about the new boundary.
