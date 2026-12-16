"""Who may do what: signing in, the signed-in person, and the people list."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/health", "public"),
    ("GET", "/api/auth/config", "public"),
    ("GET", "/api/auth/dev-users", "public"),
    ("POST", "/api/auth/dev-login", "public"),
    ("POST", "/api/auth/session", "login proof"),
    ("POST", "/api/auth/logout", "signed in"),
    (
        "POST",
        "/api/me/export",
        P.SUBMISSION_ASSIGN,
        {R.UNDERWRITING_MANAGER, R.CONFIGURATION_OWNER},
    ),
    ("GET", "/api/me", "signed in"),
    ("PATCH", "/api/me", "signed in"),
    (
        "GET",
        "/api/users",
        P.USER_READ,
        {R.UNDERWRITING_MANAGER, R.ADMINISTRATOR, R.CONFIGURATION_OWNER},
    ),
]
