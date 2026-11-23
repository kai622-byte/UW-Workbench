"""The review pack (docs/review-pack/) against the code it describes (docs/lanes/bg-review-pack.md).

- The model inventory is generated, and the generated page is the committed one; every call
  to a model under `api/app` belongs to a row of its notes, and every client class is named.
  The generator refuses notes it cannot join with the code.
- Nothing under `api/app` imports the answer-key stand-in or a model SDK outside `app.llm`.
- The secret scan's rule for the workbench's own key matches a key the code makes.
- Every file the pack cites exists, and every symbol cited with a file is in it.
- Every row of the decision log resolves to its source.
- The pack holds no address: no Azure host name, no identifier of a tenant or subscription.

No database: these tests read files and import modules.
"""

from __future__ import annotations

import ast
import functools
import importlib
import itertools
import re
import tomllib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from uw_evals import model_inventory

ROOT = model_inventory.ROOT
PACK = ROOT / "docs" / "review-pack"
API_APP = ROOT / "api" / "app"


@functools.cache
def _python_files() -> tuple[Path, ...]:
    return tuple(sorted(API_APP.rglob("*.py")))


@functools.cache
def _source(path: Path) -> str:
    return path.read_text()


@functools.cache
def _tree(path: Path) -> ast.Module:
    return ast.parse(_source(path))


def _relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


# -- the model inventory: the page is the code's -----------------------------------------------


def test_the_committed_inventory_is_a_fresh_one() -> None:
    page = model_inventory.PAGE
    assert page.exists(), f"{_relative(page)} is missing: run `{model_inventory.COMMAND}`"
    assert page.read_text() == model_inventory.render(), (
        f"{_relative(page)} differs from the code and the notes: run `{model_inventory.COMMAND}`"
    )


# -- every call to a model belongs to a row --------------------------------------------------
#
# Each `.structured(...)` call under api/app is found in the syntax tree. Its `task=` and
# `prompt_version=` are resolved to the values they can take, from the module as imported: a
# literal, a module constant (`TASK`, `prompts.SPOT_TASK`), every value of a dict subscripted
# (`TASKS[kind]`), both branches of a conditional, and the returns of a function of the same
# module (`ask_version(version)`). Anything else fails the test, so a task name made up at run
# time cannot slip past. The (task, version) pairs the code can send must be exactly the pairs
# of the notes, and each row's `called_from` must cite the file and function of its call.


class Unresolved(Exception):
    pass


@dataclass(frozen=True)
class CallSite:
    path: str
    line: int
    function: str
    pairs: frozenset[tuple[str, str]]


