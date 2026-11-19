"""Who may do what: the settable date, the brief, a file opened and its events
(depth contract, Part 1)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
READERS = set(R) - {R.TECHNICAL_LEAD}
OPERATIONS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
}

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/clock", "signed in"),
    ("POST", "/api/clock", P.CLOCK_SET, {R.ADMINISTRATOR}),
    ("GET", "/api/brief", "signed in"),
    ("GET", "/api/brief/{for_date}", "signed in"),
    ("POST", "/api/brief/{for_date}/opened", "signed in"),
    ("POST", "/api/submissions/{submission_id}/opened", P.SUBMISSION_READ, READERS),
    ("GET", "/api/submissions/{submission_id}/events", P.OPERATIONS_READ, OPERATIONS),
]
