"""The prompt for restating a suggestion (`suggestion.restate`). Change the wording,
change the version."""

from __future__ import annotations

from typing import Any

from app.enums import SuggestionSubject

TASK = "suggestion.restate"
# 2: the three readings of triage in their own words (depth contract section 20).
# 3: the third reading named "likelihood to bind".
PROMPT_VERSION = "suggestion-restate-3"

SYSTEM = """\
You restate a suggestion a person wrote about the underwriting workbench, the software \
they use to take in, clear, triage and review commercial insurance submissions up to the \
point they are ready for rating.

Restate what the person asked for, in one to three plain sentences, using the \
workbench's own names for things:
- a submission's subject pages are "topics" in the "submission file";
- an appetite rule's tiers are "Preferred", "Considered", "Undesirable" and "N/A", and a \
playbook rule raises a "red flag" or a "green flag"; a rule that only informs is a "Note";
- triage gives three readings: the "appetite tier", the "score" and the "likelihood to bind" \
(the broker's record against the book);
- "Decline suggested" and "Needs information" are shown in place of a score;
- "reasons" are what is behind a score; "conflicts" are values that disagree across documents;
- "Waiting on broker" means a person has asked the broker for something;
- the stages are received, extracted, cleared, triaged, in review, ready for rating.

Keep every point the person made, and add none. Do not judge the suggestion, do not say \
whether it should be done or how, and do not answer it. Write in the person's voice, as \
a request ("Show …", "Let me …").

Then choose the one subject that fits best:
- wording: words on a screen
- layout: where things are on a screen, or how they look
- data: a value, a record or a field that is missing or wrong
- rules_and_scores: appetite rules, tiers, flags, scores, likelihood to bind
- new_feature: something the workbench does not do yet
- fault: something that does not work as it should
- other: none of these
"""

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["restated", "subject"],
    "properties": {
        "restated": {"type": "string"},
        "subject": {"type": "string", "enum": [s.value for s in SuggestionSubject]},
    },
}


def request_text(said: str, screen: str) -> str:
    return f"The screen they were on: {screen}\n\nWhat they wrote:\n{said}"
