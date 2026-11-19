"""The appetite guide as uploaded (`m2h-appetite-upload`): the file stored unchanged, its
passages, the rules a model drafts from them, what changed since the current version,
and the walk-through in which the CUO decides each one.

- `passages`: the file split into passages, by code, with no model.
- `prompts`: the drafting prompt and its version.
- `drafting`: one model task through `app.llm`; every rule checked like a loaded one.
- `changes`: a draft against the version it is based on, and keeping a rule it dropped.
- `upload`: a new draft version from a file, and the drafting job.
- `walkthrough`: the steps the CUO is taken through.
- `shapes`: what the guide's routes answer with.
"""
