"""Who may do what: senders, their keys and deliveries (`m2f-ingestion`).

The delivery route takes no session: an outside product calls it with a sender's key.
No key, a wrong key and a revoked key are tested in `test_ingestion_access.py`.
"""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

ADMIN = {R.ADMINISTRATOR}
MANAGE = P.INGESTION_MANAGE

# method, path, permission (or "public", "signed in", "sender key"), roles
ROWS = [
    ("POST", "/api/ingestion/deliveries", "sender key"),
    ("GET", "/api/ingestion/senders", MANAGE, ADMIN),
    ("POST", "/api/ingestion/senders", MANAGE, ADMIN),
    ("POST", "/api/ingestion/senders/{sender_id}/key", MANAGE, ADMIN),
    ("POST", "/api/ingestion/senders/{sender_id}/revoke", MANAGE, ADMIN),
    ("GET", "/api/ingestion/deliveries", MANAGE, ADMIN),
    ("POST", "/api/ingestion/deliveries/{delivery_id}/retry", MANAGE, ADMIN),
    ("GET", "/api/ingestion/brokers", MANAGE, ADMIN),
]
