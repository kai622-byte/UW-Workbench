"""Sign-in and permissions.

How a person proves who they are is isolated in `routers/auth.py` (the
development login today, OpenID Connect in M7). Everything after that point
works on a session token issued by this API and on the `User` it resolves to,
so replacing the login does not touch permission checks.
"""
