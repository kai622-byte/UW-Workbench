"""Synthetic IT boundary. Neither the issuer nor its independent state is in the kit."""

import hashlib
import json
import os
import secrets
import sys
import time
import uuid
from pathlib import Path


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def setup(state, target):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.generate()
    (state / "authority.key").write_bytes(key.private_bytes_raw())
    deployment = str(uuid.uuid4())
    pair = digest(
        [
            target[name]
            for name in (
                "organisation",
                "workspace",
                "host",
                "app",
                "runtime",
                "migrator",
                "endpoint",
                "pg_host",
                "database",
                "volume",
                "volume_id",
            )
        ]
    )
    # The disposable custodian explicitly commissions only a pristine empty test database.
    initial = hashlib.sha256(b"").hexdigest()
    journal = {
        "state": initial,
        "head": digest([deployment, pair, initial]),
        "pair": pair,
        "deployment": deployment,
        "history": [],
    }
    (state / "journal").write_bytes(canonical(journal))
    print(
        json.dumps(
            {
                "host": "witness.test.example",
                "key": key.public_key().public_bytes_raw().hex(),
                "deployment": deployment,
            }
        )
    )


def head(state):
    return json.loads((state / "journal").read_text())["head"]


def approve(state, operation, owner):
    saved = state / ("old-" + operation)
    if os.environ.get("TRIAL_REPLAY") == "old":
        os.environ.update(json.loads(saved.read_text()))
        return
    if os.environ.get("TRIAL_SAVE"):
        saved.write_text(
            json.dumps({k: os.environ[k] for k in ("WORKBENCH_TRUST", "WORKBENCH_APPROVAL")})
        )
    proof = json.loads(os.environ["WORKBENCH_APPROVAL"])
    del proof["signatures"]
    (state / ("active-" + operation)).write_text(digest(proof))
    os.environ["WORKBENCH_CUSTODY_TOKEN"] = owner


def respond(state, req, target):
    import httpx
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    assert str(req.url) == "https://witness.test.example/v1/current"
    incoming = json.loads(req.content)
    op = incoming["operation"]
    principal = incoming["principal"]
    assert req.headers["Authorization"] == "Bearer " + principal
    assert (
        principal
        == target[
            "migrator" if op.startswith("operator-") else "job" if op == "brief" else "runtime"
        ]
    )
    if os.environ.get("TRIAL_REPLAY") == "missing" or not (state / "journal").exists():
        return httpx.Response(503)
    if os.environ.get("TRIAL_REPLAY") == "stale":
        return httpx.Response(200, content=(state / "old-answer").read_bytes())
    if (state / ("active-" + op)).read_text() != incoming["approval"]:
        return httpx.Response(403)
    journal = json.loads((state / "journal").read_text())
    if journal["pair"] != incoming["pair"] or incoming["deployment"] != journal["deployment"]:
        return httpx.Response(403)
    if incoming["action"] == "append":
        entry = incoming["entry"]
        assert op in ("serve", "operator-enrol", "operator-revoke", "operator-hold")
        assert entry["change"]["kind"] in (
            ("policy", "remove") if op == "serve" else (op.removeprefix("operator-"),)
        )
        assert entry["approval"] == incoming["approval"]
        if (entry["before"], entry["previous"]) != (journal["state"], journal["head"]):
            return httpx.Response(409)
        journal["history"].append(entry)
        journal.update(head=digest(entry), state=entry["after"])
        tmp = state / (secrets.token_hex(16) + ".tmp")
        tmp.write_bytes(canonical(journal))
        tmp.replace(state / "journal")
        if os.environ.get("TRIAL_REPLAY") == "lost":
            return httpx.Response(503)
    answer = {
        "issued": int(time.time()),
        "request": digest(incoming),
        "head": journal["head"],
        "state": journal["state"],
    }
    if incoming["action"] == "history":
        assert op == "operator-reconcile"
        answer["history"] = journal["history"]
        if os.environ.get("TRIAL_REPLAY") == "incomplete":
            answer["history"] = answer["history"][:-1]
    key = Ed25519PrivateKey.from_private_bytes((state / "authority.key").read_bytes())
    answer["signature"] = key.sign(canonical(answer)).hex()
    if os.environ.get("TRIAL_SAVE"):
        (state / "old-answer").write_bytes(canonical(answer))
    return httpx.Response(200, json=answer)