def _module_of(path: Path) -> ModuleType:
    parts = list(path.relative_to(ROOT / "api").with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return importlib.import_module(".".join(parts))


def _object(expr: ast.expr, module: ModuleType) -> Any:
    """The object a name or a dotted name stands for, in the module's namespace."""
    if isinstance(expr, ast.Name):
        if not hasattr(module, expr.id):
            raise Unresolved(f"`{expr.id}` is not a name of the module")
        return getattr(module, expr.id)
    if isinstance(expr, ast.Attribute):
        base = _object(expr.value, module)
        if not hasattr(base, expr.attr):
            raise Unresolved(f"`{ast.unparse(expr)}` does not resolve")
        return getattr(base, expr.attr)
    raise Unresolved(f"`{ast.unparse(expr)}` is not a name")


def _keyed(
    expr: ast.expr, module: ModuleType, functions: Mapping[str, ast.FunctionDef]
) -> dict[object, str]:
    """The values an argument can take, keyed by the dict key they come from (or by
    themselves when they come from no dict)."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return {expr.value: expr.value}
    if isinstance(expr, ast.Subscript):
        table = _object(expr.value, module)
        if not isinstance(table, Mapping) or not all(isinstance(v, str) for v in table.values()):
            raise Unresolved(f"`{ast.unparse(expr.value)}` is not a dict of strings")
        return dict(table)
    if isinstance(expr, ast.IfExp):
        return _keyed(expr.body, module, functions) | _keyed(expr.orelse, module, functions)
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id in functions:
        found: dict[object, str] = {}
        for node in ast.walk(functions[expr.func.id]):
            if isinstance(node, ast.Return):
                if node.value is None:
                    raise Unresolved(f"`{expr.func.id}` returns nothing")
                found |= _keyed(node.value, module, functions)
        return found
    value = _object(expr, module)
    if not isinstance(value, str):
        raise Unresolved(f"`{ast.unparse(expr)}` is not a string")
    return {value: value}


def _is_structured_call(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "structured"
    )


@dataclass(frozen=True)
class ModelCall:
    node: ast.Call
    function: str  # the innermost function around the call; "" at a module's top level
    hands_on: str  # the class whose `structured` passes its caller's task on; "" if none


def _hands_on(call: ast.Call, method: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Whether `call`, inside a method named `structured`, passes the method's own `task` and
    `prompt_version` parameters on unchanged: a client answering for its caller, as
    RecordedModelClient does for the live client. A literal, another name, or a parameter
    the method assigns to before the call is not passing on."""
    if method.name != "structured":
        return False
    own = {a.arg for a in [*method.args.posonlyargs, *method.args.args, *method.args.kwonlyargs]}
    keywords = {k.arg: k.value for k in call.keywords if k.arg is not None}
    assigned = {
        target.id
        for node in ast.walk(method)
        for target in (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.target]
            if isinstance(node, ast.AugAssign | ast.AnnAssign | ast.NamedExpr | ast.For)
            else []
        )
        if isinstance(target, ast.Name)
    }
    return all(
        isinstance(keywords.get(name), ast.Name)
        and keywords[name].id == name  # type: ignore[attr-defined]
        and name in own
        and name not in assigned
        for name in ("task", "prompt_version")
    )


def _model_calls(tree: ast.Module) -> list[ModelCall]:
    """Every `.structured(...)` call in a module, with the function around it, and whether
    it is a client's method passing its caller's task on."""
    found: list[ModelCall] = []

    def visit(node: ast.AST, owner: ast.ClassDef | None, function: ast.AST | None) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, child, None)
            elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                # A method is a function directly in a class's body; one inside it is not.
                visit(child, owner if function is None else None, child)
            else:
                if isinstance(child, ast.Call) and _is_structured_call(child):
                    method = function if owner is not None else None
                    hands_on = (
                        owner.name
                        if owner is not None
                        and isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef)
                        and _hands_on(child, method)
                        else ""
                    )
                    name = getattr(function, "name", "") if function is not None else ""
                    found.append(ModelCall(child, name, hands_on))
                visit(child, owner, function)

    visit(tree, None, None)
    return found


@functools.cache
def _call_sites() -> tuple[CallSite, ...]:
    sites: list[CallSite] = []
    problems: list[str] = []
    for path in _python_files():
        # A file without the word holds no call.
        if "structured" not in _source(path):
            continue
        tree = _tree(path)
        functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        for call in _model_calls(tree):
            # The one call excused: in api/app/llm.py, a client's `structured` handing its
            # caller's task on (RecordedModelClient to the live client). The caller's own
            # call is the one with a row. Any other call in llm.py is checked like the rest.
            if path == API_APP / "llm.py" and call.hands_on:
                continue
            node = call.node
            where = f"{_relative(path)}:{node.lineno}"
            arguments = {k.arg: k.value for k in node.keywords if k.arg is not None}
            if "task" not in arguments or "prompt_version" not in arguments:
                problems.append(f"{where}: name `task=` and `prompt_version=` in the call")
                continue
            module = _module_of(path)
            try:
                tasks = _keyed(arguments["task"], module, functions)
                versions = _keyed(arguments["prompt_version"], module, functions)
            except Unresolved as exc:
                problems.append(f"{where}: {exc}")
                continue
            same_key = (
                isinstance(arguments["task"], ast.Subscript)
                and isinstance(arguments["prompt_version"], ast.Subscript)
                and ast.dump(arguments["task"].slice) == ast.dump(arguments["prompt_version"].slice)
            )
            if same_key:
                # TASKS[kind] with PDF_PROMPT_VERSIONS[kind]: paired by the key.
                if tasks.keys() != versions.keys():
                    problems.append(f"{where}: the two dicts have different keys")
                    continue
                pairs = {(tasks[k], versions[k]) for k in tasks}
            else:
                pairs = set(itertools.product(tasks.values(), versions.values()))
            sites.append(CallSite(_relative(path), node.lineno, call.function, frozenset(pairs)))
    assert not problems, "Model calls the inventory cannot read:\n" + "\n".join(problems)
    return tuple(sites)


