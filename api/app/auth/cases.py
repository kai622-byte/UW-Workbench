"""Request-local case visibility for shared installations, including ORM lists and joins."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import event, select
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from app import listeners
from app.auth.permissions import Permission, has_permission
from app.config import get_settings
from app.models import (
    ActivityEvent,
    AgentFinding,
    AgentRun,
    Document,
    EmailSubmission,
    Fact,
    InboundEmail,
    Submission,
    User,
)


@contextmanager
def reader(db: Session, user: User) -> Iterator[Session]:
    """The session as `user` has it. The nightly run asks as nobody: what it writes for a
    person names no file that they may not open."""
    if db.info.get("case_restricted") or get_settings().auth_mode not in ("databricks", "gateway"):
        yield db
        return
    db.flush()
    with Session(db.connection(), autoflush=False) as theirs:
        restrict(theirs, user)
        yield theirs


@contextmanager
def whole_office(db: Session, *, writes: bool = True) -> Iterator[Session]:
    """A session that sees every file, for work that is the whole office's although one person's
    click began it. `db` itself is never widened: the work shares its transaction, so both are
    kept or neither is, and what it asks to follow waits for that commit. Build no answer to
    the person from it: `db` reads again what the work wrote, as far as they may. Work that
    only asks for totals says `writes=False`, and `db` keeps what it has loaded.

    Load in this session whatever the work changes: it does not save a change made to an object
    of `db`, and `db` drops that change when it reads again. Let an error reach the request. Who
    catches one rolls `db` back, or what the work had already saved is committed with the rest."""
    if not db.info.get("case_restricted"):
        yield db
        return
    db.flush()
    with Session(db.connection(), join_transaction_mode="rollback_only") as office:
        yield office
        office.flush()
        listeners.queue(db, office.info.pop(listeners._PENDING, []))
    if writes:
        db.expire_all()


def restrict(db: Session, user: User) -> None:
    if has_permission(user.role_keys, Permission.SUBMISSION_ASSIGN):
        return
    db.info["case_restricted"] = True
    org = user.organisation_id
    person = user.id
    cases = Submission.__table__.alias()
    links = EmailSubmission.__table__.alias()
    mail = InboundEmail.__table__.alias()
    mine = select(mail.c.id).where(
        mail.c.organisation_id == org, mail.c.uploaded_by_user_id == person
    )
    opened = select(links.c.submission_id).where(
        links.c.organisation_id == org, links.c.role == "origin", links.c.inbound_email_id.in_(mine)
    )
    visible = select(cases.c.id).where(
        cases.c.organisation_id == org,
        (cases.c.assigned_underwriter_id == person)
        | (cases.c.assigned_underwriter_id.is_(None) & cases.c.id.in_(opened)),
    )
    hidden = select(links.c.inbound_email_id).where(
        links.c.organisation_id == org, links.c.submission_id.not_in(visible)
    )
    readable = mine.where(mail.c.id.not_in(hidden))
    options = [
        with_loader_criteria(Submission, Submission.id.in_(visible), include_aliases=True),
        with_loader_criteria(InboundEmail, InboundEmail.id.in_(readable), include_aliases=True),
        with_loader_criteria(
            Document,
            Document.submission_id.in_(visible)
            | (Document.submission_id.is_(None) & Document.inbound_email_id.in_(readable)),
            include_aliases=True,
        ),
    ]
    own_document = select(Document.__table__.c.id).where(
        Document.__table__.c.organisation_id == org,
        Document.__table__.c.inbound_email_id.in_(readable),
    )
    options.append(
        with_loader_criteria(
            ActivityEvent,
            ActivityEvent.submission_id.in_(visible)
            | (
                (ActivityEvent.subject_type == "inbound_email")
                & ActivityEvent.subject_id.in_(readable)
            )
            | (
                (ActivityEvent.subject_type == "document")
                & ActivityEvent.subject_id.in_(own_document)
            ),
            include_aliases=True,
        )
    )
    for model in (AgentRun, AgentFinding, Fact):
        options.append(
            with_loader_criteria(model, model.submission_id.in_(visible), include_aliases=True)
        )

    @event.listens_for(db, "do_orm_execute")
    def scope(state: ORMExecuteState) -> None:
        if state.is_select and not state.is_column_load:
            state.statement = state.statement.options(*options)
