"""A scanner failure must block publication even if the other scanner reports clean."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "ci"


def _tool(folder: Path, name: str, body: str) -> None:
    script = folder / name
    script.write_text(f"#!/bin/sh\n{body}\n")
    script.chmod(0o700)


@pytest.mark.parametrize(
    ("python_status", "lock_status", "npm_status"),
    [(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0), (0, 0, 1), (0, 0, 2)],
)
def test_both_registries_must_answer_cleanly(
    tmp_path: Path, python_status: int, lock_status: int, npm_status: int
) -> None:
    _tool(tmp_path, "uv", f'echo "python $1"\nexit {python_status}')
    _tool(
        tmp_path,
        "pnpm",
        f'echo "web $1"\ncase "$1" in\n'
        f"  install) exit {lock_status};;\n  audit) exit {npm_status};;\n  *) exit 3;;\nesac",
    )
    result = subprocess.run(
        ["bash", SCRIPTS / "dependency-audit.sh"],
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
    )
    assert (result.returncode == 0) == (python_status == lock_status == npm_status == 0)
    assert result.stdout.count("python audit") == 2
    if not lock_status:
        assert "web audit" in result.stdout


def test_docker_unavailable_means_incomplete(tmp_path: Path) -> None:
    _tool(tmp_path, "docker", "exit 1")
    result = subprocess.run(
        ["bash", SCRIPTS / "cso.sh"],
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "incomplete" in result.stderr