def test_only_the_recorded_client_handing_on_is_excused() -> None:
    """In api/app/llm.py exactly one call is left out: RecordedModelClient's, which hands its
    caller's task to the live client."""
    excused = [c for c in _model_calls(_tree(API_APP / "llm.py")) if c.hands_on]
    assert [(c.hands_on, c.function) for c in excused] == [("RecordedModelClient", "structured")]


EXTRA_CALLS = {
    "a function that runs a task": """
def run_agent(client):
    return client.structured(task="agent.run", prompt_version="agent-1")
""",
    "a call at the top level": """
REPLY = get_client().structured(task="agent.run", prompt_version="agent-1")
""",
    "a client's method naming a task of its own": """
class AgentClient:
    def structured(self, *, task, prompt_version, **rest):
        return self._live.structured(task="agent.run", prompt_version=prompt_version, **rest)
""",
    "a client's method changing the task before handing it on": """
class AgentClient:
    def structured(self, *, task, prompt_version, **rest):
        task = "agent.run"
        return self._live.structured(task=task, prompt_version=prompt_version, **rest)
""",
    "a name the method was not given": """
class AgentClient:
    def structured(self, *, prompt_version, **rest):
        return self._live.structured(task=task, prompt_version=prompt_version, **rest)
""",
    "a function inside a client's method": """
class AgentClient:
    def structured(self, *, task, prompt_version, **rest):
        def run(task, prompt_version):
            return self._live.structured(task=task, prompt_version=prompt_version, **rest)
        return run("agent.run", prompt_version)
""",
    "a method of another name": """
class AgentClient:
    def run(self, *, task, prompt_version, **rest):
        return self._live.structured(task=task, prompt_version=prompt_version, **rest)
""",
}


@pytest.mark.parametrize("extra", EXTRA_CALLS.values(), ids=EXTRA_CALLS.keys())
def test_a_new_call_in_the_model_module_is_not_excused(extra: str) -> None:
    """A copy of api/app/llm.py with one more model call: the new call is checked like any
    other, and the one excused call stays the only one."""
    calls = _model_calls(ast.parse(_source(API_APP / "llm.py") + "\n\n" + extra))
    assert [c.hands_on for c in calls if c.hands_on] == ["RecordedModelClient"]
    assert len([c for c in calls if not c.hands_on]) == 1


def _notes() -> dict[str, Any]:
    return model_inventory.load_notes()


def _noted_pairs() -> dict[tuple[str, str], str]:
    """(task, prompt version) for each row of the notes, with the row's `called_from`."""
    pairs: dict[tuple[str, str], str] = {}
    for row in _notes()["tasks"]:
        version = model_inventory.resolve_version(row["version_from"]).value
        pair = (row["task"], version)
        assert pair not in pairs, f"Two rows of the notes for {pair}"
        pairs[pair] = row["called_from"]
    return pairs


