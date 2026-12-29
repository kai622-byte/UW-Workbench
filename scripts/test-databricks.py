"""Exercise an extracted kit with a disposable, socket-only cluster and platform doubles.

The doubles live outside the archive. No workspace, model credentials or shared databases.
"""

import contextlib
import hashlib
import http.client
import json
import os
import re
import runpy
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
import uuid
from pathlib import Path

HERE = Path(__file__).resolve()
matrix = runpy.run_path(str(HERE.with_name("apps_matrix.py")))
witness = runpy.run_path(str(HERE.with_name("apps_custody.py")))
review = runpy.run_path(str(HERE.with_name("apps_review.py")))
EXAMPLE_JOB = "55555555-5555-4555-8555-555555555555"
TOKEN = "synthetic-app-only"
PROFILE = "UW_PROFILE"
COMPILE = """import py_compile, sys
sys.path[:0] = sys.argv[1:]
import httpx, psycopg, uvicorn, maintenance_actions, app.assurance, app.databricks.launch
import app.databricks.custody, app.databricks.database, app.databricks.job, app.databricks.server
import app.databricks.serving, app.databricks.volume, app.installation.recovery, app.intake.erasure
by_content = py_compile.PycInvalidationMode.CHECKED_HASH
for file in {getattr(module, "__file__", None) or "" for module in list(sys.modules.values())}:
    if file.endswith(".py"):
        py_compile.compile(file, doraise=True, invalidation_mode=by_content)
"""


def sample(follow=False):
    from email.message import EmailMessage

    message = EmailMessage()
    message["From"] = "Invented Broker <mail@broker.example>"
    message["To"] = "reader@carrier.example"
    message["Subject"] = (
        "An additional document" if follow else "Synthetic submission for Alder Cove Studio"
    )
    if not follow:
        message["Message-ID"] = "<installer-1@broker.example>"
    message.set_content(
        "Simulated follow-up." if follow else "Please review this simulated submission."
    )
    message.add_attachment(
        b"An extra row" if follow else b"Rehearsal attachment: 27 invented rows.",
        maintype="text",
        subtype="plain",
        filename="extra.txt" if follow else "schedule.txt",
    )
    message.set_boundary("example-boundary")
    return message.as_bytes()


def installed(state, measurement, action, raw):
    """What was installed, measured once: every later start has to find the same files."""
    import app.assurance as assurance

    saved, inventory = state / "measured.json", assurance.inventory
    if not saved.exists():
        saved.write_text(json.dumps(measurement(Path.cwd(), "install", os.environ[PROFILE])))
    kept = json.loads(saved.read_text())
    # measurement() takes every other value anew; only the three walks of the files are left out.
    assurance.inventory = lambda *_, **__: ""
    try:
        now = measurement(Path.cwd(), action, os.environ[PROFILE], raw)
    finally:
        assurance.inventory = inventory
    return {**now, **{k: kept[k] for k in ("source", "packages", "platform")}}


