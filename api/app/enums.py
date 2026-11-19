"""Fixed vocabularies. Stored as text with CHECK constraints, not native enums,
so adding a value is an ordinary migration."""

from enum import StrEnum


class RoleKey(StrEnum):
    UNDERWRITER = "underwriter"
    UNDERWRITING_ASSISTANT = "underwriting_assistant"
    UNDERWRITING_MANAGER = "underwriting_manager"
    PRICING_ACTUARY = "pricing_actuary"
    ADMINISTRATOR = "administrator"
    # Keys name what the role does; its title is data on the role record (contract C4).
    CONFIGURATION_OWNER = "configuration_owner"  # titled "Chief underwriting officer" at home
    CONFIGURATION_APPROVER = "configuration_approver"  # "Head of the profit centre"
    # Builds and maintains the workbench: reads suggestions and feedback, no submission
    # (depth contract section 2). Titled "Technical lead" at home.
    TECHNICAL_LEAD = "technical_lead"


class Line(StrEnum):
    GENERAL_LIABILITY = "general_liability"
    COMMERCIAL_AUTO = "commercial_auto"
    WORKERS_COMPENSATION = "workers_compensation"
    EXCESS = "excess"
    PROPERTY = "property"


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
    DELIVERY = "delivery"  # an outside ingestion product delivered it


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


class Palette(StrEnum):
    """The colours a person chooses (plan M1b): monochrome, or Ciel. Saved on the account."""

    MONOCHROME = "monochrome"
    CIEL = "ciel"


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


# -- the whole-path contract (docs/contracts/whole-path.md, section 4) ------------------


class VehicleType(StrEnum):
    TRUCKS_TRACTORS_TRAILERS = "trucks_tractors_trailers"
    PRIVATE_PASSENGER = "private_passenger"
    PUBLIC = "public"
    SPECIAL = "special"
    DEALERS_GARAGES = "dealers_garages"


class TruckSize(StrEnum):
    LIGHT = "light"
    MEDIUM = "medium"
    HEAVY = "heavy"
    EXTRA_HEAVY = "extra_heavy"


class RadiusBand(StrEnum):
    LOCAL = "local"
    INTERMEDIATE = "intermediate"
    LONG_DISTANCE = "long_distance"


class ConfigKind(StrEnum):
    """What a version holds. Each kind is approved on its own (contract C3)."""

    APPETITE_RULES = "appetite_rules"
    ENDORSEMENT_RULES = "endorsement_rules"
    SCORE_SETTINGS = "score_settings"


class VersionStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"  # the current one of its kind
    SUPERSEDED = "superseded"
    DISCARDED = "discarded"


class VersionOrigin(StrEnum):
    UPLOAD = "upload"
    RULES_FILE = "rules_file"
    MANUAL = "manual"
    SEED = "seed"


