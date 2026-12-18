"""Rehearse an approved local archive with fresh private stores and offline dependencies."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

BROWSER = Path(__file__).with_name("install-browser.mjs").resolve()


def unpack(archive: Path, target: Path) -> Path:
    checksum = archive.with_suffix(".gz.sha256").read_text().split()[0]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != checksum:
        raise SystemExit("Archive checksum mismatch")
    with tarfile.open(archive) as tar:
        if not all(item.isfile() and not item.mode & 0o077 for item in tar):
            raise SystemExit("Unexpected member type or permissions")
        tar.extractall(target, filter="data")
    root = target / archive.name.removesuffix(".tar.gz")
    subprocess.run(
        ["uv", "venv", "--offline", "--no-config", "--python", "3.14", ".venv"],
        check=True,
        cwd=root,
    )
    subprocess.run(
        [
            "uv",
            "pip",
            "sync",
            "--offline",
            "--no-config",
            "--python",
            ".venv/bin/python",
            "--require-hashes",
            "--only-binary",
            ":all:",
            "requirements.txt",
        ],
        check=True,
        cwd=root,
    )
    subprocess.run(["./workbench", "verify-files"], cwd=root, check=True)
    return root


def run(root: Path, state: Path, action: str, *, refusal: str = "") -> str:
    result = subprocess.run(
        ["./workbench", str(state), action], cwd=root, capture_output=True, text=True, timeout=140
    )
    if refusal:
        assert result.returncode != 0 and refusal in result.stderr, action
    else:
        result.check_returncode()
    print(f"{state.name} {action} passed", flush=True)
    return result.stdout


def browser(root: Path, state: Path, phase: str) -> None:
    setup = phase in {"setup", "customer"}
    action = "setup" if setup else "serve"
    shots = state.parent / (state.name + "-screenshots")
    shots.mkdir(exist_ok=True)
    log = state.parent / f"{phase}.log"
    with log.open("w") as output:
        server = subprocess.Popen(
            ["./workbench", str(state), action], cwd=root, stdout=output, stderr=subprocess.STDOUT
        )
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and server.poll() is None:
            found = re.search(r"http://127\.0\.0\.1:[0-9]+", log.read_text())
            if found:
                break
            time.sleep(0.1)
        else:
            raise RuntimeError(f"Could not start {action}")
        codes = list(state.glob("*.code"))
        assert len(codes) == (1 if setup else 2)
        assert all(path.stat().st_mode & 0o777 == 0o600 for path in codes)
        proofs = [path.read_text() for path in codes]
        subprocess.run(
            ["node", BROWSER, phase, found[0], state, shots],
            cwd=state.parent,
            check=True,
            timeout=120,
        )
        if setup:
            assert server.wait(timeout=20) == 0
            assert not (state / "database").exists()
            exported = (state / "profile.json").read_text()
            assert all(code not in exported for code in proofs)
        elif phase == "first":
            run(root, state, "install", refusal="busy")
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=110)
    assert server.returncode == 0 and not list(state.glob("*.code"))
    assert all(code not in log.read_text() for code in proofs)


def hashes(state: Path) -> dict[Path, str]:
    return {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (state / "originals").rglob("*")
        if path.is_file()
    }


def main() -> None:
    if not __debug__:
        raise SystemExit("Checks require Python assertions")
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    target = Path(tempfile.mkdtemp(prefix="uw-check-", dir="/tmp")).resolve()
    print(f"Disposable installation and screenshots in {target}", flush=True)
    root = unpack(args.archive.resolve(), target)
    customer = target / "customer"
    browser(root, customer, "customer")
    summary = run(root, customer, "summary")
    assert "example.openai.azure.com" in summary and "@carrier.example" not in summary
    assert "22222222-2222-" not in summary
    run(root, customer, "preflight", refusal="postgres.pem")
    state = target / "rehearsal"
    browser(root, state, "setup")
    assert json.loads(run(root, state, "summary"))["AI"].startswith("Off")
    run(root, state, "setup", refusal="Already configured")
    run(root, state, "preflight")
    try:
        run(root, state, "install")
        run(root, state, "verify")
        run(root, state, "tick", refusal="scheduling is off")
        browser(root, state, "first")
        before = hashes(state)
        assert len(before) == 4
        run(root, state, "stop")
        run(root, state, "install")
        browser(root, state, "restart")
        assert hashes(state) == before
    finally:
        if (state / "cluster.id").exists():
            run(root, state, "stop")
    print("Both profiles checked. File hashes and downloaded attachment survived restart.")


if __name__ == "__main__":
    main()
