"""The hand-off ready for rating (`m2e-handoff`): endorsement recommendations and the
underwriter's selection, the hand-off itself, and the outcomes recorded after it.

- `endorsements.py`: the approved endorsement rules run on entering in review; a person
  adds or removes an endorsement with a reason, and may ask for them to run again.
- `handoff.py`: a person hands the submission off as ready for rating, logged.
- `outcomes.py`: indicated, quoted, bound, lost or withdrawn, with the premium as
  reported, a time where given and a premium for each line; one function lands a
  person's outcome and an imported row alike (`m5e-handoff`).
- `snapshot.py`: what was known when a quote was recorded (DP14).
- `indication.py`: the indication draft, written by code around the typed figure (DP2).
- `imports.py`: the outcome import in the published layout (DP8).
- `no_outcome.py`: the tick's job listing quotes with no outcome in the brief (DP9).

The workbench never rates: nothing here computes, compares or estimates a premium.
"""
