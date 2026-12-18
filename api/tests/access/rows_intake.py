"""Who may do what: intake (emails and documents) and reviewing what was read."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
WORKERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
READ = P.SUBMISSION_READ
MANAGE = P.INTAKE_MANAGE
REVIEW = P.FACT_REVIEW

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/intake/config", READ, EVERYONE),
    ("GET", "/api/intake/emails", READ, EVERYONE),
    ("GET", "/api/intake/emails/{email_id}", READ, EVERYONE),
    ("POST", "/api/intake/emails", MANAGE, WORKERS),
    ("POST", "/api/intake/emails/{email_id}/retry", MANAGE, WORKERS),
    ("POST", "/api/intake/emails/{email_id}/resolve", MANAGE, WORKERS),
    # Whoever uploaded the email may delete it, and a manager may delete any
    # (test_deletion.py); everyone else is refused here.
    ("POST", "/api/intake/emails/{email_id}/delete", MANAGE, WORKERS),
    ("GET", "/api/intake/brokers", MANAGE, WORKERS),
    ("POST", "/api/intake/brokers", MANAGE, WORKERS),
    ("GET", "/api/submissions/{submission_id}/documents", READ, EVERYONE),
    ("GET", "/api/documents/{document_id}", READ, EVERYONE),
    ("GET", "/api/documents/{document_id}/coverage", READ, EVERYONE),
    ("GET", "/api/documents/{document_id}/content", READ, EVERYONE),
    ("GET", "/api/documents/{document_id}/sheets", READ, EVERYONE),
    ("POST", "/api/documents/{document_id}/type", MANAGE, WORKERS, ("manage_documents", True)),
    ("POST", "/api/documents/{document_id}/extract", MANAGE, WORKERS, ("manage_documents", True)),
    ("GET", "/api/submissions/{submission_id}/facts", READ, EVERYONE),
    ("POST", "/api/facts/{fact_id}/confirm", REVIEW, WORKERS, ("review_facts", True)),
    (
        "POST",
        "/api/submissions/{submission_id}/facts/confirm",
        REVIEW,
        WORKERS,
        ("review_facts", True),
    ),
    ("POST", "/api/facts/{fact_id}/override", REVIEW, WORKERS, ("review_facts", True)),
]
