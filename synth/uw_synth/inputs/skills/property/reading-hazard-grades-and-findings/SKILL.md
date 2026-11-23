---
name: reading-hazard-grades-and-findings
description: Open when hazard or crime grades, or the public hazard findings (flood zone, ground elevation, seismic values), are held for a premises. What each is and is not, when one is unknown, and how to set it against what the submission says about the same hazard.
---

# Reading the hazard and crime grades and the public hazard findings

Where a building stands decides much of what can happen to it, and the submission rarely says. The workbench holds grades and findings for each premises from outside sources. You read them as held. You ask no source yourself, you change no grade, and you turn nothing into a grade.

Tools: `get_outside_findings`, `get_facts`, `get_standing`, `read_page`, `get_losses`, `record_finding`.

## What is held

`get_outside_findings` returns, for each premises:

- **Hazard grades**: flood, hail, lightning, tornado, storm surge, earthquake, wildfire.
- **Crime grades**: burglary, theft, vandalism, robbery, assault.
- Each grade is one of five steps from very low to very high, or it is unknown.
- **The connector** that answered and **whether the result is synthetic**.
- **The address that was matched** for the premises, where a public source answered.
- **The public hazard findings**: the flood zone at the premises and whether it is a special flood hazard area; the ground elevation; the seismic design values. Each is worded by code and carries the values as the source gave them.

## What each is, and is not

| Held | It is | It is not |
|---|---|---|
| A hazard grade from public sources | A description of the census tract the premises lies in, and the result says "by census tract" | A description of the building, its roof, its floor level or its protection |
| A grade marked synthetic | A stand-in for a source, labelled so | Evidence about the real place. Say that it is synthetic whenever you cite it |
| "Does not apply here" | The source's statement that the hazard does not occur there, held as very low | Unknown |
| A flood zone finding | The mapped zone at the point, and whether it is a special flood hazard area | A statement about heavy rain, drains, or water from any cause the map does not cover; the height of the floor |
| "No flood zone mapped here" | The source has not mapped the point | "Minimal", or any step of grade |
| Ground elevation | The height of the ground at the point | The height of the lowest floor, or of anything kept on it |
| Seismic design values | Design ground motion at the point, for a default kind of ground | A statement about this building's frame or its ground |

## Unknown is unknown, never low

A grade or finding is unknown, and stays so, when:

- the source gave no rating or said it had too little data;
- no public source gives it, as with every crime grade on a result from public sources;
- the address was not found, or matched more than one place;
- the service failed, in which case the result says so and may show the last answer that returned;
- no result is held at all, because no person has asked for one.

Do not search the web for a grade, do not take a neighbouring premises' grade, and do not read "unknown" as any step. `get_standing` shows each rule that could not be evaluated for want of a grade.

## Order of work

1. `get_outside_findings`. For each premises note what is held, from which connector, whether synthetic, and the matched address.
2. **Is it about this premises?** Set the matched address beside the premises address as held (`get_facts`). Where they differ in street, city or state, every grade and finding on that result may describe another place: record that as a finding of kind `outside_discrepancy`, with the two addresses, before anything else.
3. **What does the submission say about the same hazard?** Read the application, the email and any report (`read_page`) for statements about flood, wind, hail, earthquake, wildfire, and about crime and security. Read the loss runs for weather, water and theft losses at the premises (`get_losses`).
4. **Set the two side by side** (below).
5. **Read what the documents say of how each building would take the hazard** (below). This is establishing, not judging.

## Setting a grade or finding against the submission

Record a finding, kind `outside_discrepancy`, only where the submission's own statement and what is held cannot both be right as worded.

| Held | The submission may say | A finding when |
|---|---|---|
| The flood zone finding | Whether the premises is in a flood zone or a special flood hazard area; a zone by name | The two give different answers, in either direction |
| The ground elevation | A ground elevation, on an elevation certificate or a survey among the documents | Both state the height of the ground and differ. A floor elevation is a different measure: set it beside the ground elevation only to say what each measures, and never take one from the other |
| The seismic design values | A seismic category or zone stated by an engineer's report | The report's words and the held values are given side by side, in the report's own terms. Do not convert one into the other |
| A hazard grade | A plain statement about that hazard at that premises: "no exposure to wildfire", "not on the coast" | The statement cannot stand beside the grade as held. Say that the grade is by census tract, or synthetic, as the result says |
| A crime grade | A plain statement about crime at the premises | The same |

What is not a discrepancy, and is not recorded as one:

- A loss beside a low grade, or a high grade beside no loss. Both can be true. A weather loss belongs to the reading of the loss runs (the skill `reading-property-loss-runs`).
- A grade the appetite guide's rules have already read. Their results are in `get_standing`; do not restate them.
- A grade that is unknown.

## How each building would take the hazard

The grade is about the place. The documents are about the building. For each hazard with a grade or finding held, establish what the documents state; each item is unknown where they are silent.

| Hazard | In the documents, look for |
|---|---|
| Flood, storm surge | Whether the floor is at ground level, raised or below ground; what stands low: switchgear, pump rooms, boilers, pits, basements, goods on the floor; an elevation certificate; any flood barrier and the plan for putting it up; whether flood cover is asked for |
| Hail, tornado, wind | The roof year and what the roof is covered with; rooftop equipment and skylights; large doors; whether the roof was replaced after a hail or wind loss |
| Earthquake | The construction as held, the year built, the stories; any engineer's report on the frame or a strengthening; whether earthquake cover is asked for |
| Wildfire | What the walls and roof are made of; what is kept in the yard; what a report says of cleared ground around the building |
| Lightning | What a report says of protection for electrical equipment |
| Crime | Alarms and who watches them; fences, lighting, guards; goods that are easily carried off; hours when the building stands empty |

Do not join the grade and these items into a view of your own. Where two documents differ on one of the items, that is a finding under the skill `cross-checking-the-schedule-of-values`.

## Recording

Open the skill `recording-findings` first.

- Cite the grade or the public hazard finding as `get_outside_findings` returned it, and name the premises by its location number.
- The sentence gives the held grade or finding in its own words, with "by census tract" or "synthetic" as the result says, and the submission's words. It does not say what the hazard means for the account.
- The playbook reading reads the public hazard findings by itself (the skill `the-playbook-reading`). Record nothing to bring them to it.
