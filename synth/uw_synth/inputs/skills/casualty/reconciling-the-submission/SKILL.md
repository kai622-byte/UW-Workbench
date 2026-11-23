---
name: reconciling-the-submission
description: Open at the start of step 2 on any casualty submission. The order to read the file in, and the checks that set the application, the schedules, the loss runs and the broker's email against each other in both directions.
---

# Reconciling the submission

The aim is a true picture of the business as the submission's own documents give it, and a list of the places where two of them do not say the same thing. Each check runs in both directions: what one document states that another does not bear out, and what another shows that the first leaves out.

## Order of work

1. **Where it stands.** `get_standing`: the lines asked for, what is missing, the attention items, and each rule result that could not be evaluated with its missing fields. This is code's work. Start from it and do not redo it.
2. **What was sent.** `list_documents`: each document, its type and page count. Note which line each serves and which policy period each loss run covers.
3. **What is held.** `get_facts` for each topic: the insured, the named insureds, the coverages by line, the exposure, the vehicles, the premises, and on an excess submission the policies under it. Read each value's source, its status (proposed, confirmed or overridden) and its flags.
4. **What already disagrees.** `get_conflicts`. These are held; do not record them again.
5. **The pages.** `read_page`. Read the broker's email and the application's description of operations first, in the submission's own words. Then the schedules, the first and last page of each before the middle, since stated totals are printed there. Then the loss runs (the skill `reading-loss-runs`). Then any contract, certificate, safety or loss control report.

A document that was not sent is unknown. It is not a finding, and nothing is assumed in its place.

## The checks

| Set against each other | One direction | The other direction |
|---|---|---|
| Operations and classes | Exposure is entered under a class, and no document shows that work | A document describes work that no class, exposure or description covers |
| Entities | A named insured appears on no schedule, loss run, contract or licence | An entity employs the staff, owns or garages the vehicles, holds a licence or owns the premises, and is not a named insured |
| Premises | A listed address shows no sign of operations in any document | A loss run, vehicle schedule, contract or the email names an address that is not among the premises |
| Vehicles | The schedule lists units that no other document accounts for | The application, the email or a loss run gives a count, a unit or a garaging state the schedule does not hold |
| Workforce | Payroll or headcount is stated for work the description does not mention | The description, a contract or a loss run shows shifts, sites, temporary or leased labour that the payroll and headcount do not reflect |
| Loss runs | A loss run covers a period, an entity or a line the submission does not ask about | A claim names an entity, a premises or a vehicle that is on no schedule, or falls outside the stated policy periods |
| Description | The stated description is broader than anything the other documents show | The other documents show more than the stated description: a product, a service, a state, a kind of customer |
| Stated totals | A schedule prints a total | The application or the email states a different figure for the same thing |

For the stated totals, never add a schedule up yourself. Use the flag the workbench holds on the value (`get_facts`), or set two printed figures against each other, each on its page.

## Going further

Open with `read_skill`, by this skill's name and the path:

- `references/entities-and-exposure.md`: describing the physical business, mapping each entity to its role, labour the insured does not employ, and whether the exposure base fits the coming term.
- `references/by-line.md`: what to establish and set against what for workers compensation, commercial auto, general liability and excess.

The other skills take the work on from here:

- `industry-notes`: what is particular to six industries.
- `reading-loss-runs`: the loss runs as evidence.
- `comparing-with-the-earlier-term`: on a renewal, or wherever `get_earlier_submissions` returns an earlier submission.
- `checking-the-public-record`: before any web search.
- `the-playbook-reading`: when step 2 is done.

## Recording

Open the skill `recording-findings` before the first `record_finding`.

- Two documents that say different things about the same value: kind `disagreement`.
- A document that shows something the application does not state: kind `left_out`.
- Each side carries its page and exact words, or its fact.
- One finding for one mismatch. Do not fold several into one sentence, and do not record the same mismatch once for each page it shows on.
- The sentence says what each source says. It gives no reason for the difference: a separate policy, an old page or a different entity may explain it.

## What this skill does not do

- It does not say which of two values is right. A person confirms a value.
- It does not fill a value that is missing. Unknown stays unknown, and the sentence may name the document that would settle it.
- It does not say whether anything found is in or out of appetite. The appetite guide's rules do that, and `get_standing` gives their results.
