"""Who may do what: the appetite guide, uploaded and walked through (`m2h-appetite-upload`)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

READERS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
}
EDITORS = {R.CONFIGURATION_OWNER}

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/guide", P.CONFIG_READ, READERS),
    ("POST", "/api/guide/upload", P.CONFIG_EDIT, EDITORS),
    ("GET", "/api/guide/versions/{version_id}", P.CONFIG_READ, READERS),
    ("POST", "/api/guide/versions/{version_id}/draft", P.CONFIG_EDIT, EDITORS),
    ("POST", "/api/guide/versions/{version_id}/keep", P.CONFIG_EDIT, EDITORS),
    ("POST", "/api/guide/passages/{passage_id}/disposition", P.CONFIG_EDIT, EDITORS),
    ("GET", "/api/guide/documents/{document_id}/file", P.CONFIG_READ, READERS),
]
