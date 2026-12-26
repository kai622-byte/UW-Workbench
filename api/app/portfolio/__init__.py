"""The portfolio: five views of the book behind one filter bar.

- `filters`: the filter bar, as SQL conditions the work queue shares, so every count
  opens exactly the submissions behind it.
- `common`: the office rule, which the work queue shares, and the error for a bad cut.
- `book`: the filtered submissions, read once, with what each view counts.
- `views`: the overview (the flow and its counts), exposures, the mix against targets,
  the team and the producers.
- `targets`: the CUO's targets, in counts, logged when changed.

Counts only: a premium is listed where an outcome recorded one, never summed or
estimated (plan section 10, "Portfolio units").
"""
