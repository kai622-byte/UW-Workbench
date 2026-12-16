"""Build the private POSIX distribution from committed, allowlisted inputs."""

import argparse
import gzip
import hashlib
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

VERSION = "1.0.0-preview.1"
REPO = Path(__file__).resolve().parents[1]
BUILD = {
    "web/index.html",
    "web/setup.html",
    "web/pnpm-lock.yaml",
    "web/package.json",
    "web/vite.config.ts",
    "web/vite.setup.ts",
    "web/tsconfig.json",
    "pyproject.toml",
    "uv.lock",
    "api/pyproject.toml",
    "synth/pyproject.toml",
    "evals/pyproject.toml",
}
PAYLOAD = {
    "api/alembic.ini": "api/alembic.ini",
    "api/migrations/env.py": "api/migrations/env.py",
    "synth/uw_synth/sanctions.py": "api/uw_synth/sanctions.py",
    "scripts/installation/workbench": "workbench",
    "scripts/installation/launch.py": "launch.py",
    "docs/installation.md": "INSTALL.md",
}


def capture(directory: Path, *args: str) -> str:
    return subprocess.check_output(args, cwd=directory, text=True).strip()


def stage(tree: Path, release: Path, revision: str) -> None:
    files = dict(PAYLOAD)
    inputs = set(BUILD)
    for name in capture(REPO, "git", "ls-tree", "-r", "--name-only", revision).splitlines():
        if (
            name.startswith("web/src/")
            and not name.startswith("web/src/test/")
            and ".test." not in name
        ):
            inputs.add(name)
        if name.endswith(".py") and (
            name.startswith("api/migrations/versions/")
            or (
                name.startswith("api/app/")
                and not name.startswith(("api/app/seed/", "api/app/databricks/"))
                and name != "api/app/routers/auth_demo.py"
                and name != "api/app/development.py"
                and name != "api/app/outside/custody.py"
            )
        ):
            files[name] = name
    snapshot = subprocess.check_output(
        ["git", "archive", revision, "--", *sorted(inputs | set(files))], cwd=REPO
    )
    with tarfile.open(fileobj=io.BytesIO(snapshot)) as archive:
        archive.extractall(tree, filter="data")
    for source, target in files.items():
        path = release / target
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tree / source, path)
    (release / "api/uw_synth/__init__.py").touch()
    (release / "requirements.txt").write_text(
        capture(
            tree,
            "uv",
            "export",
            "--frozen",
            "--offline",
            "--no-dev",
            "--package",
            "uw-api",
            "--no-emit-workspace",
            "--no-header",
        )
        + "\n"
    )
    build_web(tree, release)


def build_web(tree: Path, release: Path, *, workspace: bool = False) -> None:
    web = tree / "web"
    if (capture(web, "node", "--version"), capture(web, "pnpm", "--version")) != (
        "v24.22.3",
        "10.28.0",
    ):
        raise SystemExit("Use Node 24.22.3 and pnpm 10.28.0.")
    if capture(tree, "uv", "--version").split()[1] != "0.13.7":
        raise SystemExit("Use uv 0.13.7.")
    env = {k: os.environ[k] for k in ("PATH", "HOME")}
    env.update(CI="true", TZ="UTC", COREPACK_ENABLE_NETWORK="0", LC_ALL="C")
    subprocess.run(
        ["pnpm", "install", "--offline", "--ignore-scripts", "--frozen-lockfile"],
        check=True,
        cwd=web,
        env=env,
    )
    targets = [("web", "vite.config.ts")]
    if not workspace:
        targets.append(("setup", "vite.setup.ts"))
    for folder, config in targets:
        script = """import {build} from 'vite';
          await build({configFile:process.argv[1], logLevel:"error",mode:process.argv[3],
            build:{license:{fileName:"third-party.md"},outDir:process.argv[2]}});"""
        subprocess.run(
            [
                "node",
                "--input-type=module",
                "-e",
                script,
                config,
                str(release / folder),
                "databricks" if workspace else "production",
            ],
            check=True,
            cwd=web,
            env=env,
        )


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bundle(directory: Path, out: Path, revision: str) -> Path:
    hashes = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise SystemExit("Refusing a link in the payload.")
        if path.is_file():
            name = path.relative_to(directory).as_posix()
            if (
                path.suffix not in {".py", ".ini", ".css", ".md", ".html", ".txt", ".js", ".woff2"}
                and name != "workbench"
                and not path.relative_to(directory).match("web/assets/pdf.worker.min-*.mjs")
                and not path.relative_to(directory).match("web/assets/us-counties-10m-*.json")
            ):
                raise SystemExit(f"Unexpected release file {name}")
            content = path.read_bytes()
            if any(
                x in content
                for x in (
                    b"/Users/",
                    b"/home/",
                    b"-----BEGIN PRIVATE KEY",
                    b"dev-only-secret",
                    b"workbench:workbench@",
                )
            ):
                raise SystemExit(f"Check private or development content in {name}")
            hashes[name] = hashlib.sha256(content).hexdigest()
    info = {"version": VERSION, "revision": revision, "sha256": hashes}
    (directory / "manifest.json").write_text(json.dumps(info, sort_keys=True, indent=2) + "\n")
    name = f"uw-workbench-{VERSION}-{revision[:12]}"
    target = out / f"{name}.tar.gz"
    with (
        target.open("xb") as f,
        gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as gz,
        tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for filename in sorted([*hashes, "manifest.json"]):
            content = (directory / filename).read_bytes()
            item = tarfile.TarInfo(f"{name}/{filename}")
            item.size = len(content)
            item.mode = 0o700 if filename == "workbench" else 0o600
            archive.addfile(item, io.BytesIO(content))
    with (out / (target.name + ".sha256")).open("x") as check:
        check.write(f"{digest(target)}  {target.name}\n")
    return target


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output.resolve()
    if out.is_relative_to(REPO):
        raise SystemExit("Use a private output directory outside the worktree.")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if out.stat().st_uid != os.getuid() or out.stat().st_mode & 0o077:
        raise SystemExit("Use an owner-only output directory.")
    revision = capture(REPO, "git", "rev-parse", "HEAD")
    if capture(REPO, "git", "status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("Commit the intended changes before building.")
    with tempfile.TemporaryDirectory() as temp:
        tree = Path(temp) / "source"
        release = Path(temp) / "release"
        stage(tree, release, revision)
        print(bundle(release, out, revision))


if __name__ == "__main__":
    main()
