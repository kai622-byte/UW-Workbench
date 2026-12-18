import hashlib
import json
from pathlib import Path
from uuid import uuid4

import pytest
from app.installation.profile import Profile, Refused, validate
from pydantic import ValidationError
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


def managed() -> dict[str, object]:
    return {
        "host": "records.postgres.database.azure.com",
        "database": "book",
        "runtime": "reader",
        "migrator": "installer",
        "account": "documents123",
        "container": "originals",
        "tenant": str(uuid4()),
        "admin": str(uuid4()),
        "underwriter": str(uuid4()),
        "admin_email": "operator@company.example",
        "underwriter_email": "reader@company.example",
    }


def test_profile_is_closed_and_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "ANTHROPIC_API_KEY",
        "FOUNDRY_API_KEY",
        "INTAKE_MAILBOX",
        "SUGGESTION_INBOX",
        "AZURE_STORAGE_CONNECTION_STRING",
        "DATABASE_URL",
    ):
        monkeypatch.setenv(key, "unexpected")
    for key in (
        "LIVE_HAZARD_GRADES",
        "TICK_ON_SCHEDULE",
        "ALLOW_SET_DATE",
        "INTAKE_RESUME_ON_START",
        "SAMPLE_INBOX_ON_FIRST_START",
    ):
        monkeypatch.setenv(key, "true")
    profile = Profile()
    cfg = profile.resolve(tmp_path)
    assert cfg.auth_mode == "rehearsal"
    assert make_url(cfg.database_url).query["host"] == str(tmp_path)
    assert not any(
        (
            cfg.anthropic_api_key,
            cfg.foundry_api_key,
            cfg.intake_mailbox,
            cfg.suggestion_inbox,
            cfg.azure_storage_connection_string,
            cfg.azure_storage_account_url,
            cfg.live_hazard_grades,
            cfg.tick_on_schedule,
            cfg.allow_set_date,
            cfg.intake_resume_on_start,
            cfg.sample_inbox_on_first_start,
        )
    )
    with pytest.raises(ValidationError):
        Profile.model_validate({"model_route": "anthropic"})


def test_managed_configuration_and_secrets(tmp_path: Path) -> None:
    ai = {
        "endpoint": "https://pilot.openai.azure.com/openai/v1/",
        "deployment": "model-one",
        "effort": "low",
        "input_rate": "1.15",
        "output_rate": "8",
    }
    draft = {"customer": managed(), "ai": ai, "tick": True}
    profile = Profile.model_validate(draft)
    validate(profile, tmp_path)
    with pytest.raises(Refused):
        profile.resolve(tmp_path)
    marker = "invented-opaque-string-for-isolation"
    for file in ("runtime.password", "foundry.key", "postgres.pem"):
        (tmp_path / file).write_text(marker)
        (tmp_path / file).chmod(0o600)
    cfg = profile.resolve(tmp_path)
    assert cfg.auth_mode == "gateway"
    assert cfg.foundry_api_key == marker and cfg.model_route == cfg.agent_runner == "foundry-gpt"
    from app import llm

    assert isinstance(llm.client_for(cfg), llm.NoModelClient)
    assert cfg.model_name == "model-one" and cfg.model_effort == "low"
    assert cfg.agent_output_usd_per_million == "8" and cfg.tick_on_schedule
    assert cfg.azure_storage_account_url == "https://documents123.blob.core.windows.net"
    assert make_url(cfg.database_url).query["sslmode"] == "verify-full"
    assert marker not in profile.model_dump_json() + json.dumps(profile.summary(tmp_path))
    for bad in ({"endpoint": ai["endpoint"] + "?key=fake"}, {"input_rate": "0"}):
        with pytest.raises(ValidationError):
            Profile.model_validate({**draft, "ai": {**ai, **bad}})
    with pytest.raises(ValidationError):
        Profile.model_validate({"ai": ai})


def test_offline_package_check(tmp_path: Path) -> None:
    raw = (Path(__file__).parent / "fixtures/intelligence-demo.json").read_bytes()
    profile = Profile(reference=hashlib.sha256(raw).hexdigest())
    path = tmp_path / "reference.json"
    path.write_bytes(raw)
    assert "5" in validate(profile, tmp_path)
    path.write_bytes(raw + b" ")
    with pytest.raises(Refused):
        validate(profile, tmp_path)


