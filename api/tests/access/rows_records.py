"""Who may do what: rows added, removed and restored by hand (depth contract DP12), for
every kind of row. The contract's code; the lanes draw them."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

REVIEWERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
ROWS_OF = "/api/submissions/{submission_id}/rows/{kind}"

# method, path, permission, roles, (action, needs a person)
ROWS = [
    ("POST", ROWS_OF, P.FACT_REVIEW, REVIEWERS, ("add_row", True)),
    ("POST", f"{ROWS_OF}/{{row_id}}/remove", P.FACT_REVIEW, REVIEWERS, ("remove_row", True)),
    ("POST", f"{ROWS_OF}/{{row_id}}/restore", P.FACT_REVIEW, REVIEWERS, ("restore_row", True)),
]
