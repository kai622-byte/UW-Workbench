---
name: comparing-with-the-earlier-term
description: Open when the submission is a renewal, or when `get_earlier_submissions` returns an earlier submission of the same insured. What to set against the earlier term, in both directions, and how to record a change.
---

# Comparing a renewal with the earlier term

An earlier submission of the same insured is a second account of the same business, given at another time. Where the two accounts differ, a person working the renewal wants the difference in front of them, with both values and where each came from. A change is not a problem by itself; your work is to show it, not to weigh it.

Tools: `get_earlier_submissions`, `get_facts`, `get_losses`, `list_documents`, `read_page`, `record_finding`.

## What is held, and what is not

- `get_earlier_submissions` returns the earlier submissions clearance linked to this insured, each with its stage and the values the renewal comparison sets side by side.
- Use only those links. A submission under a like name that clearance did not link is not this insured, and nothing is taken from it.
- Nothing of a recorded outcome is returned: no figure of what was indicated, offered or bound. Do not look for one, and do not infer one from anything else.
- With no earlier submission returned, there is nothing to compare. Say nothing about the earlier term.

## Order of work

1. `get_earlier_submissions`. Note which earlier submission is the latest and which term each covers.
2. `get_facts` for this submission, topic by topic, and `get_losses`.
3. Walk the table below. For each row, read the two values. Where they differ, read the pages of this submission that could explain the change (`read_page`: the broker's email and the description of operations first).
4. Record what differs, as set out under "Recording".

## What to set side by side

| Subject | This term against the earlier term | Look for |
|---|---|---|
| Named insureds | The list in each | An entity added or dropped; a role that moved from one entity to another |
| Premises | The list in each | A premises added or dropped; an address that changed its use |
| Operations | The description in each, in the submission's own words | A product, service, customer or state that appears or disappears |
| Exposure | Each line, class and measure | The direction of each; a class that appears or disappears; figures repeated exactly from the earlier term where the documents describe change |
| Estimate and audit | The estimate the earlier submission gave for a period, and the audited figure this one reports for that same period | The two figures for the one period, side by side |
| Vehicles | Counts by type of vehicle, truck size, radius and garaging state | Units added or dropped; a radius or a business use that changed |
| Coverage asked for | Limits, deductibles, and on an excess line where it attaches and the policies under it | A term that changed, and whether the email mentions it |
| Carrier | The current carrier in each | A change the email does not mention |
| Loss history | The same policy period as each submission's loss runs report it | A claim in the earlier run that is absent from this one; a period whose count or total moved; a period this submission leaves out |
| Answers | A question both applications answer | An answer that changed, with nothing in the documents about what changed in the business |

## Reading a change

- **Both directions.** What the earlier term has that this one lacks, and what this one has that the earlier lacks.
- **Explained or not.** Where this submission's documents explain the change (an acquisition, a sale, a new premises), the finding cites the explaining page as a further side. Where nothing explains it, the sentence says so.
- **Against the direction described.** The email describes growth and the exposure is lower, or describes no change and a premises is gone. Give the words of the email and the two values.
- **The same period, valued twice.** Two loss runs reporting one policy period at different valuation dates will differ as claims develop. Give both figures with both valuation dates. A claim that is in the earlier run and not in the later one is a different matter: name it by claim number.
- **Nothing held on one side.** Where the earlier submission holds no value for a subject, it is unknown, and there is no change to record.

## Recording

Open the skill `recording-findings` first.

- Kind `term_change`.
- One side is this submission's value: a fact, or a page with its exact words. The other is the earlier submission's value as `get_earlier_submissions` returned it. Label each side with its term.
- The sentence gives both values and which term each belongs to. It does not say whether the change is good or bad, and it does not say what the earlier term's result should have been.
- One finding for one subject. Several premises dropped at once are one finding that names them.
- A difference the conflicts card already holds is not recorded again.
