"""Who may do what: risk analysis, its loss history, findings, waiting on the broker,
outside data and the summary (`m2d-risk`)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
READ = P.SUBMISSION_READ
REVIEWERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
NOTERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER, R.CONFIGURATION_OWNER}
SUBMISSION = "/api/submissions/{submission_id}"
CONFIG_READERS = {
    R.UNDERWRITING_MANAGER, R.PRICING_ACTUARY, R.CONFIGURATION_OWNER, R.CONFIGURATION_APPROVER,
}  # fmt: skip

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", f"{SUBMISSION}/losses", READ, EVERYONE),
    (
        "POST",
        f"{SUBMISSION}/claims/{{loss_id}}/exclude",
        P.FACT_REVIEW,
        REVIEWERS,
        ("exclude_claim", True),
    ),
    (
        "POST",
        f"{SUBMISSION}/claims",
        P.FACT_REVIEW,
        REVIEWERS,
        ("add_claim", True),
    ),
    ("GET", f"{SUBMISSION}/findings", READ, EVERYONE),
    # m5d-risk: who the file waits on, the prepared ask and drafts to copy
    ("GET", f"{SUBMISSION}/waiting-on", READ, EVERYONE),
    ("POST", f"{SUBMISSION}/waiting-on", P.SUBMISSION_NOTE, NOTERS, ("set_waiting_on", True)),
    ("POST", f"{SUBMISSION}/waiting-on/clear", P.SUBMISSION_NOTE, NOTERS, ("set_waiting_on", True)),
    ("GET", f"{SUBMISSION}/ask", READ, EVERYONE),
    (
        "POST",
        f"{SUBMISSION}/ask/{{item_id}}/received",
        P.SUBMISSION_NOTE,
        NOTERS,
        ("copy_draft", True),
    ),
    ("GET", f"{SUBMISSION}/drafts", READ, EVERYONE),
    ("POST", f"{SUBMISSION}/drafts", P.SUBMISSION_NOTE, NOTERS, ("copy_draft", True)),
    (
        "POST",
        f"{SUBMISSION}/drafts/{{draft_id}}/copy",
        P.SUBMISSION_NOTE,
        NOTERS,
        ("copy_draft", True),
    ),
    ("GET", f"{SUBMISSION}/outside/workplace-safety", READ, EVERYONE),
    (
        "POST",
        f"{SUBMISSION}/outside/workplace-safety",
        P.OUTSIDE_DATA_REQUEST,
        REVIEWERS,
        ("request_outside_data", True),
    ),
    (
        "POST",
        f"{SUBMISSION}/outside/findings/{{finding_id}}/hide",
        P.OUTSIDE_DATA_REQUEST,
        REVIEWERS,
        ("hide_finding", True),
    ),
    ("GET", f"{SUBMISSION}/summary", READ, EVERYONE),
    (
        "POST",
        f"{SUBMISSION}/summary",
        P.SUMMARY_WRITE,
        REVIEWERS,
        ("write_summary", True),
    ),
    # m5d-risk: exposure, named insureds, class tables and the factor table
    ("GET", f"{SUBMISSION}/exposure", READ, EVERYONE),
    ("GET", f"{SUBMISSION}/losses/developed", READ, EVERYONE),
    ("GET", f"{SUBMISSION}/named-insureds", READ, EVERYONE),
    ("GET", "/api/risk/class-tables", P.CONFIG_READ, CONFIG_READERS),
    ("GET", "/api/risk/class-tables/{table_id}", P.CONFIG_READ, CONFIG_READERS),
    ("POST", "/api/risk/class-tables", P.CONFIG_EDIT, {R.CONFIGURATION_OWNER}),
    ("GET", "/api/risk/factors", READ, EVERYONE),
    ("POST", "/api/risk/factors", P.FACTORS_LOAD, {R.PRICING_ACTUARY}),
]
