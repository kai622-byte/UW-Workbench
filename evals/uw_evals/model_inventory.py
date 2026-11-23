"""Write the model inventory of the review pack (docs/lanes/bg-review-pack.md, section 3).

    uv run python -m uw_evals.model_inventory           # write docs/review-pack/model-inventory.md
    uv run python -m uw_evals.model_inventory --check   # exit 1 if the committed page differs

The page joins two sources. The code gives what it holds: each task's prompt version
(through the task's `version_from`), the default model, effort and mode (`app.config.Settings`)
and the classes that answer a model call (`app.llm`). `docs/review-pack/model-inventory.toml`
gives what code cannot say: what is sent, what checks the answer, where it is recorded.
`api/tests/test_review_pack.py` fails when the page is stale or the notes and the code part.

The output is deterministic: no date, no machine's path, nothing from the environment.
"""

from __future__ import annotations

import argparse
import importlib
import re
import sys
import tomllib
import typing
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "docs" / "review-pack" / "model-inventory.toml"
PAGE = ROOT / "docs" / "review-pack" / "model-inventory.md"
COMMAND = "uv run python -m uw_evals.model_inventory"

_VERSION_FROM = re.compile(r"^(?P<module>[\w.]+):(?P<name>\w+)(?:\[(?P<member>\w+)\])?$")


class NotesError(Exception):
    """The notes cannot be joined with the code: a key is missing or a reference is wrong."""


@dataclass(frozen=True)
class Version:
    """A prompt version, and the file and constant it was read from."""

    value: str
    path: str
    symbol: str


def source_path(module: ModuleType) -> str:
    """The module's file, relative to the repository root, with forward slashes."""
    file = getattr(module, "__file__", None)  # a built-in module has none
    if file is None:
        raise NotesError(f"{module.__name__} has no file")
    path = Path(file).resolve()
    if not path.is_relative_to(ROOT):
        raise NotesError(f"{module.__name__} is not in the repository")
    return path.relative_to(ROOT).as_posix()


def resolve_version(spec: str) -> Version:
    """Read `module:NAME`, or `module:NAME[MEMBER]` for a dict keyed by an enum member."""
    match = _VERSION_FROM.match(spec)
    if match is None:
        raise NotesError(f"version_from {spec!r} is not module:NAME or module:NAME[MEMBER]")
    try:
        module = importlib.import_module(match["module"])
    except ImportError as exc:
        raise NotesError(f"version_from {spec!r}: no module {match['module']}") from exc
    if not hasattr(module, match["name"]):
        raise NotesError(f"version_from {spec!r}: {match['module']} has no {match['name']}")
    value: object = getattr(module, match["name"])
    member = match["member"]
    if member is not None:
        if not isinstance(value, Mapping):
            raise NotesError(f"version_from {spec!r}: {match['name']} is not a dict")
        keyed = [v for k, v in value.items() if getattr(k, "name", k) == member]
        if len(keyed) != 1:
            raise NotesError(f"version_from {spec!r}: no key {member} in {match['name']}")
        value = keyed[0]
    if not isinstance(value, str):
        raise NotesError(f"version_from {spec!r} is not a string")
    return Version(value, source_path(module), match["name"])


def client_classes() -> list[type]:
    """The classes in `app.llm` that answer a model call (have `structured`), in the order
    the module defines them; the `ModelClient` protocol itself is not one."""
    from app import llm

    return [
        obj
        for obj in vars(llm).values()
        if isinstance(obj, type)
        and obj.__module__ == llm.__name__
        and callable(getattr(obj, "structured", None))
        and not typing.is_protocol(obj)
    ]


def load_notes(path: Path | None = None) -> dict[str, Any]:
    return tomllib.loads((path or NOTES).read_text())


def _text(notes: Mapping[str, Any], table: str) -> str:
    section = notes.get(table)
    if not isinstance(section, Mapping) or not isinstance(section.get("text"), str):
        raise NotesError(f"[{table}] needs a `text`")
    return str(section["text"]).strip()


