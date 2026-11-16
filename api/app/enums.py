"""Fixed vocabularies. Stored as text with CHECK constraints, not native enums,
so adding a value is an ordinary migration."""

from enum import StrEnum


class RoleKey(StrEnum):
    UNDERWRITER = "underwriter"
    UNDERWRITING_ASSISTANT = "underwriting_assistant"
    UNDERWRITING_MANAGER = "underwriting_manager"
    PRICING_ACTUARY = "pricing_actuary"
    ADMINISTRATOR = "administrator"


class Line(StrEnum):
    PROPERTY = "property"
    GENERAL_LIABILITY = "general_liability"


class Stage(StrEnum):
    RECEIVED = "received"
    EXTRACTED = "extracted"
    CLEARED = "cleared"
    TRIAGED = "triaged"
    IN_REVIEW = "in_review"
    # The workbench's last stage: handed off to be rated in the existing system.
    READY_FOR_RATING = "ready_for_rating"
    BOUND = "bound"
    # Endings
    BLOCKED = "blocked"
    DECLINED = "declined"
    LOST = "lost"
    WITHDRAWN = "withdrawn"


class DocumentType(StrEnum):
    BROKER_EMAIL = "broker_email"
    APPLICATION = "application"
    STATEMENT_OF_VALUES = "statement_of_values"
    LOSS_RUN = "loss_run"
    OTHER = "other"
    UNKNOWN = "unknown"


class FactSource(StrEnum):
    DOCUMENT = "document"  # a page and verbatim quote in a stored document
    PROVIDER = "provider"  # a data provider or connector
    USER = "user"  # a person keyed or corrected it


class FactStatus(StrEnum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    OVERRIDDEN = "overridden"


class ConstructionType(StrEnum):
    FRAME = "frame"
    JOISTED_MASONRY = "joisted_masonry"
    NON_COMBUSTIBLE = "non_combustible"
    MASONRY_NON_COMBUSTIBLE = "masonry_non_combustible"
    MODIFIED_FIRE_RESISTIVE = "modified_fire_resistive"
    FIRE_RESISTIVE = "fire_resistive"


class ExposureBasis(StrEnum):
    PAYROLL = "payroll"
    SALES = "sales"
    AREA = "area"


class LossStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    REOPENED = "reopened"


class EmailSource(StrEnum):
    UPLOAD = "upload"  # a person uploaded the .eml
    MAILBOX = "mailbox"  # fetched by mailbox polling


class EmailKind(StrEnum):
    NEW_SUBMISSION = "new_submission"
    FOLLOW_UP = "follow_up"
    UNRELATED = "unrelated"
    UNKNOWN = "unknown"  # not read yet, or the reading was not sure


class EmailStatus(StrEnum):
    RECEIVED = "received"  # stored, not yet worked
    PROCESSED = "processed"
    NEEDS_REVIEW = "needs_review"  # in the intake queue, waiting for a person
    UNRELATED = "unrelated"
    FAILED = "failed"


class EmailLinkRole(StrEnum):
    ORIGIN = "origin"  # the email that started the submission
    FOLLOW_UP = "follow_up"


class ExtractionSlot(StrEnum):
    """The two places an extraction provider plugs in (plan section 9a)."""

    SUBMISSION_DOCUMENTS = "submission_documents"
    LOSS_RUNS = "loss_runs"


class RunStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"  # the provider could not run, e.g. no model configured


class Evidence(StrEnum):
    VERIFIED = "verified"  # the quoted text is on the stated page or cell
    NOT_FOUND = "not_found"  # a page or cell and quote were given, and do not match
    UNEVIDENCED = "unevidenced"  # the provider gave no page, cell or quote


class AuthorityKind(StrEnum):
    MAX_TOTAL_INSURED_VALUE = "max_total_insured_value"
    MAX_LIABILITY_LIMIT = "max_liability_limit"
    MAX_PREMIUM = "max_premium"


class ActorType(StrEnum):
    USER = "user"
    SYSTEM = "system"  # deterministic code: pipeline stages, rules, seeding
    MODEL = "model"  # a language model; details carry model and prompt version


class Theme(StrEnum):
    """How a person wants the screens shown. Saved on their account."""

    LIGHT = "light"
    DARK = "dark"
    DEVICE = "device"  # match the light or dark setting of the device in use


class QueueTab(StrEnum):
    """The work queue's tabs (contract decision P24). Each groups stages, except
    "waiting", which holds open submissions marked as waiting on the broker."""

    ARRIVING = "arriving"
    TO_WORK = "to_work"
    IN_REVIEW = "in_review"
    WAITING = "waiting"
    READY_FOR_RATING = "ready_for_rating"
    BOUND = "bound"
    CLOSED = "closed"


class ViewScreen(StrEnum):
    """The screens whose tables a person can save named views of (`saved_view`)."""

    QUEUE = "queue"
    CLEARANCE = "clearance"
    RULES = "rules"
    LOSS_RUNS = "loss_runs"
    PREMISES = "premises"
    PORTFOLIO = "portfolio"
    DELIVERIES = "deliveries"