class ApprovalDecision(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    RETURNED = "returned"


class PassageKind(StrEnum):
    SENTENCE = "sentence"
    LIST_ITEM = "list_item"
    TABLE_CELL = "table_cell"
    HEADING = "heading"


class PassageDisposition(StrEnum):
    UNDECIDED = "undecided"
    NO_RULE_NEEDED = "no_rule_needed"


class RuleSubject(StrEnum):
    """The kind of record a rule applies to (contract section 4.4)."""

    SUBMISSION = "submission"
    LINE = "line"
    VEHICLE_GROUP = "vehicle_group"
    LIABILITY_EXPOSURE = "liability_exposure"
    LOCATION = "location"
    BUILDING = "building"
    CLAIM = "claim"


class RuleOutcome(StrEnum):
    DECLINE = "decline"  # suggests declining; never declines (contract C6)
    FLAG = "flag"
    PREFER = "prefer"
    COMMENT = "comment"
    RECOMMEND = "recommend"  # an endorsement rule: recommend one endorsement


class RuleOrigin(StrEnum):
    DRAFTED = "drafted"
    CLARIFIED = "clarified"
    LOADED = "loaded"
    MANUAL = "manual"
    CARRIED = "carried"


class Decision(StrEnum):
    UNDECIDED = "undecided"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class MessageAuthor(StrEnum):
    MODEL = "model"
    USER = "user"


class CustomFieldType(StrEnum):
    TEXT = "text"
    NUMBER = "number"
    MONEY = "money"
    YES_NO = "yes_no"
    DATE = "date"
    CHOICE = "choice"


class CustomFieldScope(StrEnum):
    SUBMISSION = "submission"
    LINE = "line"


class CustomFieldStatus(StrEnum):
    PROPOSED = "proposed"
    ACTIVE = "active"
    RETIRED = "retired"


class CustomFieldOrigin(StrEnum):
    MANUAL = "manual"
    MODEL = "model"


class EvaluationKind(StrEnum):
    APPETITE_RULES = "appetite_rules"
    ENDORSEMENT_RULES = "endorsement_rules"


class EvaluationTrigger(StrEnum):
    TRIAGE = "triage"
    FACT_CHANGED = "fact_changed"
    RESCORE = "rescore"
    REVIEW_STARTED = "review_started"


class RuleResultKind(StrEnum):
    FIRED = "fired"
    DID_NOT_FIRE = "did_not_fire"
    COULD_NOT_EVALUATE = "could_not_evaluate"
    NOT_APPLICABLE = "not_applicable"


class ScoreState(StrEnum):
    SCORED = "scored"
    NEEDS_INFORMATION = "needs_information"
    DECLINE_SUGGESTED = "decline_suggested"


class Tier(StrEnum):
    """What the rules that fired say about a submission or a line (contract P22)."""

    ATTRACTIVE = "attractive"
    CAUTION = "caution"
    ADVERSE = "adverse"
    NONE = "none"


class ClearanceKind(StrEnum):
    SAME_INSURED = "same_insured"
    DUPLICATE = "duplicate"
    COMPETING_BROKER = "competing_broker"


class FindingStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"


class ClearanceResolution(StrEnum):
    SAME_INSURED = "same_insured"
    NOT_THE_SAME = "not_the_same"
    CARRY_ON = "carry_on"
    BLOCKED_AS_DUPLICATE = "blocked_as_duplicate"
    THIS_ONE_PROCEEDS = "this_one_proceeds"
    THE_OTHER_PROCEEDS = "the_other_proceeds"


class LinkRelation(StrEnum):
    SAME_INSURED = "same_insured"


class OutcomeKind(StrEnum):
    QUOTED = "quoted"
    BOUND = "bound"
    LOST = "lost"
    WITHDRAWN = "withdrawn"


class OutcomeSource(StrEnum):
    PERSON = "person"
    IMPORT = "import"
    SYNTHETIC_HISTORY = "synthetic_history"


class OutsideSource(StrEnum):
    WORKPLACE_SAFETY = "workplace_safety"
    LOCATION_GRADES = "location_grades"


class OutsideStatus(StrEnum):
    RETURNED = "returned"
    NO_MATCH = "no_match"
    FAILED = "failed"


class GradeKind(StrEnum):
    HAZARD = "hazard"
    CRIME = "crime"


class GradeSubject(StrEnum):
    FLOOD = "flood"
    HAIL = "hail"
    LIGHTNING = "lightning"
    TORNADO = "tornado"
    STORM_SURGE = "storm_surge"
    EARTHQUAKE = "earthquake"
    BURGLARY = "burglary"
    THEFT = "theft"
    VANDALISM = "vandalism"


class Grade(StrEnum):
    VERY_LOW = "very_low"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    VERY_HIGH = "very_high"


class DeliveryStatus(StrEnum):
    RECEIVED = "received"
    PROCESSED = "processed"
    REJECTED = "rejected"
    FAILED = "failed"


class TargetDimension(StrEnum):
    LINE = "line"
    INDUSTRY_TYPE = "industry_type"
    STATE = "state"


class TargetMeasure(StrEnum):
    SUBMISSIONS = "submissions"
    BOUND = "bound"


class FeedbackSubject(StrEnum):
    SCORE = "score"
    SUMMARY = "summary"
    FINDING = "finding"


class Verdict(StrEnum):
    UP = "up"
    DOWN = "down"


class DecisionKind(StrEnum):
    """A completed decision whose facts are watched (contract P19)."""

    CLEARANCE = "clearance"
    TRIAGE = "triage"
    ENDORSEMENT_SELECTION = "endorsement_selection"
    HAND_OFF = "hand_off"


class EventKind(StrEnum):
    """One thing that happened, counted for operations analysis (depth contract section 5).
    Written only by `app.activity.record` (and the file-opened route) through `app.events`."""

    # Arriving
    EMAIL_RECEIVED = "email_received"
    DELIVERY_RECEIVED = "delivery_received"
    DOCUMENT_RECEIVED = "document_received"
    DOCUMENT_READ = "document_read"
    SUBMISSION_OPENED = "submission_opened"  # the record made
    EXTRACTED = "extracted"
    # Clearance
    CLEARANCE_FLAG_OPENED = "clearance_flag_opened"
    CLEARANCE_FLAG_RESOLVED = "clearance_flag_resolved"
    CLEARED = "cleared"
    CLEARANCE_LAPSED = "clearance_lapsed"
    CLEARANCE_REVOKED = "clearance_revoked"
    SANCTIONS_SCREENED = "sanctions_screened"
    # Triage
    TRIAGED = "triaged"
    SCORED = "scored"
    ASSIGNED = "assigned"
    LINE_DROPPED = "line_dropped"
    MOVED_TO_REVIEW = "moved_to_review"
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"
    BLOCKED = "blocked"
    # Review
    WAITING_STARTED = "waiting_started"
    WAITING_ENDED = "waiting_ended"
    DRAFT_COPIED = "draft_copied"
    ASK_ITEM_RECEIVED = "ask_item_received"
    SUMMARY_WRITTEN = "summary_written"
    VALUE_CONFIRMED = "value_confirmed"
    VALUE_CORRECTED = "value_corrected"
    FLAG_SPOTTED = "flag_spotted"
    FLAG_DECIDED = "flag_decided"
    # Hand-off and after
    COMPLETED = "completed"  # handed off ready for rating (DP1)
    INDICATED = "indicated"
    QUOTED = "quoted"
    BOUND = "bound"
    LOST = "lost"
    # People
    FILE_OPENED = "file_opened"  # DP4
    # Configuration
    VERSION_SUBMITTED = "version_submitted"
    VERSION_APPROVED = "version_approved"
    TABLE_LOADED = "table_loaded"


class EventActor(StrEnum):
    PERSON = "person"
    SYSTEM = "system"
    MODEL = "model"
    IMPORT = "import"


class WaitingParty(StrEnum):
    """Who a submission waits on (depth contract 4.2, `waiting_on`)."""

    BROKER = "broker"
    UNDERWRITER = "underwriter"
    MANAGER = "manager"
    CONFIGURATION_OWNER = "configuration_owner"
    OUTSIDE_SOURCE = "outside_source"


class WaitingEndedBy(StrEnum):
    REPLY = "reply"
    DELIVERY = "delivery"
    PERSON = "person"
    TICK = "tick"


class TickStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"  # at least one job failed; the others still ran


class SuggestionStatus(StrEnum):
    DRAFTED = "drafted"  # written, wording not yet confirmed by the person
    KEPT = "kept"  # the person confirmed the wording
    WITHDRAWN = "withdrawn"


class SuggestionSubject(StrEnum):
    """What a suggestion is about: the fixed list the restating model picks one from."""

    WORDING = "wording"
    LAYOUT = "layout"
    DATA = "data"
    RULES_AND_SCORES = "rules_and_scores"
    NEW_FEATURE = "new_feature"
    FAULT = "fault"
    OTHER = "other"
