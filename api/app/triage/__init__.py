"""Triage (`m2c-triage`): the profitability table, the broker's hit ratio, the score
settings, the priority score with its reasons, and the triage run itself.

- `profitability.py`: load the table and look up a line's tier;
- `hit_ratio.py`: a broker's record over 24 months, which `m2g-portfolio` reads too;
- `settings.py`: the score settings in versions, and the score worked out in words;
- `score.py`: the score from a rule run, the table and the record (contract section 6);
- `run.py`: triage on entering cleared, re-running when a fact changes, re-scoring;
- `shapes.py`: the triage routes' answers, built from the records.

Rule evaluation and approval are `m2b-rules`' (`app.rules.evaluate`, `app.approval`).
"""