def test_every_model_call_belongs_to_a_row() -> None:
    sites = _call_sites()
    assert sites, "No call to `structured` found under api/app"
    in_code = {pair for site in sites for pair in site.pairs}
    noted = _noted_pairs()
    unlisted = sorted(in_code - noted.keys())
    stale = sorted(noted.keys() - in_code)
    assert not unlisted, (
        f"The code calls a model for (task, prompt version) pairs the inventory does not list:"
        f" {unlisted}. Add a row to docs/review-pack/model-inventory.toml and run"
        f" `{model_inventory.COMMAND}`."
    )
    assert not stale, f"Rows of the inventory no call in api/app makes: {stale}"
    for site in sites:
        for pair in sorted(site.pairs):
            called_from = noted[pair]
            assert f"`{site.path}`" in called_from and f"`{site.function}`" in called_from, (
                f"The row for {pair} says it is called from {called_from!r}, but a call is in"
                f" `{site.path}` (`{site.function}`), line {site.line}"
            )


def _task_constants() -> dict[str, str]:
    """Every task name a module under api/app holds at its top level, with where: a `TASK`
    or `*_TASK` string, or the values of a `TASKS` or `*_TASKS` dict. Each must be a literal,
    so that none is missed."""
    found: dict[str, str] = {}
    problems: list[str] = []
    for path in _python_files():
        for node in _tree(path).body:
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            else:
                continue
            for target in targets:
                if not isinstance(target, ast.Name):
                    continue
                where = f"{_relative(path)} ({target.id})"
                if target.id == "TASK" or target.id.endswith("_TASK"):
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        found[value.value] = where
                    else:
                        problems.append(f"{where} is not a literal string")
                elif target.id == "TASKS" or target.id.endswith("_TASKS"):
                    if isinstance(value, ast.Dict) and all(
                        isinstance(v, ast.Constant) and isinstance(v.value, str)
                        for v in value.values
                    ):
                        for v in value.values:
                            assert isinstance(v, ast.Constant)
                            found[str(v.value)] = where
                    else:
                        problems.append(f"{where} is not a literal dict of strings")
    assert not problems, "Task names the inventory cannot read:\n" + "\n".join(problems)
    return found


def test_every_task_name_in_the_code_is_in_the_notes() -> None:
    """The task names the code holds as constants, as well as those its calls use: a name
    defined and not yet called is listed too, so the inventory hears of it first."""
    named = _task_constants()
    for site in _call_sites():
        for task, _ in site.pairs:
            named.setdefault(task, f"{site.path}, line {site.line}")
    noted = {row["task"] for row in _notes()["tasks"]}
    missing = sorted(f"{task} ({where})" for task, where in named.items() if task not in noted)
    assert missing == [], f"Task names missing from the inventory: {missing}"


def test_every_client_class_is_named() -> None:
    in_code = {cls.__name__ for cls in model_inventory.client_classes()}
    assert "ModelClient" not in in_code
    named = {client["name"] for client in _notes()["clients"]}
    assert in_code == named, (
        f"The classes in api/app/llm.py that answer a model call are {sorted(in_code)};"
        f" the inventory's [[clients]] name {sorted(named)}"
    )
    for route in _notes()["routes"]:
        if route["status"] == "built":
            assert route.get("client") in in_code, f"Route {route['name']!r} names no client"
        else:
            assert route["status"] == "in progress" and route.get("lane"), route["name"]
            assert "client" not in route, f"Route {route['name']!r} is not built yet"


# -- the generator refuses what it cannot join ---------------------------------------------


@pytest.mark.parametrize(
    ("spec", "refusal"),
    [
        ("app.risk.prompts.PROMPT_VERSION", "is not module:NAME"),
        ("app.no_such_module:VERSION", "no module"),
        ("app.risk.prompts:NO_SUCH_NAME", "has no NO_SUCH_NAME"),
        ("app.risk.prompts:PROMPT_VERSION[APPLICATION]", "is not a dict"),
        ("app.extraction.builtin.prompts:PDF_PROMPT_VERSIONS[NO_SUCH_KIND]", "no key"),
        ("app.extraction.builtin.prompts:PDF_PROMPT_VERSIONS", "is not a string"),
        ("string:digits", "is not in the repository"),
        ("sys:platform", "has no file"),
    ],
)
def test_the_generator_refuses_a_version_it_cannot_read(spec: str, refusal: str) -> None:
    with pytest.raises(model_inventory.NotesError, match=re.escape(refusal)):
        model_inventory.resolve_version(spec)


