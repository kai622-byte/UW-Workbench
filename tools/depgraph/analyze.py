"""Build the module graph of this repository and check it.

Reads Python (with `ast`) and TypeScript (with regular expressions) imports, then reports:

- import cycles, split into those that bite at import time and those that only exist through
  function-level or type-only imports;
- layering rules (who may import whom), kept as data in `RULES`;
- coupling numbers per module (fan-in, fan-out, instability, transitive reach);
- modules nothing imports, and the longest chain of dependencies;
- third-party packages each module uses.

Standard library only, so it runs anywhere the repository does.
"""

from __future__ import annotations

import ast
import posixpath
import re
import sys
from collections import defaultdict, deque
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

Kind = Literal["runtime", "lazy", "type"]
_STRENGTH: dict[Kind, int] = {"runtime": 2, "lazy": 1, "type": 0}

# (directory, area). Anything below a directory belongs to its area.
SCAN: tuple[tuple[str, str], ...] = (
    ("api/app", "api"),
    ("api/migrations", "migrations"),
    ("api/tests", "api-tests"),
    ("synth/uw_synth", "synth"),
    ("synth/tests", "synth-tests"),
    ("web/src", "web"),
)
# Directories that are importable Python packages, and the dotted name they answer to.
PY_ROOTS = {"api/app": "app", "synth/uw_synth": "uw_synth"}
# Modules that are started rather than imported, so having no importers is expected.
ENTRY_POINTS = frozenset(
    {"api/app/main.py", "api/app/seed.py", "synth/uw_synth/cli.py", "web/src/main.tsx"}
)


# -- what the graph is made of -------------------------------------------------------------


@dataclass(frozen=True)
class Node:
    id: str  # repository-relative path
    area: str
    label: str
    lines: int

    @property
    def is_test(self) -> bool:
        return self.area.endswith("-tests")


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    kind: Kind  # runtime: at import time; lazy: inside a function; type: only for type checkers


@dataclass(frozen=True)
class Metrics:
    fan_in: int  # modules that import this one
    fan_out: int  # modules this one imports
    instability: float | None  # fan_out / (fan_in + fan_out); 1 is easy to change, 0 is depended on
    dependencies: int  # everything reachable by following imports
    dependents: int  # everything that reaches this module
    layer: int  # 0 for modules nothing imports; one more than the deepest importer


# -- the rules -----------------------------------------------------------------------------


@dataclass(frozen=True)
class ImportRule:
    """Files under `sources` must not import files under `forbidden` (or any test file)."""

    name: str
    why: str
    sources: tuple[str, ...]
    forbidden: tuple[str, ...] = ()
    forbid_tests: bool = False


@dataclass(frozen=True)
class PackageRule:
    """Third-party `packages` may only be imported by files under `allowed_in`."""

    name: str
    why: str
    packages: tuple[str, ...]
    allowed_in: tuple[str, ...] = ()
    include_tests: bool = False


Rule = ImportRule | PackageRule

