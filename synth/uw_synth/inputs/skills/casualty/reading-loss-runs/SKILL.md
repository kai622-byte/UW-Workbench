---
name: reading-loss-runs
description: Open when a casualty submission has loss runs or claims held. Checking what a loss run can be relied on for, reading its shape before its total, and matching a public event to a claim.
---

# Reading loss runs as evidence

A loss run is the one direct record of how this account has behaved. Read it for what it shows about the operation, not only for its total. Three things in order: what the run can be relied on for, its shape, and whether what is known from outside appears in it.

Tools: `get_losses` for the claims and loss run periods by line, policy year or amount, and the totals as the loss grid has them; `list_documents` and `read_page` for the pages of the runs; `get_facts` for the exposure of each year; `get_outside_findings` for events known from outside; `record_finding`.

## 1. What the run can be relied on for

Read the first page of each run with `read_page`, then check:

| Check | Why | Where it cannot be told |
|---|---|---|
| Who issued it: the carrier or its administrator, or the insured's own summary | A summary by the insured can leave claims out | Unknown. The carrier's own run would settle it |
| The valuation date, on every run | Reserves move. Runs valued at different dates are not like for like | Unknown. Do not set an undated run beside a dated one as if they were |
| The policy periods covered, line by line, with no gap between them | A period with no run is unknown, not clean | The run for the missing period would settle it |
| Whether amounts are in full or after a deductible | A run for a policy with a deductible may show only the carrier's share | Unknown. Say the page does not state it |
| Whether paid, reserved and expense are shown apart | A total without expense is a different total | Say what the page shows |
| Each claim has a date of loss inside its policy period, a status and a description | Needed for every reading below | Name the claims that lack one, by claim number |
| The named insured on the run | A run under another name may be another entity's history | Set the name against the named insureds (`get_facts`) |
| Claims marked as record only, or with no amount | They are counts without cost and are read apart | Count them apart |

The workbench has already checked that the claims add up to the stated totals. A value that failed that check carries a flag (`get_facts`, `get_losses`). Do not add a run up yourself.

## 2. The shape before the total

Use `get_losses` by policy year, then by amount. Describe what you see in words and cite the totals as the workbench holds them. Work out no figure of your own.

- **How often, year by year, beside that year's exposure.** `get_facts` gives the exposure of earlier years. A count that climbs while the exposure stays level is the earliest sign of a change in the operation. Give the counts and the exposures as held.
- **How much of a year sits in its largest claim.** One claim that carries a year is a different history from many small ones.
- **The largest claims.** For each: the cause, the injury or damage, the status, and whether the description and the amounts fit each other. A claim whose description is of a grave injury and whose amounts are small is worth setting out, description and amounts side by side, with no view on what the amount should be.
- **Open claims.** How much of the latest years is reserve and how much is paid, and which open claims are old.
- **Causes.** The one or two causes that recur. Name them from the descriptions; say nothing about what should be done.

`get_losses` gives the totals as reported and, where factors are loaded, developed and trended. Say which view a figure comes from, and never develop or trend a figure yourself.

For what recurs on each line, open `references/patterns-by-line.md` with `read_skill`.

## 3. Claims against the schedules

For each claim that names an entity, a premises, a vehicle or a state, look for it in what is held (`get_facts`: named insureds, premises, vehicles, exposure).

- A claim on an entity, premises or unit that is on no schedule: kind `left_out`, with the page of the run and the schedule's page or fact.
- A claim dated outside the policy period it is listed under: kind `disagreement`, with the claim's line and the period as printed.
- The same period reported with different counts or totals on two runs: kind `disagreement`, both pages, both valuation dates.

## 4. A public event with no matching claim

1. `get_outside_findings`: workplace safety findings and web findings. Take only those that are about the insured. A near match is never used.
2. For each event with a date (an inspection after a death or a severe injury, a crash, a fire, a violent incident, a recall, a lawsuit), call `get_losses` for the policy year the date falls in, on the line the event belongs to.
3. **A claim with that date of loss is there.** Nothing to record, unless the outside finding and the claim describe the event differently; then set the two side by side.
4. **No claim with that date is there.** Record a finding of kind `outside_discrepancy`. One side is the outside finding. The other is the page of the loss run that covers the period, with the exact words that state the period. The sentence says that the run for that period lists no claim with that date, and that the claim may sit with another carrier, another entity or a staffing firm.
5. **No run covers the date.** Say so in those words. The history for that date is unknown.

Never put an amount on an event that has no claim.

## Recording

Open the skill `recording-findings` first. Name a claim by its claim number, date, amount and cause, never by a person's name. Copy exact words from the run for every side that cites a page.
