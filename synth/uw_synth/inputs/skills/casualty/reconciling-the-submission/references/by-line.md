# What to set against what, line by line

Part of the skill `reconciling-the-submission`. Tools: `get_facts`, `list_documents`, `read_page`, `get_conflicts`, `get_losses`, `record_finding`.

Work only the lines the submission asks for (`get_standing`). For each, establish the items listed, then run the comparisons. An item no document gives is unknown; the last column says what would settle it. Nothing here is a test of whether the line is acceptable: the appetite guide's rules and the playbook hold that.

## Workers compensation

Establish: payroll and employees by class and state as held (`get_facts`, the exposure topic); the states where people work; shifts; temporary, leased or contracted labour; the largest number of people in one building on one shift, where a document states it.

| Set | Against | What would settle it |
|---|---|---|
| The classes the payroll sits under | What the description, the contracts and the loss runs show people doing. Payroll that sits mostly under office and sales classes beside documents that describe a plant, a warehouse, crews or kitchens is a finding with both sources | Headcount by class with duties |
| The states listed for the line | The states of the premises, of job sites named in contracts, and of claims in the loss runs | A list of states with ongoing work, remote employees included |
| Payroll and headcount | Each other, class by class, where both are stated: payroll for a handful beside a headcount of many, or the reverse, is a finding that gives both figures | Payroll and headcount by class for each year |
| Payroll | The revenue the application states and the work the description implies. Where the documents show the work and little payroll for it, find who supplies the labour (`references/entities-and-exposure.md`, section 3) | The staffing, management or subcontract agreement |
| Causes and places of injury in the loss runs (`get_losses`) | The classes and premises stated. An injury at a machine, on a roof or on the road, with no class for that work, is a finding | Duties of the injured worker's job |
| What the application says about safety, return to work and orientation | Any program document, report or record among the pages that bears on it. A statement with nothing behind it stays a statement and is not a finding. It becomes one only when another source contradicts it | The program document with a record of its use |

## Commercial auto

Establish: the vehicles as held, by type of vehicle, truck size, radius, business use and garaging state (`get_facts`, the vehicles topic); the count of drivers; whether anything is hauled for others; whether people ride in the vehicles; whether employees drive their own.

| Set | Against | What would settle it |
|---|---|---|
| The count of units on the schedule | Any count the application, the email or another document states. Give both figures as printed | A current schedule that includes leased units and owner-operators |
| The truck size a unit is entered under | What the same line of the schedule says the unit is: a tractor entered as light is a finding that cites the one line | The unit's registration |
| The radius stated | The branches, customers and routes the documents describe. A stated local radius beside a contract for deliveries several states away is a finding | A list of regular routes with the longest |
| The garaging states | The premises and the places named in the loss runs | The garaging address of each unit |
| The count of drivers | The count of power units and what the documents say about shifts. Give both counts; say nothing of what follows from them | A driver list by count, hire date and licence state |
| Roles that drive on business (sales, delivery, field service, managers between sites) | Any hired or non-owned exposure stated. Roles that drive, with nothing stated for them, is a finding of kind `left_out` | The count of employees who drive their own vehicles on business |
| A statement that all goods move by outside carriers, or that the fleet hauls only the insured's goods | Any document that shows trucks of its own, hauling for others, hazardous loads or passengers | The carrier registration record and any authority to haul for hire |
| Units and drivers named in the loss runs | The schedule. A claim on a unit that is not scheduled is a finding | The schedule in force on the date of loss |
| What the application says about driver hiring standards, record reviews, cameras or tracking | Any criteria, review summary or report among the pages | The written criteria and the date and count of the last review |

## General liability

Establish: the exposure by class and measure as held (sales, payroll, area, units, subcontracted cost, admissions); what the insured's role is with what it sells (maker, importer, seller under its own name, seller of others' goods); whether it installs, services or rents out what it sells; whether alcohol is sold and where; what it lets to others and what it occupies itself.

| Set | Against | What would settle it |
|---|---|---|
| Sales by class, where the application prints their total | The revenue the application or another document states. Two printed figures, each on its page | A statement that ties sales by class to total revenue |
| A class for selling others' goods | Any document that shows the insured designing, relabelling, assembling, mixing or importing | Sales by product with who makes each and under whose name |
| Sales with no installation, service or rental exposure | Any contract, invoice or description that shows such work | Receipts by activity |
| The share of receipts from alcohol, by premises | The same share stated elsewhere, and the hours and kind of licence the documents give. The licence and the hours show the kind of operation; they do not give the share, which stays unknown until a sales report states it | A sales report by premises |
| A building entered as let to others | Any document that shows the insured occupying or operating part of it | The lease and a list of tenants |
| Subcontracted cost | The agreements, tracking reports and certificates among the documents. With none among them, how liability sits between the insured and its subcontractors is unknown | The agreement template, a tracking report, and sample certificates with their endorsements |
| Sales outside the country stated in one place | The same stated or absent elsewhere | Sales by country |
| What a contract with a customer, landlord, franchisor or manager requires of the insured | What the submission asks for. Say what the contract's page says and what the application says; give no view on whether one meets the other | The contract's insurance and indemnity clauses |

## Excess

Establish: the policies under the excess as held (`get_facts`): for each its line, carrier, policy period, limits, and its premium as the submission reports it; the limit asked for and where the excess attaches.

| Set | Against | What would settle it |
|---|---|---|
| Each policy on the schedule of policies under the excess | The coverage the same submission asks for on that line: carrier, period and limits stated in two places | The policy's declarations |
| The periods of the policies under the excess | The term the excess is asked for. Give the dates of each; say nothing of what differing dates lead to | The dates of each policy |
| The amount the excess is stated to attach at | The limits stated for the policies under it | The schedule as the broker confirms it |
| The lines the excess is asked to sit over | The schedule. An exposure the documents show (alcohol sold, employees, vehicles) with no policy scheduled for it is a finding of kind `left_out` | The policy for that exposure |
| A restriction printed in a document of a policy under the excess | What the excess application says about the same exposure | The pages of the policy that carry the restriction |
| A premium of a policy under the excess, as held | The same premium printed elsewhere in the broker's documents. Only where the two disagree, and only as reported (the skill `recording-findings`, "A premium") | The policy's declarations |
| The largest claims across the lines under the excess (`get_losses`, by amount) | The schedule and the periods: a large claim on a line or in a period with no policy scheduled is a finding | The loss run of the missing line or period |

Say nothing about whether the limits under the excess are enough, where the excess should attach, or what the excess is worth.