# Test files may import anything, so rules never apply to them as the importing side.
RULES: tuple[Rule, ...] = (
    ImportRule(
        "The generator stands alone",
        "synth describes the outside world and must run without the API or the web app. "
        "The API seeds from it, never the reverse.",
        sources=("synth/uw_synth/",),
        forbidden=("api/", "web/"),
    ),
    ImportRule(
        "Models are the bottom layer",
        "Tables must not know about routes, response shapes, workflow, sign-in or storage.",
        sources=("api/app/models/",),
        forbidden=(
            "api/app/routers/",
            "api/app/schemas.py",
            "api/app/workflow.py",
            "api/app/activity.py",
            "api/app/auth/",
            "api/app/main.py",
            "api/app/seed.py",
            "api/app/storage.py",
        ),
    ),
    ImportRule(
        "Business rules do not depend on HTTP",
        "Workflow, permissions and the activity log must be usable by background jobs and "
        "the agent, not only by routes.",
        sources=("api/app/workflow.py", "api/app/activity.py", "api/app/auth/"),
        forbidden=("api/app/routers/", "api/app/main.py", "api/app/schemas.py"),
    ),
    ImportRule(
        "Routers do not call each other",
        "Shared logic belongs below the routers, where every router can reach it.",
        sources=("api/app/routers/",),
        forbidden=("api/app/routers/",),
    ),
    ImportRule(
        "Nothing in the app imports main",
        "main wires the app together; it sits at the top.",
        sources=("api/app/",),
        forbidden=("api/app/main.py",),
    ),
    ImportRule(
        "Production code never imports tests",
        "Test helpers must not ship with, or shape, the product.",
        sources=("api/app/", "synth/uw_synth/", "web/src/"),
        forbid_tests=True,
    ),
    ImportRule(
        "UI primitives know nothing about the app",
        "Components in ui/ are generic building blocks: no data, no pages, no sign-in.",
        sources=("web/src/components/ui/",),
        forbidden=(
            "web/src/pages/",
            "web/src/App.tsx",
            "web/src/lib/api.ts",
            "web/src/lib/auth.tsx",
            "web/src/components/AppShell.tsx",
            "web/src/components/StageBadge.tsx",
        ),
    ),
    ImportRule(
        "lib sits below components and pages",
        "Helpers and the API client must not depend on what is drawn with them.",
        sources=("web/src/lib/",),
        forbidden=("web/src/components/", "web/src/pages/", "web/src/App.tsx"),
    ),
    ImportRule(
        "Pages are independent of each other",
        "Shared pieces go in components/ or lib/.",
        sources=("web/src/pages/",),
        forbidden=("web/src/pages/",),
    ),
    PackageRule(
        "Azure is the only cloud",
        "The platform is Azure. No AWS SDKs.",
        packages=("boto3", "botocore", "s3transfer", "mypy_boto3_s3"),
    ),
    PackageRule(
        "The Azure SDK stays behind one module",
        "Each Azure service sits behind a small module with a local stand-in, so the stack "
        "still runs offline.",
        packages=("azure",),
        allowed_in=("api/app/storage.py",),
    ),
)


@dataclass(frozen=True)
class Violation:
    rule: str
    why: str
    source: str
    target: str  # a node id, or a package name for a package rule
    kind: str  # the import's kind, or "package"


# -- the result ----------------------------------------------------------------------------


@dataclass
class Report:
    nodes: dict[str, Node]
    edges: list[Edge]
    externals: dict[str, list[str]]  # node id -> third-party packages it imports
    metrics: dict[str, Metrics]
    cycles: list[list[str]]  # import-time cycles: these break things
    soft_cycles: list[list[str]]  # cycles that exist only through lazy or type-only imports
    violations: list[Violation]
    unreferenced: list[str]
    chain: list[str]  # the longest chain of imports, importer first
    rules: Sequence[Rule]
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.cycles and not self.violations

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": [
                {
                    "id": n.id,
                    "label": n.label,
                    "area": n.area,
                    "test": n.is_test,
                    "lines": n.lines,
                    "layer": m.layer,
                    "fanIn": m.fan_in,
                    "fanOut": m.fan_out,
                    "instability": None if m.instability is None else round(m.instability, 2),
                    "dependencies": m.dependencies,
                    "dependents": m.dependents,
                    "external": self.externals.get(n.id, []),
                }
                for n in self.nodes.values()
                for m in (self.metrics[n.id],)
            ],
            "edges": [{"s": e.source, "t": e.target, "kind": e.kind} for e in self.edges],
            "cycles": self.cycles,
            "softCycles": self.soft_cycles,
            "violations": [
                {
                    "rule": v.rule,
                    "why": v.why,
                    "source": v.source,
                    "target": v.target,
                    "kind": v.kind,
                }
                for v in self.violations
            ],
            "unreferenced": self.unreferenced,
            "chain": self.chain,
            "rules": [{"name": r.name, "why": r.why} for r in self.rules],
            "warnings": self.warnings,
        }


