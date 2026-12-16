"""The event record (depth contract DP5, section 5): one row per thing that happened.

`app.activity.record` calls `write_for` in the same transaction as the activity entry;
nothing else writes events, except `file_opened`, which has no activity entry (DP4).
`MAPPED` says which event an activity action makes: a kind, or a function of the entry
when the kind depends on what it says (a stage change, an outcome). `NOT_EVENTS` lists
the actions that make none. A test fails when an action in the code is in neither, so a
new action cannot be forgotten. Kinds whose actions arrive with a lane are in the
vocabulary (`EventKind`) and are mapped by that lane with one line here.

What an event holds is fixed per kind (`MEASURES`): counts and codes, never a person's
words, so the record is append-only with no exception.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy.orm import Session

from app.enums import ActorType, EventActor, EventKind, OutcomeSource, Stage
from app.models import ActivityEvent, Event


@dataclass(frozen=True)
class Spec:
    """One event an activity entry makes; empty fields come from the entry."""

    kind: EventKind
    occurred_at: datetime | None = None
    stage_from: Stage | None = None
    stage_to: Stage | None = None
    actor: EventActor | None = None
    subject_type: str | None = None
    subject_id: uuid.UUID | None = None
    measures: dict[str, Any] = field(default_factory=dict)
    line: str | None = None  # the line the event is about, when it is one line's


# The keys each kind's measures may carry; anything else in a Spec is dropped.
MEASURES: dict[EventKind, tuple[str, ...]] = {
    EventKind.SCORED: ("state", "value", "tier"),
    EventKind.CLEARANCE_FLAG_OPENED: ("finding_kind",),
    EventKind.DOCUMENT_READ: ("values",),
    EventKind.ASSIGNED: ("to_user_id",),
    EventKind.WAITING_STARTED: ("party",),
    EventKind.WAITING_ENDED: ("party", "ended_by"),
    EventKind.VERSION_SUBMITTED: ("config_kind",),
    EventKind.VERSION_APPROVED: ("config_kind",),
    EventKind.TABLE_LOADED: ("table",),
    # A follow-up to a broker's contact (depth contract 15): which one, and the file's step.
    EventKind.DRAFT_COPIED: ("follow_up_id", "step"),
}

_STAGE_KINDS: dict[Stage, EventKind] = {
    Stage.EXTRACTED: EventKind.EXTRACTED,
    Stage.CLEARED: EventKind.CLEARED,
    Stage.TRIAGED: EventKind.TRIAGED,
    Stage.IN_REVIEW: EventKind.MOVED_TO_REVIEW,
    Stage.READY_FOR_RATING: EventKind.COMPLETED,
    Stage.DECLINED: EventKind.DECLINED,
    Stage.WITHDRAWN: EventKind.WITHDRAWN,
    Stage.BLOCKED: EventKind.BLOCKED,
    Stage.BOUND: EventKind.BOUND,
    Stage.LOST: EventKind.LOST,
}
ENDING_KINDS = frozenset(
    {EventKind.DECLINED, EventKind.WITHDRAWN, EventKind.BLOCKED, EventKind.BOUND, EventKind.LOST}
)


def _noon(day: str | None) -> datetime | None:
    if not day:
        return None
    return datetime.combine(datetime.fromisoformat(day).date(), time(12, 0), tzinfo=UTC)


def _stage_changed(entry: ActivityEvent) -> list[Spec]:
    moved_from = Stage(entry.details["from_stage"])
    moved_to = Stage(entry.details["to_stage"])
    kind = _STAGE_KINDS.get(moved_to)
    # An ending from ready for rating comes from a recorded outcome, whose own entry makes
    # the event at the date the outcome happened (`_outcome`).
    if kind is None or (moved_from == Stage.READY_FOR_RATING and kind in ENDING_KINDS):
        return []
    return [Spec(kind, stage_from=moved_from, stage_to=moved_to)]


_OUTCOME_KINDS = {
    "indicated": EventKind.INDICATED,  # it leaves the submission open
    "quoted": EventKind.QUOTED,
    "bound": EventKind.BOUND,
    "lost": EventKind.LOST,
    "withdrawn": EventKind.WITHDRAWN,
}


def _outcome(entry: ActivityEvent) -> list[Spec]:
    """A recorded outcome, at the date it happened, not the moment it was entered."""
    kind = _OUTCOME_KINDS.get(str(entry.details.get("kind")))
    if kind is None:
        return []
    ending = Stage(kind.value) if kind in ENDING_KINDS else None
    when = _noon(entry.details.get("occurred_on"))
    if entry.details.get("occurred_moment"):  # its time, where given (DP3)
        when = datetime.fromisoformat(entry.details["occurred_moment"])
    imported = entry.details.get("source") not in (None, OutcomeSource.PERSON.value)
    return [
        Spec(
            kind,
            occurred_at=when,
            stage_from=Stage.READY_FOR_RATING if ending else None,
            stage_to=ending,
            actor=EventActor.IMPORT if imported else None,
        )
    ]


def _imported(entry: ActivityEvent) -> list[Spec]:
    """The synthetic history, standing in for an outcome import: opened when received,
    quoted when quoted, and its ending, at the dates the history has."""
    details = entry.details
    found = [
        Spec(
            EventKind.SUBMISSION_OPENED,
            occurred_at=_noon(details.get("received_on")),
            actor=EventActor.IMPORT,
        )
    ]
    if details.get("quoted_on"):
        found.append(
            Spec(EventKind.QUOTED, occurred_at=_noon(details["quoted_on"]), actor=EventActor.IMPORT)
        )
    ending = details.get("stage")
    if ending and (kind := _STAGE_KINDS.get(Stage(ending))) in ENDING_KINDS:
        found.append(Spec(kind, stage_to=Stage(ending), actor=EventActor.IMPORT))
    return found


def _measured(kind: EventKind, **keys: str) -> Callable[[ActivityEvent], list[Spec]]:
    """`kind`, with measures read from the entry's details: {measure: detail key}."""

    def make(entry: ActivityEvent) -> list[Spec]:
        measures = {name: entry.details.get(source) for name, source in keys.items()}
        return [Spec(kind, measures=measures)]

    return make


