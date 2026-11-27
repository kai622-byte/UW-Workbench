"""The workbench's own extraction attempt (plan sections 9 and 9a).

PDFs are sent to the model whole; every value comes back with its page and a
verbatim quote. Spreadsheets are read by code; the model only says which
column, or which cell, holds which field, so no number is ever retyped by a model.
"""

from app import llm

NAME = "builtin"
VERSION = "1.0.0"


def version() -> str:
    """The provider version recorded on every run and fact: ours plus the model's."""
    return f"{VERSION}+{llm.get_client().model}"
