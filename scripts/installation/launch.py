"""Check the extracted release before importing application modules."""

import hashlib
import json
import runpy
import sys
from pathlib import Path

directory = Path(__file__).resolve().parent


def verified() -> bool:
    manifest = directory / "manifest.json"
    if manifest.is_symlink():
        return False
    expected = json.loads(manifest.read_bytes())["sha256"]
    seen = set()
    for item in directory.iterdir():
        if item == manifest or item.name == ".venv":
            continue
        for path in [item, *item.rglob("*")]:
            if path.is_symlink():
                return False
            if path.is_dir():
                continue
            name = path.relative_to(directory).as_posix()
            if not path.is_file() or name not in expected:
                return False
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]:
                return False
            seen.add(name)
    return bool(seen) and seen == set(expected)


try:
    intact = verified()
except (ValueError, KeyError, OSError, TypeError):
    intact = False
if not intact:
    sys.exit("Release files changed or missing. Re-extract from a trusted archive.")
if sys.argv[1:] == ["verify-files"]:
    print("All release files match the manifest.")
    sys.exit(0)
sys.path.insert(0, str(directory / "api"))
runpy.run_module("app.installation", run_name="__main__", alter_sys=True)
