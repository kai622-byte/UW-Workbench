"""Who may do what: the underwriter agents' skill files and settings (depth contract
section 17). Read under `config:read`; a draft uploaded and the settings
changed under `config:edit`. Submitting, approving and returning a version are the rows
of `rows_config.py`. Reading the AI check and the runs is every reader's;
starting the AI check and hiding or showing a finding of an agent's is `agent:run`, granted to
the underwriter, the underwriting assistant and the manager."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

READERS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
}
EDITORS = {R.CONFIGURATION_OWNER}
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
RUNNERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
AGENT = "/api/submissions/{submission_id}/agent"
AI_CHECK = "/api/submissions/{submission_id}/ai-check"

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/agent/skill-files", P.CONFIG_READ, READERS),
    ("POST", "/api/agent/skill-files", P.CONFIG_EDIT, EDITORS),
    ("GET", "/api/agent/skill-files/{version_id}", P.CONFIG_READ, READERS),
    ("GET", "/api/agent/settings", P.CONFIG_READ, READERS),
    ("PUT", "/api/agent/settings", P.CONFIG_EDIT, EDITORS),
    ("GET", AGENT, P.SUBMISSION_READ, EVERYONE),
    ("GET", f"{AGENT}/review-scope", P.AGENT_RUN, RUNNERS, ("run_agent", True)),
    ("POST", f"{AGENT}/runs/{{run_id}}/review", P.AGENT_RUN, RUNNERS, ("run_agent", True)),
    ("GET", AI_CHECK, P.SUBMISSION_READ, EVERYONE),
    ("POST", AI_CHECK, P.AGENT_RUN, RUNNERS, ("run_agent", True)),
    (
        "POST",
        f"{AGENT}/findings/{{finding_id}}/hide",
        P.AGENT_RUN,
        RUNNERS,
        ("hide_agent_finding", True),
    ),
]