# -- reading the source --------------------------------------------------------------------


def _discover(root: Path, scan: Sequence[tuple[str, str]]) -> dict[str, str]:
    """Repository-relative path -> area, for every Python and TypeScript file."""
    found: dict[str, str] = {}
    for directory, area in scan:
        base = root / directory
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix not in {".py", ".ts", ".tsx"}:
                continue
            if {"__pycache__", "node_modules"} & set(path.parts):
                continue
            rel = path.relative_to(root).as_posix()
            is_web_test = rel.startswith("web/src/") and (
                ".test." in path.name or rel.startswith("web/src/test/")
            )
            found[rel] = "web-tests" if is_web_test else area
    return found


def _label(rel: str) -> str:
    """A short name for display: no top directory, no extension, packages end in a slash."""
    if rel.startswith("web/src/"):
        rel = "web/" + rel[len("web/src/") :]  # keeps App and main apart from the API's modules
    else:
        for prefix in ("api/", "synth/"):
            if rel.startswith(prefix):
                rel = rel[len(prefix) :]
                break
    stem = rel.rsplit(".", 1)[0]
    return stem[: -len("__init__")] if stem.endswith("/__init__") or stem == "__init__" else stem


def _py_module_name(rel: str) -> str | None:
    for prefix, dotted in PY_ROOTS.items():
        if rel.startswith(prefix + "/") and rel.endswith(".py"):
            parts = rel[len(prefix) + 1 : -len(".py")].split("/")
            if parts[-1] == "__init__":
                parts = parts[:-1]
            return ".".join([dotted, *parts])
    return None


@dataclass(frozen=True)
class _PyImport:
    module: str  # absolute dotted name
    names: tuple[str, ...]  # what `from module import ...` pulls in; empty for `import module`
    kind: Kind


def _is_type_checking(test: ast.expr) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


def _absolute(module: str | None, level: int, package: tuple[str, ...]) -> str | None:
    if level == 0:
        return module
    if level - 1 > len(package) or not package:
        return None
    base = package[: len(package) - (level - 1)]
    return ".".join([*base, *(module.split(".") if module else [])]) or None


def _py_imports(tree: ast.AST, package: tuple[str, ...]) -> list[_PyImport]:
    found: list[_PyImport] = []

    def walk(node: ast.AST, kind: Kind) -> None:
        for child in ast.iter_child_nodes(node):
            handle(child, kind)

    def handle(node: ast.AST, kind: Kind) -> None:
        if isinstance(node, ast.Import):
            found.extend(_PyImport(alias.name, (), kind) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = _absolute(node.module, node.level, package)
            if module:
                found.append(_PyImport(module, tuple(a.name for a in node.names), kind))
        elif isinstance(node, ast.If) and _is_type_checking(node.test):
            for stmt in node.body:
                handle(stmt, "type")
            for stmt in node.orelse:
                handle(stmt, kind)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            walk(node, "lazy" if kind == "runtime" else kind)
        else:
            walk(node, kind)

    walk(tree, "runtime")
    return found


_TS_STATIC = re.compile(
    r"""(?:^|[;}\n])\s*(?:import|export)\s+(?P<type>type\s+)?"""
    r"""(?:[^;'"]*?\sfrom\s*)?["'](?P<spec>[^"']+)["']"""
)
_TS_DYNAMIC = re.compile(r"""\bimport\(\s*["'](?P<spec>[^"']+)["']\s*\)""")
_TS_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_TS_LINE_COMMENT = re.compile(r"^\s*//.*$", re.MULTILINE)


def _ts_imports(text: str) -> list[tuple[str, Kind]]:
    text = _TS_LINE_COMMENT.sub("", _TS_BLOCK_COMMENT.sub("", text))
    found: list[tuple[str, Kind]] = []
    for match in _TS_STATIC.finditer(text):
        found.append((match["spec"], "type" if match["type"] else "runtime"))
    found.extend((m["spec"], "lazy") for m in _TS_DYNAMIC.finditer(text))
    return found


def _ts_package(spec: str) -> str:
    parts = spec.split("/")
    return "/".join(parts[:2]) if spec.startswith("@") else parts[0]


def _resolve_ts(spec: str, rel: str, nodes: dict[str, Node]) -> tuple[str | None, str | None]:
    """(internal node id, external package). Either may be None: assets resolve to neither."""
    if spec.startswith("node:"):
        return None, None
    if spec.startswith("@/"):
        base = "web/src/" + spec[2:]
    elif spec.startswith("."):
        base = posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))
    else:
        return None, _ts_package(spec)
    for candidate in (base, f"{base}.ts", f"{base}.tsx", f"{base}/index.ts", f"{base}/index.tsx"):
        if candidate in nodes:
            return candidate, None
    return None, None