TASK_FIELDS = ("task", "purpose", "version_from", "prompt", "called_from", "sent", "checked_by")


@pytest.mark.parametrize("field", [*TASK_FIELDS, "recorded_in"])
def test_the_generator_refuses_a_row_without_a_field(field: str) -> None:
    notes = _notes()
    del notes["tasks"][0][field]
    with pytest.raises(model_inventory.NotesError, match=f"`{field}`"):
        model_inventory.render(notes)


@pytest.mark.parametrize(
    "broken",
    [
        {"clients": {"name": "AnthropicModelClient"}},
        {"routes": ["Anthropic API"]},
        {"tasks": []},
        {"intro": "text, not a table"},
        {"stand_in": {}},
        {"routes": [{"name": "A route", "status": "maybe", "note": "x"}]},
    ],
)
def test_the_generator_refuses_malformed_notes(broken: dict[str, Any]) -> None:
    with pytest.raises(model_inventory.NotesError):
        model_inventory.render(_notes() | broken)


def test_the_command_says_when_the_page_is_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    page = tmp_path / "model-inventory.md"
    monkeypatch.setattr(model_inventory, "PAGE", page)
    assert model_inventory.main(["--check"]) == 1
    page.write_text("An old page\n")
    assert model_inventory.main(["--check"]) == 1
    assert model_inventory.COMMAND in capsys.readouterr().err
    assert model_inventory.main([]) == 0
    assert page.read_text() == model_inventory.render()
    assert model_inventory.main(["--check"]) == 0

    notes = tmp_path / "notes.toml"
    notes.write_text('[intro]\ntext = "only an introduction"\n')
    monkeypatch.setattr(model_inventory, "NOTES", notes)
    assert model_inventory.main(["--check"]) == 2
    assert "model inventory:" in capsys.readouterr().err


# -- what the code must not do ---------------------------------------------------------------


def _imports(path: Path) -> Iterator[str]:
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module


def test_the_answer_key_stand_in_is_for_tests_only() -> None:
    """Nothing under api/app names uw_evals: no import statement, and no import by name at
    run time, can do without the name."""
    found = [_relative(path) for path in _python_files() if "uw_evals" in _source(path)]
    assert found == [], f"api/app refers to uw_evals: {found}"


MODEL_SDKS = ("anthropic", "openai", "azure.ai")


def test_only_the_model_module_imports_a_model_sdk() -> None:
    """So a model call cannot bypass `structured`, and the inventory sees every call."""
    found = [
        f"{_relative(path)} imports {name}"
        for path in _python_files()
        if path != API_APP / "llm.py"
        for name in _imports(path)
        if any(name == sdk or name.startswith(f"{sdk}.") for sdk in MODEL_SDKS)
    ]
    assert found == [], found


# -- the secret scan's own rule --------------------------------------------------------------


def test_the_secret_scan_finds_a_sender_key_as_the_code_makes_it() -> None:
    """The rule in .gitleaks.toml against app.ingestion.keys.new_key(), wherever a key may sit
    in a file. (gitleaks reads the regex as Go's; this one means the same in Python's.)"""
    from app.ingestion.keys import new_key

    config = tomllib.loads((ROOT / ".gitleaks.toml").read_text())
    (rule,) = [r for r in config["rules"] if r["id"] == "workbench-sender-key"]
    pattern = re.compile(rule["regex"])
    for _ in range(200):
        key, prefix, _ = new_key()
        for text in (key, f'"{key}"', f"x{key}", f"\\n{key}\n", f"%20{key}&", f"KEY={key} # note"):
            match = pattern.search(text)
            assert match is not None, f"The rule misses a key in {text.replace(key, '<key>')!r}"
            assert match.group(rule["secretGroup"]) == key
        assert pattern.search(f"{prefix}_...") is None
        assert pattern.search(f"{key}x") is None, "A longer token is not a key"