def child(state, script, args):
    import httpx
    import psycopg
    import uvicorn

    target = json.loads(os.environ[PROFILE])
    root = state / "originals"
    login = os.environ["DATABRICKS_CLIENT_ID"]
    user = login == target["runtime"]
    operator = login == target["migrator"]
    issued = set()

    def respond(_, req):
        if req.url.host == "witness.test.example":
            return witness["respond"](state, req, target)
        assert str(req.url).startswith(target["host"] + "/")
        path = req.url.path
        auth = req.headers.get("Authorization", "")
        if path == "/oidc/v1/token":
            assert auth.startswith("Basic ") and req.method == "POST"
            return httpx.Response(200, json={"access_token": TOKEN, "expires_in": 3600})
        if path == "/api/2.0/preview/scim/v2/Me":
            assert user and auth in (
                "Bearer 456",
                "Bearer 457",
                "Bearer 458",
                "Bearer 459",
                "Bearer 460",
                "Bearer 789",
            )
            return httpx.Response(
                200,
                json={
                    "active": auth != "Bearer 789" and not (state / "revoked").exists(),
                    "id": auth[7:],
                    "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
                },
            )
        assert auth == "Bearer " + TOKEN
        if path == "/api/2.0/postgres/" + target["endpoint"]:
            return httpx.Response(
                200,
                json={"name": target["endpoint"], "status": {"hosts": {"host": target["pg_host"]}}},
            )
        if path == "/api/2.0/postgres/credentials":
            assert json.loads(req.content) == {"endpoint": target["endpoint"]}
            token = uuid.uuid4().hex
            issued.add(token)
            return httpx.Response(200, json={"token": token})
        if path == "/api/2.0/serving-endpoints/test-route":
            assert user and target["ai"] == review["ENDPOINT"]
            matrix["pause"](state, "outbound")
            return httpx.Response(200, json=review["endpoint"]())
        if path == "/ai-gateway/openai/v1/responses":
            assert user and target["ai"] == review["ENDPOINT"] and req.method == "POST"
            result = review["respond"](state, json.loads(req.content))
            if result["output"][0]["type"] == "message":
                matrix["pause"](state, "storage")
            return httpx.Response(200, json=result)
        assert operator or user
        if path == "/api/2.1/unity-catalog/volumes/workbench.private.originals":
            return httpx.Response(
                200,
                json={"full_name": "workbench.private.originals", "volume_id": target["volume_id"]},
            )
        directory = path.startswith("/api/2.0/fs/directories")
        prefix = "/api/2.0/fs/" + ("directories" if directory else "files") + target["volume"]
        assert path == prefix or path.startswith(prefix + "/")
        file = (root / path[len(prefix) :].lstrip("/")).resolve()
        assert file.is_relative_to(root)
        if req.method == "PUT":
            if directory:
                file.mkdir(parents=True, exist_ok=True)
            else:
                assert req.url.params["overwrite"] == "false"
                try:
                    with file.open("xb") as stream:
                        stream.write(req.content)
                except FileExistsError:
                    return httpx.Response(409)
            return httpx.Response(204)
        if not file.exists():
            return httpx.Response(404)
        if req.method == "DELETE":
            if (state / "interrupt-removal").exists():
                return httpx.Response(503)
            file.rmdir() if directory else file.unlink()
            return httpx.Response(204)
        assert req.method == "GET"
        if directory:
            return httpx.Response(
                200,
                json={
                    "contents": [
                        {
                            "name": p.name,
                            "path": target["volume"] + "/" + p.relative_to(root).as_posix(),
                            "is_directory": p.is_dir(),
                        }
                        for p in file.iterdir()
                    ]
                },
            )
        return httpx.Response(200, content=file.read_bytes())

    connect = psycopg.connect

    def synthetic(**kwargs):
        assert kwargs["sslmode"] == "verify-full" and kwargs["sslrootcert"] == "system"
        assert kwargs["host"] == target["pg_host"] and kwargs["port"] == 5432
        assert kwargs["user"] == login and kwargs["dbname"] == "workbench"
        issued.remove(kwargs["password"])
        return connect(
            user=login, dbname="workbench", host=str(state), port=5432, options=kwargs["options"]
        )

    run = uvicorn.Server.run

    def loopback(server, *args, **kwargs):
        assert server.config.host == "0.0.0.0" and server.config.proxy_headers is False
        server.config.host = "127.0.0.1"
        return run(server, *args, **kwargs)

    httpx.HTTPTransport.handle_request = respond
    psycopg.connect = synthetic
    uvicorn.Server.run = loopback
    # Private keys exist only inside this synthetic launcher, never in the kit.
    import io

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    sys.path.insert(0, str(Path.cwd() / "api"))
    from app.assurance import canonical, measurement

    raw = sys.stdin.read() if operator and args[0] in ("enrol", "revoke", "hold") else ""
    sys.stdin = io.StringIO(raw)
    action = "operator-" + args[0] if operator else args[0] if user else "brief"
    keys = {owner: Ed25519PrivateKey.generate() for owner in ("release", "operations")}
    proof = {
        "purpose": "uw-workbench-v1",
        "head": witness["head"](state),
        "expires": int(time.time()) + 900,
        "owners": list(keys),
        "scope": installed(state, measurement, action, raw),
    }
    if action in ("serve", "operator-reconcile"):
        proof["snapshot"] = (state / "snapshot").read_text()
    proof["signatures"] = {name: key.sign(canonical(proof)).hex() for name, key in keys.items()}
    os.environ["WORKBENCH_TRUST"] = json.dumps(
        {name: key.public_key().public_bytes_raw().hex() for name, key in keys.items()}
    )
    os.environ["WORKBENCH_APPROVAL"] = json.dumps(proof)
    os.environ["WORKBENCH_CUSTODY_TOKEN"] = login
    witness["approve"](state, action, login)
    if action == "serve":
        if target.get("ai"):
            review["prepare"](state, keys, target["organisation"])
        for follow in (False, True):
            message = sample(follow)
            ticket = {k: v for k, v in proof.items() if k not in ("signatures", "scope")}
            ticket["scope"] = {
                "operation": "clear-email",
                "organisation": target["organisation"],
                "sha256": hashlib.sha256(message).hexdigest(),
            }
            ticket["signatures"] = {
                name: key.sign(canonical(ticket)).hex() for name, key in keys.items()
            }
            (state / ("follow.ticket" if follow else "sample.ticket")).write_text(
                json.dumps(ticket)
            )
        (state / "sample.eml").write_bytes(sample())
    sys.argv = [str(script), *args]
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exc:
        if exc.code and exc.__context__:
            cause = exc.__context__
            print(
                type(cause).__name__,
                [
                    (Path(f.filename).name, f.lineno)
                    for f in traceback.extract_tb(cause.__traceback__)[-8:]
                ],
                file=sys.stderr,
            )
        raise