def _waiting(kind: EventKind) -> Callable[[ActivityEvent], list[Spec]]:
    def make(entry: ActivityEvent) -> list[Spec]:
        measures = {"party": entry.details.get("party", "broker")}
        if kind == EventKind.WAITING_ENDED:
            measures["ended_by"] = entry.details.get("ended_by")
        return [Spec(kind, measures=measures)]

    return make


Mapping = EventKind | Callable[[ActivityEvent], list[Spec]]

MAPPED: dict[str, Mapping] = {
    # Arriving
    "email.received": EventKind.EMAIL_RECEIVED,
    "delivery.received": EventKind.DELIVERY_RECEIVED,
    "submission.document_added": EventKind.DOCUMENT_RECEIVED,
    "document.extracted": _measured(EventKind.DOCUMENT_READ, values="values"),
    "submission.received": EventKind.SUBMISSION_OPENED,
    "submission.imported": _imported,
    # Every stage: extracted, cleared, triaged, moved to review, completed, the endings
    "submission.stage_changed": _stage_changed,
    # Clearance
    "clearance.flag_raised": _measured(EventKind.CLEARANCE_FLAG_OPENED, finding_kind="kind"),
    "clearance.flag_resolved": EventKind.CLEARANCE_FLAG_RESOLVED,
    "clearance.lapsed": EventKind.CLEARANCE_LAPSED,
    "clearance.revoked": EventKind.CLEARANCE_REVOKED,
    "sanctions.screened": EventKind.SANCTIONS_SCREENED,
    # Triage
    "triage.scored": _measured(EventKind.SCORED, state="state", value="value", tier="tier"),
    "submission.assigned": _measured(EventKind.ASSIGNED, to_user_id="to_user_id"),
    "submission.line_dropped": lambda entry: [
        Spec(EventKind.LINE_DROPPED, line=(entry.details or {}).get("line"))
    ],
    # Review
    "submission.waiting_on_broker": _waiting(EventKind.WAITING_STARTED),
    "submission.broker_replied": _waiting(EventKind.WAITING_ENDED),
    "submission.waiting_on": _waiting(EventKind.WAITING_STARTED),
    "submission.waiting_ended": _waiting(EventKind.WAITING_ENDED),
    "summary.written": EventKind.SUMMARY_WRITTEN,
    "draft.copied": lambda entry: [  # a follow-up's carries its step
        Spec(
            EventKind.DRAFT_COPIED,
            measures={
                k: entry.details[k] for k in ("follow_up_id", "step") if k in (entry.details or {})
            },
        )
    ],
    "ask.item_received": EventKind.ASK_ITEM_RECEIVED,
    "flag.spotted": EventKind.FLAG_SPOTTED,
    "flag.decided": EventKind.FLAG_DECIDED,
    "fact.confirmed": EventKind.VALUE_CONFIRMED,
    "fact.overridden": EventKind.VALUE_CORRECTED,
    "fact.entered": EventKind.VALUE_CORRECTED,
    # Hand-off and after
    "outcome.recorded": _outcome,
    # Configuration
    "config.submitted": _measured(EventKind.VERSION_SUBMITTED, config_kind="kind"),
    "config.approved": _measured(EventKind.VERSION_APPROVED, config_kind="kind"),
    "config.loaded": lambda entry: [Spec(EventKind.TABLE_LOADED, measures={"table": "rules"})],
    "profitability.loaded": lambda entry: [
        Spec(EventKind.TABLE_LOADED, measures={"table": "profitability"})
    ],
    "class_table.loaded": lambda entry: [Spec(EventKind.TABLE_LOADED, measures={"table": "class"})],
    "factors.loaded": lambda entry: [Spec(EventKind.TABLE_LOADED, measures={"table": "factors"})],
}

