---
name: cross-checking-the-schedule-of-values
description: Open at the start of step 2 on a property submission. The order to read the file in, and the checks that set the statement of values against the application, the premises and buildings held, every other document and the earlier term, building by building.
---

# Cross-checking the schedule of values

Everything said about a property account rests on its statement of values: which buildings there are, where, what each is made of, what is in it and what each is stated to be worth. Mismatches between that schedule and the other documents are where the real account differs from the stated one, and they are the findings a person can settle most cheaply.

## Order of work

1. **Where it stands.** `get_standing`: what is missing, the attention items, and each rule result that could not be evaluated with its missing fields. Start from it and do not redo it.
2. **What was sent.** `list_documents`. Note the statement of values, the application, the loss runs, and any report by someone who visited: an engineering or loss control report, a sprinkler inspection report, a water or pump test, a roof report, an appraisal. Note the date of each.
3. **What is held.** `get_facts` for the premises and buildings: for each building its location and building numbers, address, occupancy, construction, year built, stories, square feet, protection class, whether it is sprinklered, its building, contents and business income values, and its roof year. Then the property coverage asked for (deductible, valuation) and the insured. Read each value's source, status and flags.
4. **What already disagrees.** `get_conflicts`. These are held; do not record them again.
5. **The pages.** `read_page`: the broker's email and the application's description first, then the statement of values, its first and last page before the middle, then each report, then the loss runs (the skill `reading-property-loss-runs`).

`read_page` gives the text of a page. A photograph, a plan or a chart on a page is not something you have seen. Its caption is a statement by the document's author and may be cited as that.

## The checks

| Check | Set against each other | Finding when |
|---|---|---|
| One line for one building | The lines of the schedule, and the count of buildings any other document gives for the same address | A single line covers what another document shows to be several buildings |
| The same premises everywhere | The premises on the application, the addresses on the schedule, on the loss runs and in each report | An address is in one and not in another, in either direction |
| Stated totals | The total the schedule prints, and the total the application or the email states | Two printed totals differ. Never add the schedule up yourself: where its lines do not agree with its stated total, the workbench holds a flag on the value (`get_facts`) |
| Values present | Building, contents and business income values for each building | The email or the application asks for cover on something the schedule gives no value for (kind `left_out`). A value not stated is unknown, never nothing |
| The same fact across documents | Area, year built, construction, stories, roof year, whether sprinklered, occupancy and tenants' names: the schedule, the application, each report | Two documents give different values for one building. Give both, each with its page and its date |
| A building's line against itself | The year built and the roof year; the stories, the area and the description; the construction and the words that describe the building | The line cannot be right as it stands: a roof year earlier than the year built, a "single-storey" building entered with several stories |
| Protection as stated | "Sprinklered" on the schedule or application, and what an inspection or engineering report says the system covers | The report describes less than the schedule states: a system serving one part of a building entered as sprinklered |
| How the values were arrived at | The valuation the coverage asks for, and what the documents say about where each value came from and when | Two documents give different bases or dates. Where none says, it is unknown |

For what each building fact can be set against and which document would settle it, open `references/building-facts.md` with `read_skill`, by this skill's name and the path.

The other skills take the work on from here:

- `occupancy-and-operations`: the stated occupancy against what is done in each building.
- `reading-property-loss-runs`: the loss runs as evidence.
- `reading-hazard-grades-and-findings`: the grades and public hazard findings held for each premises.
- `verifying-premises-on-the-web`: before any web search.
- `the-playbook-reading`: when step 2 is done.

## Against the earlier term

`get_earlier_submissions` returns the earlier submissions clearance linked to this insured, with the values the renewal comparison sets side by side. Use only those links. Nothing of a recorded outcome is returned, and none is looked for.

Set this schedule beside the earlier one, in both directions:

- A building or a premises added or dropped.
- A value that moved, or values repeated exactly where the documents describe works, new stock or a new tenant.
- A fact about a building that should not change and has: the year built, the construction, the stories, the area.
- A fact that may change and whose change the documents do not mention: the occupancy, the roof year, whether sprinklered.

Record each as kind `term_change`, one side from each term, each labelled with its term. Say what the two values are and nothing about whether the change is good or bad.

## Recording

Open the skill `recording-findings` before the first `record_finding`.

- Name a building by its location number and building number in every label.
- Two documents that differ on one value: kind `disagreement`. A document that shows what the application or schedule does not state: kind `left_out`.
- One finding for one mismatch on one building. The same mismatch across many buildings (every building's area differs between two documents) is one finding that names them.
- The sentence says what each source says. It does not say which is right; a person confirms a value.

## What this skill does not do

- It does not say what a building should be worth, and it compares no value with any figure of its own.
- It does not say whether protection is good enough, or put a building into any category the documents do not state.
- It fills nothing. A fact no document gives is unknown, and the sentence of a finding may name the document that would settle it.
