"""The hand-off ready for rating (`m2e-handoff`): endorsement recommendations and the
underwriter's selection, the hand-off itself, and the outcomes recorded after it.

- `endorsements.py`: the approved endorsement rules run on entering in review; a person
  adds or removes an endorsement with a reason, and may ask for them to run again.
- `handoff.py`: a person hands the submission off as ready for rating, logged.
- `outcomes.py`: quoted, bound, lost or withdrawn, with the premium as reported.

The workbench never rates: nothing here computes, compares or estimates a premium.
"""
