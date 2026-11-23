# What recurs in a loss run, line by line

Part of the skill `reading-loss-runs`. Tools: `get_losses`, `read_page`, `get_facts`, `record_finding`.

Each item is something to look for and describe. None is a test, and none says what the account is worth or what should be done about it. Where the run does not give the detail an item needs, the item is unknown; the last line of each section says what would settle it.

## Workers compensation

- **Cause of injury.** Which cause recurs in the descriptions: strains from handling, caught in or struck by a machine, falls, vehicles, cuts and burns. Name the cause and the claims by number.
- **Where and at what work.** The premises, the state and the task each description gives. Set them against the classes and states the exposure is entered under (`get_facts`).
- **Claims with time away from work beside claims for treatment only.** Where the run marks the two kinds, say how each year divides, in the run's own counts.
- **How long the injured had worked there.** Only where the run states it.
- **Time from injury to report.** The date of loss beside the date reported, claim by claim. Name the claims where the two are far apart; work out no average.
- **Old open claims.** Open claims from the earliest years, with their reserves as held.
- **Several people hurt in one event.** Claims that share a date of loss and a premises.
- **Claims that name another employer.** A staffing firm, a payroll company or a related entity on the claim line.

What would settle what is missing: the carrier's run with cause, premises and status for each claim, and for the largest claims a note of the injury and what was changed afterwards.

## Commercial auto

- **Liability apart from damage to the insured's own vehicles.** Read the two apart where the run marks them. If it does not, say so.
- **The kind of crash that recurs.** Striking the vehicle in front, changing lanes, backing, intersections. Name it from the descriptions.
- **Injury claims that have been open a long time.** List them by claim number with their status and amounts as held.
- **The unit and the place.** A unit that is not on the vehicle schedule, or a state that is neither a garaging state nor within the radius stated.
- **Passengers.** A claim with several injured people in one vehicle.
- **Counts by year beside the count of units of that year,** where the exposure of earlier years is held. Give both as held.

What would settle what is missing: the run with the unit, the place and the kind of crash for each claim; the schedule in force on each date of loss.

## General liability

- **Falls,** and whether they gather at one premises.
- **Assaults and other violence** at a premises, and the hour where the description gives it.
- **Claims from what the insured made, sold, installed or served,** set against the role the application gives the insured with that product or work.
- **Claims from alcohol,** which may sit on a policy of their own. Where a separate run for them is among the documents, read it with the general liability run and keep its claims listed apart.
- **Claims by employees of subcontractors** against the insured, set against what the documents show of agreements and certificates.
- **Claims at a premises let to others,** set against what the lease says, where a lease is among the documents.
- **Several claimants from one event or one product.**

What would settle what is missing: the run with the premises, the cause and the product or work for each claim.

## Excess

- **The largest claims on every line under the excess,** from `get_losses` by amount, each with its line, date, status and amounts as held. Do not trend them, and do not say how near any of them comes to where the excess attaches.
- **A large claim on a line or in a period for which no policy is on the schedule of policies under the excess** (`get_facts`).
- **An event known from outside with no claim on any line** (the skill's section 4).
- **Claims on the excess itself,** where a run for an earlier excess policy is among the documents.

What would settle what is missing: runs for every line under the excess, over the same periods and valued at the same date.
