"""Cross-build the private Windows 11 x64 installation from a clean commit."""

import argparse
import hashlib
import json
import ntpath
import os
import re
import runpy
import shutil
import struct
import subprocess
import tempfile
import urllib.request
from pathlib import Path, PureWindowsPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

shared = runpy.run_path(str(Path(__file__).with_name("build-install.py")))
capture = shared["capture"]
REPO = shared["REPO"]
ARCHIVES = {
    "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip": (
        "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
    ),
    "https://get.enterprisedb.com/postgresql/postgresql-17.12-4-windows-x64-binaries.zip": (
        "a8cc32b7b87f849fe02f53a07a08f5f3fea1941bd607d347f1454e0502806a08"
    ),
    "https://download.osgeo.org/postgis/windows/pg17/postgis-bundle-pg17-3.7.0x64.zip": (
        "719f633cb69fc847edb8caed5bf2e90e6c2c5f41dad198272ab9e1f4aadaeb76"
    ),
}

PG_TOOLS = [
    "postgres.exe",
    "pg_ctl.exe",
    "initdb.exe",
    "libintl-9.dll",
    "libpq.dll",
    "icuuc67.dll",
    "libzstd.dll",
    "libssl-3-x64.dll",
    "icuin67.dll",
    "libxml2.dll",
    "libcrypto-3-x64.dll",
    "liblz4.dll",
    "libiconv-2.dll",
    "icudt67.dll",
    "zlib1.dll",
    "libcurl.dll",
]
GIS_LIBS = [
    "libgeos_c.dll",
    "libstdc++-6.dll",
    "libwinpthread-1.dll",
    "libxml2-2.dll",
    "libprotobuf-c-1.dll",
    "libproj_9.dll",
    "libgcc_s_seh-1.dll",
    "libgeos.dll",
    "liblzma-5.dll",
    "libtiff-6.dll",
    "libsqlite3-0.dll",
    "libjpeg-8.dll",
    "libLerc.dll",
    "libdeflate.dll",
    "libjbig-0.dll",
    "libwebp-7.dll",
    "libsharpyuv-0.dll",
]


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def download(cache: Path, url: str) -> Path:
    path = cache / url.rsplit("/", 1)[1]
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=cache, delete_on_close=False) as f:
            with urllib.request.urlopen(url, timeout=120) as source:
                shutil.copyfileobj(source, f)
            f.close()
            if digest(Path(f.name)) != ARCHIVES[url]:
                raise SystemExit(f"Unexpected download for {path.name}")
            os.link(f.name, path)
    if path.is_symlink() or digest(path) != ARCHIVES[url]:
        raise SystemExit(f"Archive checksum failed for {path.name}")
    return path


def include(archive: ZipFile, prefix: str, dest: Path, names: list[str]) -> None:
    for name in names:
        if name.endswith("/"):
            continue
        path = dest / name
        if ".." in path.parts or not path.is_relative_to(dest):
            raise SystemExit("Unexpected runtime path.")
        path.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(prefix + name) as src, path.open("xb") as out:
            shutil.copyfileobj(src, out)


def runtime(release: Path, cache: Path) -> None:
    python, pg, gis = (download(cache, url) for url in ARCHIVES)
    home = release / "python"
    with ZipFile(python) as archive:
        include(archive, "", home, archive.namelist())
    (home / "python314._pth").write_text("python314.zip\n.\npackages\n..\\api\n")
    packages = home / "packages"
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--no-config",
            "--no-python-downloads",
            "--python-version",
            "3.14",
            "--python-platform",
            "windows",
            "--target",
            str(packages),
            "--require-hashes",
            "--only-binary",
            ":all:",
            "--link-mode",
            "copy",
            "--strict",
            "-r",
            str(release / "requirements.txt"),
        ],
        check=True,
        cwd=release,
    )
    # Cross-target uv creates build-host entry points. Only the imported packages ship.
    shutil.rmtree(packages / "bin")
    for record in packages.glob("*.dist-info/RECORD"):
        lines = record.read_bytes().splitlines(keepends=True)
        record.write_bytes(b"".join(line for line in lines if not line.startswith(b"bin/")))
    db = release / "pgsql"
    with ZipFile(pg) as archive:
        names = [f"bin/{name}" for name in PG_TOOLS]
        names += [
            "server_license.txt",
            "commandlinetools_3rd_party_licenses.txt",
            "lib/plpgsql.dll",
            "lib/dict_snowball.dll",
        ]
        for item in archive.namelist():
            name = item.removeprefix("pgsql/")
            if (
                (name.startswith("lib/") and "_and_" in name and name.endswith(".dll"))
                or name.startswith("share/extension/plpgsql")
                or (
                    name.startswith("share/")
                    and not name.startswith(("share/doc/", "share/locale/", "share/extension/"))
                )
            ):
                names.append(name)
        include(archive, "pgsql/", db, names)
    with ZipFile(gis) as archive:
        prefix = gis.stem + "/"
        names = [f"bin/{name}" for name in GIS_LIBS]
        names += [
            "lib/postgis-3.dll",
            "LICENSE",
            "bin/COPYING",
            "README.txt",
            "share/extension/postgis.control",
            "share/extension/postgis--3.7.0.sql",
        ]
        names.extend(
            item.removeprefix(prefix)
            for item in archive.namelist()
            if item.startswith(prefix + "share/contrib/postgis-3.7/proj/")
        )
        include(archive, prefix, db, names)


