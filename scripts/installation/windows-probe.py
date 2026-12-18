"""Exercise the installed loopback endpoints from the Windows smoke test."""

import json
import secrets
import sys
import time
from email import policy
from email.message import EmailMessage
from http.client import HTTPConnection
from pathlib import Path

import psycopg

ATTACHMENT = b"Synthetic schedule. Four invented premises."
SUBJECT = "Synthetic submission for Alder Cove Studio"


def call(
    port: int,
    path: str,
    expected: int,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> bytes:
    client = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        client.request(
            "POST" if body is not None else "GET", path, body=body, headers=headers or {}
        )
        response = client.getresponse()
        if response.status != expected:
            raise RuntimeError(f"Expected HTTP {expected}, got {response.status}")
        return response.read()
    finally:
        client.close()


def setup(state: Path, port: int) -> None:
    code = (state / "setup.code").read_text().strip()
    headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"}
    call(port, "/unlock", 403, headers | {"X-Setup": "invalid"}, b"{}")
    unlock = headers | {"X-Setup": code}
    result = json.loads(call(port, "/unlock", 200, unlock, b"{}"))
    assert result["windows"]
    call(port, "/unlock", 403, unlock, b"{}")
    headers["X-Setup"] = result["token"]
    call(port, "/review", 422, headers, b'{"tick":true}')
    call(port, "/review", 422, headers, b'{"reference":"' + b"0" * 64 + b'"}')
    reviewed = json.loads(call(port, "/review", 200, headers, b'{"tick":false}'))
    assert "127.0.0.1" in reviewed["summary"]["Records"]
    assert reviewed["summary"]["UW Intelligence"] == reviewed["summary"]["Daily brief"] == "Off"
    call(port, "/save", 409, headers, b'{"review":"stale"}')
    assert not (state / "profile.json").exists()
    call(port, "/save", 200, headers, json.dumps({"review": reviewed["review"]}).encode())
    saved = json.loads((state / "profile.json").read_bytes())
    assert not any(saved[k] for k in ("customer", "ai", "tick", "reference"))
    assert saved["organisation"] == result["organisation"]


def check_cluster(state: Path) -> None:
    db = state / "database"
    port = int((db / "data/postmaster.pid").read_text().splitlines()[3])

    def connect(password: str) -> psycopg.Connection:
        return psycopg.connect(
            host="127.0.0.1",
            port=port,
            user="workbench",
            dbname="postgres",
            password=password,
            require_auth="scram-sha-256",
            sslmode="disable",
            gssencmode="disable",
            connect_timeout=5,
        )

    try:
        with connect(secrets.token_urlsafe()):
            raise RuntimeError("Database accepted incorrect credentials")
    except psycopg.OperationalError:
        pass
    with connect((db / "workbench.password").read_text().strip()) as conn:
        row = conn.execute(
            "SELECT current_user, current_setting('listen_addresses'), "
            "current_setting('is_superuser'), postgis_lib_version()"
        ).fetchone()
        assert row and row[:3] == ("workbench", "127.0.0.1", "off")
        if sys.platform == "win32":
            assert conn.info.server_version // 10000 == 17 and row[3] == "3.7.0"


def upload(port: int, headers: dict[str, str]) -> None:
    mail = EmailMessage(policy=policy.SMTP)
    mail["From"] = "broker@broker.example"
    mail["To"] = "reader@carrier.example"
    mail["Subject"] = SUBJECT
    mail["Message-ID"] = "<smoke@broker.example>"
    mail.set_content("Please review this simulated submission.")
    mail.add_attachment(ATTACHMENT, maintype="text", subtype="plain", filename="schedule.txt")
    body = (
        b'--uw-test\r\nContent-Disposition: form-data; name="file"; filename="test.eml"\r\n'
        b"Content-Type: message/rfc822\r\n\r\n" + mail.as_bytes() + b"\r\n--uw-test--\r\n"
    )
    call(
        port,
        "/api/intake/emails",
        201,
        headers | {"Content-Type": "multipart/form-data; boundary=uw-test"},
        body,
    )


def app(state: Path, port: int, first: bool) -> None:
    check_cluster(state)
    health = json.loads(call(port, "/api/health", 200))
    assert health["model"] == health["suggestion_mail"] == "not_configured"
    assert health["storage"] == "local" and health["database"] == "ok"
    call(port, "/api/me", 401)
    call(port, "/api/auth/dev-users", 404)
    call(port, "/api/intake/emails", 401)
    call(port, "/api/auth/session", 401, {"X-Workbench-Login": "invalid"}, b"")
    login = {"X-Workbench-Login": (state / "underwriter.code").read_text().strip()}
    session = json.loads(call(port, "/api/auth/session", 200, login, b""))
    call(port, "/api/auth/session", 401, login, b"")
    headers = {"X-Workbench-Session": session["access_token"]}
    queue = "/api/intake/emails"
    if first:
        assert json.loads(call(port, queue, 200, headers))["total"] == 0
        upload(port, headers)
    page = json.loads(call(port, queue, 200, headers))
    assert page["total"] == 1 and page["items"][0]["subject"] == SUBJECT
    path = queue + "/" + page["items"][0]["id"]
    if first:
        for _ in range(120):
            if json.loads(call(port, path, 200, headers))["status"] != "received":
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("Intake did not finish")
        body = {
            "name": "Invented Bay Brokerage",
            "office": {"name": "Lake office", "city": "Toledo", "state": "OH"},
        }
        form = headers | {"Content-Type": "application/json"}
        broker = json.loads(call(port, "/api/intake/brokers", 201, form, json.dumps(body).encode()))
        decision = {
            "kind": "new_submission",
            "broker_id": broker["id"],
            "insured_name": "Alder Cove Studio",
        }
        call(port, path + "/resolve", 200, form, json.dumps(decision).encode())
    for _ in range(120):
        detail = json.loads(call(port, path, 200, headers))
        if not detail["submissions"]:
            time.sleep(0.25)
            continue
        (linked,) = detail["submissions"]
        assert linked["insured_name"] == "Alder Cove Studio"
        record = "/api/submissions/" + linked["id"]
        call(port, record, 401)
        call(port, record, 200, headers)
        print("Verified synthetic submission", linked["id"])
        for doc in detail["documents"]:
            if doc["filename"] == "schedule.txt":
                assert doc["submission_id"] == linked["id"]
                content = "/api/documents/" + doc["id"] + "/content"
                call(port, content, 401)
                assert call(port, content, 200, headers) == ATTACHMENT
                return
        time.sleep(0.25)
    raise RuntimeError("Missing synthetic attachment")


if __name__ == "__main__":
    mode = sys.argv[1]
    folder = Path(sys.argv[2])
    marker = "setup.port" if mode == "setup" else "app.port"
    number = int((folder / marker).read_text().strip())
    if mode == "setup":
        setup(folder, number)
    elif mode in {"first", "restart"}:
        app(folder, number, mode == "first")
    else:
        sys.exit("Choose setup, first or restart.")
    print(mode, "passed")
