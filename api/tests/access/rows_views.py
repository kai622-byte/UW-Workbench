"""Who may do what: a person's own saved views of a table (contract decision P30)."""

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/views", "signed in"),
    ("POST", "/api/views", "signed in"),
    ("DELETE", "/api/views/{view_id}", "signed in"),
]
