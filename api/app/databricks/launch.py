"""Bind the process before importing any settings-dependent routers."""

import logging
import os
import secrets
import sys
from collections.abc import Callable

from app.assurance import authorize
from app.config import activate
from app.databricks.config import Target
from app.databricks.workspace import Workspace, bind
from app.installation.base import Installed, Refused


def configure(*, maintenance: bool = False, job: bool = False) -> Workspace:
    env = os.environ
    target = Target.model_validate_json(env["UW_PROFILE"])
    principal = target.migrator if maintenance else target.runtime
    if job:
        if (
            maintenance
            or not target.job
            or env.get("UW_JOB") != "briefs-v1"
            or env.get("DATABRICKS_WORKSPACE_ID") != target.workspace
            or env.get("DATABRICKS_APP_NAME")
        ):
            raise Refused("The dedicated brief job is disabled or misconfigured.")
        principal = target.job
    if env.get("DATABRICKS_HOST") != target.host or env.get("DATABRICKS_CLIENT_ID") != str(
        principal
    ):
        raise Refused("Check workspace host and service principal.")
    ws = Workspace(target, principal, env["DATABRICKS_CLIENT_SECRET"])
    activate(
        Installed(
            auth_mode="databricks",
            installed_org=str(target.organisation),
            session_secret=secrets.token_urlsafe(48),
            session_ttl_minutes=30,
            cors_origins=[],
            database_url="",
            model_name="",
            model_route="foundry-gpt",
            agent_runner="foundry-gpt",
            extraction_provider_submission_documents="application-cells",
        )
    )
    bind(ws)
    return ws


def run(args: list[str]) -> str:
    if args not in (["serve"], ["check"], ["cleanup"]):
        raise Refused("Choose check or serve.")
    ws = configure()
    port = ws.target.check_app(os.environ)
    ws.approval = authorize(args[0])
    from app.databricks import custody
    from app.databricks.database import lease
    from app.databricks.server import serve
    from app.databricks.volume import Volume
    from app.db import get_engine

    with lease(ws):
        if Volume(ws).state() != "complete":
            raise Refused("An installed volume is required.")
        with get_engine().connect() as sql:
            custody.check(sql, ws, clean=args == ["serve"])
        if args in (["serve"], ["cleanup"]):
            from app.db import get_sessionmaker
            from app.intake.erasure import drain

            with get_sessionmaker()() as db:
                failed = drain(db, ws.target.organisation)
            if args == ["cleanup"]:
                if failed:
                    raise Refused("Cleanup incomplete. Retry with the same installation.")
                return "Cleanup batch processed."
        from app.installation.recovery import reconcile

        with get_engine().connect() as sql:
            custody.check(sql, ws)
            volume = Volume(ws)
            snapshot = reconcile(sql, volume, volume.files(), ws.target.organisation, volume.marker)
        if args == ["check"]:
            print("Verified snapshot", snapshot, flush=True)
        elif ws.approval.get("snapshot") != snapshot:
            raise Refused("The approved snapshot does not match. Reconcile the stopped pair.")
        if ws.target.ai:
            from app.databricks.serving import runner, verify

            runner(ws)
            verify(ws, ws.target.ai)
        if args == ["serve"]:
            print('{"event":"admission_verified"}', flush=True)
            serve(ws, port)
    return "App preflight passed."


def main(command: Callable[[list[str]], str] = run) -> None:
    logging.disable(logging.CRITICAL)
    try:
        message = command(sys.argv[1:])
        print('{"event":"operation_completed"}', file=sys.stderr, flush=True)
        print(message, flush=True)
    except Refused as exc:
        print('{"event":"operation_refused"}', file=sys.stderr, flush=True)
        raise SystemExit(str(exc)) from None
    except Exception:
        print('{"event":"operation_failed"}', file=sys.stderr, flush=True)
        raise SystemExit(
            "Startup refused. Check the profile, bindings, service access and release."
        ) from None
