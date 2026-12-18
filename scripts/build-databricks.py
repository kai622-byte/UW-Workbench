"""Build the private Apps source and separate operator kit from a clean revision."""

import argparse
import gzip
import hashlib
import io
import json
import os
import runpy
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path

shared = runpy.run_path(str(Path(__file__).with_name("build-install.py")))
capture = shared["capture"]
repo = shared["REPO"]
platform = "infra/databricks/"
entrypoints = {
    "app.yaml": "app_source/app.yaml",
    "pyproject.toml": "app_source/pyproject.toml",
    "uv.lock": "app_source/uv.lock",
    "entry.py": "app_source/api/entry.py",
    "maintenance.py": "maintenance.py",
    "brief.py": "brief.py",
    "lakeflow.py": "lakeflow.py",
    "job.json": "job.json",
    "resources.json": "resources.json",
    "profile.example.json": "profile.example.json",
}


def stage(tree: Path, kit: Path, revision: str) -> None:
    files = {platform + name: target for name, target in entrypoints.items()}
    files.update(
        {
            "docs/databricks.md": "INSTALL.md",
            "api/tests/fixtures/intelligence-demo.json": "offline/intelligence-demo.json",
            "synth/uw_synth/sanctions.py": "app_source/api/uw_synth/sanctions.py",
            "api/app/databricks/operator.py": "maintenance_actions.py",
            "api/alembic.ini": "app_source/api/alembic.ini",
            "api/migrations/env.py": "app_source/api/migrations/env.py",
        }
    )
    inputs = set(shared["BUILD"])
    for name in capture(repo, "git", "ls-tree", "-r", "--name-only", revision).splitlines():
        if (
            name.startswith("web/src/")
            and not name.startswith("web/src/test/")
            and ".test." not in name
        ):
            inputs.add(name)
        if not name.endswith(".py") or name in files:
            continue
        if name.startswith(("api/app/seed/", "api/app/development.", "api/app/routers/auth_demo.")):
            continue
        if name.startswith("api/app/installation/") and Path(name).name not in {
            "base.py",
            "release.py",
            "recovery.py",
            "__init__.py",
        }:
            continue
        if name.startswith(("api/app/", "api/migrations/versions/")):
            files[name] = "app_source/" + name
    snapshot = subprocess.check_output(
        ["git", "archive", revision, "--", *sorted(inputs | set(files))], cwd=repo
    )
    with tarfile.open(fileobj=io.BytesIO(snapshot)) as archive:
        archive.extractall(tree, filter="data")
    for source, target in files.items():
        path = kit / target
        path.parent.mkdir(parents=True, exist_ok=True)
        if (tree / source).is_symlink():
            raise SystemExit("Unexpected source symlink.")
        shutil.copyfile(tree / source, path)
    app = kit / "app_source"
    (app / "api/uw_synth/__init__.py").touch()
    lock = tomllib.loads((app / "uv.lock").read_text())
    versions = {
        (p["name"], p["version"]) for p in tomllib.loads((tree / "uv.lock").read_text())["package"]
    }
    for package in lock["package"]:
        if package.get("source") == {"virtual": "."}:
            continue
        if (package["name"], package["version"]) not in versions or package["source"] != {
            "registry": "https://pypi.org/simple"
        }:
            raise SystemExit(
                "Check the Apps dependency lock against the audited workspace versions."
            )
    subprocess.run(
        ["uv", "lock", "--check", "--offline", "--no-config"],
        cwd=app,
        env={k: os.environ[k] for k in ("PATH", "HOME")},
        check=True,
    )
    shared["build_web"](tree, app, workspace=True)
    (app / "manifest.json").write_text(
        json.dumps({"revision": revision, "platform": "azure-databricks"}) + "\n"
    )


def bundle(kit: Path, out: Path, revision: str) -> Path:
    hashes = {}
    for path in sorted(kit.rglob("*")):
        if path.is_symlink():
            raise SystemExit("Unexpected link.")
        if not path.is_file():
            continue
        name = path.relative_to(kit).as_posix()
        data = path.read_bytes()
        if path.suffix not in {
            ".py",
            ".ini",
            ".yaml",
            ".toml",
            ".lock",
            ".json",
            ".md",
            ".html",
            ".mjs",
            ".js",
            ".css",
            ".woff2",
        }:
            raise SystemExit(f"Unexpected file type in {name}")
        blocked = [
            b"/Users/",
            b"/home/",
            b"-----BEGIN PRIVATE KEY",
            b"dev-only-secret",
            b"workbench:workbench@",
        ]
        if name.startswith("app_source/"):
            blocked.extend(
                [
                    b"/auth/dev-",
                    b"X-Workbench-Login",
                    b"rehearsal:underwriter",
                    b"Sign in to the rehearsal",
                    b"Choose a role",
                    b"demo-login",
                ]
            )
        if any(x in data for x in blocked):
            raise SystemExit(f"Check private or development content in {name}")
        hashes[name] = hashlib.sha256(data).hexdigest()
    (kit / "manifest.json").write_text(
        json.dumps({"revision": revision, "sha256": hashes}, sort_keys=True, indent=2) + "\n"
    )
    name = f"uw-workbench-apps-preview-{revision[:12]}"
    target = out / (name + ".tar.gz")
    with (
        target.open("xb") as f,
        gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as gz,
        tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for item in sorted([*hashes, "manifest.json"]):
            data = (kit / item).read_bytes()
            info = tarfile.TarInfo(name + "/" + item)
            info.mode = 0o600
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    with (out / (target.name + ".sha256")).open("x") as checksum:
        checksum.write(f"{shared['digest'](target)}  {target.name}\n")
    return target


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output.resolve()
    if out.is_relative_to(repo):
        raise SystemExit("Build outside the source tree.")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if out.stat().st_uid != os.getuid() or out.stat().st_mode & 0o077:
        raise SystemExit("Use an owner-only output directory.")
    revision = capture(repo, "git", "rev-parse", "HEAD")
    if capture(repo, "git", "status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("Commit the intended changes first.")
    with tempfile.TemporaryDirectory() as temp:
        kit = Path(temp) / "kit"
        stage(Path(temp) / "source", kit, revision)
        print(bundle(kit, out, revision))


if __name__ == "__main__":
    main()
