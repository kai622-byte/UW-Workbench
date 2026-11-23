# Operations, entities and the exposure for the coming term

Part of the skill `reconciling-the-submission`. Tools: `get_facts`, `list_documents`, `read_page`, `get_conflicts`, `get_earlier_submissions`, `record_finding`.

## 1. Describe the physical business

From the documents (`read_page`), for each premises and for the account as a whole, establish:

- What it makes, sells, installs, hauls, serves or services.
- Where the work happens: its own premises, customers' sites, public roads, at height, below ground, inside homes.
- Who does it: employees, subcontractors, temporary or leased staff, owner-operators.
- With what equipment, vehicles and materials.
- For which customers and markets, over what territory.

A job title or a line in a contract shows that a task exists. The exposure by class (`get_facts`, the exposure topic) shows how much of the workforce or the sales the submission puts to it. Keep the two apart: the first is evidence that work is done, the second is what the submission states about its size.

Anything in this picture that no document gives is unknown. Write nothing in its place.

## 2. Map every entity to its role

List each name that appears in any document and say what it does there. Then set the list against the named insureds (`get_facts`, the named insureds topic).

| Role | Where it shows |
|---|---|
| Employs the staff | Payroll records, loss runs for workers compensation, staffing or management agreements |
| Owns or garages the vehicles | The vehicle schedule, registrations printed in documents, loss runs for commercial auto |
| Holds a licence or permit tied to the operations | The application, contracts, certificates |
| Owns or leases the premises | Leases, the premises list, contracts |
| Operates the business at an address | The description of operations, contracts, the email |

Gaps that recur:

- A management or payroll company employs the staff, and only the operating or property company is named.
- Each property sits in its own company, and one of them is missing from the named insureds.
- A licence or a carrier registration is held by an entity that is not named.
- A related entity under the same ownership has a policy of its own, and the submission does not say so.
- A named insured appears to do nothing: no payroll, no premises, no vehicles, no sales.

Each gap is a finding only when a document shows it: kind `left_out` when an entity acts and is not named, kind `disagreement` when two documents give the same role to different entities. Where the role of an entity cannot be told from the documents, it is unknown; the document that would settle it is the agreement between the entities or the policy that covers the unnamed one.

## 3. Labour the insured does not employ

Establish, from the documents, whether any of these is present and under what paper:

- **Temporary staff.** Whose employees they are, and whether a staffing agreement and a certificate of the staffing firm's coverage are among the documents.
- **Leased employees or a payroll company.** Whose policy covers them, and whether the loss history for them sits in this submission's loss runs or elsewhere.
- **Independent contractors doing the core work.** Whether the documents show them carrying coverage of their own.
- **Subcontractors.** The subcontracted cost as stated, and whether an agreement, a tracking report or certificates are among the documents.

What a certificate shows: that a policy existed on the day the certificate was issued. It does not show the policy's exclusions and gives its holder no rights. Say what the certificate says and no more.

Where none of these papers is among the documents, the arrangement is unknown. Do not treat the labour as the insured's own and do not treat it as covered elsewhere.

## 4. Does the exposure fit the coming term?

1. `get_facts`, the exposure topic: the exposure stated for the term, by line, class, state and measure, and the exposure of earlier years with whether each is estimated or audited.
2. Set the figure stated for the coming term beside the latest audited figure for the same line and measure. Where the two differ and a document explains the change, note the explanation's page. Where they differ and nothing explains it, record both figures as a finding of kind `disagreement` if both are in this submission, or `term_change` if the earlier figure comes from `get_earlier_submissions`.
3. Read the email and the application for a known change: an acquisition, a new plant or premises, a discontinued line, added vehicles, a new state. Then look at whether the exposure, the premises and the vehicles reflect it. A change that is announced in one document and absent from the schedules is a finding of kind `left_out`.
4. Loss history follows the operation. Where an entity was acquired, look for its loss runs among the documents. Where an operation was sold, look for a statement of which claims went with it. If neither is there, the history for that operation is unknown.
5. Where an estimate for an earlier year and the audited figure for that same year are both held, set them side by side. A run of years in which the audited figure stands above the estimate is worth one finding that gives each pair of figures; say what the figures are and nothing about the cause.

Do not project an exposure, restate one, or adjust one for a change. Give the figures as stated, each with its source.
