"""An installed customer profile with synthetic Blob, database transport, gateway and Foundry."""

import http.client
import json
import os
import re
import runpy
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve()
review = runpy.run_path(str(SCRIPT.with_name("apps_review.py")))
matrix = runpy.run_path(str(SCRIPT.with_name("apps_matrix.py")))


class Container:
    def __init__(self, root):
        self.root = root

    def path(self, name):
        path = (self.root / name).resolve()
        assert path.is_relative_to(self.root)
        return path

    def get_container_properties(self):
        return SimpleNamespace(public_access=False)

    def upload_blob(self, name, data, **options):
        assert not options.get("overwrite")
        path = self.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)

    def get_blob_client(self, name):
        return SimpleNamespace(
            exists=self.path(name).exists, download_blob=lambda **kw: self.download_blob(name, **kw)
        )

    def download_blob(self, name, offset=0, length=None):
        data = self.path(name).read_bytes()[offset:]
        return SimpleNamespace(readall=lambda: data[:length])

    def list_blob_names(self, name_starts_with=""):
        return [
            str(p.relative_to(self.root))
            for p in self.root.rglob("*")
            if p.is_file() and str(p.relative_to(self.root)).startswith(name_starts_with)
        ]


def child(state, operation):
    root = Path.cwd()
    sys.path.insert(0, str(root / "api"))
    import httpx2
    import psycopg
    from app import storage
    from app.assurance import canonical, measurement
    from app.installation.profile import Profile
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    profile = Profile.model_validate_json((state / "profile.json").read_bytes())
    native = psycopg.connect

    def connect(**options):
        assert options["host"] == "records.postgres.database.azure.com"
        assert options["sslmode"] == "verify-full" and options["dbname"] == "book"
        assert options["user"] in ("installer", "reader")
        return native(host=str(state), user=options["user"], dbname="book")

    psycopg.connect = connect
    container = Container(state / "originals")
    storage.get_container = lambda: container

    def response(_, req):
        assert req.url.host == "synthetic.openai.azure.com"
        assert req.url.path == "/openai/v1/responses"
        data = json.loads(req.content)
        result = review["respond"](state, data, deployment=profile.ai.deployment)
        if result["output"][0]["type"] == "message":
            matrix["pause"](state, "storage")
        else:
            matrix["pause"](state, "outbound")
        return httpx2.Response(200, json=result)

    httpx2.HTTPTransport.handle_request = response

    def no_network(event, args):
        if event == "socket.connect" and args[0].family != socket.AF_UNIX:
            raise PermissionError("Unexpected network access")

    sys.addaudithook(no_network)
    keys = {k: Ed25519PrivateKey.generate() for k in ("release", "operations")}
    account = (state / "person.json").read_text() if operation == "enrol" else ""
    proof = {
        "purpose": "uw-workbench-v1",
        "owners": list(keys),
        "expires": int(time.time()) + (12 if (state / "short-approval").exists() else 900),
        "scope": measurement(root, operation, profile.model_dump_json(), account),
        "processing": "restricted-files-v1",
    }
    if operation == "serve":
        proof["snapshot"] = (state / "snapshot").read_text()
        review["prepare"](state, keys, str(profile.organisation))
    proof["signatures"] = {k: key.sign(canonical(proof)).hex() for k, key in keys.items()}
    os.environ["WORKBENCH_TRUST"] = json.dumps(
        {k: v.public_key().public_bytes_raw().hex() for k, v in keys.items()}
    )
    os.environ["WORKBENCH_APPROVAL"] = json.dumps(proof)
    sys.argv = ["launch.py", str(state), operation]
    runpy.run_path("launch.py", run_name="__main__")


