"""The work queue's tabs (contract decision P24): which submissions each one holds.

A tab groups stages. "Waiting on broker" holds open submissions a person has marked
as waiting; while marked, a submission shows there and not in its stage's tab.
A tab for quoted submissions arrives with outcomes (`m2e-handoff`): one line in `TABS`.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import ColumnElement, and_

from app.enums import QueueTab, Stage
from app.models import Submission
from app.workflow import OPEN_STAGES


@dataclass(frozen=True)
class Tab:
    key: QueueTab
    label: str
    condition: ColumnElement[bool]


def _stages(*stages: Stage) -> ColumnElement[bool]:
    return Submission.stage.in_(stages)


_WAITING = and_(Submission.waiting_on_broker_since.is_not(None), _stages(*OPEN_STAGES))
_NOT_WAITING = Submission.waiting_on_broker_since.is_(None)

TABS: tuple[Tab, ...] = (
    Tab(
        QueueTab.ARRIVING,
        "Arriving",
        and_(_stages(Stage.RECEIVED, Stage.EXTRACTED, Stage.CLEARED), _NOT_WAITING),
    ),
    Tab(QueueTab.TO_WORK, "To work", and_(_stages(Stage.TRIAGED), _NOT_WAITING)),
    Tab(QueueTab.IN_REVIEW, "In review", and_(_stages(Stage.IN_REVIEW), _NOT_WAITING)),
    Tab(QueueTab.WAITING, "Waiting on broker", _WAITING),
    Tab(
        QueueTab.READY_FOR_RATING,
        "Ready for rating",
        and_(_stages(Stage.READY_FOR_RATING), _NOT_WAITING),
    ),
    Tab(QueueTab.BOUND, "Bound", _stages(Stage.BOUND)),
    Tab(
        QueueTab.CLOSED,
        "Closed",
        _stages(Stage.DECLINED, Stage.LOST, Stage.WITHDRAWN, Stage.BLOCKED),
    ),
)

BY_KEY: dict[QueueTab, Tab] = {tab.key: tab for tab in TABS}
