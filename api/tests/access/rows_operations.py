"""Who may do what: the Operations page (`m5g-portfolio`; depth contract section 5). Its
view by named underwriter is a filter on the route, so it is refused with it."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

OPERATIONS_READERS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
}

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/operations", P.OPERATIONS_READ, OPERATIONS_READERS),
]
