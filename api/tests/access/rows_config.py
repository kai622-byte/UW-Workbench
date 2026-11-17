"""Who may do what: the CUO view, versions, approval and added fields (`m2b-rules`)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

READERS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
}
EDITORS = {R.CONFIGURATION_OWNER}
APPROVERS = {R.CONFIGURATION_APPROVER}

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/config", P.CONFIG_READ, READERS),
    ("GET", "/api/config/versions", P.CONFIG_READ, READERS),
    ("POST", "/api/config/versions/load", P.CONFIG_EDIT, EDITORS),
    ("GET", "/api/config/versions/{version_id}", P.CONFIG_READ, READERS),
    ("GET", "/api/config/versions/{version_id}/mapping", P.CONFIG_READ, READERS),
    ("POST", "/api/config/versions/{version_id}/discard", P.CONFIG_EDIT, EDITORS),
    ("GET", "/api/config/versions/{version_id}/rules", P.CONFIG_READ, READERS),
    ("POST", "/api/config/versions/{version_id}/rules", P.CONFIG_EDIT, EDITORS),
    ("PUT", "/api/config/rules/{rule_id}", P.CONFIG_EDIT, EDITORS),
    ("DELETE", "/api/config/rules/{rule_id}", P.CONFIG_EDIT, EDITORS),
    ("POST", "/api/config/rules/{rule_id}/decision", P.CONFIG_EDIT, EDITORS),
    ("POST", "/api/config/versions/{version_id}/decide-all", P.CONFIG_EDIT, EDITORS),
    ("GET", "/api/config/versions/{version_id}/notes", P.CONFIG_READ, READERS),
    ("POST", "/api/config/notes/{note_id}/decision", P.CONFIG_EDIT, EDITORS),
    ("GET", "/api/config/catalogue", P.CONFIG_READ, READERS),
    ("POST", "/api/config/versions/{version_id}/submit", P.CONFIG_EDIT, EDITORS),
    ("POST", "/api/config/versions/{version_id}/approve", P.CONFIG_APPROVE, APPROVERS),
    ("POST", "/api/config/versions/{version_id}/return", P.CONFIG_APPROVE, APPROVERS),
    # Everyone who reads the view sees what waits; only the approver decides (screens 9).
    ("GET", "/api/config/approvals", P.CONFIG_READ, READERS),
    ("GET", "/api/config/fields", P.CONFIG_READ, READERS),
    ("POST", "/api/config/fields", P.CONFIG_EDIT, EDITORS),
    ("PUT", "/api/config/fields/{field_id}", P.CONFIG_EDIT, EDITORS),
    ("POST", "/api/config/fields/{field_id}/retire", P.CONFIG_EDIT, EDITORS),
]
