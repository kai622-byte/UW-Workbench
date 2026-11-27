"""Who may do what: the list of brokers, and removing a broker nothing refers to."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

REMOVERS = {R.CONFIGURATION_OWNER, R.CONFIGURATION_APPROVER}

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/brokers", P.BROKER_REMOVE, REMOVERS),
    ("POST", "/api/brokers/{broker_id}/remove", P.BROKER_REMOVE, REMOVERS),
]
