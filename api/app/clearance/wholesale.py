"""Wholesale chains (whole-path 10.3, B4; A-P9): who placed a submission.

A broker is a retailer or a wholesaler, and a wholesaler's submission names its retailer
(`submission.retail_broker_id`, read from `broker.retailer`). Clearance attaches to the
retailer and the insured: the same retailer through a second wholesaler is flagged with
the suggestion to block it; a different retailer is a competing broker.

A wholesaler's submission whose retailer is not known (given but matched to no single
broker, or not given) has no retailer to compare: it is never "the same retailer" as
another submission, so a clash with it goes to a person as a competing broker.
"""

from __future__ import annotations

import uuid

from app.enums import BrokerKind
from app.models import Submission


def retailer_known(submission: Submission) -> bool:
    return (
        submission.retail_broker_id is not None or submission.broker.kind != BrokerKind.WHOLESALER
    )


def retailer_id(submission: Submission) -> uuid.UUID:
    """Who placed the submission: the retailer a wholesaler names, else its broker. A
    wholesaler's submission with no retailer known answers the wholesaler; ask
    `retailer_known` before comparing two."""
    return submission.retail_broker_id or submission.broker_id


def retailer_name(submission: Submission) -> str:
    if not retailer_known(submission):
        return "an unknown retailer"
    retailer = submission.retail_broker
    return retailer.name if retailer is not None else submission.broker.name


def same_retailer(a: Submission, b: Submission) -> bool:
    return retailer_known(a) and retailer_known(b) and retailer_id(a) == retailer_id(b)
