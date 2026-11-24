"""Who may do what: a submission's key figures (`m5m-key-figures`, depth contract 19)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/submissions/{submission_id}/key-figures", P.SUBMISSION_READ, EVERYONE),
]
