"""Who may do what: follow-ups to a broker's contact and the tick's numbers (lane
`m5j-brief`; depth contract 15), and the switch for file status and follow-ups (depth
contract 18): read by every signed-in person, changed under `config:edit`. A follow-up
is read and copied only by the person it was written for (`test_followups.py` checks
that; the permission here is the gate)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

NOTERS = {
    R.UNDERWRITER,
    R.UNDERWRITING_ASSISTANT,
    R.UNDERWRITING_MANAGER,
    R.CONFIGURATION_OWNER,
}
READERS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
}
EDITORS = {R.CONFIGURATION_OWNER}

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/follow-ups", P.SUBMISSION_NOTE, NOTERS),
    ("GET", "/api/follow-ups/{follow_up_id}", P.SUBMISSION_NOTE, NOTERS),
    ("POST", "/api/follow-ups/{follow_up_id}/copied", P.SUBMISSION_NOTE, NOTERS),
    ("GET", "/api/submissions/{submission_id}/follow-up", P.SUBMISSION_NOTE, NOTERS),
    ("GET", "/api/tick/settings", P.CONFIG_READ, READERS),
    ("PUT", "/api/tick/settings", P.CONFIG_EDIT, EDITORS),
    ("GET", "/api/tick/switch", "signed in"),
    ("PUT", "/api/tick/switch", P.CONFIG_EDIT, EDITORS),
]
