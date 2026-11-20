"""Who may do what: triage, its decisions, re-scoring, the score settings and the
profitability table (`m2c-triage`)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
READ = P.SUBMISSION_READ
DECIDE = {R.UNDERWRITER, R.UNDERWRITING_MANAGER}
MANAGER_OR_OWNER = {R.UNDERWRITING_MANAGER, R.CONFIGURATION_OWNER}
REVIEWERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
CONFIG_READERS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
}
OWNER = {R.CONFIGURATION_OWNER}
SUBMISSION = "/api/submissions/{submission_id}"

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", f"{SUBMISSION}/triage", READ, EVERYONE),
    (
        "POST",
        f"{SUBMISSION}/triage/move-to-review",
        P.TRIAGE_DECIDE,
        DECIDE,
        ("move_to_review", True),
    ),
    (
        "POST",
        f"{SUBMISSION}/triage/send-on",
        P.TRIAGE_SEND_ON,
        MANAGER_OR_OWNER,
        ("send_on_to_review", True),
    ),
    ("POST", f"{SUBMISSION}/triage/decline", P.TRIAGE_DECIDE, DECIDE, ("decline", True)),
    ("POST", f"{SUBMISSION}/withdraw", P.TRIAGE_DECIDE, DECIDE, ("withdraw", True)),
    (
        "POST",
        f"{SUBMISSION}/triage/rescore",
        P.TRIAGE_RESCORE,
        MANAGER_OR_OWNER,
        ("rescore", False),
    ),
    ("POST", f"{SUBMISSION}/values", P.FACT_REVIEW, REVIEWERS, ("enter_value", True)),
    ("POST", f"{SUBMISSION}/triage/drop-line", P.TRIAGE_DECIDE, DECIDE, ("drop_line", True)),
    (
        "POST",
        f"{SUBMISSION}/triage/restore-line",
        P.TRIAGE_DECIDE,
        DECIDE,
        ("restore_line", True),
    ),
    ("POST", "/api/triage/rescore", P.TRIAGE_RESCORE, MANAGER_OR_OWNER),
    ("GET", "/api/triage/hit-ratios", P.CONFIG_READ, CONFIG_READERS),
    ("GET", "/api/triage/assignment-rules", P.CONFIG_READ, CONFIG_READERS),
    ("PUT", "/api/triage/assignment-rules", P.ASSIGNMENT_MANAGE, {R.UNDERWRITING_MANAGER}),
    ("GET", "/api/triage/likelihood-models", P.CONFIG_READ, CONFIG_READERS),
    ("POST", "/api/triage/likelihood-models", P.CONFIG_EDIT, OWNER),
    ("GET", "/api/triage/replays", P.CONFIG_READ, CONFIG_READERS),
    ("POST", "/api/triage/replays", P.CONFIG_EDIT, OWNER),
    ("GET", "/api/triage/replays/{run_id}", P.CONFIG_READ, CONFIG_READERS),
    ("GET", "/api/triage/calibration-memo", P.CONFIG_READ, CONFIG_READERS),
    ("GET", "/api/triage/assistant", P.CONFIG_READ, CONFIG_READERS),
    (
        "POST",
        "/api/triage/assistant",
        (P.CONFIG_EDIT, P.CONFIG_APPROVE),
        {R.CONFIGURATION_OWNER, R.CONFIGURATION_APPROVER},
    ),
    (
        "POST",
        "/api/triage/assistant/messages",
        (P.CONFIG_EDIT, P.CONFIG_APPROVE),
        {R.CONFIGURATION_OWNER, R.CONFIGURATION_APPROVER},
    ),
    ("GET", "/api/triage/industry-types", READ, EVERYONE),
    ("GET", "/api/brokers/{broker_id}/hit-ratio", READ, EVERYONE),
    ("GET", "/api/triage/settings", P.CONFIG_READ, CONFIG_READERS),
    ("POST", "/api/triage/settings", P.CONFIG_EDIT, OWNER),
    ("PUT", "/api/triage/settings/{version_id}", P.CONFIG_EDIT, OWNER),
    ("GET", "/api/triage/profitability", P.CONFIG_READ, CONFIG_READERS),
    ("GET", "/api/triage/profitability/loads", P.CONFIG_READ, CONFIG_READERS),
    ("POST", "/api/triage/profitability", P.CONFIG_EDIT, OWNER),
]
