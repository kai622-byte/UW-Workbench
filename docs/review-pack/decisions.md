# Decision log

Where every decision about the workbench is written down, with its date, so a reader can find the source. This page is an index. It repeats no decision: the second column is the source's own heading, copied word for word, and the last column is the file to open. A test fails if a heading here no longer occurs in its file, so the log cannot quietly part from what it points to.

## How to read it

- **Reference** is how the source numbers the decision. Search the file for the heading.
- **Date** is the day the owner decided, where the source gives one. "by 16 November 2026" means the decision stands in the plan as rewritten that day and the plan gives it no day of its own.
- **Status** is one of: `decided`; `proposed`, which means the owner has not approved it and nothing rests on it; `replaced`, with what replaced it; `open`, for a question nobody has answered.
- **Which source governs.** The same decision is often stated in the plan, in a contract and in `AGENTS.md`. Where a contract states it more precisely, the contract governs (the first paragraph of plan section 10, and the opening of each contract); the status column names the governing row. `AGENTS.md` restates decisions as rules for the people and agents who write the code and decides nothing by itself.
- The log is built from `main`. A ruling that sits in a workspace and has not been merged is not here.

## Where two sources read differently

Found while this log was built, on 23 November 2026. The log does not choose between them; they are for the owner.

1. **Whether the tick calls a model.** `AGENTS.md` says, in "Follow-ups and the standing picture", that the tick calls no model, and point 34 of plan section 14 says no model is called. Both are written about the follow-ups and the standing picture, which are worded by code. But the tick as built also runs two jobs that go to a model when one is configured: reading changed documents again for the playbook, and writing a stale summary again (`api/app/tick/__init__.py`, `JOBS`). Read alone, the sentence in `AGENTS.md` says more than is true of the whole tick.
2. **What is recorded behind a model's answer.** Design decision 10 says the activity log records the model and prompt version behind every model output. For three tasks the code does not: `docs/review-pack/threat-model.md`, row M5. This is a source against the code, not against another source, and is listed here so it is not missed.

## The plan: design decisions (section 6)

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| Design decision 1 | A fact with provenance is the core record. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 2 | The hand-off is a logged decision. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 3 | Deterministic core, AI at the edges. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 4 | The appetite guide is data the CUO controls. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 5 | Scores come with reasons. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 6 | The workbench never rates. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 7 | API first. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 8 | Ingestion is replaceable. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 9 | Everything company-specific is data. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 10 | Everything is logged. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 11 | Stale decisions are shown, not silently kept | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 12 | A change to how submissions are ranked takes two people. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 13 | Text a model wrote is labelled and cites its sources. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 14 | Feedback is captured. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 15 | Unknown is shown and counted. | by 16 November 2026 | decided | `docs/plan.md` |
| Design decision 16 | Unattended work has two outputs. | 17 November 2026 | decided (a suggestion a person sends is not a notification: section 14, point 74) | `docs/plan.md` |
| Design decision 17 | Nothing is sent to a broker. | 17 November 2026 | decided (one exception since 9 December 2026, which sends nothing to a broker: section 14, point 74) | `docs/plan.md` |
| Design decision 18 | What unattended work never does. | 17 November 2026 | decided | `docs/plan.md` |
| Design decision 19 | A flag a model spots is a reading, not a decision | 18 November 2026 | decided | `docs/plan.md` |
| Design decision 20 | Exposure is held to be understood, not to rate | 18 November 2026 | decided | `docs/plan.md` |
| Design decision 21 | An agent is bounded by its tools | 22 November 2026 | decided (not built; section 14, points 23 to 27) | `docs/plan.md` |
| Design decision 22 | Method, thresholds and calculations have three owners | 22 November 2026 | decided (not built; section 14, point 25) | `docs/plan.md` |

## The plan: contract decisions (section 10)

