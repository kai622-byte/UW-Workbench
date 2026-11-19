"""Who may do what: feedback on scores, summaries and findings (contract P25, P30)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

GIVERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER, R.CONFIGURATION_OWNER}
READERS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
    R.TECHNICAL_LEAD,
}

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("PUT", "/api/feedback", P.FEEDBACK_GIVE, GIVERS),
    # Either permission opens it (depth contract section 2).
    ("GET", "/api/feedback", (P.CONFIG_READ, P.FEEDBACK_READ), READERS),
]