def exercise(root, state):
    python = root / ".venv/bin/python"

    def admin(sql, database="book"):
        return subprocess.check_output(
            [
                "psql",
                "-XAtq",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "postgres",
                "-h",
                state,
                "-d",
                database,
                "-c",
                sql,
            ],
            text=True,
        ).strip()

    admin("CREATE DATABASE book", "postgres")
    admin(
        "CREATE EXTENSION postgis; CREATE ROLE installer LOGIN; CREATE ROLE reader LOGIN; "
        "GRANT CREATE ON SCHEMA public TO installer"
    )
    identities = {k: str(uuid.uuid4()) for k in ("456", "457", "458", "459", "460")}
    tenant = str(uuid.uuid4())
    customer = {
        "host": "records.postgres.database.azure.com",
        "database": "book",
        "runtime": "reader",
        "migrator": "installer",
        "account": "syntheticstorage",
        "container": "sources",
        "tenant": tenant,
        "admin": identities["457"],
        "underwriter": identities["456"],
        "admin_email": "operator@carrier.example",
        "underwriter_email": "reader@carrier.example",
    }
    endpoint = review["ENDPOINT"]
    profile = {
        "version": 1,
        "organisation": str(uuid.uuid4()),
        "customer": customer,
        "ai": {
            "endpoint": "https://synthetic.openai.azure.com/openai/v1/",
            "deployment": endpoint["name"],
            **{k: endpoint[k] for k in ("effort", "input_rate", "output_rate")},
        },
        "tick": False,
        "reference": None,
    }
    for name in ("runtime.password", "migrator.password", "postgres.pem", "foundry.key"):
        (state / name).write_text(uuid.uuid4().hex)
    (state / "profile.json").write_text(json.dumps(profile))

    def command(operation):
        args = [python, "-I", "-B", SCRIPT, "--child", state, operation]
        env = {"PATH": os.environ["PATH"], "LC_ALL": "C"}
        if operation == "serve":
            return subprocess.Popen(args, env=env, cwd=root)
        result = subprocess.check_output(args, env=env, cwd=root, text=True, timeout=90)
        print(operation, result.strip().splitlines()[-1], flush=True)
        return result

    command("preflight")
    command("install")
    for key, role in (
        ("459", "configuration_owner"),
        ("460", "configuration_approver"),
        ("458", "underwriter"),
    ):
        (state / "person.json").write_text(
            json.dumps(
                {"object_id": identities[key], "email": key + "@carrier.example", "role": role}
            )
        )
        command("enrol")
        (state / "person.json").unlink()
    snapshot = re.search("Verified snapshot ([a-f0-9]{64})", command("verify"))
    assert snapshot
    (state / "snapshot").write_text(snapshot[1])
    sock = state / "workbench.sock"

    class Local(http.client.HTTPConnection):
        def connect(self):
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.settimeout(45)
            self.sock.connect(str(sock))

    def invoke(path, headers, data, method):
        client = Local("gateway.example")
        client.request(method, path, body=data, headers=headers)
        result = client.getresponse()
        body = result.read()
        client.close()
        return result.status, body, result.getheaders()

    def request(path, headers, data=None, method="POST"):
        status, body, _ = invoke(path, headers, data, method)
        return status, body

    def authenticated(key):
        return {
            "X-Workbench-Object": identities[key],
            "X-Workbench-Tenant": tenant,
            "Origin": "https://gateway.example",
            "Content-Type": "application/json",
        }

    def session(key):
        headers = authenticated(key)
        code, data = request("/api/auth/session", headers)
        assert code == 200, (code, data[:120])
        return {**headers, "X-Workbench-Session": json.loads(data)["access_token"]}

    class Gateway(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def forward(self):
            length = int(self.headers.get("content-length", "0"))
            headers = authenticated("456")
            for name in (
                "Content-Type",
                "X-Workbench-Session",
                "X-Submission-Version",
                "X-Workbench-Clearance",
                "X-Workbench-Review",
            ):
                if self.headers.get(name):
                    headers[name] = self.headers[name]
            status, data, metadata = invoke(
                self.path, headers, self.rfile.read(length), self.command
            )
            self.send_response(status)
            for name, value in metadata:
                if name.lower() not in (
                    "connection",
                    "transfer-encoding",
                    "date",
                    "server",
                    "content-length",
                ):
                    self.send_header(name, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PATCH = do_PUT = forward

    class Proxy(ThreadingHTTPServer):
        # A single browser navigation opens several simultaneous connections.
        request_queue_size = 64

    def listening():
        if server.poll() is not None:
            raise RuntimeError("The gateway service did not start")
        with socket.socket(socket.AF_UNIX) as probe:
            return probe.connect_ex(str(sock)) == 0

    short = state / "short-approval"
    short.touch()
    server = command("serve")
    try:
        matrix["wait"](listening)
        assert server.wait(timeout=25) == 70
        assert not sock.exists()
    finally:
        short.unlink()
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=25)
    server = command("serve")
    try:
        matrix["wait"](listening)
        print(
            "Expired gateway released its socket and renewed approval restarted service", flush=True
        )
        assert server.poll() is None
        assert request("/api/auth/session", {})[0] == 401
        assert (
            request(
                "/api/auth/session",
                {**authenticated("456"), "X-Workbench-Tenant": identities["456"]},
            )[0]
            == 401
        )
        review["configure"](request, session)
        code, data = request(
            "/api/intake/brokers",
            session("456"),
            json.dumps(
                {
                    "name": "Invented Bay Brokerage",
                    "appointed": True,
                    "office": {"name": "Lake office", "city": "Reno", "state": "NV"},
                }
            ),
        )
        assert code == 201, (code, data[:150])
        with Proxy(("127.0.0.1", 0), Gateway) as proxy:
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
            try:
                subprocess.run(
                    [
                        "node",
                        SCRIPT.with_name("apps-review.mjs"),
                        f"http://127.0.0.1:{proxy.server_port}",
                        state,
                    ],
                    check=True,
                    timeout=200,
                )
            finally:
                proxy.shutdown()
        assert (state / "turns").read_text().splitlines() == [
            f"{line} {turn}" for line in review["CASES"] for turn in (0, 3, 16, 18)
        ]
        matrix["exercise"](state, python, request, session, admin, gateway=True)
        review["portions"](state, request, session, admin)
    finally:
        server.terminate()
        server.wait(timeout=25)
    command("verify")


if __name__ == "__main__":
    os.umask(0o077)
    if not __debug__:
        raise SystemExit("Enable assertions")
    if sys.argv[1] == "--child":
        child(Path(sys.argv[2]), sys.argv[3])
    else:
        state = Path(tempfile.mkdtemp(prefix="uw-gw-", dir="/tmp")).resolve()
        print("Synthetic gateway", state, flush=True)
        root = runpy.run_path(str(SCRIPT.with_name("test-install.py")))["unpack"](
            Path(sys.argv[1]).resolve(), state
        )
        state = state / "customer"
        state.mkdir()
        with runpy.run_path(str(SCRIPT.with_name("test-databricks.py")))["postgres"](state):
            exercise(root, state)