def _field(entry: Mapping[str, Any], key: str, where: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise NotesError(f"{where} needs `{key}`")
    return value.strip()


def _rows(notes: Mapping[str, Any], key: str) -> list[Mapping[str, Any]]:
    """The notes' array of tables `[[key]]`; absent is none."""
    rows = notes.get(key, [])
    if not isinstance(rows, list) or not all(isinstance(row, Mapping) for row in rows):
        raise NotesError(f"`{key}` is an array of tables ([[{key}]])")
    return rows


def _cell(text: str) -> str:
    """Markdown for one table cell: one line, no unescaped pipe."""
    return " ".join(text.split()).replace("|", "\\|")


def _model_section() -> list[str]:
    from app.config import Settings

    fields = Settings.model_fields
    rows = [
        ("The model", "model_name"),
        ("Effort", "model_effort"),
        ("Mode (`live`, `record` or `replay`)", "model_mode"),
    ]
    lines = [
        "## The model",
        "",
        "A task cannot choose a model: `structured` takes none, and every client is built"
        " with the configured one (`api/app/llm.py`, `get_client`). The defaults below are"
        " those of `api/app/config.py` (`Settings`); a deployment may set each one in the"
        " environment variable beside it.",
        "",
        "| Setting | Default | Environment variable |",
        "|---|---|---|",
    ]
    for label, name in rows:
        lines.append(f"| {label} | `{fields[name].default}` | `{name.upper()}` |")
    return lines


def _clients_section(notes: Mapping[str, Any]) -> list[str]:
    described = {
        _field(c, "name", "[[clients]]"): _field(c, "role", "[[clients]]")
        for c in _rows(notes, "clients")
    }
    lines = [
        "## The clients",
        "",
        "The classes in `api/app/llm.py` that answer a model call, read from the module.",
        "",
        "| Class | What it does |",
        "|---|---|",
    ]
    for cls in client_classes():
        role = described.get(cls.__name__, "**Not described in the notes.**")
        lines.append(f"| `api/app/llm.py` (`{cls.__name__}`) | {_cell(role)} |")
    return lines


def _routes_section(notes: Mapping[str, Any]) -> list[str]:
    lines = [
        "## The routes",
        "",
        "Where a model call can go.",
        "",
        "| Route | Status | Client | Note |",
        "|---|---|---|---|",
    ]
    for route in _rows(notes, "routes"):
        name = _field(route, "name", "[[routes]]")
        status = _field(route, "status", f"route {name!r}")
        if status == "built":
            shown = "Built"
            client = f"`{_field(route, 'client', f'route {name!r}')}`"
        elif status == "in progress":
            shown = f"In progress, lane `{_field(route, 'lane', f'route {name!r}')}`"
            client = "None yet"
        else:
            raise NotesError(f"route {name!r}: status is `built` or `in progress`")
        note = _field(route, "note", f"route {name!r}")
        lines.append(f"| {_cell(name)} | {shown} | {client} | {_cell(note)} |")
    return lines


def _tasks_section(notes: Mapping[str, Any]) -> list[str]:
    tasks = _rows(notes, "tasks")
    if not tasks:
        raise NotesError("the notes list no [[tasks]]")
    summary = [
        "## The tasks",
        "",
        f"{len(tasks)} rows, {len({t.get('task') for t in tasks})} task names. The prompt"
        " version is read from the constant named under each task; the test that compares"
        " this page with the code also checks that every call to a model under `api/app`"
        " belongs to a row.",
        "",
        "| Task | Prompt version | Prompt | Called from |",
        "|---|---|---|---|",
    ]
    details: list[str] = []
    for entry in tasks:
        task = _field(entry, "task", "[[tasks]]")
        variant = entry.get("variant")
        label = f"`{task}`" + (f", {variant}" if variant else "")
        where = f"task {task!r}" + (f" ({variant})" if variant else "")
        version = resolve_version(_field(entry, "version_from", where))
        prompt = _field(entry, "prompt", where)
        called_from = _field(entry, "called_from", where)
        summary.append(
            f"| {_cell(label)} | `{version.value}` | {_cell(prompt)} | {_cell(called_from)} |"
        )
        details += [
            "",
            f"### {label}",
            "",
            _field(entry, "purpose", where),
            "",
            f"- **Prompt:** {prompt}, version `{version.value}`, read from"
            f" `{version.path}` (`{version.symbol}`).",
            f"- **Called from:** {called_from}.",
            f"- **What is sent:** {_field(entry, 'sent', where)}",
            f"- **What checks the answer:** {_field(entry, 'checked_by', where)}",
            f"- **Where the model and the prompt version are recorded:**"
            f" {_field(entry, 'recorded_in', where)}",
        ]
    return summary + details


def render(notes: Mapping[str, Any] | None = None) -> str:
    """The whole page, from the code and the notes."""
    notes = load_notes() if notes is None else notes
    blocks = [
        [
            f"<!-- Generated by `{COMMAND}`. Do not edit: change"
            " docs/review-pack/model-inventory.toml or the code, then run the command. -->",
            "",
            "# The model inventory",
            "",
            f"Generated by `{COMMAND}` from the code and"
            " `docs/review-pack/model-inventory.toml`; `api/tests/test_review_pack.py` fails"
            " when this page and the code part.",
        ],
        [_text(notes, "intro")],
        _model_section(),
        _clients_section(notes),
        _routes_section(notes),
        _tasks_section(notes),
        ["## The answer-key stand-in", "", _text(notes, "stand_in")],
        [_text(notes, "closing")],
    ]
    return "\n\n".join("\n".join(block).strip() for block in blocks) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the review pack's model inventory.")
    parser.add_argument(
        "--check", action="store_true", help="exit 1 if the committed page differs from a fresh one"
    )
    args = parser.parse_args(argv)
    try:
        page = render()
    except NotesError as exc:
        print(f"model inventory: {exc}", file=sys.stderr)
        return 2
    shown = PAGE.relative_to(ROOT).as_posix() if PAGE.is_relative_to(ROOT) else str(PAGE)
    if args.check:
        if not PAGE.exists() or PAGE.read_text() != page:
            print(f"{shown} is out of date: run `{COMMAND}`", file=sys.stderr)
            return 1
        print(f"{shown} is up to date")
        return 0
    PAGE.write_text(page)
    print(f"wrote {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
