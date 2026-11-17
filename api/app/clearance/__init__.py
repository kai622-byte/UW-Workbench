"""Clearance: is this insured one the workbench already knows, is this a duplicate or a
competing broker's submission, and is it a renewal (lane `m2a-clearance`).

Deterministic code, no model. `matching` compares two insureds and says why; `engine`
runs clearance on one submission (when it enters "extracted", again when the insured's
name, tax ID or address changes, and from the seed); `renewal` sets the same insured's
earlier values beside the new ones; `wording` puts a finding into words for a person.
A person's resolution of a flag is `app.workflow.clearance`'s.
"""
