"""Who may do what: the work queue and what can be done to a submission at any stage."""

from app.enums import RoleKey as R

EVERYONE = frozenset(R)
WORKERS = frozenset({R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER})

# method, path, who may, (the action the screens offer for it, needs a person)
ROWS = [
    ("GET", "/api/submissions", EVERYONE),
    ("GET", "/api/submissions/filters", EVERYONE),
    ("GET", "/api/submissions/{submission_id}", EVERYONE),
    ("GET", "/api/submissions/{submission_id}/activity", EVERYONE),
    (
        "POST",
        "/api/submissions/{submission_id}/assign",
        frozenset({R.UNDERWRITING_MANAGER}),
        ("assign", False),
    ),
    ("POST", "/api/submissions/{submission_id}/claim", frozenset({R.UNDERWRITER}), ("claim", True)),
    ("POST", "/api/submissions/{submission_id}/notes", WORKERS, ("add_note", True)),
]
