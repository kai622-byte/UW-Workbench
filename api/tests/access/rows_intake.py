"""Who may do what: intake (emails and documents) and reviewing what was read."""

from app.enums import RoleKey as R

EVERYONE = frozenset(R)
WORKERS = frozenset({R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER})

# method, path, who may, (the action the screens offer for it, needs a person)
ROWS = [
    ("GET", "/api/intake/config", EVERYONE),
    ("GET", "/api/intake/emails", EVERYONE),
    ("GET", "/api/intake/emails/{email_id}", EVERYONE),
    ("POST", "/api/intake/emails", WORKERS),
    ("POST", "/api/intake/emails/{email_id}/retry", WORKERS),
    ("POST", "/api/intake/emails/{email_id}/resolve", WORKERS),
    # Whoever uploaded the email may delete it, and a manager may delete any
    # (test_deletion.py); everyone else is refused here.
    ("POST", "/api/intake/emails/{email_id}/delete", WORKERS),
    ("GET", "/api/submissions/{submission_id}/documents", EVERYONE),
    ("GET", "/api/documents/{document_id}", EVERYONE),
    ("GET", "/api/documents/{document_id}/content", EVERYONE),
    ("GET", "/api/documents/{document_id}/sheets", EVERYONE),
    ("POST", "/api/documents/{document_id}/type", WORKERS, ("manage_documents", True)),
    ("POST", "/api/documents/{document_id}/extract", WORKERS, ("manage_documents", True)),
    ("GET", "/api/submissions/{submission_id}/facts", EVERYONE),
    ("POST", "/api/facts/{fact_id}/confirm", WORKERS, ("review_facts", True)),
    ("POST", "/api/submissions/{submission_id}/facts/confirm", WORKERS, ("review_facts", True)),
    ("POST", "/api/facts/{fact_id}/override", WORKERS, ("review_facts", True)),
]
