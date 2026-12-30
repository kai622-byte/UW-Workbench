"""Fault injection against installed reviews. Only the test owner can disturb the disposable DB."""

import contextlib
import json
import subprocess
import time
import uuid


def pause(state, boundary):
    signal = state / "pause"
    if signal.exists() and signal.read_text() == boundary:
        (state / "held").touch()
        wait(lambda: not signal.exists(), 45)


def wait(read, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if value := read():
            return value
        time.sleep(0.05)
    raise AssertionError("The installed review did not reach its expected boundary")


def signed(state, python, scope, lifetime):
    value = {
        "purpose": "uw-workbench-v1",
        "owners": ["release", "operations"],
        "scope": scope,
        "expires": int(time.time()) + lifetime,
        "id": str(uuid.uuid4()),
    }
    data = json.dumps(value, sort_keys=True, separators=(",", ":"))
    signature = subprocess.check_output(
        [
            python,
            "-I",
            "-B",
            "-c",
            """
import json, sys
from pathlib import Path
from cryptography.hazmat.primitives.serialization import load_pem_private_key
raw=sys.stdin.buffer.read()
print(json.dumps({name:load_pem_private_key(Path(name+".pem").read_bytes(),None).sign(raw).hex()
                  for name in json.loads(raw)["owners"]}))
""",
        ],
        input=data.encode(),
        cwd=state,
    )
    return {**value, "signatures": json.loads(signature)}


def exercise(state, python, request, session, admin, *, gateway=False):
    cases = json.loads((state / "cases.json").read_text())
    owner = session("459")
    assert request("/api/agent/settings", owner, '{"run_cap":"0.20"}', method="PUT")[0] == 200

    def get(path, auth):
        code, raw = request(path, auth, method="GET")
        assert code == 200, (code, raw[:120])
        return json.loads(raw)

    def turns():
        return (state / "turns").read_text().splitlines()

    @contextlib.contextmanager
    def change(kind, case, proof, actor):
        case_id = case["submission"]
        document = case["document"]
        user = proof["scope"]["user"]
        line = "property" if case == cases["property"] else "commercial_auto"
        other = "property" if line != "property" else "commercial_auto"

        def role(key):
            return (
                f"UPDATE user_role SET role_id=(SELECT id FROM role WHERE key='{key}') "
                f"WHERE user_id='{user}'"
            )

        field = " WHERE document_id='" + document + "' AND page_number=1"
        flip = {
            "role": (role("underwriting_manager"), role("underwriter")),
            "line": (
                f"UPDATE submission SET lines=ARRAY['{other}'] WHERE id='{case_id}'",
                f"UPDATE submission SET lines=ARRAY['{line}'] WHERE id='{case_id}'",
            ),
            "skill": (
                "UPDATE skill_file SET content=content||'X'",
                "UPDATE skill_file SET content=left(content,-1)",
            ),
            "document": (
                "UPDATE document_page SET text=text||'X'" + field,
                "UPDATE document_page SET text=left(text,-1)" + field,
            ),
        }
        if kind == "original":
            key = admin(f"SELECT storage_key FROM document WHERE id='{document}'")
            original = state / "originals" / key
            raw = original.read_bytes()
            original.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
        elif kind in flip:
            admin(flip[kind][0])
        elif kind == "expiry":
            wait(lambda: time.time() >= proof["expires"] + 0.02)
        elif kind == "session":
            assert request("/api/auth/logout", actor)[0] == 204
        elif kind == "delegation":
            (state / "revoked").touch()
        elif kind == "conflict":
            assert (
                request(
                    "/api/submissions/" + case_id + "/notes",
                    actor,
                    '{"text":"Concurrent verification note"}',
                )[0]
                == 201
            )
        else:
            raise AssertionError(kind)
        try:
            yield
        finally:
            if kind == "original":
                original.write_bytes(raw)
            if kind in flip:
                admin(flip[kind][1])
            if kind == "delegation":
                (state / "revoked").unlink()

    def check(boundary, kind, case):
        before = turns()
        actor = session("456")
        path = "/api/submissions/" + case["submission"]
        check_path = path + "/ai-check"
        wait(lambda: not get(check_path, actor)["running"])
        previous = get(check_path, actor)["id"]
        scope = get(path + "/agent/review-scope", actor)
        actor["X-Submission-Version"] = str(get(path, actor)["version"])
        # Allow the installed parser and four turns to finish even on slower hosts.
        proof = signed(state, python, scope, 20 if kind == "expiry" else 180)
        if boundary in ("outbound", "storage"):
            (state / "pause").write_text(boundary)
        if boundary == "omission":
            (state / "omit").touch()
        code, body = request(
            check_path,
            {**actor, "X-Workbench-Review": json.dumps(proof)},
            json.dumps({"parts": [scope["agent"]], "seen": previous, "again": True}),
        )
        assert code == 202, (code, body[:240])
        assert json.loads(body)["running"]
        latest = get(path + "/agent", actor)["agents"][0]["runs"][0]
        run = str(uuid.UUID(latest["id"]))
        assert run != case["run"] and latest["status"] == "working"

        def ended():
            status = admin(f"SELECT status FROM agent_run WHERE id='{run}'")
            return status if status != "working" else None

        if boundary == "acceptance":
            assert wait(ended) == "finished"
            wait(lambda: not get(check_path, actor)["running"])
            agent = get(path + "/agent", actor)
            assert agent["agents"][0]["runs"][0]["needs_review"]
            actor["X-Submission-Version"] = str(agent["submission_version"])
            with change(kind, case, proof, actor):
                code, reply = request(
                    path + "/agent/runs/" + run + "/review", actor, '{"decision":"accept"}'
                )
                expected = {
                    "role": (401, 403, 409, 503),
                    "delegation": (401, 403),
                    "session": (401,),
                    "line": (409,),
                    "document": (409,),
                    "original": (409,),
                    "skill": (409,),
                    "expiry": (409,),
                    "conflict": (409,),
                }
                assert code in expected[kind], (code, reply[:120])
                if kind == "conflict":
                    assert json.loads(reply)["code"] == "file_changed"
        else:
            if boundary == "omission":
                assert wait(ended) == "failed"
                (state / "omit").unlink()
                failure = admin(f"SELECT failure FROM agent_run WHERE id='{run}'")
                assert "skipped sheet 1" in failure and case["document"] in failure, failure
            else:
                wait((state / "held").exists)
                with change(kind, case, proof, actor):
                    (state / "held").unlink()
                    (state / "pause").unlink()
                    assert wait(ended) == "failed"
            assert admin(f"SELECT count(*) FROM agent_finding WHERE run_id='{run}'") == "0"
            assert (
                admin(
                    f"SELECT count(*) FROM activity_event WHERE action='agent.finding_recorded' "
                    f"AND details->>'run_id'='{run}'"
                )
                == "0"
            )
            key = admin(f"SELECT record_key FROM agent_run WHERE id='{run}'")
            record = json.loads((state / "originals" / key).read_bytes())
            assert record == {"run_id": run, "events": [], "answers": {}, "status": "failed"}
        count = len(turns()) - len(before)
        expected_count = {
            "outbound": 1 if gateway else 0,
            "storage": 4,
            "acceptance": 4,
            "omission": 4,
        }
        assert count == expected_count[boundary], (boundary, kind, count)
        if count:
            assert admin(f"SELECT list_cost FROM agent_run WHERE id='{run}'") == "0.01"
        assert admin(f"SELECT accepted_at IS NULL FROM agent_run WHERE id='{run}'") == "t"
        assert (
            admin(f"SELECT count(*) FROM agent_finding WHERE run_id='{run}' AND is_current") == "0"
        )
        current = get(path + "/agent", session("456"))["agents"][0]["runs"]
        assert [r["id"] for r in current if r["is_current"]] == [case["run"]]
        print("Protected", boundary, kind, scope["agent"], count, "turns", flush=True)

    for index, boundary in enumerate(("outbound", "storage", "acceptance")):
        changes = ["role", "session", "expiry", "line", "skill", "document", "original"]
        if not gateway:
            changes.append("delegation")
        if boundary == "acceptance":
            changes.append("conflict")
        for step, kind in enumerate(changes):
            check(boundary, kind, cases["property" if (index + step) % 2 == 0 else "auto"])
    check("omission", "missing", cases["property"])

    actor = session("456")
    path = "/api/submissions/" + cases["auto"]["submission"]

    def again():
        before = get(path + "/agent", actor)["agents"][0]["runs"]
        scope = get(path + "/agent/review-scope", actor)
        check = get(path + "/ai-check", actor)
        assert not check["running"]
        actor["X-Submission-Version"] = str(get(path, actor)["version"])
        code, body = request(
            path + "/ai-check",
            {**actor, "X-Workbench-Review": json.dumps(signed(state, python, scope, 180))},
            json.dumps({"parts": [scope["agent"]], "seen": check["id"], "again": True}),
        )
        assert code == 202, (code, body[:240])
        wait(lambda: not get(path + "/ai-check", actor)["running"])
        runs = get(path + "/agent", actor)["agents"][0]["runs"]
        assert len(runs) == len(before) + 1 and runs[0]["needs_review"]
        return runs[0]["id"]

    def accept(run):
        actor["X-Submission-Version"] = str(get(path, actor)["version"])
        return request(path + "/agent/runs/" + run + "/review", actor, '{"decision":"accept"}')

    older, newer = again(), again()
    assert accept(newer)[0] == 200
    code, reply = accept(older)
    assert code == 409 and b"superseded" in reply
    runs = get(path + "/agent", actor)["agents"][0]["runs"]
    assert [r["id"] for r in runs if r["is_current"]] == [newer]
    assert next(r for r in runs if r["id"] == older)["findings"]
    print("Only the newer accepted reading stands. The earlier one stays readable.", flush=True)
