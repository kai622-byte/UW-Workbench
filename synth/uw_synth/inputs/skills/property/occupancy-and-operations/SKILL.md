---
name: occupancy-and-operations
description: Open when the stated occupancy of a building is to be checked against what the documents and pages show is done, stored and housed in it. Processes, storage, tenants, vacancy and change of use, in both directions.
---

# Occupancy and what is done in each building

An application says "light manufacturing" or "warehouse". The reports, the loss runs and the business's own pages say what people do there. This skill sets the two against each other, building by building, and records where they part.

Tools: `get_facts`, `list_documents`, `read_page`, `get_losses`, `get_outside_findings`, `record_finding`.

## Establish, for each building

From `get_facts` (the premises and buildings: the occupancy as held) and from the pages (`read_page`):

- What is made, stored, sold, served or housed there.
- The processes, in the documents' own words.
- What is stored, and what the documents say of how: on the floor or in racks, in what packaging, how high.
- Who occupies it: the insured, tenants, or both; the tenants' names and what each does.
- Hours and shifts, where stated.
- Whether it is in use, partly in use, vacant, under renovation or being built.
- What has changed and when: a new tenant, a new line, a new product, an extension.

An item no document gives is unknown. A building let to tenants whose names and trades no document gives has an unknown occupancy, whatever word the schedule carries.

## Where each source speaks

| Source | What it says about occupancy | Read it for |
|---|---|---|
| The schedule and the application | The stated occupancy | The word to test |
| An engineering, loss control or inspection report | What a visitor saw on a date | Processes, storage, tenants, anything out of service; the date |
| The loss runs (`get_losses`) | What has gone wrong | Causes that name a process the description leaves out: a fire at a fryer, in a dust collector, at a spray booth, in a battery store |
| A lease, a contract or the email | Who is there and for what | Tenants, their use, works planned |
| Outside findings (`get_outside_findings`) and the web (the skill `verifying-premises-on-the-web`) | What the business and the public record say | Processes named in job postings and on the business's pages, listings, permits, an inspection by a safety or environmental agency |

## The checks, in both directions

| The stated occupancy is | And a source shows | Kind |
|---|---|---|
| Narrower than what is there | A process, a store of goods or a tenant the stated occupancy does not cover | `left_out`, or `outside_discrepancy` when the source is an outside finding |
| Broader or older than what is there | A building described as in use that a report, a listing or the email shows as vacant, let, or changed in use | `disagreement`, or `outside_discrepancy` |
| The same word, different content | "Warehouse" on the schedule, and a report that describes what is stored in terms the application does not use | `left_out` |
| Stated differently in two documents | Two occupancies for one building | `disagreement` |

Then two checks on dates:

- **A change after the report.** Where a report describes the building under one tenant or use and a later document shows another, give both dates. What the report says about protection and storage belongs to the earlier use.
- **A change the submission does not mention.** A tenant, a product or a process that appears in a document dated after the application's description was written.

For the processes worth looking for by name and the words that show them, open `references/processes-to-look-for.md` with `read_skill`, by this skill's name and the path.

## What the business depends on

Where the submission asks for business income cover, establish from the documents, without judging any of it:

- Whether one building or one machine carries the whole output.
- Whether the documents name a supplier or a customer the business depends on.
- Whether the trade is seasonal.
- Whether the business has another site that could take the work.

Each is unknown where no document says. Set two documents against each other only where both speak.

## Recording

Open the skill `recording-findings` first.

- Name the building by its location number and building number.
- Copy the exact words of the page that names the process, the goods or the tenant. The stated occupancy is cited as the fact, or as the page of the schedule with its words.
- The sentence says what the schedule states and what the other source shows. It does not say how hazardous anything is, and it puts the building into no category.
- A process named only in a page about a business with a like name at another address is not this building's. See the skill `verifying-premises-on-the-web` on whose page it is.