def test_setup_requires_review_and_consumes_authority(tmp_path: Path) -> None:
    from app.installation.wizard import wizard
    from fastapi.testclient import TestClient

    origin = "http://127.0.0.1:50144"
    client = TestClient(wizard(tmp_path, origin, "unlock"), base_url=origin)
    headers = {"origin": origin, "x-setup": "unlock"}
    assert client.post("/unlock", json={}, headers={**headers, "origin": "null"}).status_code == 403
    assert client.post("/unlock", json={}, headers={**headers, "host": "other"}).status_code == 403
    assert client.post("/unlock", json={}, headers={**headers, "x-setup": "bad"}).status_code == 403
    r = client.post("/unlock", json={}, headers=headers)
    assert r.status_code == 200
    assert client.post("/unlock", json={}, headers=headers).status_code == 403
    headers["x-setup"] = r.json()["token"]
    assert client.post("/save", headers=headers, json={}).status_code == 409
    r = client.post("/review", headers=headers, json={"customer": {"host": "unapproved?secret"}})
    assert r.status_code == 422 and "unapproved" not in r.text
    assert not (tmp_path / "profile.json").exists()
    old = client.post("/review", headers=headers, json={"tick": True}).json()["review"]
    review = client.post("/review", headers=headers, json={}).json()["review"]
    assert client.post("/save", headers=headers, json={"review": old}).status_code == 409
    assert client.post("/save", headers=headers, json={"review": review}).status_code == 200
    assert client.post("/save", headers=headers, json={"review": review}).status_code == 403
    raw = (tmp_path / "profile.json").read_text()
    assert not Profile.model_validate_json(raw).tick
    assert "unlock" not in raw and headers["x-setup"] not in raw


def test_both_stores_must_belong_to_the_installation(tmp_path: Path) -> None:
    from app.installation.stores import Documents, check_pair

    profile = Profile()
    originals = tmp_path / "originals"
    docs = Documents(tmp_path, profile, None)
    assert docs.status() == "empty"
    originals.mkdir()
    (originals / "unrelated").write_text("keep")
    with pytest.raises(Refused):
        docs.status()
    (originals / "unrelated").unlink()
    with pytest.raises(Refused):
        check_pair(docs.status(), populated=True)
    docs.claim()
    assert docs.status() == "pending"
    check_pair(docs.status(), populated=False)
    with pytest.raises(Refused):
        Documents(tmp_path, Profile(), None).status()
    with pytest.raises(FileExistsError):
        docs.claim()
    check_pair(docs.status(), populated=True)
    docs.finish()
    assert docs.status() == "complete"
    with pytest.raises(Refused):
        check_pair(docs.status(), populated=False)
    (originals / "installation.id").unlink()
    with pytest.raises(Refused):
        docs.status()


def test_managed_container_is_private_and_exclusive(tmp_path: Path) -> None:
    from unittest.mock import MagicMock

    from app.installation.stores import Documents
    from azure.storage.blob import ContainerClient

    profile = Profile.model_validate({"customer": managed()})
    container = MagicMock(spec=ContainerClient)
    docs = Documents(tmp_path, profile, container)
    props = container.get_container_properties.return_value
    props.public_access = "blob"
    with pytest.raises(Refused):
        docs.status()
    props.public_access = None
    container.get_blob_client.return_value.exists.return_value = False
    container.list_blob_names.return_value = ["untouched.pdf"]
    with pytest.raises(Refused):
        docs.status()
    container.upload_blob.assert_not_called()
    container.list_blob_names.return_value = []
    assert docs.status() == "empty"
    docs.claim()
    container.upload_blob.assert_called_once_with(
        "installation.id", str(profile.organisation).encode(), overwrite=False
    )
    with pytest.raises(Refused):
        Documents(tmp_path, profile, None)


def test_rehearsal_cannot_adopt_other_cluster(tmp_path: Path) -> None:
    from app.installation.cluster import check_identity

    profile = Profile()
    (tmp_path / "database").mkdir()
    with pytest.raises(Refused):
        check_identity(tmp_path, profile)
    (tmp_path / "cluster.id").write_text(str(uuid4()))
    with pytest.raises(Refused):
        check_identity(tmp_path, profile)


