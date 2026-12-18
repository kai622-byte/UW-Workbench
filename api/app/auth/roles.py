from app.enums import RoleKey

# Titles are data (contract C4): a role is known by its key; its name may change.
ROLES: list[tuple[RoleKey, str, str]] = [
    (RoleKey.UNDERWRITER, "Underwriter",
     "Works the ranked queue, reviews the risk, declines or hands off ready for rating"),
    (RoleKey.UNDERWRITING_ASSISTANT, "Underwriting assistant",
     "Resolves intake and clearance exceptions, chases missing information"),
    (RoleKey.UNDERWRITING_MANAGER, "Underwriting manager",
     "Assigns work, re-scores, sends on a submission that needs information"),
    (RoleKey.PRICING_ACTUARY, "Pricing actuary",
     "Reads the book, the profitability table and the outcomes"),
    (RoleKey.ADMINISTRATOR, "Administrator", "Users and connections"),
    (RoleKey.CONFIGURATION_OWNER, "Chief underwriting officer",
     "Owns the appetite guide, endorsement rules, score settings and targets; submits changes"),
    (RoleKey.CONFIGURATION_APPROVER, "Head of the profit centre",
     "Approves or returns the changes the configuration owner submits"),
    (RoleKey.TECHNICAL_LEAD, "Technical lead",
     "Builds and maintains the workbench; reads suggestions and feedback"),
]  # fmt: skip
