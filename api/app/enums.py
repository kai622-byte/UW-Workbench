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
    PRICED = "priced"
    QUOTED = "quoted"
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


class AuthorityKind(StrEnum):
    MAX_TOTAL_INSURED_VALUE = "max_total_insured_value"
    MAX_LIABILITY_LIMIT = "max_liability_limit"
    MAX_PREMIUM = "max_premium"


class ActorType(StrEnum):
    USER = "user"
    SYSTEM = "system"  # deterministic code: pipeline stages, rules, seeding
    MODEL = "model"  # a language model; details carry model and prompt version
