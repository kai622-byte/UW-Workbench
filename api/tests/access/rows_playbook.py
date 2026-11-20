"""Who may do what: the flags a model spotted for the playbook (`m5h-playbook`). The
playbook's own versions go through the guide's and the CUO view's routes (`rows_guide`,
`rows_config`)."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
REVIEWERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
FLAGS = "/api/submissions/{submission_id}/flags"

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", FLAGS, P.SUBMISSION_READ, EVERYONE),
    ("POST", FLAGS + "/{flag_id}/confirm", P.FACT_REVIEW, REVIEWERS, ("confirm_flag", True)),
    ("POST", FLAGS + "/{flag_id}/dismiss", P.FACT_REVIEW, REVIEWERS, ("dismiss_flag", True)),
    ("POST", FLAGS + "/read", P.FACT_REVIEW, REVIEWERS),
]
