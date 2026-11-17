"""Risk analysis (`m2d-risk`): the loss history by line and policy year, the claims
table and its actions, what is missing, the documents that have not arrived, waiting
on the broker, outside data, and the summary a model writes.

This package evaluates no rule: it reads the results `m2b-rules` and `m2c-triage`
stored, and asks triage to score again (`app.triage.run.rerun_kept`) when a person
changes the loss history.
"""
