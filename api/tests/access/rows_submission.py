"""Who may do what: the work queue and what can be done to a submission at any stage."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
WORKERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
READ = P.SUBMISSION_READ

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/submissions", READ, EVERYONE),
    ("GET", "/api/submissions/queue", READ, EVERYONE),
    ("GET", "/api/submissions/needs-you", P.SUBMISSION_CLAIM, {R.UNDERWRITER}),
    ("GET", "/api/submissions/filters", READ, EVERYONE),
    ("GET", "/api/submissions/tabs", READ, EVERYONE),
    ("GET", "/api/submissions/{submission_id}", READ, EVERYONE),
    ("GET", "/api/submissions/{submission_id}/overview", READ, EVERYONE),
    ("GET", "/api/submissions/{submission_id}/activity", READ, EVERYONE),
    (
        "POST",
        "/api/submissions/{submission_id}/assign",
        P.SUBMISSION_ASSIGN,
        {R.UNDERWRITING_MANAGER, R.CONFIGURATION_OWNER},
        ("assign", False),
    ),
    (
        "POST",
        "/api/submissions/{submission_id}/claim",
        P.SUBMISSION_CLAIM,
        {R.UNDERWRITER},
        ("claim", True),
    ),
    (
        "POST",
        "/api/submissions/{submission_id}/notes",
        P.SUBMISSION_NOTE,
        WORKERS | {R.CONFIGURATION_OWNER},
        ("add_note", True),
    ),
]