def pe64(file: Path) -> None:
    with file.open("rb") as f:
        if f.read(2) != b"MZ":
            raise SystemExit(f"Missing PE header in {file}")
        f.seek(60)
        f.seek(struct.unpack("<I", f.read(4))[0])
        if f.read(6) != b"PE\0\0\x64\x86":
            raise SystemExit(f"Expected Windows AMD64 in {file}")


def build(go: Path, dest: Path, payload: Path | None = None) -> None:
    flags = "-s -w -buildid= -H=windowsgui"
    if payload:
        flags += (
            f" -X main.payloadHash={digest(payload)} -X main.payloadSize={payload.stat().st_size}"
        )
    subprocess.run(
        [
            "go",
            "build",
            "-mod=readonly",
            "-trimpath",
            "-buildvcs=false",
            "-ldflags",
            flags,
            "-o",
            str(dest),
            ".",
        ],
        cwd=go,
        check=True,
        env={
            **os.environ,
            "CGO_ENABLED": "0",
            "GOOS": "windows",
            "GOARCH": "amd64",
            "GOWORK": "off",
            "GOTOOLCHAIN": "local",
            "GOFLAGS": "",
        },
    )
    pe64(dest)
    if payload:
        with dest.open("ab") as f, payload.open("rb") as src:
            shutil.copyfileobj(src, f)


def package(release: Path, payload: Path, revision: str, go: Path) -> str:
    constants = (go / "package.go").read_text().splitlines()

    def constant(key: str) -> str:
        return next(
            x.split(" = ")[1].strip('"') for x in constants if x.startswith(f"const {key} = ")
        )

    names = set()
    hashes = {}
    for path in sorted(release.rglob("*")):
        name = path.relative_to(release).as_posix()
        if (
            path.is_symlink()
            or name.casefold() in names
            or ntpath.isreserved(str(PureWindowsPath(name)))
        ):
            raise SystemExit(f"Invalid package path {name}")
        names.add(name.casefold())
        if path.is_file():
            if path.suffix.lower() in (".exe", ".dll", ".pyd"):
                pe64(path)
            data = path.read_bytes()
            pem = rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----\s*[A-Za-z0-9+/]{16}"
            if re.search(pem, data) or any(
                secret in data
                for secret in (
                    str(Path.home()).encode(),
                    b"dev-only-secret",
                    b"workbench:workbench@",
                )
            ):
                raise SystemExit(f"Review private content in {name}")
            hashes[name] = hashlib.sha256(data).hexdigest()
    version = constant("version")
    manifest = {
        "version": version,
        "build": int(constant("build")),
        "product": constant("product"),
        "revision": revision,
        "sources": ARCHIVES,
        "sha256": hashes,
    }
    (release / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    with ZipFile(payload, "x") as archive:
        for name in ["manifest.json", *sorted(hashes)]:
            info = ZipInfo(name)
            info.external_attr = 0o100600 << 16
            archive.writestr(
                info, (release / name).read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=6
            )
    return version


def private(path: Path) -> Path:
    path = path.resolve()
    if path.is_relative_to(REPO):
        raise SystemExit("Use private directories outside the worktree.")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise SystemExit("Use owner-only directories.")
    return path


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    out, cache = private(args.output), private(args.cache)
    revision = capture(REPO, "git", "rev-parse", "HEAD")
    if capture(REPO, "git", "status", "--porcelain"):
        raise SystemExit("Commit the intended changes first.")
    with tempfile.TemporaryDirectory(dir=out) as temp:
        root = Path(temp)
        release = root / "release"
        shared["stage"](root / "source", release, revision)
        for name in (
            "workbench",
            "launch.py",
            "INSTALL.md",
            "api/app/installation/__main__.py",
            "api/app/installation/cluster.py",
        ):
            (release / name).unlink()
        (release / "Windows.md").write_bytes(
            subprocess.check_output(["git", "show", f"{revision}:docs/windows.md"], cwd=REPO)
        )
        go = root / "windows"
        go.mkdir()
        for name in capture(
            REPO, "git", "ls-tree", "-r", "--name-only", revision, "scripts/windows"
        ).splitlines():
            (go / Path(name).name).write_bytes(
                subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=REPO)
            )
        if capture(go, "go", "env", "GOVERSION") != "go1.27.5":
            raise SystemExit("Use Go 1.27.5 with GOTOOLCHAIN=local.")
        build(go, release / "Workbench.exe")
        shutil.copyfile(
            Path(capture(go, "go", "env", "GOROOT")) / "LICENSE", release / "Go-LICENSE.txt"
        )
        shutil.copyfile(
            Path(capture(go, "go", "list", "-m", "-f", "{{.Dir}}", "golang.org/x/sys")) / "LICENSE",
            release / "x-sys-LICENSE.txt",
        )
        runtime(release, cache)
        payload = root / "runtime.zip"
        version = package(release, payload, revision, go)
        target = out / f"UW-Workbench-{version}-{revision[:12]}-windows-x64-setup.exe"
        build(go, root / "setup.exe", payload)
        os.link(root / "setup.exe", target)
        with target.with_suffix(".exe.sha256").open("x") as f:
            f.write(f"{digest(target)}  {target.name}\n")
        shutil.copyfile(release / "manifest.json", out / (target.stem + ".manifest.json"))
        print(target)


if __name__ == "__main__":
    main()
