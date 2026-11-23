"""Who may do what: the underwriter agents' skill files and settings (lane `m5l-agent`;
depth contract section 17). Read under `config:read`; a draft uploaded and the settings
changed under `config:edit`. Submitting, approving and returning a version are the rows
of `rows_config.py`."""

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
    ("GET", "/api/agent/skill-files", P.CONFIG_READ, READERS),
    ("POST", "/api/agent/skill-files", P.CONFIG_EDIT, EDITORS),
    ("GET", "/api/agent/skill-files/{version_id}", P.CONFIG_READ, READERS),
    ("GET", "/api/agent/settings", P.CONFIG_READ, READERS),
    ("PUT", "/api/agent/settings", P.CONFIG_EDIT, EDITORS),
]
