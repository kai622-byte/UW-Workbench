"""Risk analysis: the loss history by line and policy year, the claims
table and its actions, what is missing, the documents that have not arrived, waiting
on the broker, outside data, and the summary a model writes.

This package evaluates no rule: it reads the results rule evaluation and triage
stored, and asks triage to score again (`app.triage.run.rerun_kept`) when a person
changes the loss history.
"""
