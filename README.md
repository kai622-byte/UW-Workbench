# Underwriting workbench

A workbench for commercial property and casualty underwriting: it takes a broker's submission from the inbox to a bindable quote.

**Status:** planning. No code yet.

## Read first

- [Build plan](docs/plan.md): scope, screens, architecture, data model and milestones.
- [Competitive research](docs/research.md): what Kalepa, Federato and hyperexponential built, and what this project takes from each.

## The idea in three lines

- **Evidence.** Every value extracted from a submission links to the page it came from.
- **Portfolio steering.** Submissions are ranked, and quotes are checked, against the current book and its targets.
- **Pricing as code.** Prices come from versioned Python models and rate tables, so any quote can be reproduced.

## First version

US commercial property and general liability, new business, synthetic data only. Milestones 0 to 4 in the plan cover intake, clearance, triage, risk review, pricing and quote.