# Actions that make no event: corrections of the record itself, configuration drafting,
# housekeeping, and steps whose event is the stage change they lead to.
NOT_EVENTS: frozenset[str] = frozenset(
    {
        # The underwriter agents (depth contract section 17, amendment point 5): a run is
        # a reading, decides nothing and makes no event.
        "agent.accepted",
        "agent.cancelled",
        "agent.defined",
        "agent.finding_hidden",
        "agent.finding_recorded",
        "agent.finding_shown",
        "agent.run_failed",
        "agent.run_finished",
        "agent.run_started",
        "agent.run_stopped_at_cap",
        "agent.settings_changed",
        "review.reserved",
        "export.authorized",
        "claim.excluded",
        "claim.included",
        "clearance.cleared_without_minimum",  # the stage change to cleared is the event
        "clearance.escalated",  # listed for revoking; the revocation counts
        "clearance.extended",  # a reply moved cleared_until
        "clearance.letter_effective",  # letters, a record of their own
        "clearance.letter_recorded",
        "clearance.letter_rejected",
        "clearance.letter_rescinded",
        "clearance.reply_after_lapse",  # a reply that could not take the insured back
        "clearance.settings_changed",  # configuration, logged
        "sanctions.resolved",  # a person's decision on an outside finding
        "sanctions.not_screened",  # OFAC's lists not held: nothing was screened
        "clearance.flag_withdrawn",
        "clearance.same_insured_confirmed",
        "clearance.same_insured_matched",
        "config.discarded",
        "config.drafted",
        "config.edited",
        "config.returned",
        "broker.added",  # the list of brokers, not a submission's
        "broker.removed",
        "delivery.failed",
        "delivery.processed",
        "delivery.rejected",
        "delivery.taken_in_again",
        "delivery.waiting",
        "document.classified",
        "document.extraction_failed",
        "email.attachment_opened",  # documents taken from an attached email, not received
        "email.deleted",
        "installation.initialised",
        "installation.enrolled",
        "installation.revoked",
        "installation.sealed",
        "installation.retention",
        "installation.reconciled",
        "email.read",
        "email.resolved",
        "feedback.given",
        "field.added",
        "field.changed",
        "field.rejected",
        "field.retired",
        "guide.ask_again",
        "guide.asked",
        "guide.asking_failed",
        "guide.drafted",
        "guide.drafting",
        "guide.drafting_failed",
        "guide.message",
        "guide.replied",
        "guide.reply_failed",
        "guide.uploaded",
        "handoff.endorsement_added",
        "handoff.endorsement_removed",
        "handoff.handed_off",  # the stage change to ready for rating is `completed`
        "outcome.line_premium_reported",  # a figure, not a milestone
        "outcome.line_premium_replaced",
        "outcome_import.loaded",  # each outcome it lands is its own event
        "outcome_import.row_settled",
        "outcome_import.row_dismissed",
        "handoff.recommended",
        "handoff.waiting",
        "ingestion.key_issued",
        "ingestion.key_revoked",
        "ingestion.sender_created",
        "outside_data.requested",
        "outside_data.asked",  # a request to the public sources; its answer is logged
        "outside_finding.hidden",
        "outside_finding.shown",
        "passage.decided",
        "flag.retired",  # a flag stops counting after a reading
        "playbook.read",  # each flag it spots is its own event
        "playbook.read_failed",
        "portfolio.target_removed",
        "portfolio.target_set",
        "draft.written",  # a draft is text to copy; copying it is the event
        "follow_up.prepared",  # likewise a follow-up, written by the tick
        "ask.item_not_needed",  # no longer missing, with nothing received
        "premises.position_cleared",  # a premises' address corrected
        "record.added",
        "record.removed",  # DP12: a correction of the record itself
        "record.restored",
        "rule.added",
        "rule.decided",
        "rule.edited",
        "rule.kept",
        "rule.removed",
        "rules.decided",
        "rules.evaluated",
        "submission.follow_up_failed",
        "submission.note_added",
        "submission.renewal_cleared",
        "submission.renewal_marked",
        "submission.unassigned",
        "submission.line_restored",  # undoes a drop; the score is the event
        "assignment.rules_changed",  # the manager's list, logged
        "replay.ran",  # a replay is never current and changes no score
        "assistant.started",  # the design assistant's draft, a copy
        "summary.not_written",
        "summary.stale",
        "triage.waiting",
        "view.deleted",
        "view.saved",
        # The depth contract's own actions.
        "clock.set",
        "suggestion.written",  # no longer written; old entries carry it
        "suggestion.kept",
        "suggestion.withdrawn",
        "suggestion.emailed",  # depth contract 22, SM4: a send's outcome, logged
        "suggestion.email_failed",
        "suggestion.email_not_set_up",
        "tick.settings_changed",
        "tick.switch_changed",  # depth contract 18: file status and follow-ups, logged
    }
)

