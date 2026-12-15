"""Windows rehearsal policy and cluster boundaries, also exercised on a POSIX build host."""

from pathlib import Path

import pytest
from app.installation.profile import Refused


def test_missing_database_is_not_a_new_install(tmp_path: Path) -> None:
    from app.installation.windows import Local, check_state

    profile = Local()
    assert check_state(tmp_path, profile) == "empty"
    (tmp_path / "applied.sha256").write_text("wrong")
    with pytest.raises(Refused):
        check_state(tmp_path, profile)
    (tmp_path / "applied.sha256").unlink()
    originals = tmp_path / "originals"
    originals.mkdir()
    (originals / "installation.id").write_text(str(profile.organisation))
    with pytest.raises(Refused):
        check_state(tmp_path, profile)
    assert not (tmp_path / "database").exists()


def test_database_is_loopback_only_and_requires_scram(tmp_path: Path) -> None:
    from app.installation.windows import Local

    profile = Local()
    profile._port = 52189
    database = tmp_path / "database"
    database.mkdir()
    for name in ("installer", "workbench"):
        (database / (name + ".password")).write_text(name * 8)
    runtime = profile.database(tmp_path)
    migration = profile.database(tmp_path, migrate=True)
    assert runtime.password != migration.password
    assert runtime.username == "workbench" and migration.username == "installer"
    for url in (runtime, migration):
        assert url.host == "127.0.0.1" and url.port == 52189
        assert url.query["require_auth"] == "scram-sha-256"
        assert url.password and url.password not in str(url) and url.password not in str(profile)
