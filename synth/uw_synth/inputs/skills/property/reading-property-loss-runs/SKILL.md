---
name: reading-property-loss-runs
description: Open when a property submission has loss runs or claims held. Checking what a loss run can be relied on for, reading each loss as evidence about a building, and setting losses against the schedule, the reports and what is known from outside.
---

# Reading property loss runs as evidence

Past losses are the only direct evidence of how these buildings behave. Read each one for what it says about a building: what went wrong, whether it could go wrong again, and whether the other documents show that anything was changed.

Tools: `get_losses` for the claims and loss run periods by policy year or amount, and the totals as the loss grid has them; `list_documents` and `read_page` for the pages; `get_facts` for the premises and buildings; `get_outside_findings`; `record_finding`.

## 1. What the run can be relied on for

Read the first page of each run with `read_page`, then check:

| Check | Why | Where it cannot be told |
|---|---|---|
| Who issued it: the carrier or its administrator, or the insured's own summary | A summary by the insured can leave losses out | Unknown. The carrier's own run would settle it |
| The valuation date | Reserves move | Unknown. Say the page does not state it |
| The policy periods covered, with no gap between them | A period with no run is unknown, not clean | The run for the missing period would settle it |
| Which premises and buildings the run covers | A run for part of the schedule says nothing about the rest | Set the addresses on the run against the premises held (`get_facts`) |
| Each loss has a date, a cause, a premises and a status | Needed for every reading below | Name the losses that lack one, by claim number |
| How long the business, or its present owner, has been there | "No losses" from a new business or a new owner is a short record, not a clean one | The year established (`get_facts`); otherwise unknown |

The workbench has already checked that the claims add up to the stated totals; a value that failed carries a flag. Do not add a run up yourself, and use the totals as `get_losses` gives them, saying whether a figure is as reported or developed and trended.

## 2. Each loss as evidence

Go through the losses by policy year, then by amount (`get_losses`). For each, read its description and look in the other documents for what followed.

| Loss | Look for | Set against |
|---|---|---|
| The same cause more than once: water, electrical, a roof in hail, theft | Whether the documents mention a repair, a replacement or a change after the first | The reports and the application. A cause that recurs with nothing in the documents about what was changed is a finding that gives the claims and says the documents are silent |
| Fire | The cause; whether the description says sprinklers operated and held it; whether the documents say the cause was put right | What the schedule and the reports state about protection in that building |
| Wind or hail on a roof | Whether the roof was replaced afterwards | The roof year held for the building (`get_facts`). A roof year earlier than the date of loss, with nothing about a replacement, is a finding with both |
| Flood or water from outside | The premises, and how the description says water came in | What the application says about flood at that premises, and the public hazard findings held (the skill `reading-hazard-grades-and-findings`) |
| Freeze, burst pipe, collapse under snow | Whether the building was in use and heated at the time, where the description says | The occupancy and vacancy stated |
| Theft, break-in, vandalism | The premises and whether it recurs | What the application says about alarms and security |
| A large reserve still open | What happened, as far as the run says | Any mention in the email or the application |
| A loss at a process or a building the schedule does not show | The process, the address | The occupancy and the premises held (the skill `occupancy-and-operations`) |

Say what each source says. Do not say what the loss shows about how the site is run, and put no figure on what a like loss would cost.

## 3. Losses against the schedule

- A loss at an address that is not among the premises: kind `left_out`, with the page of the run and the premises as held.
- A loss dated outside the policy period it is listed under: kind `disagreement`.
- The same period reported with different counts or totals on two runs: kind `disagreement`, both pages, both valuation dates.
- The application states "no losses" for a period in which a run lists one: kind `disagreement`, the application's words and the run's.

## 4. An event known from outside with no matching loss

1. `get_outside_findings`: web findings, and any other finding that carries a date. Take only those about the insured or one of its premises, matched by address. A near match is never used.
2. For a fire, a flood, a storm or a collapse reported at a premises on a date, call `get_losses` for the policy year the date falls in.
3. **A loss with that date is there.** Nothing to record, unless the two describe the event differently; then set them side by side.
4. **No loss with that date is there.** Record a finding of kind `outside_discrepancy`. One side is the outside finding. The other is the page of the loss run that covers the period, with the exact words that state the period. The sentence says the run for that period lists no loss with that date, and that the loss may sit with another carrier, another owner or a tenant.
5. **No run covers the date.** Say so in those words. The history for that date is unknown.

Never put an amount on an event that has no claim.

## Recording

Open the skill `recording-findings` first. Name a loss by its claim number, date, cause and premises, and a building by its location and building numbers. Copy exact words from the run for every side that cites a page.
