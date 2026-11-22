"""Who may do what: property, its insured values, construction, premises and the hazard
and crime grades (`m2i-property`). Premises and buildings added, removed and restored
by hand are the shared rows' (`rows_records.py`)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
READ = P.SUBMISSION_READ
REQUESTERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
PROPERTY = "/api/submissions/{submission_id}/property"

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", f"{PROPERTY}/values", READ, EVERYONE),
    ("GET", f"{PROPERTY}/construction", READ, EVERYONE),
    ("GET", f"{PROPERTY}/premises", READ, EVERYONE),
    ("GET", f"{PROPERTY}/grades", READ, EVERYONE),
    (
        "POST",
        f"{PROPERTY}/grades",
        P.OUTSIDE_DATA_REQUEST,
        REQUESTERS,
        ("request_location_grades", True),
    ),
]
