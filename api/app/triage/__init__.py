"""Triage: the appetite tier, the score and the winnability (depth contract section 20),
the score settings, the broker's hit ratio, the profitability table, and the triage run.

- `tiers.py`: each line's appetite tier and the submission's average, the one place a
  tier is worked out;
- `profitability.py`: load the table and look up a line's tier (read by no score, T19);
- `hit_ratio.py`: a broker's record over 24 months, which the portfolio reads too;
- `settings.py`: the score settings in versions, and the score worked out in words;
- `score.py`: the three readings from a rule run, the playbook and the broker's record;
- `run.py`: triage on entering cleared, re-running when a fact changes, re-scoring;
- `shapes.py`: the triage routes' answers, built from the records;
- `assignment.py`: the manager's assignment rules (DP7);
- `lines.py`: dropping a line and restoring it (DP10);
- `bind_model.py`: the likelihood model, loaded from a fitted file (D6, DP15);
- `replay.py`: replays of a version over the open book or the closed history;
- `memo.py`: the tick's jobs: stale scores, the weekly replay and calibration memo;
- `assistant.py`: the triage design assistant, its prompt and version.

Rule evaluation uses `app.rules.evaluate`; approval uses `app.approval`.
"""