def test_enrol_is_explicit_and_cannot_change_an_existing_account(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.agent import settings
    from app.config import get_settings
    from app.enums import RoleKey
    from app.installation.stores import Mapping, enrol, revoke
    from app.models import User
    from sqlalchemy import select

    existing = db.scalars(select(User).where(User.name == "Priya Venkataraman")).one()
    customer = managed()
    profile = Profile.model_validate(
        {"customer": customer, "organisation": existing.organisation_id}
    )
    person = Mapping(object_id=uuid4(), email="second@carrier.example", role=RoleKey.UNDERWRITER)
    with pytest.raises(Refused):
        enrol(db, Profile(), person)
    enrol(db, profile, person)
    db.flush()
    user = db.scalars(select(User).where(User.email == person.email)).one()
    assert user.external_subject == f"{customer['tenant']}:{person.object_id}"
    assert user.role_keys == {RoleKey.UNDERWRITER}
    for new in (
        person.model_copy(update={"email": "other@carrier.example"}),
        person.model_copy(update={"object_id": uuid4()}),
    ):
        with pytest.raises(Refused):
            enrol(db, profile, new)
    with pytest.raises(Refused):
        revoke(db, profile, person.model_copy(update={"email": "other@carrier.example"}))
    revoke(db, profile, person)
    db.flush()
    assert not user.is_active
    with pytest.raises(Refused):
        revoke(db, profile, person)
    monkeypatch.setattr(get_settings(), "installed_org", str(existing.organisation_id))
    with pytest.raises(settings.Refused):
        settings.change(db, existing, web_enabled=True)


def test_offline_installation_explains_disabled_reading(tmp_path: Path) -> None:
    from app import llm

    cfg = Profile().resolve(tmp_path)
    with pytest.raises(llm.ModelUnavailable, match="AI is off"):
        llm.client_for(cfg).structured(
            task="test", prompt_version="offline", system="No request", parts=[], schema={}
        )


def test_temporary_authority_expires(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.installation import wizard
    from fastapi.testclient import TestClient

    origin = "http://127.0.0.1:50188"
    monkeypatch.setattr(wizard, "monotonic", lambda: 0)
    client = TestClient(wizard.wizard(tmp_path, origin, "once"), base_url=origin)
    headers = {"origin": origin, "x-setup": "once"}
    headers["x-setup"] = client.post("/unlock", json={}, headers=headers).json()["token"]
    receipt = client.post("/review", json={}, headers=headers).json()["review"]
    monkeypatch.setattr(wizard, "monotonic", lambda: wizard.TTL)
    assert client.post("/save", json={"review": receipt}, headers=headers).status_code == 403
    assert not (tmp_path / "profile.json").exists()


def test_windows_setup_only_accepts_an_offline_rehearsal(tmp_path: Path) -> None:
    from app.installation.profile import WindowsProfile
    from app.installation.wizard import wizard
    from fastapi.testclient import TestClient

    origin = "http://127.0.0.1:50999"
    client = TestClient(wizard(tmp_path, origin, "unlock", windows=True), base_url=origin)
    headers = {"origin": origin, "x-setup": "unlock"}
    unlocked = client.post("/unlock", json={}, headers=headers).json()
    assert unlocked["windows"] is True
    headers["x-setup"] = unlocked["token"]
    for forbidden in ({"tick": True}, {"reference": "a" * 64}, {"customer": managed()}):
        old = client.post("/review", headers=headers, json={}).json()["review"]
        result = client.post("/review", headers=headers, json=forbidden)
        assert result.status_code == 422 and "Windows" in result.text
        assert client.post("/save", headers=headers, json={"review": old}).status_code == 409
        with pytest.raises(ValidationError):
            WindowsProfile.model_validate_json(Profile.model_validate(forbidden).model_dump_json())
    review = client.post("/review", headers=headers, json={}).json()
    assert "127.0.0.1" in review["summary"]["Records"]
    assert client.post("/save", headers=headers, json={"review": review["review"]}).is_success
    saved = WindowsProfile.model_validate_json((tmp_path / "profile.json").read_bytes())
    assert not any((saved.tick, saved.customer, saved.ai, saved.reference))


@pytest.mark.parametrize("replacement", ["none", "file", "socket", "symlink"])
def test_gateway_expires_under_lease_without_unlinking_replacements(
    monkeypatch: pytest.MonkeyPatch, replacement: str
) -> None:
    import os
    import socket
    import tempfile
    import threading
    import time
    from typing import Any

    import uvicorn
    from app.config import get_settings
    from app.installation import service

    monkeypatch.setattr(service, "web_app", lambda: object())
    monkeypatch.setattr(get_settings(), "auth_mode", "gateway")
    timers = []
    monkeypatch.setattr(threading.Timer, "start", lambda timer: timers.append(timer))
    with tempfile.TemporaryDirectory(dir="/tmp") as folder, socket.socket(socket.AF_UNIX) as other:
        root = Path(folder)
        path = root / "workbench.sock"
        unrelated = root / "other"
        unrelated.write_text("kept")

        def stop(code: int) -> None:
            assert code == 70 and path.exists() == (replacement != "none")
            raise SystemExit(code)

        monkeypatch.setattr(os, "_exit", stop)

        def run(self: Any, sockets: list[socket.socket]) -> None:
            assert path.is_socket()
            if replacement != "none":
                path.unlink()
                if replacement == "file":
                    path.write_text("keep")
                elif replacement == "socket":
                    other.bind(str(path))
                    other.listen()
                else:
                    path.symlink_to(unrelated)
            timers[-1].function()

        monkeypatch.setattr(uvicorn.Server, "run", run)
        with pytest.raises(SystemExit):
            service.serve(root, 0, expires=int(time.time()) + 60)
        assert unrelated.read_text() == "kept"
        if replacement == "none":
            assert not path.exists()
        else:
            with pytest.raises(OSError):
                service.serve(root, 0, expires=int(time.time()) + 60)
            assert path.exists()
        if replacement == "socket":
            with socket.socket(socket.AF_UNIX) as probe:
                probe.connect(str(path))