if __name__ == "__main__":
    setup(Path(sys.argv[1]), json.load(sys.stdin))


def restore(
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
):
    import re
    import shutil

    turns = (state / "turns").read_bytes()
    cases = json.loads((state / "cases.json").read_text())
    removed = cases["property"]
    kept = cases["auto"]
    digest_kept = hashlib.sha256((state / "commercial_auto.eml").read_bytes()).hexdigest()
    reason = json.dumps({"reason": "End of approved synthetic exercise"})

    def removal(case):
        return "/api/intake/emails/" + case["origin"] + "/delete"

    def original(case):
        return "/api/documents/" + case["document"] + "/content"

    def submission(case):
        return "/api/submissions/" + case["submission"]

    def inventory():
        result = command("inventory")
        snapshot = re.search("Stopped snapshot ([a-f0-9]{64})", result)[1]
        (state / "snapshot").write_text(snapshot)
        return snapshot

    def objects():
        return {
            p.relative_to(state / "originals"): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (state / "originals").rglob("*")
            if p.is_file()
        }

    def fingerprints():
        return admin(f"""select destination,fingerprint from erasure
          where email_id='{removed["origin"]}' and completed_at is not null and target is null
          order by 1,2""")

    def assert_protected():
        assert admin("select count(*) from erasure where completed_at is null") == "0"
        assert (
            admin(f"select count(*) from agent_run where submission_id='{removed['submission']}'")
            == "0"
        )
        assert (
            admin(f"select count(*) from fact where submission_id='{removed['submission']}'") == "0"
        )
        assert (
            admin(
                f"select count(*) from agent_finding where submission_id='{removed['submission']}'"
            )
            == "0"
        )
        assert objects() == remaining
        assert fingerprints() == proof

    saved = {"TRIAL_SAVE": "1"}
    old = {"TRIAL_REPLAY": "old"}
    denied = "independent recovery proof"
    # A is made with all connections drained. It includes real accepted reviews and receipts.
    command("job", extra=saved)
    before = inventory()
    admin("create database before_changes template workbench", "postgres")
    shutil.copytree(state / "originals", state / "before")
    originals = objects()
    assert any(removed["run"] in str(p) for p in originals)
    assert any(kept["run"] in str(p) for p in originals)
    audit = admin(f"""select id from activity_event where submission_id='{removed["submission"]}'
        order by id""").splitlines()
    assert audit
    with serving(saved):
        assert request("/ready", {}, method="GET")[0] == 200
        ops = session("457")
        upload = {
            **ops,
            "Content-Type": "multipart/form-data; boundary=part",
            "X-Workbench-Clearance": (state / "follow.ticket").read_text(),
        }
        code, reply = request("/api/intake/emails", upload, mail)
        assert code == 201
        transient = json.loads(reply)["id"]
        settled()
        extra = {
            p: (state / "originals" / p).read_bytes() for p in objects() if transient in p.parts
        }
        assert len(extra) >= 2
        assert request(removal({"origin": transient}), ops, reason)[0] == 200
        assert objects() == originals
        assert request(removal(removed), ops, reason)[0] == 200
        assert request(submission(removed), ops, method="GET")[0] == 404
    hold = {"email_id": kept["origin"], "sha256": digest_kept, "held": True}
    command("hold", body=hold, extra={"TRIAL_REPLAY": "lost"}, refuse=denied)
    command("check", refuse=denied)
    inventory()
    assert "Reconciled 1" in command("reconcile")
    command("revoke", body=other)
    remaining = objects()
    proof = fingerprints()
    assert len(proof.splitlines()) >= 4 and len(originals) - len(remaining) >= 3
    assert not any(removed["run"] in str(p) for p in remaining)
    assert all(originals[p] == v for p, v in remaining.items())
    assert_protected()
    later = inventory()
    assert before != later
    admin("alter database workbench rename to later", "postgres")
    admin("create database workbench template before_changes", "postgres")
    command("inventory", refuse="Unmatched originals")
    (state / "originals").rename(state / "after")
    shutil.copytree(state / "before", state / "originals")
    assert inventory() == before
    command("serve", extra=old, refuse=denied)
    command("job", extra=old, refuse=denied)
    command("check", extra={"TRIAL_REPLAY": "missing"}, refuse=denied)
    command("job", extra={"TRIAL_REPLAY": "stale"}, refuse=denied)
    command("check", refuse=denied)
    command("serve", refuse=denied)
    command("job", refuse=denied)
    command("reconcile", extra={"TRIAL_REPLAY": "incomplete"}, refuse=denied)
    assert inventory() == before
    (state / "snapshot").write_text(later)
    command("reconcile", refuse="stopped snapshot")
    inventory()
    # A later message is absent from the restored database. Only independently
    # recorded, exact remnants may accompany the approved baseline.
    key, raw = next(iter(extra.items()))
    leftover = state / "originals" / key
    leftover.parent.mkdir(parents=True, exist_ok=True)
    leftover.write_bytes(b"changed")
    command("reconcile", refuse=denied)
    assert leftover.read_bytes() == b"changed"
    leftover.write_bytes(raw)
    unexpected = leftover.with_name("unclaimed")
    unexpected.write_bytes(raw)
    command("reconcile", refuse=denied)
    assert unexpected.read_bytes() == raw
    unexpected.unlink()
    assert "Reconciled 4" in command("reconcile")
    assert admin(f"select count(*) from erasure where email_id='{transient}'") == str(
        len(extra) + 1
    )
    assert leftover.read_bytes() == raw
    assert "Physical cleanup pending" in command("reconcile")
    (state / "interrupt-removal").touch()
    command("cleanup", refuse="Cleanup incomplete")
    command("job", refuse=denied)
    command("serve", refuse=denied)
    (state / "interrupt-removal").unlink()
    command("cleanup")
    command("cleanup")
    assert_protected()
    recovered = inventory()
    assert "Reconciled 0" in command("reconcile")
    assert inventory() == recovered
    assert set(audit) <= set(
        admin("""select id from activity_event where submission_id is null
                        and details->>'redacted'='true'""").splitlines()
    )
    assert (
        admin("select count(*) from activity_event where action='installation.reconciled'") == "4"
    )
    command("serve", extra=old, refuse=denied)
    command("job")
    profile.pop("ai")
    bindings.pop("UW_MODEL")
    with serving():
        assert request("/ready", {}, method="GET")[0] == 200
        assert (
            request("/api/auth/session", {**headers, "X-Forwarded-Access-Token": other["user"]})[0]
            == 401
        )
        ops = session("457")
        for url in (
            submission(removed),
            original(removed),
            "/api/intake/emails/" + removed["origin"],
        ):
            assert request(url, ops, method="GET")[0] == 404
        assert request(removal(kept), ops, reason)[0] == 403
        assert request(original(kept), ops, method="GET")[0] == 200
        owner = session("456")
        code, body = request(submission(kept), owner, method="GET")
        assert code == 200
        owner["X-Submission-Version"] = str(json.loads(body)["version"])
        check = json.dumps({"parts": ["property"], "seen": None, "again": True})
        assert request(submission(kept) + "/ai-check", owner, check)[0] == 409
        assert request(submission(kept) + "/agent/review-scope", owner, method="GET")[0] == 409
        assert (state / "turns").read_bytes() == turns
    print(
        "Post-snapshot removal and exact remnants, older pair and approvals refused, "
        "current replay, physical receipts, "
        "retained bytes, audit, hold, revocation and default-off review passed"
    )
