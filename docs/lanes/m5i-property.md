# Lane `m5i-property`: premises added and removed, roof age, the new grades, grades a rule can test

| | |
|---|---|
| Branch | `m5i-property` (Conductor may prefix it with `kai622-byte/`) |
| Review link | Reviewed on the stack in this workspace (the Run button). `uw-workbench-m5i` only if the owner asks for it (the workflow run by hand on the branch); removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m5-contract`, all three parts merged. Easier after `m5d-risk`, whose Exposure topic shows this lane's figures |
| Its link gets the model key | No |
| Cut line if it must split | None needed |

Depth lane of the property topics. It owns what `m2i-property` owned. Read `docs/contracts/depth.md` (DP11, DP12, sections 4.1 and 4.4) and `docs/screens.md` sections 6 and 12.

## What the owner will judge

In the Premises topic, add a premises and a building by hand; correct an address; remove a premises with a reason: it stays, struck through, and leaves the insured values, the charts and the count. Construction and protection shows each building's roof year and roof age, with "unknown" counted. Hazard and crime grades shows wildfire beside the other hazards, and robbery and assault beside burglary, theft and vandalism, all labelled synthetic. In the CUO view, write a rule on a grade ("flag when a premises' flood grade is high or very high"), have it approved, and see it fire on the right premises with the grade named in the reason. The Exposure topic's catastrophe and crime rows show the insured value at each grade.

## What it builds

- **Premises and buildings by hand** (DP12): `add_row`, `remove_row`, `restore_row` for a premises and a building, through `app.facts.add_record` and the removal mark; a correction is the existing value review. A removed premises removes its buildings from every total with it and says so. Changing an address asks for the grades again.
- **Roof year** (research E17): shown and reviewable; roof age worked out against the effective date, never stored; the share of buildings and of insured value by roof age band.
- **New grades** (DP11, E13): `wildfire`, `robbery` and `assault` in the `location_grades` stand-in, deterministic from the address as the others are, and labelled synthetic. Wind is not added.
- **Grades as rule fields** (contract 4.4): the reader of a location's `grade_<subject>` fields for the evaluator (the catalogue declares them; this lane supplies the values, through the function the catalogue names). A grade not fetched makes the rule "could not be evaluated" and names the premises; it is never read as "low". The contract's Part 3 already reads the latest grades in `app/rules/values.py` and cites each grade's own `location_grade` record in the result's facts read (a grade is outside data, not a fact). What this lane adds: when grades arrive or are fetched again, the submission's rules are run again (one call to the triage lane's re-score), since no fact changes to set it off; and a completed decision that read a grade is flagged when the grade changes.
- **Insured value at each grade**: one function, by subject and grade, with the count and value unknown; the Exposure topic and the portfolio call it.
- **A map** of the premises on the Premises topic, where addresses have a position; drawn with the chart tokens, no outside tile service at home (state and county outlines from a file in the repository).
- **Seed step**: grades for the property submissions in review, as before, with the new subjects.

## As built (21 November 2026)

- Premises and buildings are added, removed and restored through the shared rows of the contract amendment (`app/rows.py`, `app/routers/rows.py`, `app/workflow/rows.py`; depth contract section 12), as the owner chose. This lane draws the rows and buttons on them and defines no action or route of its own for them. What is property's own: a removed premises takes its buildings out of every total, count and chart; a completed decision that read a grade of a removed premises or building is flagged (`app/property/records.py`, from the grades listener); an address corrected loses its map position; an address entered, corrected or restored in review asks for the grades again.
- The Exposure topic is `m5d-risk`'s and has not merged: its catastrophe and crime rows call `app.property.grades.insured_value_by_grade`. Until then the insured value at each grade is shown in the Hazard and crime grades topic.
- A rule's reason in the triage topic does not name the premises it fired on. The Hazard and crime grades topic lists each rule on a grade that fired, with the premises and their grades, and each that could not be evaluated, with the premises that have no grade.

## Left out

Distance to the coast, modelled catastrophe loss, the per-premises profile of class-specific attributes (each needs a licensed source); wind.

## Files

Owns what `m2i-property` owned (`api/app/property/`, `api/app/outside/location_grades.py`, `api/app/workflow/property.py`, `api/app/routers/property.py`, `api/app/seed/property.py`, its tests and access rows, `web/src/lib/api/property.ts`, `web/src/pages/submission/property/`), and adds `api/app/property/grades.py`, `web/src/components/ui/map.tsx` (a shared piece: the portfolio lane uses it; colours only from the chart tokens).

Uses, does not change: `app/facts.py`, `app/rules/`, `app/risk/`, the models, migrations, enums and permissions.

## Contract it relies on

`location`, `building` with `roof_year` and the removal mark, `location_grade` with the new subjects, the grade fields of the rule catalogue; `fact:review`, `outside_data:request`; actions `add_row`, `remove_row`, `restore_row`, `request_location_grades`.

## Tests it adds

- Its access rows. A removed premises leaves every total and count and is listed as removed; restoring brings it back; a removal needs its reason.
- Total insured value still follows P31 with rows removed.
- Roof age at the effective date; a missing roof year is unknown and counted.
- A rule on a grade fires on the premises that has it and names it; with no grade fetched it could not be evaluated.
- The stand-in gives the same grade for the same address, and none for an incomplete one.
- Browser test: a premises added, removed and restored; a grade rule's reason on a submission.

## Report at the end

The local address and what to click (which development user, which submission); screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
