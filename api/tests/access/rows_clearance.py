"""Who may do what: clearance, its flags and the renewal mark."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

EVERYONE = set(R)
WORKERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
READ = P.SUBMISSION_READ

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/clearance", READ, EVERYONE),
    ("GET", "/api/submissions/{submission_id}/clearance", READ, EVERYONE),
    ("GET", "/api/submissions/{submission_id}/renewal", READ, EVERYONE),
    (
        "POST",
        "/api/submissions/{submission_id}/clearance/{finding_id}/resolve",
        P.CLEARANCE_RESOLVE,
        WORKERS,
        ("resolve_clearance", True),
    ),
    (
        "PUT",
        "/api/submissions/{submission_id}/renewal",
        P.CLEARANCE_RESOLVE,
        WORKERS,
        ("set_renewal", True),
    ),
]