# -- citations ---------------------------------------------------------------------------------
#
# The pack cites a file as a backticked path from the repository root, and a symbol with it as
# `path` (`symbol`) or `path`, `symbol`. A path that does not exist, a symbol not in its file,
# a line number, or a path that leaves out its first folder fails.

PATH_PREFIXES = (
    "api/",
    "web/",
    "synth/",
    "evals/",
    "infra/",
    "docs/",
    "scripts/",
    ".github/",
    ".gstack/",
)
ROOT_FILES = {
    "uv.lock",
    "compose.yaml",
    ".env.example",
    ".gitleaks.toml",
    "Makefile",
    "AGENTS.md",
    "CLAUDE.md",
    "pyproject.toml",
}
NOT_A_PATH = ("<", "*", "{", "…")
CODE_SPAN = re.compile(r"`([^`\n]+)`")
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)


def _unfenced(text: str) -> str:
    """The text without its fenced blocks (a diagram's source, a command), lines kept."""
    return FENCE.sub(lambda block: "\n" * block.group(0).count("\n"), text)


def _as_path(token: str) -> str | None:
    """The repository path a backticked token cites, or None if it cites none."""
    if any(c in token for c in NOT_A_PATH):
        return None
    word = token.split()[0] if token.split() else ""
    if word.startswith(PATH_PREFIXES) or word in ROOT_FILES:
        return word.split("#")[0]
    return None


@dataclass(frozen=True)
class Citation:
    source: str
    path: str
    symbol: str | None


def _citations(text: str, source: str) -> Iterator[Citation]:
    text = _unfenced(text)
    spans = list(CODE_SPAN.finditer(text))
    for index, span in enumerate(spans):
        path = _as_path(span.group(1))
        if path is None:
            continue
        symbol = None
        if index + 1 < len(spans):
            following = spans[index + 1]
            between = text[span.end() : following.start()]
            if between in (" (", ", ") and _as_path(following.group(1)) is None:
                symbol = following.group(1)
        yield Citation(source, path, symbol)


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _pack_citations() -> list[Citation]:
    found: list[Citation] = []
    for page in sorted(PACK.glob("*.md")):
        found += _citations(page.read_text(), _relative(page))
    notes = PACK / "model-inventory.toml"
    for text in _strings(tomllib.loads(notes.read_text())):
        found += _citations(text, _relative(notes))
    return found


def test_the_pack_has_its_pages() -> None:
    expected = {
        "README.md",
        "data-flow.md",
        "threat-model.md",
        "model-inventory.toml",
        "model-inventory.md",
        "decisions.md",
        "supply-chain.md",
    }
    missing = sorted(name for name in expected if not (PACK / name).exists())
    assert missing == [], f"Missing from docs/review-pack/: {missing}"


def test_every_cited_file_and_symbol_exists() -> None:
    citations = _pack_citations()
    assert citations, "The pack cites no file"
    problems: list[str] = []
    for c in citations:
        target = ROOT / c.path
        if re.search(r":\d+$", c.path):
            problems.append(f"{c.source}: `{c.path}` cites a line number; cite a symbol")
        elif not target.exists():
            problems.append(f"{c.source}: `{c.path}` does not exist")
        elif c.symbol is not None:
            if not target.is_file():
                problems.append(f"{c.source}: `{c.path}` is a folder; cite `{c.symbol}`'s file")
            elif c.symbol not in target.read_text():
                problems.append(f"{c.source}: `{c.symbol}` is not in `{c.path}`")
    assert problems == [], "\n".join(problems)


