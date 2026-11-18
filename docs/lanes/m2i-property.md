# Lane `m2i-property`: the property topics and the hazard and crime grades

| | |
|---|---|
| Branch | `m2i-property` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m2i`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m2d-risk` (it adds a source to that lane's connector) |
| Its link gets the model key | No |
| Cut line if it must split | (1) insured values, construction, occupancy and protection, the premises table; (2) hazard and crime grades |

## What the owner will judge

Open a property submission in review. **Insured values:** the total with its parts (building, contents, business income), by premises, and a warning where a value is unknown. **Construction, occupancy, protection:** how the buildings spread across construction types, year built, occupancies and protection classes, how many are sprinklered, with "unknown" counted. **Premises:** the schedule as a table you can filter by state, city and sprinklered and by value, with each premises opening to its buildings. **Hazard and crime grades:** for each peril and each kind of crime, a grade and how the premises spread across the grades, labelled synthetic, with when they were fetched. The overview carries the total insured value and the highest grades. A submission with no property line shows these topics greyed.

## The thin slice

- **Insured values.** From the buildings read off the statement of values. The measure can be switched between total, building, contents and business income; shown as a sum, an average and by premises, with a table. Totals follow contract decision P31 exactly: a building's total is known only when all three values are given; otherwise it is unknown and the sum of what is given is shown as "at least"; a submission's total is unknown if any building's is. Averages are over buildings with a known total, and say how many were left out.
- **Construction, occupancy and protection.** Counts and insured value by construction type, by decade built, by occupancy, by protection class; sprinklered yes, no and unknown; average building area.
- **The Premises topic.** On the shared table component: address, insured value and its parts, building area, year built, stories, construction, sprinklered; filters by state, city, sprinklered and a value range; a premises row opens to its buildings. View and edit: a value is corrected through the existing review of facts. It replaces the contract's display-only Premises topic.
- **Grades.** A second source, `location_grades`, registered in the contract's `SOURCES` (`app/outside/__init__.py`) with one line. At home a deterministic stand-in grades each location from its place, on the six perils and three kinds of crime of the contract, and every result is stored and shown as synthetic. `request_location_grades` fetches and stores them; the topic shows one card per peril and per kind of crime with the highest grade and the spread across premises, the time of the last fetch and a refresh.
- **Overview card.** Total insured value, the number of premises and buildings, and the perils graded high or very high with the number of premises affected.
- **Seed step.** Requests grades for the seeded property submissions in review, through this lane's own code.

Rules on a location or a building are `m2b-rules`' work and already run at triage. Grades are not rule fields in this iteration.

## Left for depth

The per-premises profile of class-specific attributes with a likelihood for each inferred one; a map; grades as rule fields; accumulation across the book; real sources. Added on 18 November 2026 (plan Step 5): crime grades for violent crime; insured value at each hazard grade; a premises added, corrected or removed by a person.

## Files

| Owns | What for |
|---|---|
| `api/app/property/` | Values, distributions, the premises list |
| `api/app/outside/location_grades.py` | The grades source and its stand-in; one line in `SOURCES` |
| `api/app/workflow/property.py` | `request_location_grades`; one line in `STAGE_FILES` |
| `api/app/routers/property.py` | Its routes; one line in `main.py` |
| `api/app/seed/property.py` | Its seed step; one line in `STEPS`, after risk |
| `api/tests/access/rows_property.py`, `api/tests/test_property*.py` | Its tests |
| `web/src/lib/api/property.ts` | Its calls |
| `web/src/pages/submission/property.tsx` | The Insured values, Construction and protection, Premises and Grades topics and the overview card; lines in `TOPICS` and `OVERVIEW_CARDS` |

Uses, does not change: `app/outside/` (one line added to `SOURCES`), the shared table component, `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations.

## Contract it relies on

`location`, `building`, `location_grade`, `outside_data_result`; `total_insured_value` and decision P31; `submission:read`, `outside_data:request`, `fact:review`; `LocationGradeOut`, `OutsideDataResultOut`.

## Tests it adds

- Its rows file for who may do what.
- Totals with a building that has no values: "unknown", counted, never zero.
- Each distribution adds up to the number of buildings, "unknown" included.
- The premises filters.
- The stand-in is deterministic; every stored grade is marked synthetic.
- A submission without property shows no values and no error.
- Browser test: the four topics on a seeded property submission.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
