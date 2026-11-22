"""Sets a portfolio figure opens that no plain filter can name: the queue's `cut` filter.

A cut is a short text, `family:arguments`, that a view puts in a figure's link. The view
counts a set and this module turns the same text back into the condition the work queue
applies, through the same function the view counted with, so a figure always equals the
number of submissions it opens (AGENTS.md: every count opens its submissions). Whether
a submission is in a cut depends on the submission alone, never on the other filters:
the queue adds the bar's filters beside it, as the view did.

Families:

- `outcomes:indicated+quoted`: it has an outcome of every kind named (quoted as the
  funnel counts it: a quoted or a bound outcome).
- `office:none`: neither the submission nor its producer names an office.
- `dated:none`: the submission has no effective date (it is in no month).
- `held:<line>:none`: it requests the line and holds nothing that measures it.
- `x:...`, `band:...`: an exposure part or a size band (`app.portfolio.exposure`,
  `app.portfolio.bands`).
- `premium:...`, `perunit:...`: outcomes with or without a line's premium, and those a
  premium per unit rests on (`app.portfolio.premium`).
- `ops:...`: a milestone's time known or unknown (`app.operations`).

Several cuts joined with `;` are all of them (a row that is itself a cut, such as the
offices not known, narrowed again by a count of its own); at most `MOST` distinct parts,
so a crafted address cannot make one request read the book many times over.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, and_, false
from sqlalchemy.orm import Session

from app.enums import OutcomeKind
from app.models import Submission

Members = Callable[[Session, uuid.UUID, list[str]], set[uuid.UUID]]
# A view joins at most two; a little room beyond that, and no more.
MOST = 4


class BadCut(ValueError):
    """A cut that does not parse."""


def outcomes(*kinds: OutcomeKind) -> str:
    return "outcomes:" + "+".join(k.value for k in kinds)


def joined(queue: dict[str, str], cut: str) -> dict[str, str]:
    """`queue` narrowed by `cut` as well as any cut it already holds."""
    before = queue.get("cut")
    return {**queue, "cut": f"{before};{cut}" if before else cut}


def _outcomes(args: list[str]) -> ColumnElement[bool]:
    from app.portfolio.filters import outcome_condition

    if len(args) != 1 or not args[0]:
        raise BadCut("outcomes needs the kinds, joined with +")
    try:
        kinds = [OutcomeKind(k) for k in args[0].split("+")]
    except ValueError as error:
        raise BadCut(str(error)) from error
    return and_(*(outcome_condition(k) for k in kinds))


def _office(args: list[str]) -> ColumnElement[bool]:
    from app.portfolio.filters import office_of_submission

    if args != ["none"]:
        raise BadCut("office takes only none")
    return office_of_submission().is_(None)


def _dated(args: list[str]) -> ColumnElement[bool]:
    if args != ["none"]:
        raise BadCut("dated takes only none")
    return Submission.effective_date.is_(None)


def _python_families() -> dict[str, Members]:
    # Imported here: these modules import the views, which import the filters.
    from app.operations import times
    from app.portfolio import bands, exposure, premium

    return {
        "x": exposure.members,
        "held": exposure.held_members,
        "band": bands.members,
        "premium": premium.members,
        "perunit": premium.per_unit_members,
        "ops": times.members,
    }


def condition(db: Session, organisation_id: uuid.UUID, cut: str) -> ColumnElement[bool]:
    """The work queue's condition for `cut`. A cut that does not parse answers 422, never
    an empty queue that would look like a true count of nothing."""
    if ";" in cut:
        split = cut.split(";")
        if any(not p for p in split):
            # `cut=;` would leave no condition, and no condition opens the whole queue.
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "cut: an empty part")
        parts = list(dict.fromkeys(split))
        if len(parts) > MOST:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"cut: at most {MOST} parts")
        return and_(*(condition(db, organisation_id, part) for part in parts))
    family, _, rest = cut.partition(":")
    args = rest.split(":") if rest else []
    try:
        if family == "outcomes":
            return _outcomes(args)
        if family == "office":
            return _office(args)
        if family == "dated":
            return _dated(args)
        members = _python_families().get(family)
        if members is None:
            raise BadCut(f"no such cut: {family}")
        ids = members(db, organisation_id, args)
    except BadCut as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"cut: {error}") from error
    return Submission.id.in_(ids) if ids else false()
