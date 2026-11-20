"""Triage (`m2c-triage`): the profitability table, the broker's hit ratio, the score
settings, the priority score with its reasons, and the triage run itself.

- `profitability.py`: load the table and look up a line's tier;
- `hit_ratio.py`: a broker's record over 24 months, which `m2g-portfolio` reads too;
- `settings.py`: the score settings in versions, and the score worked out in words;
- `score.py`: the score from a rule run, the table and the record (contract section 6);
- `run.py`: triage on entering cleared, re-running when a fact changes, re-scoring;
- `shapes.py`: the triage routes' answers, built from the records;
- `assignment.py`: the manager's assignment rules (DP7);
- `lines.py`: dropping a line and restoring it (DP10);
- `bind_model.py`: the likelihood model, loaded from a fitted file (D6, DP15);
- `replay.py`: replays of a version over the open book or the closed history;
- `memo.py`: the tick's jobs: stale scores, the weekly replay and calibration memo;
- `assistant.py`: the triage design assistant, its prompt and version.

Rule evaluation and approval are `m2b-rules`' (`app.rules.evaluate`, `app.approval`).
"""
