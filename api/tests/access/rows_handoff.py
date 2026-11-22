"""Who may do what: the hand-off, its endorsements and outcomes, the endorsement
catalogue and the endorsement rules grid (`m2e-handoff`), and the outcome import
(`m5e-handoff`)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
READ = P.SUBMISSION_READ
DECIDE = {R.UNDERWRITER, R.UNDERWRITING_MANAGER}
RECORD = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
CONFIG_READERS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
}
IMPORTERS = {R.UNDERWRITING_MANAGER, R.CONFIGURATION_OWNER}
SUBMISSION = "/api/submissions/{submission_id}"
IMPORT = "/api/outcome-imports/{import_id}"

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", f"{SUBMISSION}/handoff", READ, EVERYONE),
    (
        "POST",
        f"{SUBMISSION}/endorsements",
        P.HANDOFF_DECIDE,
        DECIDE,
        ("adjust_endorsements", True),
    ),
    ("POST", f"{SUBMISSION}/endorsements/run-again", P.HANDOFF_DECIDE, DECIDE),
    ("POST", f"{SUBMISSION}/hand-off", P.HANDOFF_DECIDE, DECIDE, ("hand_off", True)),
    ("POST", f"{SUBMISSION}/outcomes", P.OUTCOME_RECORD, RECORD, ("record_outcome", True)),
    ("GET", "/api/handoff/endorsements", READ, EVERYONE),
    ("GET", "/api/handoff/endorsement-rules", P.CONFIG_READ, CONFIG_READERS),
    ("GET", "/api/outcome-imports", P.OUTCOME_IMPORT, IMPORTERS),
    ("POST", "/api/outcome-imports", P.OUTCOME_IMPORT, IMPORTERS),
    ("GET", IMPORT, P.OUTCOME_IMPORT, IMPORTERS),
    ("POST", f"{IMPORT}/rows/{{line}}/settle", P.OUTCOME_IMPORT, IMPORTERS),
    ("POST", f"{IMPORT}/rows/{{line}}/dismiss", P.OUTCOME_IMPORT, IMPORTERS),
]
