"""What holds the hand-off at clearance (whole-path 10.3, B2; depth contract DP6): one
check, which the hand-off's workflow file asks before whose submission it is. The hand-off
is refused, saying why, while a possible sanctions match or a clearance flag waits on a person
(or the names are not screened yet), and while the clearance has lapsed or been revoked: such
a submission needs clearing again. Everything that says so asks here: the action, its page,
the overview and the list "Needs you".
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app import clock
from app.auth.permissions import Permission, has_permission
from app.clearance import queries, sanctions, window, wording
from app.enums import ClearanceKind, FindingStatus, RoleKey, Stage
from app.models import ClearanceFinding, Insured, Role, Submission, User

SANCTIONS = "A possible sanctions match waits on a person: decide it at clearance first"
NOT_SCREENED = "Not through OFAC screening"
LAPSED = "The clearance has lapsed: it needs clearing again before the hand-off"
REVOKED = "The clearance was revoked: it needs clearing again before the hand-off"


@dataclass
class Flags:
    """A file's open clearance flags, as one reader has them: what each is about, or that it
    is about a file they may not open, of which they learn nothing more."""

    about: list[str] = field(default_factory=list)
    hidden: int = 0
    since: datetime | None = None


def open_flags(db: Session, files: Sequence[Submission]) -> dict[uuid.UUID, list[ClearanceFinding]]:
    """The flags that wait on a person, the oldest first. Held as too early waits on its day."""
    found: dict[uuid.UUID, list[ClearanceFinding]] = defaultdict(list)
    if files:
        for flag in db.scalars(
            select(ClearanceFinding)
            .where(
                ClearanceFinding.organisation_id == files[0].organisation_id,
                ClearanceFinding.submission_id.in_([f.id for f in files]),
                ClearanceFinding.status == FindingStatus.OPEN,
                ClearanceFinding.kind != ClearanceKind.TOO_EARLY,
            )
            .order_by(ClearanceFinding.created_at, ClearanceFinding.id)
        ):
            found[flag.submission_id].append(flag)
    return found


def read(db: Session, user: User, flags: Sequence[ClearanceFinding]) -> dict[uuid.UUID, Flags]:
    """The flags of some files as `user` may know them, in their session."""
    out: dict[uuid.UUID, Flags] = {}
    found = queries.counterparts(db, user.organisation_id, flags)
    names = {other.insured_id: other.insured.legal_name for other, _ in found if other}
    alone = {f.other_insured_id for f, (_, hidden) in zip(flags, found, strict=True) if not hidden}
    if alone := alone - {None, *names}:  # of an insured without a file: once for all
        asked = select(Insured.id, Insured.legal_name).where(
            Insured.organisation_id == user.organisation_id, Insured.id.in_(alone)
        )
        names |= dict(db.execute(asked).tuples().all())
    for flag, (_, hidden) in zip(flags, found, strict=True):
        file = out.setdefault(flag.submission_id, Flags(since=flag.created_at))
        if hidden:
            file.hidden += 1
            continue
        name = names.get(flag.other_insured_id) if flag.other_insured_id else None
        file.about.append(wording.short(ClearanceKind(flag.kind), flag.basis, name))
    return out


def decider(db: Session, organisation_id: uuid.UUID) -> str:
    """Who decides a flag about a file that its underwriter may not open, by the role's title."""
    title = db.scalar(
        select(Role.name).where(
            Role.organisation_id == organisation_id, Role.key == RoleKey.UNDERWRITING_MANAGER
        )
    )
    return wording.a_role(title or "manager")


def elsewhere(db: Session, organisation_id: uuid.UUID, what: str) -> str:
    who = decider(db, organisation_id)
    return f"{who[0].upper()}{who[1:]} decides {what}, because it is about a file you cannot open"


@dataclass(frozen=True)
class Hold:
    """What waits on a person, in words for this reader, and how many of it they can decide."""

    what: Literal["match", "flag"]
    reason: str
    count: int = 0


def waits(submission: Submission, user: User | None) -> Hold | None:
    """What somebody has to decide before the hand-off: a match before a flag, and of the flags
    the reader's own before one about a file they may not open."""
    db = object_session(submission)
    if db is None:
        return None
    decides = user is not None and has_permission(user.role_keys, Permission.CLEARANCE_RESOLVE)
    if matches := sanctions.undecided(db, submission):
        return Hold("match", SANCTIONS, len(matches) if decides else 0)
    if submission.stage != Stage.IN_REVIEW:
        return None
    if not (flags := open_flags(db, [submission])[submission.id]):
        return None
    if user is None:
        return Hold("flag", "A clearance flag is open")
    about = read(db, user, flags)[submission.id].about
    if not about:
        return Hold("flag", elsewhere(db, submission.organisation_id, "a clearance flag first"))
    first = f"Decide the clearance flag first: {about[0]}"
    several = f"Decide the {len(about)} clearance flags first"
    return Hold("flag", first if len(about) == 1 else several, len(about) if decides else 0)


def reason(submission: Submission, user: User | None = None, *, fresh: bool = False) -> str | None:
    """Why the hand-off is held, or None. `fresh` reads who answers OFAC screening afresh
    (the hand-off under its lock) rather than as this process found it in the last minute."""
    db = object_session(submission)
    if db is None:
        return None
    if submission.stage.value in sanctions.SCREENED_IN and (
        why := sanctions.why_not_screened(db, submission, fresh=fresh)
    ):
        return f"{NOT_SCREENED}: {why}"
    if held := waits(submission, user):
        return held.reason
    if window.is_revoked(submission):
        return REVOKED
    if window.is_lapsed(submission, clock.today(db, submission.organisation_id)):
        return LAPSED
    return None


def still_open(db: Session, submission: Submission, user: User) -> str | None:
    """Handed off with a flag open, in words for this reader: nobody can decide it any more."""
    if submission.stage != Stage.READY_FOR_RATING:
        return None
    if not (flags := open_flags(db, [submission])[submission.id]):
        return None
    if about := read(db, user, flags)[submission.id].about:
        what = f"{about[0]}{'' if about[0].endswith('.') else '.'} Look at it"
    else:
        who = decider(db, submission.organisation_id)
        what = f"a possible conflict with a file you cannot open. Talk to {who}"
    return f"A clearance flag is still open: {what} before the file is rated."


def hand_off_held(submission: Submission) -> bool:
    return reason(submission) is not None