def _resolve_py(
    imp: _PyImport, known: dict[str, str], internal_roots: set[str]
) -> tuple[list[str], str | None]:
    root = imp.module.split(".")[0]
    if root in internal_roots:
        targets: list[str] = []
        if imp.names:
            for name in imp.names:
                if name != "*" and f"{imp.module}.{name}" in known:
                    targets.append(known[f"{imp.module}.{name}"])
                elif imp.module in known:
                    targets.append(known[imp.module])
        else:
            parts = imp.module.split(".")
            while parts:
                if ".".join(parts) in known:
                    targets.append(known[".".join(parts)])
                    break
                parts.pop()
        return targets, None
    if root in sys.stdlib_module_names:
        return [], None
    return [], root


# -- graph algorithms ----------------------------------------------------------------------


def _sccs(ids: Sequence[str], adjacency: dict[str, list[str]]) -> list[list[str]]:
    """Strongly connected components (Tarjan, iterative), dependencies before importers."""
    index_of: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    result: list[list[str]] = []
    counter = 0
    for start in ids:
        if start in index_of:
            continue
        index_of[start] = low[start] = counter
        counter += 1
        stack.append(start)
        on_stack.add(start)
        work: list[tuple[str, Iterator[str]]] = [(start, iter(adjacency.get(start, ())))]
        while work:
            v, children = work[-1]
            descended = False
            for w in children:
                if w not in index_of:
                    index_of[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on_stack.add(w)
                    work.append((w, iter(adjacency.get(w, ()))))
                    descended = True
                    break
                if w in on_stack:
                    low[v] = min(low[v], index_of[w])
            if descended:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
            if low[v] == index_of[v]:
                component: list[str] = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    component.append(w)
                    if w == v:
                        break
                result.append(component)
    return result


def _adjacency(edges: Sequence[Edge], kinds: set[str] | None = None) -> dict[str, list[str]]:
    adjacency: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        if kinds is None or edge.kind in kinds:
            adjacency[edge.source].append(edge.target)
    return adjacency


def _cycles(ids: Sequence[str], edges: Sequence[Edge], kinds: set[str]) -> list[list[str]]:
    components = _sccs(ids, _adjacency(edges, kinds))
    return sorted(sorted(c) for c in components if len(c) > 1)


def _reach(start: str, adjacency: dict[str, list[str]]) -> int:
    seen = {start}
    queue = deque([start])
    while queue:
        for nxt in adjacency.get(queue.popleft(), ()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return len(seen) - 1


def _layers(ids: Sequence[str], edges: Sequence[Edge]) -> tuple[dict[str, int], list[str]]:
    """Layer of each module (longest path from a module nothing imports) and the longest chain.

    Cycles are collapsed first, so every module in a cycle shares one layer.
    """
    components = _sccs(ids, _adjacency(edges))
    component_of = {node: i for i, comp in enumerate(components) for node in comp}
    predecessors: dict[int, set[int]] = defaultdict(set)
    for edge in edges:
        a, b = component_of[edge.source], component_of[edge.target]
        if a != b:
            predecessors[b].add(a)
    layer: dict[int, int] = {}
    best: dict[int, int] = {}
    # Components come out dependencies-first, so walking backwards visits importers first.
    for i in reversed(range(len(components))):
        preds = sorted(predecessors.get(i, ()))
        if preds:
            parent = max(preds, key=lambda p: layer[p])
            layer[i] = layer[parent] + 1
            best[i] = parent
        else:
            layer[i] = 0
    chain: list[str] = []
    if layer:
        current: int | None = max(sorted(layer), key=lambda c: layer[c])
        while current is not None:
            chain.append(sorted(components[current])[0])
            current = best.get(current)
        chain.reverse()
    return {n: layer[component_of[n]] for n in ids}, chain


# -- checking the rules --------------------------------------------------------------------


def _violations(
    rules: Sequence[Rule],
    nodes: dict[str, Node],
    edges: Sequence[Edge],
    externals: dict[str, list[str]],
) -> list[Violation]:
    found: list[Violation] = []
    for rule in rules:
        if isinstance(rule, ImportRule):
            for edge in edges:
                source, target = nodes[edge.source], nodes[edge.target]
                if source.is_test or not source.id.startswith(rule.sources):
                    continue
                if (rule.forbid_tests and target.is_test) or target.id.startswith(rule.forbidden):
                    found.append(Violation(rule.name, rule.why, source.id, target.id, edge.kind))
        else:
            for node_id, packages in externals.items():
                node = nodes[node_id]
                if (node.is_test and not rule.include_tests) or node_id.startswith(rule.allowed_in):
                    continue
                found.extend(
                    Violation(rule.name, rule.why, node_id, package, "package")
                    for package in packages
                    if package in rule.packages
                )
    return sorted(found, key=lambda v: (v.rule, v.source, v.target))


# -- putting it together -------------------------------------------------------------------


def analyze(
    root: Path,
    *,
    rules: Sequence[Rule] = RULES,
    scan: Sequence[tuple[str, str]] = SCAN,
) -> Report:
    files = _discover(root, scan)
    texts = {rel: (root / rel).read_text(encoding="utf-8") for rel in files}
    nodes = {
        rel: Node(rel, area, _label(rel), len(texts[rel].splitlines()))
        for rel, area in files.items()
    }
    known_py = {name: rel for rel in nodes if (name := _py_module_name(rel))}
    internal_roots = set(PY_ROOTS.values())

    strongest: dict[tuple[str, str], Kind] = {}
    external_sets: dict[str, set[str]] = defaultdict(set)
    warnings: list[str] = []

    def add(source: str, target: str, kind: Kind) -> None:
        if source == target:
            return
        key = (source, target)
        if key not in strongest or _STRENGTH[kind] > _STRENGTH[strongest[key]]:
            strongest[key] = kind

    for rel, text in texts.items():
        if rel.endswith(".py"):
            try:
                tree = ast.parse(text, filename=rel)
            except SyntaxError as exc:
                warnings.append(f"{rel}: could not parse ({exc.msg}, line {exc.lineno})")
                continue
            module = _py_module_name(rel)
            parts = tuple(module.split(".")) if module else ()
            package = parts if rel.endswith("__init__.py") else parts[:-1]
            for imp in _py_imports(tree, package):
                targets, external = _resolve_py(imp, known_py, internal_roots)
                for target in targets:
                    add(rel, target, imp.kind)
                if external:
                    external_sets[rel].add(external)
        else:
            for spec, kind in _ts_imports(text):
                target_id, external = _resolve_ts(spec, rel, nodes)
                if target_id:
                    add(rel, target_id, kind)
                if external:
                    external_sets[rel].add(external)

    edges = [Edge(s, t, k) for (s, t), k in sorted(strongest.items())]
    externals = {rel: sorted(pkgs) for rel, pkgs in sorted(external_sets.items())}
    ids = list(nodes)

    forward = _adjacency(edges)
    backward: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        backward[edge.target].append(edge.source)
    layers, _ = _layers(ids, edges)
    # The longest chain is about the product, so tests are left out of it.
    product = [n for n in ids if not nodes[n].is_test]
    product_set = set(product)
    _, chain = _layers(
        product, [e for e in edges if e.source in product_set and e.target in product_set]
    )
    metrics: dict[str, Metrics] = {}
    for node_id in ids:
        fan_in, fan_out = len(backward.get(node_id, ())), len(forward.get(node_id, ()))
        total = fan_in + fan_out
        metrics[node_id] = Metrics(
            fan_in=fan_in,
            fan_out=fan_out,
            instability=fan_out / total if total else None,
            dependencies=_reach(node_id, forward),
            dependents=_reach(node_id, backward),
            layer=layers[node_id],
        )

    hard = _cycles(ids, edges, {"runtime"})
    everything = _cycles(ids, edges, {"runtime", "lazy", "type"})
    unreferenced = [
        n.id
        for n in nodes.values()
        if metrics[n.id].fan_in == 0
        and not n.is_test
        and n.area != "migrations"
        and n.id not in ENTRY_POINTS
        and not n.id.endswith("__init__.py")
    ]
    return Report(
        nodes=nodes,
        edges=edges,
        externals=externals,
        metrics=metrics,
        cycles=hard,
        soft_cycles=[c for c in everything if c not in hard],
        violations=_violations(rules, nodes, edges, externals),
        unreferenced=sorted(unreferenced),
        chain=chain,
        rules=rules,
        warnings=warnings,
    )


# -- plain-text report ---------------------------------------------------------------------


def format_text(report: Report, top: int = 8) -> str:
    areas: dict[str, int] = defaultdict(int)
    for node in report.nodes.values():
        areas[node.area] += 1
    lines = [
        f"Dependency graph: {len(report.nodes)} modules, {len(report.edges)} imports",
        "  " + ", ".join(f"{area} {count}" for area, count in sorted(areas.items())),
        "",
    ]

    def section(title: str, items: Sequence[str]) -> None:
        lines.append(title if items else f"{title} none")
        lines.extend(f"  {item}" for item in items)

    section("Import-time cycles:", [" -> ".join(c) for c in report.cycles])
    section(
        "Cycles through lazy or type-only imports:", [" <-> ".join(c) for c in report.soft_cycles]
    )
    lines.append(
        f"Rule violations ({len(report.rules)} rules checked):"
        if report.violations
        else f"Rule violations ({len(report.rules)} rules checked): none"
    )
    for v in report.violations:
        lines.append(f"  [{v.rule}] {v.source} -> {v.target} ({v.kind})")
        lines.append(f"      {v.why}")
    section("Unreferenced modules:", report.unreferenced)
    lines.append("")
    if report.chain:
        label = " -> ".join(report.nodes[n].label for n in report.chain)
        lines.append(f"Longest import chain ({len(report.chain) - 1} hops):")
        lines.append(f"  {label}")
    by_in = sorted(report.nodes, key=lambda n: (-report.metrics[n].fan_in, n))[:top]
    by_out = sorted(report.nodes, key=lambda n: (-report.metrics[n].fan_out, n))[:top]
    lines.append("Most imported by others:")
    lines.extend(f"  {report.metrics[n].fan_in:3d}  {n}" for n in by_in)
    lines.append("Imports the most:")
    lines.extend(f"  {report.metrics[n].fan_out:3d}  {n}" for n in by_out)
    packages: dict[str, int] = defaultdict(int)
    for pkgs in report.externals.values():
        for package in pkgs:
            packages[package] += 1
    lines.append("Third-party packages (modules using each):")
    lines.extend(
        f"  {count:3d}  {name}"
        for name, count in sorted(packages.items(), key=lambda kv: (-kv[1], kv[0]))
    )
    for warning in report.warnings:
        lines.append(f"warning: {warning}")
    return "\n".join(lines)
