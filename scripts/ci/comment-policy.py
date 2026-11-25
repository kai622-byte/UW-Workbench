"""Check source comments for delivery history and milestone promises."""

import ast
import io
import json
import re
import subprocess
import sys
import tokenize
from collections.abc import Iterator
from pathlib import Path

RULES = {
    "Keep dated owner attributions in the governing document": (
        r"\bthe owner,? \d{1,2} (?:and \d{1,2} )?[a-z]{3,9} 20\d\d\b"
    ),
    "Keep PR history in Git": r"\b(?:first|second|third) (?:pull request|PR)\b",
    "Remove the lane-only annotation": r"^\(?(?:lane )?`?m\d+[a-z]?(?:-[a-z0-9-]+)?`?\)?[.!]?$",
    "Keep milestone forecasts in the plan": (
        r"\b(?:comes with|waits for|will ship in) (?:M\d+|milestone \d+)\b"
        r"|\bM\d+ (?:will|adds)\b"
    ),
}
WEB = {".ts", ".tsx", ".js", ".jsx"}


def comments(path: Path, source: str) -> Iterator[tuple[int, str]]:
    if path.suffix == ".py":
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                yield token.start[0], token.string[1:]
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node, clean=False)
                if doc:
                    yield node.body[0].lineno, doc
    elif path.suffix == ".css":
        for match in re.finditer(r"/\*(.*?)\*/", source, flags=re.DOTALL):
            yield source.count("\n", 0, match.start()) + 1, match[1]
    else:
        for number, line in enumerate(source.splitlines(), 1):
            if line.lstrip().startswith("#"):
                yield number, line.lstrip()[1:]


def main() -> int:
    files = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "-z"]).decode()
    entries = []
    web = []
    for name in files.split("\0"):
        path = Path(name)
        if name.startswith(("api/migrations/", "docs/")) or not path.is_file():
            continue
        if path.suffix in WEB:
            web.append(name)
        elif path.suffix in {".py", ".css", ".sh", ".yml", ".yaml"} or path.name in {
            "Makefile",
            "Dockerfile",
            "Dockerfile.static",
        }:
            entries.extend((name, n, s) for n, s in comments(path, path.read_text()))
    if web:
        out = subprocess.check_output(["node", "scripts/ci/web-comments.cjs", *web])
        entries.extend(json.loads(out))

    failed = False
    for name, number, comment in entries:
        words = " ".join(
            re.sub(r"^\s*\* ?", "", line).strip() for line in comment.splitlines()
        ).strip()
        for message, pattern in RULES.items():
            if re.search(pattern, words, flags=re.IGNORECASE):
                print(f"{name}:{number}: {message}", file=sys.stderr)
                failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