def extract(archive, state):
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert digest == Path(str(archive) + ".sha256").read_text().split()[0]
    with tarfile.open(archive) as bundle:
        assert all(i.isfile() and i.mode == 0o600 for i in bundle)
        bundle.extractall(state, filter="data")
    kit = state / archive.name.removesuffix(".tar.gz")
    info = json.loads((kit / "manifest.json").read_text())
    assert set(info["sha256"]) == {
        p.relative_to(kit).as_posix()
        for p in kit.rglob("*")
        if p.is_file() and p != kit / "manifest.json"
    }
    for name, value in info["sha256"].items():
        assert hashlib.sha256((kit / name).read_bytes()).hexdigest() == value
    app = kit / "app_source"
    assert not list(app.rglob("*.env")) and not list(app.rglob("auth_demo.py"))
    assert not list(app.rglob("operator.py")) and not list(app.rglob("seed"))
    assert not (app / "requirements.txt").exists()
    print("Verified release", info["revision"], "SHA-256", digest, "files", len(info["sha256"]))
    subprocess.run(
        ["uv", "sync", "--frozen", "--offline", "--no-config", "--no-build"],
        cwd=app,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    python = app / ".venv/bin/python"
    print(subprocess.check_output([python, "--version"], text=True).strip())
    intelligence = kit / "offline/intelligence-demo.json"
    subprocess.run(
        [
            python,
            "-B",
            "-m",
            "app.agent.package",
            "verify",
            intelligence,
            info["sha256"]["offline/intelligence-demo.json"],
        ],
        cwd=app / "api",
        check=True,
    )
    return kit, python


@contextlib.contextmanager
def postgres(state):
    pg = state / "db"
    subprocess.run(
        [
            "initdb",
            "-D",
            pg,
            "-U",
            "postgres",
            "--locale=C",
            "-E",
            "UTF8",
            "--auth-local=trust",
            "--auth-host=reject",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    ctl = ["pg_ctl", "-w", "-D", pg]
    subprocess.run(
        [
            *ctl,
            "-l",
            state / "pg.log",
            "-o",
            f"-c listen_addresses='' -k {state} -p 5432 -c fsync=off",
            "start",
        ],
        check=True,
    )
    try:
        yield
    finally:
        subprocess.run([*ctl, "-m", "fast", "stop"], check=True)


def exercise(state, kit, python):
    profile = json.loads((kit / "profile.example.json").read_text())
    app = kit / "app_source"
    (state / "originals").mkdir()
    profile["custody"] = json.loads(
        subprocess.check_output(
            [python, "-I", "-B", HERE.with_name("apps_custody.py"), state],
            input=json.dumps(profile),
            text=True,
        )
    )
    runtime = profile["runtime"]
    migrator = profile["migrator"]
    env0 = {k: os.environ[k] for k in ("PATH", "HOME")}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = {
        "DATABRICKS_HOST": profile["host"],
        "DATABRICKS_CLIENT_SECRET": "synthetic-m2m",
        "DATABRICKS_WORKSPACE_ID": "123",
    }
    bindings = {
        "DATABRICKS_APP_NAME": profile["app"],
        "DATABRICKS_APP_PORT": str(port),
        "DATABRICKS_APP_URL": profile["origin"],
        "UW_ENDPOINT": profile["endpoint"],
        "UW_VOLUME": profile["volume"],
        "PGHOST": profile["pg_host"],
        "PGPORT": "5432",
        "PGUSER": runtime,
        "PGDATABASE": "workbench",
        "PGSSLMODE": "require",
    }

    def admin(sql, database="workbench"):
        return subprocess.check_output(
            [
                "psql",
                "-X",
                "-A",
                "-t",
                "-q",
                "-v",
                "ON_ERROR_STOP=1",
                "-h",
                state,
                "-p",
                "5432",
                "-U",
                "postgres",
                "-d",
                database,
                "-c",
                sql,
            ],
            text=True,
        ).strip()

    admin("CREATE DATABASE workbench", "postgres")
    admin("CREATE EXTENSION postgis")
    version = admin("select current_setting('server_version_num'),postgis_lib_version()")
    server, extension = version.split("|")
    assert int(server) >= 160000 and int(extension.split(".")[0]) >= 3, version
    if os.environ.get("GITHUB_ACTIONS") == "true":
        assert int(server) // 10000 == 16 and extension.startswith("3."), version
    print("Verified PostgreSQL and PostGIS", version)
    for role in (migrator, runtime, EXAMPLE_JOB):
        admin(f'CREATE ROLE "{role}" LOGIN')
    admin(f'GRANT CREATE ON SCHEMA public TO "{migrator}"')
    admin(f'GRANT CREATE ON DATABASE workbench TO "{runtime}"')

    compiled = []  # the interpreter's options once the app has been compiled

    def command(action, *, refuse="", extra=None, body=None):
        if action in ("install", "preflight", "enrol", "revoke", "inventory", "reconcile", "hold"):
            script = kit / "maintenance.py"
            principal = migrator
            args = ["check" if action == "preflight" else action]
            mode = {}
        elif action == "job":
            script = kit / "brief.py"
            principal = EXAMPLE_JOB
            args = []
            mode = {"UW_JOB": "briefs-v1"}
        else:
            script = app / "api/entry.py"
            principal = runtime
            args = [action]
            mode = bindings
        env = {
            **env0,
            **base,
            **mode,
            PROFILE: json.dumps(profile),
            "DATABRICKS_CLIENT_ID": principal,
            **(extra or {}),
        }
        cmd = [python, "-I", "-B", *compiled, HERE, "--child", state, script, *args]
        if action == "serve" and not refuse:
            return subprocess.Popen(cmd, cwd=app, env=env)
        result = subprocess.run(
            cmd,
            cwd=app,
            env=env,
            timeout=60,
            capture_output=True,
            text=True,
            input=json.dumps(body) if body else None,
        )
        assert (
            TOKEN not in result.stderr + result.stdout
            and "synthetic-m2m" not in result.stderr + result.stdout
        )
        if refuse:
            assert result.returncode and refuse in result.stderr, (action, result.stderr)
            print("Refused", action, refuse)
        else:
            assert result.returncode == 0, (action, result.stderr)
            print(action, result.stdout.strip())
        return result.stdout

    command("install", refuse="CREATE")
    admin(f'REVOKE CREATE ON DATABASE workbench FROM "{runtime}"')
    command("job", refuse="disabled")
    command("preflight")
    command("install")
    # Up to here every start is as a customer has it. From here on it reads what was compiled once,
    # outside the installed files, whose digests every start checks. A compiled copy counts only
    # while its file has the same content: a changed file never runs from an older one.
    beside = ["-X", f"pycache_prefix={state}/compiled"]
    compile_all = [python, "-I", "-B", *beside, "-c", COMPILE, kit, app / "api"]
    subprocess.run(compile_all, cwd=app, env=env0, check=True)
    compiled += beside
    command("install")
    command("check", extra={"UW_MODEL": "unapproved"}, refuse="Unexpected")
    command("check", extra={"PGHOST": "wrong"}, refuse="PGHOST")
    command("check", extra={"DATABRICKS_CLIENT_ID": migrator}, refuse="principal")
    command("check", extra={"PGHOSTADDR": "127.0.0.1"}, refuse="libpq")
    command("check", extra={"UW_VOLUME": "/Volumes/other/a/b"}, refuse="UW_VOLUME")
    command("check", extra={PROFILE: json.dumps({**profile, "ai": True})}, refuse="Startup refused")
    account = {"user": "456", "email": "reader@carrier.example", "role": "underwriter"}
    command("enrol", body=account)
    command("enrol", body=account, refuse="already exists")
    marker = state / "originals/installation.id"
    original = marker.read_bytes()
    marker.write_bytes(b"foreign")
    command("check", refuse="Wrong installation")
    marker.write_bytes(original)
    admin(f'GRANT UPDATE (external_subject) ON app_user TO "{runtime}"')
    command("check", refuse="column permissions")
    admin(f'REVOKE UPDATE (external_subject) ON app_user FROM "{runtime}"')
    admin(f'GRANT CREATE ON SCHEMA public TO "{runtime}"')
    command("check", refuse="CREATE")
    admin(f'REVOKE CREATE ON SCHEMA public FROM "{runtime}"')
    command("check")

    def browser(mode):
        output = state / mode
        output.mkdir()
        result = subprocess.check_output(
            [
                "node",
                HERE.with_name("install-browser.mjs"),
                mode,
                f"http://127.0.0.1:{port}",
                state,
                output,
                "databricks",
            ],
            text=True,
            timeout=100,
        )
        print(mode, "browser passed")
        return re.search(r"Verified synthetic submission ([a-z0-9-]+)", result)[1]

    @contextlib.contextmanager
    def serving(extra=None):
        snapshot = re.search(r"Verified snapshot ([0-9a-f]{64})", command("check"))
        assert snapshot
        (state / "snapshot").write_text(snapshot[1])
        server = command("serve", extra=extra)
        try:
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline and server.poll() is None:
                with (
                    contextlib.suppress(OSError),
                    socket.create_connection(("127.0.0.1", port), timeout=1),
                ):
                    break
                time.sleep(0.15)
            else:
                raise RuntimeError("Server startup failed")
            yield server
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=20)

    def request(path, headers, data=None, method="POST"):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request(method, path, body=data, headers=headers)
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    headers = {"Origin": profile["origin"], "X-Forwarded-Host": profile["origin"][8:]}
    with serving() as server:
        path = "/api/auth/session"
        assert request(path, headers)[0] == 401
        headers["X-Forwarded-Access-Token"] = "456"
        assert request("/api/ingestion/deliveries", headers)[0] == 404
        assert request("/api/ingestion/senders", headers)[0] == 404
        command("preflight", refuse="Drain")
        command("check", refuse="Another server")
        assert request("/ready", {}, method="GET")[0] == 200
        file_id = browser("first")
        audit = admin("select count(*) from activity_event")
        assert int(audit) > 1 and admin("select count(*) from tick_run") == "0"
        files = {p: p.read_bytes() for p in (state / "originals").rglob("*") if p.is_file()}
        assert b"Rehearsal attachment: 27 invented rows." in files.values()
        assert (
            admin("""select pg_terminate_backend(pid) from pg_locks
            where locktype='advisory' and objid=(582916345826::bigint & 4294967295)
            and granted""")
            == "t"
        )
        assert server.wait(timeout=30) == 70
        print("Server exited after loss of its original backend")
    stored = next(p for p, v in files.items() if v == b"Rehearsal attachment: 27 invented rows.")
    stored.write_bytes(b"changed")
    command("check", refuse="failed verification")
    stored.write_bytes(files[stored])
    extra = stored.with_name("unpaired.txt")
    extra.write_bytes(b"orphan")
    command("check", refuse="Unmatched originals")
    extra.unlink()
    admin("CREATE FUNCTION unapproved() RETURNS int LANGUAGE SQL AS 'SELECT 1'")
    command("check", refuse="Unexpected executable")
    admin("DROP FUNCTION unapproved()")
    admin("ALTER TABLE activity_event DISABLE TRIGGER check_email_redaction")
    command("check", refuse="audit protections")
    admin("ALTER TABLE activity_event ENABLE TRIGGER check_email_redaction")
    with serving():
        assert browser("restart") == file_id
        assert all(p.read_bytes() == data for p, data in files.items())
        assert int(admin("select count(*) from activity_event")) >= int(audit)
        assert admin("select count(*) from tick_run") == "0"
        print("Same submission, unchanged originals and retained audit after restart")

    profile["job"] = EXAMPLE_JOB
    command("install")
    command(
        "check",
        extra={PROFILE: json.dumps({**profile, "job": None})},
        refuse="stale installation grantee",
    )
    command("job", extra={"UW_JOB": "off"}, refuse="disabled")
    admin("UPDATE tick_settings SET brief_hour=0")
    lock_sql = "select pg_advisory_lock(582916345827::bigint); select pg_sleep(45)"
    holder = subprocess.Popen(
        [
            "psql",
            "-X",
            "-h",
            state,
            "-p",
            "5432",
            "-U",
            "postgres",
            "-d",
            "workbench",
            "-c",
            lock_sql,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            pid = admin("select pid from pg_locks where locktype='advisory' and granted")
            if pid:
                break
            time.sleep(0.1)
        assert pid
        command("job", refuse="Another brief")
    finally:
        if pid:
            admin(f"select pg_terminate_backend({int(pid)})")
        holder.wait(timeout=5)
    admin("ALTER TABLE tick_run ADD CONSTRAINT rehearsal_abort CHECK (false)")
    command("job", refuse="Startup refused")
    assert admin("select count(*) from brief") == "0"
    admin("ALTER TABLE tick_run DROP CONSTRAINT rehearsal_abort")
    assert "recorded" in command("job")
    assert "No brief due" in command("job")
    assert admin("select count(*) from tick_run") == "1"
    assert admin("select count(*) from brief") == admin(
        "select case when extract(isodow from as_of)<6 then 1 else 0 end from tick_run"
    )
    manager = {"user": "457", "email": "manager@carrier.example", "role": "underwriting_manager"}
    other = {"user": "458", "email": "other@carrier.example", "role": "underwriter"}
    command("enrol", body=manager)
    command("enrol", body=other)
    with serving():

        def session(subject):
            auth = {**headers, "X-Forwarded-Access-Token": subject}
            code, reply = request(path, auth)
            assert code == 200
            return {
                **auth,
                "X-Workbench-Session": json.loads(reply)["access_token"],
                "Content-Type": "application/json",
            }

        owner = session("456")
        supervisor = session("457")
        other_user = session("458")
        origin_id = admin("select id from inbound_email")
        original = admin("select id from document limit 1")
        for address in (
            "/api/submissions/" + file_id,
            "/api/intake/emails/" + origin_id,
            "/api/documents/" + original + "/content",
        ):
            assert request(address, other_user, method="GET")[0] == 404, address
            assert request(address, supervisor, method="GET")[0] == 200, address
        assert (
            request("/api/me", {**other_user, "X-Forwarded-Access-Token": "457"}, method="GET")[0]
            == 401
        )
        assert request("/api/me/export", other_user)[0] == 403
        assert request("/api/me/export", supervisor)[0] == 204
        assert admin("select count(*) from activity_event where action='export.authorized'") == "1"
        assert request("/api/auth/logout", other_user)[0] == 204
        assert request("/api/me", other_user, method="GET")[0] == 401
        print("Case separation, substituted identity and logout passed")
        linked = admin("select count(*) from activity_event where submission_id is not null")
        assert int(linked) > 0
        mail = (
            b'--part\r\nContent-Disposition: form-data; name="file"; filename="more.eml"'
            b"\r\nContent-Type: message/rfc822\r\n\r\n" + sample(True) + b"\r\n--part--\r\n"
        )
        upload = {**supervisor, "Content-Type": "multipart/form-data; boundary=part"}
        assert request("/api/intake/emails", upload, mail)[0] == 403
        assert (
            request(
                "/api/intake/emails",
                {**upload, "X-Workbench-Clearance": (state / "sample.ticket").read_text()},
                mail,
            )[0]
            == 403
        )
        assert admin("select count(*) from inbound_email") == "1"
        code, reply = request(
            "/api/intake/emails",
            {**upload, "X-Workbench-Clearance": (state / "follow.ticket").read_text()},
            mail,
        )
        assert code == 201, code
        follow = "/api/intake/emails/" + json.loads(reply)["id"]

        def settled():
            for _ in range(100):
                if not admin(
                    "select id from inbound_email where status in ('received','processing')"
                ):
                    return
                time.sleep(0.1)
            raise RuntimeError("Intake did not settle")

        settled()
        code, _ = request(
            follow + "/resolve",
            supervisor,
            json.dumps({"kind": "follow_up", "submission_id": file_id}),
        )
        assert code == 200, code
        settled()
        reason = json.dumps({"reason": "End of synthetic rehearsal"})
        assert request(follow + "/delete", owner, reason)[0] in (403, 404)
        assert request(follow + "/delete", supervisor, reason)[0] == 200
        assert admin("select count(*) from submission") == "1"
        route = "/api/intake/emails/" + origin_id + "/delete"
    hold = {"email_id": origin_id, "sha256": hashlib.sha256(sample()).hexdigest(), "held": True}
    command("hold", body=hold)
    with serving():
        assert request(route, session("457"), reason)[0] == 403
    command("hold", body={**hold, "held": False})
    with serving():
        supervisor = session("457")
        upload = {**supervisor, "Content-Type": "multipart/form-data; boundary=part"}
        assert request(route, supervisor, reason)[0] == 200
        assert admin("select count(*) from submission") == "0"
        assert admin("select count(*) from inbound_email") == "0"
        assert admin("select count(*) from activity_event where submission_id is not null") == "0"
        assert int(
            admin("select count(*) from activity_event where details->>'redacted'='true'")
        ) >= int(linked)
        assert admin("select count(*) from erasure where completed_at is null") == "0"
        assert not any(
            p.is_file() for p in (state / "originals" / profile["organisation"]).rglob("*")
        )
        print("Restricted origin and follow-up deletion, hold and audit passed")
        code, reply = request(
            "/api/intake/emails",
            {**upload, "X-Workbench-Clearance": (state / "follow.ticket").read_text()},
            mail,
        )
        assert code == 201
        pending = "/api/intake/emails/" + json.loads(reply)["id"]
        settled()
        (state / "interrupt-removal").touch()
        assert request(pending + "/delete", supervisor, reason)[0] == 503
        assert request(pending, supervisor, method="GET")[0] == 404
        assert request("/ready", {}, method="GET")[0] == 503
        assert int(admin("select count(*) from erasure where completed_at is null")) >= 2
    command("cleanup", refuse="Cleanup incomplete")
    (state / "interrupt-removal").unlink()
    command("cleanup")
    command("cleanup")
    assert (
        admin("select count(*) from erasure where completed_at is null or target is not null")
        == "0"
    )
    assert int(admin("select count(*) from erasure where attempts >= 3")) >= 2
    assert not any(p.is_file() for p in (state / "originals" / profile["organisation"]).rglob("*"))
    print("Interrupted removal, pending readiness and restricted cleanup retries passed")
    for subject, role in (("459", "configuration_owner"), ("460", "configuration_approver")):
        command("enrol", body={"user": subject, "email": role + "@carrier.example", "role": role})
    profile["ai"] = review["ENDPOINT"]
    bindings["UW_MODEL"] = profile["ai"]["name"]
    with serving():
        review["configure"](request, session)
        subprocess.run(
            ["node", HERE.with_name("apps-review.mjs"), f"http://127.0.0.1:{port}", state],
            check=True,
            timeout=160,
        )
        assert (state / "turns").read_text().splitlines() == [
            f"{line} {turn}" for line in review["CASES"] for turn in (0, 3, 16, 18)
        ]
        matrix["exercise"](state, python, request, session, admin)
        review["portions"](state, request, session, admin)
    witness["restore"](
        state,
        profile,
        bindings,
        admin,
        command,
        serving,
        request,
        session,
        headers,
        other,
        mail,
        settled,
    )
    command("revoke", body=manager)
    command("revoke", body=account)
    with serving():
        assert request(path, headers)[0] == 401
    print("Job exclusion, atomic retry, replay and account revocation passed")


def main():
    if not __debug__:
        raise SystemExit("Run with assertions")
    os.umask(0o077)
    if sys.argv[1] == "--child":
        child(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:])
        return
    state = Path(tempfile.mkdtemp(prefix="uw-apps-", dir="/tmp")).resolve()
    print("Private rehearsal", state, flush=True)
    kit, python = extract(Path(sys.argv[1]).resolve(), state)
    with postgres(state):
        exercise(state, kit, python)


if __name__ == "__main__":
    main()