_ACTORS = {
    ActorType.USER: EventActor.PERSON,
    ActorType.SYSTEM: EventActor.SYSTEM,
    ActorType.MODEL: EventActor.MODEL,
}


def specs_for(entry: ActivityEvent) -> list[Spec]:
    """The events an activity entry makes; none for an action that makes none."""
    mapping = MAPPED.get(entry.action)
    if mapping is None:
        return []
    if isinstance(mapping, EventKind):
        return [Spec(mapping)]
    return mapping(entry)


def write_for(db: Session, entry: ActivityEvent) -> list[Event]:
    """Write the events `entry` makes, in the caller's transaction."""
    written = []
    for spec in specs_for(entry):
        allowed = MEASURES.get(spec.kind, ())
        event = Event(
            organisation_id=entry.organisation_id,
            kind=spec.kind,
            occurred_at=spec.occurred_at or entry.occurred_at,
            submission_id=entry.submission_id,
            actor_type=spec.actor or _ACTORS[entry.actor_type],
            actor_user_id=entry.actor_user_id,
            stage_from=spec.stage_from,
            stage_to=spec.stage_to,
            subject_type=spec.subject_type or entry.subject_type,
            subject_id=spec.subject_id or entry.subject_id,
            measures={k: v for k, v in spec.measures.items() if k in allowed},
            line=spec.line,
            activity_event_id=entry.id,
        )
        db.add(event)
        written.append(event)
    return written


def file_opened(
    db: Session, *, organisation_id: uuid.UUID, submission_id: uuid.UUID, user_id: uuid.UUID
) -> Event:
    """A person opened a submission file (DP4). No activity entry, and the file's
    version does not move: opening changes nothing in it."""
    event = Event(
        organisation_id=organisation_id,
        kind=EventKind.FILE_OPENED,
        occurred_at=datetime.now(UTC),
        submission_id=submission_id,
        actor_type=EventActor.PERSON,
        actor_user_id=user_id,
        subject_type="submission",
        subject_id=submission_id,
        measures={},
    )
    db.add(event)
    return event