def test_citations_start_at_the_repository_root() -> None:
    """`app/llm.py` would escape the check above: the root's first folder is part of a path.
    The decision log's headings are left out: they quote their source word for word, and the
    test below checks them against it."""
    quoted = {line for line, _ in _decision_rows()} if (PACK / "decisions.md").exists() else set()
    problems = [
        f"{page.name} line {number}: `{span.group(1)}`"
        for page in sorted(PACK.glob("*.md"))
        for number, line in enumerate(_unfenced(page.read_text()).splitlines(), start=1)
        if not (page.name == "decisions.md" and number in quoted)
        for span in CODE_SPAN.finditer(line)
        if span.group(1).startswith(("app/", "tests/", "e2e/", "src/", "uw_synth/", "uw_evals/"))
    ]
    assert problems == [], "Cite from the repository root (api/app/...):\n" + "\n".join(problems)


# -- the decision log ------------------------------------------------------------------------

DECISION_HEADER = "| Reference | Heading in the source | Date | Status | Source |"
STATUSES = ("decided", "proposed", "replaced", "open")


def _cells(row: str) -> list[str]:
    inner = row.strip()
    inner = inner.removeprefix("|").removesuffix("|")
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", inner)]


def _normalised(text: str) -> str:
    return " ".join(text.replace("*", "").replace("`", "").split())


def _decision_rows() -> Iterator[tuple[int, list[str]]]:
    lines = (PACK / "decisions.md").read_text().splitlines()
    for start, line in enumerate(lines):
        if line.strip() != DECISION_HEADER:
            continue
        for number in itertools.count(start + 2):
            if number >= len(lines) or not lines[number].strip().startswith("|"):
                break
            yield number + 1, _cells(lines[number])


def test_every_decision_row_resolves_to_its_source() -> None:
    rows = list(_decision_rows())
    assert rows, f"docs/review-pack/decisions.md has no table headed {DECISION_HEADER}"
    problems: list[str] = []
    for line, cells in rows:
        where = f"decisions.md line {line}"
        if len(cells) != 5:
            problems.append(f"{where}: {len(cells)} cells, not 5")
            continue
        _, heading, _, status, source = cells
        if not status.lower().startswith(STATUSES):
            problems.append(f"{where}: status {status!r} starts with none of {STATUSES}")
        paths = [p for p in (_as_path(t) for t in CODE_SPAN.findall(source)) if p]
        if len(CODE_SPAN.findall(source)) != 1 or len(paths) != 1:
            problems.append(f"{where}: the source cell holds one backticked path, not {source!r}")
            continue
        target = ROOT / paths[0]
        if not target.is_file():
            problems.append(f"{where}: `{paths[0]}` is not a file")
        elif _normalised(heading) not in _normalised(target.read_text()):
            problems.append(f"{where}: {heading!r} is not in `{paths[0]}`")
    assert problems == [], "\n".join(problems)


# -- no address ------------------------------------------------------------------------------

AZURE_HOSTS = (
    "azurecontainerapps.io",
    "azurewebsites.net",
    "vault.azure.net",
    "blob.core.windows.net",
    "database.azure.com",
    "azurecr.io",
    "onmicrosoft.com",
)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)


def _pack_texts() -> Iterator[tuple[str, str]]:
    for path in sorted(PACK.rglob("*")):
        if not path.is_file():
            continue
        try:
            yield _relative(path), path.read_text()
        except UnicodeDecodeError:
            continue  # an image


@pytest.mark.parametrize("host", AZURE_HOSTS)
def test_the_pack_holds_no_azure_host(host: str) -> None:
    found = [name for name, text in _pack_texts() if host in text.lower()]
    assert found == [], f"{host} in {found}"


def test_the_pack_holds_no_identifier() -> None:
    """A tenant, a subscription, an application or a resource is named by a UUID."""
    found = [name for name, text in _pack_texts() if UUID.search(text)]
    assert found == [], f"A UUID in {found}"