Approved by the owner on 16 November 2026. Where the whole-path contract states one of these more precisely, the contract's row below governs.

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| Section 10 | Key for industry-driven data | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Excess limit requested | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | A rule that cannot be evaluated | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Incomplete loss history | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Appetite guide version on a re-run | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Publishing a version | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Endorsement recommendations | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Fields the CUO can add | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Several rules from one statement | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Clearance flags | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Outcomes and stages | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Facts changed after a decision | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | State for a line | 16 November 2026 | decided | `docs/plan.md` |
| Section 10 | Portfolio units (thin slice) | 16 November 2026 | decided | `docs/plan.md` |

## The plan: changes, open questions and numbered points (section 14)

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| Table of 16 November | What changed on 16 November 2026, from the plan of 14-15 November | 16 November 2026 | decided | `docs/plan.md` |
| Table of the contract step | What changed at the start of the contract step (16 November 2026), on the owner's correction | 16 November 2026 | decided | `docs/plan.md` |
| Research corrections | Research corrections | 16 November 2026 | decided | `docs/plan.md` |
| Open question 1 | What must the demo show, and by when, for IT and the business leader to make this the official build? |  | open | `docs/plan.md` |
| Open question 2 | Model credentials at home |  | open (listed as open; states what is required) | `docs/plan.md` |
| Open question 3 | Where the SIC code comes from when a broker gives only NAICS or neither |  | open (whole-path P6 holds until it is answered) | `docs/plan.md` |
| Open question 4 | Which ingestion products the company is likely to consider |  | open | `docs/plan.md` |
| Open question 5 | How outcomes reach the workbench at work |  | open | `docs/plan.md` |
| Open question 6 | Written approval from IT security for Claude or GPT through Foundry on insured and claimant data |  | open | `docs/plan.md` |
| Open question 7 | How many hours a week the owner can review |  | open | `docs/plan.md` |
| Open question 8 | Whether the smallest review database server holds the | Step 1 | decided (checked: yes in normal use) | `docs/plan.md` |
| Open question 9 | A written statement from the employer on ownership before the repository is transferred |  | open | `docs/plan.md` |
| Open question 10 | Settled in the contract as proposed (decision P4 | 16 November 2026 | decided (governed by whole-path P4) | `docs/plan.md` |
| Open question 11 | Settled on 18 November 2026: no document is required for a submission to qualify for clearance | 18 November 2026 | decided (governed by whole-path A-P1) | `docs/plan.md` |
| Open question 12 | Settled on 18 November 2026 as proposed: the CUO submits the playbook | 18 November 2026 | decided | `docs/plan.md` |
| Open question 13 | Settled on 18 November 2026: the owner's licence for the bureaus' class tables is personal | 18 November 2026 | decided | `docs/plan.md` |
| Paragraph of 17 November (clearance) | Approved by the owner on 17 November 2026 (contract section 10, amendment 1) | 17 November 2026 | decided (governed by whole-path section 10) | `docs/plan.md` |
| Paragraph of 17 November (unattended work) | Decided by the owner on 17 November 2026 (unattended work, for the depth pass | 17 November 2026 | decided (design decisions 16 to 18) | `docs/plan.md` |
| Paragraph of 18 November | Decided by the owner on 18 November 2026 (notes on the built workbench | 18 November 2026 | decided (design decisions 19 and 20; the depth contract) | `docs/plan.md` |
| Paragraph of 21 November | Proposed on 21 November 2026 (the underwriting guideline as gates before rating | 21 November 2026 | proposed (nothing in it is decided until approved point by point) | `docs/plan.md` |
| Point 14 | The underwriting guideline comes into scope as gates before rating. | 21 November 2026 | proposed | `docs/plan.md` |
| Point 15 | What a guideline rule returns. | 21 November 2026 | proposed (holds answers the owner gave on 21 November 2026) | `docs/plan.md` |
| Point 16 | Only what is known before rating. | 21 November 2026 | proposed (holds answers the owner gave on 21 November 2026) | `docs/plan.md` |
| Point 17 | A gate acts through a person. | 21 November 2026 | proposed (holds answers the owner gave on 21 November 2026) | `docs/plan.md` |
| Point 18 | What the underwriter reads, and the next action. | 21 November 2026 | proposed | `docs/plan.md` |
| Point 19 | One scale; the appetite category sets the start. | 21 November 2026 | proposed | `docs/plan.md` |
| Point 20 | Green flags from the playbook. | 21 November 2026 | proposed | `docs/plan.md` |
| Point 21 | Missing and conflicting values never move the score. | 21 November 2026 | proposed | `docs/plan.md` |
| Point 22 | The letter of authority. | 21 November 2026 | proposed (holds answers the owner gave on 21 November 2026) | `docs/plan.md` |
| Paragraph of 22 and 23 November | Approved by the owner on 22 and 23 November 2026, point by point, with the owner's changes written in | 22 and 23 November 2026 | decided (the underwriter agents; nothing in it is built) | `docs/plan.md` |
| Point 23 | Two agents, chosen by code. | 22 and 23 November 2026 | decided | `docs/plan.md` |
| Point 24 | The agent's reach is its tools | 22 and 23 November 2026 | decided (changed by the owner on both days) | `docs/plan.md` |
| Point 25 | Skill files hold method, the approved documents hold judgment, and a version of the skill files is approved | 22 November 2026 | decided | `docs/plan.md` |
| Point 26 | What the agent writes is a reading. | 22 and 23 November 2026 | decided | `docs/plan.md` |
| Point 27 | The agent searches the web | 22 November 2026 | decided | `docs/plan.md` |
| Point 28 | Recommending the next step: a later capability, shown as a placeholder | 22 November 2026 | decided (not to be built now) | `docs/plan.md` |
| Point 29 | Managed Agents for the demonstration, behind one seam. | 22 and 23 November 2026 | decided | `docs/plan.md` |
| Point 30 | Other ways to run the same agent | 22 and 23 November 2026 | decided (the owner's question, answered) | `docs/plan.md` |
| Point 31 | Outside data to fill gaps stays a placeholder; the hazard grades come from public sources now | 22 and 23 November 2026 | decided | `docs/plan.md` |
| Point 32 | Schedule modification criteria: a later capability behind a switch, shown as a placeholder | 22 November 2026 | decided (not to be built now) | `docs/plan.md` |
| Point 33 | What approval changed, and what is open. | 22 and 23 November 2026 | decided | `docs/plan.md` |
| Paragraph of 22 November | Decided by the owner on 22 November 2026, the outline first and then the details below | 22 November 2026 | decided (governed by depth contract section 15) | `docs/plan.md` |
| Point 34 | Still the tick. | 22 November 2026 | decided | `docs/plan.md` |
| Point 35 | Where your files stand. | 22 November 2026 | decided | `docs/plan.md` |
| Point 36 | For a person who assigns. | 22 November 2026 | decided | `docs/plan.md` |
| Point 37 | A file nothing moves on. | 22 November 2026 | decided | `docs/plan.md` |
| Point 38 | A wait past its date, and an effective date coming close. | 22 November 2026 | decided | `docs/plan.md` |
| Point 39 | Follow-ups in two steps, then none. | 22 November 2026 | decided | `docs/plan.md` |
| Point 40 | One follow-up to a broker's contact in a week, covering every file. | 22 November 2026 | decided | `docs/plan.md` |
| Point 41 | The brief says a thing once. | 22 November 2026 | decided | `docs/plan.md` |
| Point 42 | What the workbench cannot know, and what follows. | 22 November 2026 | decided | `docs/plan.md` |
| Paragraph of 23 November (the switch) | Decided by the owner on 23 November 2026 (a switch for file status and follow-ups | 23 November 2026 | decided (governed by depth contract section 18) | `docs/plan.md` |
| Paragraph of 23 November (the review pack) | Decided by the owner on 23 November 2026 (the review pack for IT | 23 November 2026 | decided (the work order below) | `docs/plan.md` |
| Point 74 | Suggestions go as written, with pasted screenshots, to one inbox by email | 9 December 2026 | decided (an exception to design decisions 16 and 17; the details proposed; governed by depth contract section 22) | `docs/plan.md` |

## The plan: decisions stated in other sections

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| Section 2 | Refused by the owner on 17 November 2026 | 17 November 2026 | decided (design decision 18) | `docs/plan.md` |
| Section 2 | Sending anything to a broker. | 17 November 2026 | decided (design decision 17; one exception since 9 December 2026, section 14, point 74) | `docs/plan.md` |
| Section 2 | Referral for authority. | 16 November 2026 | decided (point 14 proposes to reverse it) | `docs/plan.md` |
| Section 9b | Guard against a closed loop. | 16 November 2026 | decided | `docs/plan.md` |
| Section 11 | Which model does what (the owner's rule, 16 November 2026) | 16 November 2026 | decided | `docs/plan.md` |

## The whole-path contract

Confirmed by the owner (section 1):

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| C1 | Triage runs on the appetite guide | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C2 | No rating inputs | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C3 | Two people for a change to the ranking | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C4 | Titles are data | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C5 | Preferred raises the score. Considered is in appetite and leaves the score alone. N/A is shown and has no effect | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C6 | Never decline automatically | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C7 | The appetite guide is the grid only | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C8 | Endorsements are numbers for now | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C9 | The appetite guide can be uploaded again | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C10 | Carried over from plan section 10 | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C11 | Rating, quote options and quote documents stay out | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C12 | Property is a fifth line now | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C13 | The summary written by a model is in the first iteration | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C14 | Text for the broker waits for the depth pass, and is only ever a draft to copy | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C15 | The sub-industry names are kept as the owner wrote them | 16 November 2026 | decided | `docs/contracts/whole-path.md` |
| C16 | Our own words | 16 November 2026 | decided | `docs/contracts/whole-path.md` |

Proposed as defaults and approved (section 1). The numbers the contract leaves out were dropped before approval:

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| P2 | When the whole submission is suggested for decline | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P3 | Acting on one line | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P4 | Commentary, and no "refer" | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P5 | Industry type | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P6 | SIC code only | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P7 | The SIC mapping belongs to the appetite guide version | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P8 | How appetite moves the score | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P9 | State for a line | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P10 | Vehicle types and radius are held although no rule uses them | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P11 | Fields the CUO can add | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P12 | Endorsement recommendations are rules | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P14 | The profitability table | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P15 | First score settings | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P16 | What needs approval | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P17 | Who drafts | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P18 | What the CUO may do on a submission | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P19 | A confirmed value that did not change | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P21 | Lane order | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P22 | The tier | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P23 | Likelihood to bind | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P24 | Queue tabs | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P25 | Feedback | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P26 | Excluding a claim | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P27 | Points on a rule | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P28 | Hazard and crime grades | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P29 | When the summary is written | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P30 | Two shared routes in the contract's code | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| P31 | Total insured value | 16 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |

Amendment 1, clearance rules (section 10):

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| A-C1 | The timing window is 90 days | 17 November 2026 | decided | `docs/contracts/whole-path.md` |
| A-C2 | The incumbent is protected by a person, not by the system | 17 November 2026 | decided | `docs/contracts/whole-path.md` |
| A-C3 | Incumbent protection and the qualifying submission are built in `m2a-clearance` now | 17 November 2026 | decided | `docs/contracts/whole-path.md` |
| A-C4 | A clearance lasts 60 days without follow-through | 17 November 2026 | decided | `docs/contracts/whole-path.md` |
| A-C5 | Any reply from the broker is follow-through, and a hold kept alive without substance can be revoked | 17 November 2026 | decided | `docs/contracts/whole-path.md` |
| A-C6 | A flag found after clearance can be resolved until the hand-off | 17 November 2026 | decided | `docs/contracts/whole-path.md` |
| A-P1 | What makes a submission qualify | 17 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| A-P2 | A submission that does not qualify | 17 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| A-P3 | Clearing without the minimum | 17 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| A-P4 | Who the incumbent is | 17 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| A-P5 | Displacing the incumbent before letters are recorded | 17 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| A-P6 | The rescission window | 17 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| A-P7 | Clearance settings | 17 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| A-P8 | Scope of a competing broker | 17 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |
| A-P9 | Wholesale chains | 17 November 2026 | decided (proposed as a default, approved) | `docs/contracts/whole-path.md` |

## The depth contract

Already decided when the contract was written (section 1):

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| D1 | Clearance rules, Part B: broker of record letters, the 90-day window, a clearance that lasts 60 days, escalation and revocation | by 19 November 2026 | decided | `docs/contracts/depth.md` |
| D2 | Exposure: one `exposure` record for every line, earlier years, a list of vehicles by identification number, underlying policies | by 19 November 2026 | decided | `docs/contracts/depth.md` |
| D3 | Unattended work: two outputs (the file and the daily brief), nothing sent to a broker, and the list of what it never does | by 19 November 2026 | decided | `docs/contracts/depth.md` |
| D4 | The playbook: a document of its own in versions, submitted by the CUO and approved by the head of the profit centre; a flag a | by 19 November 2026 | decided | `docs/contracts/depth.md` |
| D5 | Named insureds; premises added, corrected and removed by a person; grades as rule fields; `wildfire` as a hazard subject; the | 18 November 2026 | decided | `docs/contracts/depth.md` |
| D6 | A modelled likelihood to bind is a version, submitted and approved like the score settings, fitted at work, and never refits | by 19 November 2026 | decided | `docs/contracts/depth.md` |
| D7 | Every event is kept for operations analysis; what it shows informs people and changes no rule, weight or score by itself | 18 November 2026 | decided | `docs/contracts/depth.md` |
| D8 | A loss run must be by line of business; one that is not is an error and the submission needs attention | 18 November 2026 | decided | `docs/contracts/depth.md` |
| D9 | Ciel is a palette a person may choose | 18 November 2026 | replaced (the navy theme of 20 and 21 November 2026; AGENTS.md, Web) | `docs/contracts/depth.md` |

Proposed as defaults, with the owner's answers of 19 November 2026 (sections 1 and 10):

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| DP1 | What "completed" means in the event record | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP2 | An indication | 19 November 2026 | decided (the owner chose way B, section 10) | `docs/contracts/depth.md` |
| DP3 | The time a quote goes out | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP4 | Events about people | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP5 | Where events are kept | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP6 | Sanctions screening | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP7 | Assignment rules | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP8 | The outcome import | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP9 | A quote that never got an outcome | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP10 | Removing one line from a submission | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP11 | Violent crime grades | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP12 | A removal is a mark, not a deletion | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP13 | The factor table | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP14 | The record of what was known at the quote | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP15 | Where the likelihood model is fitted | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP16 | The brief | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP17 | The settable date | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP18 | The version guard | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |
| DP19 | The palette is saved on the account (retired: the owner, 20 and 21 November 2026, replaced both palettes with one navy theme | 19 November 2026 | replaced (the navy theme of 20 and 21 November 2026; AGENTS.md, Web) | `docs/contracts/depth.md` |
| DP20 | The model's classification of a document is kept | 19 November 2026 | decided (changed by the owner when Part 2 was built) | `docs/contracts/depth.md` |
| DP21 | Who reads suggestions | 19 November 2026 | decided (changed by the owner) | `docs/contracts/depth.md` |
| DP22 | The order of the build | 19 November 2026 | decided (proposed as a default, approved) | `docs/contracts/depth.md` |

Amendments (sections 11 to 15): whose submission it is, rows by hand, values the workbench can hold, a vehicle's make and model, where the files stand and paced follow-ups.

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| W1 | "Assign to me" only for the underwriter who brought it in | 21 November 2026 | decided | `docs/contracts/depth.md` |
| W2 | Deciding only for the assignee | 21 November 2026 | decided | `docs/contracts/depth.md` |
| W3 | No other way round | 21 November 2026 | decided | `docs/contracts/depth.md` |
| W4 | After the hand-off too (the owner, 22 November 2026) | 22 November 2026 | decided | `docs/contracts/depth.md` |
| R1 | Adding a row of each DP12 kind by hand: a premises, a building, an exposure row, an earlier year, an underlying policy, a vehicle | 21 November 2026 | decided | `docs/contracts/depth.md` |
| R2 | Removing a row, with a reason, and restoring it. The mark of DP12; the first named insured is the insured and is not removed; a | 21 November 2026 | decided | `docs/contracts/depth.md` |
| R3 | The three actions, offered from extracted to in review under `fact:review`, in one stage file | 21 November 2026 | decided | `docs/contracts/depth.md` |
| R4 | One set of routes for every kind: `POST /submissions/{id}/rows/{kind}` (values by field name), `…/{row_id}/remove` (a reason) | 21 November 2026 | decided | `docs/contracts/depth.md` |
| L1 | Refused where it is read | 22 November 2026 | decided | `docs/contracts/depth.md` |
| L2 | Limits are data on the field | 22 November 2026 | decided | `docs/contracts/depth.md` |
| L3 | Readable but out of range | 22 November 2026 | decided | `docs/contracts/depth.md` |
| L4 | Negative loss amounts are a data-quality flag | 22 November 2026 | decided | `docs/contracts/depth.md` |
| L5 | Unreadable from a reader or a delivery | 22 November 2026 | decided | `docs/contracts/depth.md` |
| L6 | By hand | 22 November 2026 | decided | `docs/contracts/depth.md` |
| V1 | `vehicle.make`, `vehicle.model` (text, 100 characters, may be empty) | 22 November 2026 | decided | `docs/contracts/depth.md` |
| V2 | Field schema | 22 November 2026 | decided | `docs/contracts/depth.md` |
| V3 | Not rule fields | 22 November 2026 | decided | `docs/contracts/depth.md` |
| V4 | By hand | 22 November 2026 | decided | `docs/contracts/depth.md` |
| V5 | Generator 0.6.2 | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F1 | It stays the tick | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F2 | The standing picture | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F3 | Three groups | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F4 | The team's files | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F5 | Nothing has moved | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F6 | Past its date; effective soon | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F7 | Follow-up steps | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F8 | One contact, one week, every file | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F9 | Said once | 22 November 2026 | decided | `docs/contracts/depth.md` |
| F10 | Copy is all the workbench knows | 22 November 2026 | decided | `docs/contracts/depth.md` |

Amendments (sections 16 to 18): hazard grades from public sources, the underwriter agents, a switch for file status and follow-ups.

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| H1 | One source, two connectors | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H2 | A setting, off by default | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H3 | Finding a premises | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H4 | Who answers a submission | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H5 | Hazard grades come from the National Risk Index | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H6 | Which hazard feeds which grade | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H7 | Which of the Index's ratings | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H8 | Ratings to grades | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H9 | Crime grades | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H10 | The other three services are findings | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H11 | Each service fails by itself | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H12 | Asked in the background | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H13 | What leaves the workbench | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H14 | Only `app/outside/` calls a service | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| H15 | Completed decisions | 22 and 23 November 2026 | decided (not built; lane m5k-hazards) | `docs/contracts/depth.md` |
| A1 | Two agents, chosen by code | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A2 | A person starts a run | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A3 | Six steps, three of them working | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A4 | The tools are the reach | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A5 | Premiums | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A6 | The platform's own tools | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A7 | Skill files are a kind of version | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A8 | Markdown only | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A9 | The skill files are served by a tool | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A10 | The agent as defined at the platform | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A11 | A run is background work, under a cap | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A12 | A finding, checked by code | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A13 | Never a fact | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A14 | The web | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A15 | The playbook reading | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A16 | A new run retires the last | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A17 | A person hides, and gives feedback | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A18 | The loop is behind one interface | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A19 | The record of a run | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A20 | A simulated submission is marked | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| A21 | What goes to the platform | 23 November 2026 | decided (not built; waits for its contract step) | `docs/contracts/depth.md` |
| S1 | One switch for the organisation | 23 November 2026 | decided | `docs/contracts/depth.md` |
| S2 | Who changes it | 23 November 2026 | decided | `docs/contracts/depth.md` |
| S3 | What off stops | 23 November 2026 | decided | `docs/contracts/depth.md` |
| S4 | What off leaves | 23 November 2026 | decided | `docs/contracts/depth.md` |
| S5 | Switching off acts at once | 23 November 2026 | decided | `docs/contracts/depth.md` |
| S6 | Switching on acts at once | 23 November 2026 | decided | `docs/contracts/depth.md` |
| S7 | Counting is not paused | 23 November 2026 | decided | `docs/contracts/depth.md` |
| S8 | It is enforced in the tick | 23 November 2026 | decided | `docs/contracts/depth.md` |

## The two published layouts

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| The whole document | The published shape of a delivery | 16 November 2026 | decided (plan section 9a) | `docs/contracts/delivery.md` |
| The whole document | The outcome import: the published layout | 19 November 2026 | decided (depth contract DP8) | `docs/contracts/outcome-import.md` |

## AGENTS.md: decisions it dates

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| Rules, scores and outcomes | Whose submission it is | 21 November 2026 | decided (governed by depth contract section 11) | `AGENTS.md` |
| Rules, scores and outcomes | An indicated figure is held the same way | 19 November 2026 | decided (also design decision 6) | `AGENTS.md` |
| Rules, scores and outcomes | The one other premium held is the premium of a policy under an excess submission | 18 November 2026 | decided (also design decision 6) | `AGENTS.md` |
| Web | There is one signal mode | 21 November 2026 | decided | `AGENTS.md` |
| Web | Design rules (the owner, 20 November 2026; they replace the monochrome and Ciel palettes of plan M1b) | 20 November 2026 | decided | `AGENTS.md` |
| Web | is not applied (the owner, 21 November 2026) | 21 November 2026 | decided | `AGENTS.md` |
| Web | Exception tints are warm | 21 November 2026 | decided | `AGENTS.md` |
| Web | A value a reader or a model gave that no person has confirmed stands as the default | 21 November 2026 | decided | `AGENTS.md` |
| Synthetic data | the owner holds a personal licence for the bureaus' class tables | 18 November 2026 | decided | `AGENTS.md` |
| Synthetic data | A vehicle's make and model are real makers' names chosen by the generator | 22 November 2026 | decided (governed by depth contract section 14) | `AGENTS.md` |
| General | Follow-ups and the standing picture | 22 November 2026 | decided (governed by depth contract section 15) | `AGENTS.md` |
| General | The workbench never sends anything to a broker | 17 November 2026 | decided (design decision 17; one exception since 9 December 2026, plan section 14, point 74) | `AGENTS.md` |
| General | The workbench never rates. | by 16 November 2026 | decided (design decision 6) | `AGENTS.md` |
| General | Only `app/llm.py` imports a model SDK. | 16 November 2026 | decided | `AGENTS.md` |
| General | Azure is the platform. | by 16 November 2026 | decided | `AGENTS.md` |

## This lane's work order

| Reference | Heading in the source | Date | Status | Source |
|---|---|---|---|---|
| The owner's decisions | Secret scanning is a CI check | 23 November 2026 | decided | `docs/lanes/bg-review-pack.md` |
| The owner's decisions | The bill of materials | 23 November 2026 | decided | `docs/lanes/bg-review-pack.md` |
| The owner's decisions | The pack lives in `docs/review-pack/`. | 23 November 2026 | decided | `docs/lanes/bg-review-pack.md` |
| Left out, and why | Watching the bill of materials against published vulnerabilities. | 23 November 2026 | decided (alerts switched on by the owner) | `docs/lanes/bg-review-pack.md` |
