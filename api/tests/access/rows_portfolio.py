"""Who may do what: the portfolio's views and the CUO's targets (`m2g-portfolio`,
`m5g-portfolio`). A view by named underwriter is a filter on these routes, so it is
refused with them to every role without the portfolio."""

from app.auth.permissions import Permission as P
from app.enums import RoleKey as R

PORTFOLIO_READERS = {
    R.UNDERWRITING_MANAGER,
    R.PRICING_ACTUARY,
    R.CONFIGURATION_OWNER,
    R.CONFIGURATION_APPROVER,
}
OWNER = {R.CONFIGURATION_OWNER}
READ = P.PORTFOLIO_READ

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/portfolio/filters", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/overview", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/exposures", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/mix", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/team", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/team/months", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/brokers", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/producers", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/offices", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/over-time", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/exposure", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/premium", READ, PORTFOLIO_READERS),
    ("GET", "/api/portfolio/targets", READ, PORTFOLIO_READERS),
    ("PUT", "/api/portfolio/targets", P.CONFIG_EDIT, OWNER),
    ("DELETE", "/api/portfolio/targets/{target_id}", P.CONFIG_EDIT, OWNER),
]
