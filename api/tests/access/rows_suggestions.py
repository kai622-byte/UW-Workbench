"""Who may do what: suggestions about the workbench (depth contract DP21)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

EVERYONE = set(R)
READERS = {R.CONFIGURATION_OWNER, R.CONFIGURATION_APPROVER, R.TECHNICAL_LEAD}

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("POST", "/api/suggestions", P.SUGGESTION_GIVE, EVERYONE),
    ("POST", "/api/suggestions/{suggestion_id}/keep", P.SUGGESTION_GIVE, EVERYONE),
    ("POST", "/api/suggestions/{suggestion_id}/withdraw", P.SUGGESTION_GIVE, EVERYONE),
    ("GET", "/api/suggestions/mine", P.SUGGESTION_GIVE, EVERYONE),
    ("GET", "/api/suggestions", P.SUGGESTION_READ, READERS),
]
