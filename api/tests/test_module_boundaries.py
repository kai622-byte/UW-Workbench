"""Which way the API's modules depend on each other, what they name as text, and what each
customer package holds: what moving code can break with every other test still passing.

Imports are read from source, and nothing here needs a database. Each exception recorded
below is how the code stands, with its reason: a new one fails, and so does one that is no
longer there. The package checks read the last commit, as the build scripts do, so they do
not see an uncommitted edit.
"""

from __future__ import annotations

import ast
import inspect
import json
import runpy
import subprocess
import sys
import sysconfig
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Hashable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from importlib import import_module
from importlib.util import resolve_name
from pathlib import Path
from typing import Any

import pytest
from app import decisions, listeners, tick, workflow

REPO = Path(__file__).resolve().parents[2]


# -- reading imports ---------------------------------------------------------------------


class Kind(StrEnum):
    PLAIN = "plain"  # runs when the module loads
    GUARDED = "guarded"  # inside a top-level `if` or `try`: runs when the module loads
    DELAYED = "delayed"  # inside a function: runs when it is called
    TYPE_ONLY = "type-only"  # under TYPE_CHECKING: never runs


AT_LOAD = (Kind.PLAIN, Kind.GUARDED)


@dataclass(frozen=True, order=True)
class Import:
    source: str
    line: int
    target: str  # the module the statement names
    kind: Kind

    def __str__(self) -> str:
        return f"{self.source} line {self.line} ({self.kind} import of {self.target})"


@dataclass(frozen=True)
class Modules:
    trees: Mapping[str, ast.Module]
    imports: tuple[Import, ...]


def within(module: str, package: str) -> bool:
    return module == package or module.startswith(f"{package}.")


def loaded_by(found: Import) -> list[str]:
    """The target and the packages around it, whose `__init__` files run first. One that
    the importing module is itself inside is already loading."""
    parts = found.target.split(".")
    around = (".".join(parts[:n]) for n in range(1, len(parts)))
    return [*(p for p in around if not within(found.source, p)), found.target]


def _statements(node: ast.AST, kind: Kind) -> Iterator[tuple[ast.Import | ast.ImportFrom, Kind]]:
    if isinstance(node, ast.Import | ast.ImportFrom):
        yield node, kind
        return
    if isinstance(node, ast.If) and "TYPE_CHECKING" in (
        getattr(node.test, "id", None),
        getattr(node.test, "attr", None),
    ):
        for child in node.body:
            yield from _statements(child, Kind.TYPE_ONLY)
        for child in node.orelse:
            yield from _statements(child, Kind.GUARDED if kind is Kind.PLAIN else kind)
        return
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and kind is not Kind.TYPE_ONLY:
        kind = Kind.DELAYED
    elif isinstance(node, ast.If | ast.Try | ast.TryStar) and kind is Kind.PLAIN:
        kind = Kind.GUARDED
    for inside in ast.iter_child_nodes(node):
        yield from _statements(inside, kind)


def module_name(path: str) -> str:
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def read(files: Mapping[str, str], known: Collection[str] = ()) -> Modules:
    """The imports `files` (path from the import root, and text) make of the `known`
    modules, by default of each other."""
    known = known or {module_name(path) for path in files}
    roots = {name.partition(".")[0] for name in known}
    trees = {module_name(path): ast.parse(text, path) for path, text in files.items()}
    packages = {module_name(path) for path in files if path.endswith("/__init__.py")}
    found: set[Import] = set()
    for source, tree in trees.items():
        package = source if source in packages else source.rpartition(".")[0]
        for node, kind in _statements(tree, Kind.PLAIN):
            if isinstance(node, ast.Import):
                targets = [name.name for name in node.names]
            else:
                base = resolve_name("." * node.level + (node.module or ""), package)
                inner = [f"{base}.{name.name}" for name in node.names]
                targets = [name if name in known else base for name in inner]
            found.update(
                Import(source, node.lineno, target, kind)
                for target in targets
                if target.partition(".")[0] in roots and target != source
            )
    return Modules(trees, tuple(sorted(found)))


def python_files(folder: Path, package: str) -> dict[str, str]:
    return {
        path.relative_to(folder).as_posix(): path.read_text()
        for path in sorted((folder / package).rglob("*.py"))
    }


@pytest.fixture(scope="module")
def source() -> Modules:
    return read(python_files(REPO / "api", "app"))


def differences(found: Mapping[Any, object], recorded: Collection[Hashable]) -> str:
    """What is new and what is gone, one to a line; empty when nothing is."""
    new = [f"new: {key}, from {found[key]}" for key in found if key not in recorded]
    gone = [f"no longer there, take it off the list: {key}" for key in recorded if key not in found]
    return "\n".join([*new, *gone])


# -- which way imports go ----------------------------------------------------------------

LOOPS = {
    ("app.decisions", "app.fact_reads", "app.models"): (
        "loading the models starts the watch on every fact written, which reads the models"
    ),
    (
        "app.agent.loss_values",
        "app.agent.tools",
        "app.agent.tools.playbook",
        "app.agent.tools.reading",
    ): "the reading tools show loss values, which are named by the tools' base module",
}
# Each import that runs at load between two modules of one of those loops. One more is one
# more way round, though the modules are the same.
LOOP_IMPORTS = {
    ("app.decisions", "app.fact_reads"): "takes the facts one read or scoring run shares",
    ("app.decisions", "app.models"): "keeps what each decision rested on",
    ("app.fact_reads", "app.models"): "reads the facts",
    ("app.models", "app.decisions"): "starts the watch on every fact written",
    ("app.agent.loss_values", "app.agent.tools"): "the base module's word for a missing value",
    ("app.agent.tools", "app.agent.tools.playbook"): "registers its tool",
    ("app.agent.tools", "app.agent.tools.reading"): "registers its tools",
    ("app.agent.tools.playbook", "app.agent.tools.reading"): "both show flags in one form",
    ("app.agent.tools.reading", "app.agent.loss_values"): "shows loss values",
}

# `app.main` and the routers are where a request enters: nothing else is built on them.
ENTRY_IMPORTS = {
    ("app.main", "app.routers.*"): "puts every router on the application",
    ("app.installation.release", "app.main"): "serves it once an installed profile is active",
    ("app.seed.brief", "app.routers.submissions"): "assigns a file as a person's click does",
    ("app.seed.handoff", "app.routers.submissions"): "assigns a file as a person's click does",
}

# What everything else is built on, so none of it is built on anything else.
FOUNDATION = (
    "app.enums",
    "app.config",
    "app.db",
    "app.clock",
    "app.models",
    "app.schemas",
    "app.development",
    "app.vin",
    "app.money_words",
)
OUTWARD_IMPORTS = {
    ("app.models", "app.decisions"): "starts the watch on every fact written",
    ("app.db", "app.databricks.database"): "the engine of a Databricks app",
    ("app.db", "app.databricks.workspace"): "the workspace that engine signs in through",
}

TWO_WAY = {
    ("activity", "listeners"): "a listener's change is logged; a log entry knows it is one",
    ("agent", "databricks"): "a Databricks app has its own agent runner, built on Foundry's",
    ("agent", "installation"): "an installed profile checks the agent's model; one refusal type",
    ("agent", "intake"): "agents read intake's documents; deleting an email forgets their runs",
    ("agent", "outside"): "agents search the web; what it returns is checked as their quotes are",
    ("approval", "rules"): "approval submits a version; a version is shown with its approval",
    ("approval", "triage"): "score settings are checked before approval and shown with it",
    ("assurance", "installation"): "an installed command is verified; one refusal type",
    ("clearance", "outside"): "clearance screens names; the screening uses clearance's words",
    ("clearance", "workflow"): "clearance moves the stage; its workflow file runs clearance",
    ("databricks", "db"): "the engine of a Databricks app",
    ("databricks", "installation"): "shares the release checks; a restore is proved by custody",
    ("databricks", "outside"): "the custody witness is asked through the workspace",
    ("databricks", "storage"): "a Databricks app keeps its files in a volume",
    ("decisions", "models"): "every fact written is watched for the decisions it may unsettle",
    ("extraction", "intake"): "intake reads documents; an installed one opens workbooks apart",
    ("facts", "rows"): "adding a record hands some kinds to the rows, which write facts",
    ("facts", "workflow"): "who may give a value is the workflow's; entering one writes a fact",
    ("followups", "tick"): "the tick prepares follow-ups; removing them edits the day's brief",
    ("guide", "triage"): "a spotted flag scores the file again; a score reads the flags",
    ("handoff", "risk"): "an indication is one of the drafts, with their greeting",
    ("handoff", "workflow"): "the hand-off moves the stage; its workflow file runs it",
    ("installation", "intake"): "a restore finishes intake's removals; one refusal type",
    ("installation", "llm"): "an installed profile checks the model; one refusal type",
    ("operations", "portfolio"): "operations times the portfolio's book; a cut uses the times",
    ("portfolio", "queue"): "the queue uses the portfolio's filters; both find an office alike",
    ("property", "rules"): "rules test the grades; the grades show the rules that tested them",
    ("queue", "triage"): "the queue shows scores; triage assigns to the queue's underwriters",
    ("routers", "seed"): "the seed assigns through a route; a demonstration lists its people",
    ("triage", "workflow"): "triage moves the stage; its workflow file runs triage",
}


def loops(imports: Iterable[Import]) -> dict[tuple[str, ...], str]:
    """Each group of modules that need one another while loading, with the imports to look
    at."""
    loading = [found for found in imports if found.kind in AT_LOAD]
    needs: dict[str, set[str]] = defaultdict(set)
    for found in loading:
        needs[found.source].update(loaded_by(found))
    reached: dict[str, set[str]] = {}
    for start in list(needs):
        waiting, seen = [start], set[str]()
        while waiting:
            new = needs.get(waiting.pop(), set()) - seen
            seen |= new
            waiting.extend(new)
        reached[start] = seen
    groups = {
        tuple(sorted(other for other in seen if start in reached.get(other, ())))
        for start, seen in reached.items()
        if start in seen
    }
    return {
        group: "; ".join(
            str(found)
            for found in loading
            if found.source in group and not set(group).isdisjoint(loaded_by(found))
        )
        for group in sorted(groups)
    }


def loop_imports(imports: Collection[Import]) -> dict[tuple[str, str], Import]:
    """Each import that runs at load from one module of a loop to another, by the two. The
    second already leads back to the first, so each of these closes a loop."""
    return {
        (found.source, module): found
        for group in loops(imports)
        for found in imports
        if found.kind in AT_LOAD and found.source in group
        for module in loaded_by(found)
        if module in group
    }


def entry_imports(imports: Iterable[Import]) -> dict[tuple[str, str], Import]:
    found = {}
    for one in imports:
        routed = within(one.target, "app.routers")
        if one.kind is Kind.TYPE_ONLY or not (routed or one.target == "app.main"):
            continue
        if routed and within(one.source, "app.routers"):
            continue
        whole = routed and one.source == "app.main"
        found[one.source, "app.routers.*" if whole else one.target] = one
    return found


def outward_imports(imports: Iterable[Import]) -> dict[tuple[str, str], Import]:
    def inside(module: str) -> bool:
        return any(within(module, base) for base in FOUNDATION)

    return {
        (one.source, one.target): one
        for one in imports
        if one.kind is not Kind.TYPE_ONLY and inside(one.source) and not inside(one.target)
    }


def two_way(imports: Iterable[Import]) -> dict[tuple[str, str], str]:
    """Each pair directly under `app` that import each other, delayed or not."""
    ways: dict[tuple[str, str], Import] = {}
    for one in imports:
        source, target = (
            name.partition(".")[2].partition(".")[0] for name in (one.source, one.target)
        )
        if one.kind is not Kind.TYPE_ONLY and source and target and source != target:
            ways.setdefault((source, target), one)
    return {
        (one, other): f"{ways[one, other]} and {ways[other, one]}"
        for one, other in sorted(ways)
        if one < other and (other, one) in ways
    }


def test_no_new_group_of_modules_loads_in_a_loop(source: Modules) -> None:
    problems = differences(loops(source.imports), LOOPS)
    assert not problems, problems


def test_no_new_import_closes_a_loop_inside_a_known_one(source: Modules) -> None:
    problems = differences(loop_imports(source.imports), LOOP_IMPORTS)
    assert not problems, problems


def test_nothing_new_is_built_on_the_app_or_its_routers(source: Modules) -> None:
    problems = differences(entry_imports(source.imports), ENTRY_IMPORTS)
    assert not problems, problems


def test_the_foundation_is_built_on_nothing_new(source: Modules) -> None:
    problems = differences(outward_imports(source.imports), OUTWARD_IMPORTS)
    assert not problems, problems


def test_no_new_pair_of_packages_depends_on_each_other(source: Modules) -> None:
    problems = differences(two_way(source.imports), TWO_WAY)
    assert not problems, problems


def test_each_kind_of_import_is_told_apart() -> None:
    names = ("plain", "guarded", "otherwise", "held", "beside", "delayed", "typed", "within")
    text = """
from typing import TYPE_CHECKING

import app.plain
from app.plain import value
if TYPE_CHECKING:
    from app import typed
else:
    from app import otherwise
try:
    from app import guarded
except ImportError:
    pass

class Holder:
    from app import held

from .beside import other

def call() -> None:
    from app import delayed
    if TYPE_CHECKING:
        from app import within
"""
    files = {f"app/{name}.py": "" for name in names} | {"app/__init__.py": "", "app/a.py": text}
    assert {(one.target, one.kind) for one in read(files).imports} == {
        ("app.plain", Kind.PLAIN),
        ("app.held", Kind.PLAIN),
        ("app.beside", Kind.PLAIN),
        ("app.guarded", Kind.GUARDED),
        ("app.otherwise", Kind.GUARDED),
        ("app.delayed", Kind.DELAYED),
        ("app.typed", Kind.TYPE_ONLY),
        ("app.within", Kind.TYPE_ONLY),
    }


@pytest.mark.parametrize(
    ("back", "found"),
    [
        ("import app.a", [("app.a", "app.b")]),
        ("try:\n    import app.a\nexcept ImportError:\n    pass", [("app.a", "app.b")]),
        ("def call():\n    import app.a", []),
        ("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import app.a", []),
    ],
)
def test_only_imports_that_run_at_load_make_a_loop(back: str, found: list[tuple[str, ...]]) -> None:
    files = {"app/__init__.py": "", "app/a.py": "import app.b", "app/b.py": back}
    assert list(loops(read(files).imports)) == found


@pytest.mark.parametrize(
    ("kind", "said"),
    [
        (Kind.PLAIN, "new: ('app.b', 'app.a'), from app.b line 2 (plain import of app.a)"),
        (Kind.GUARDED, "new: ('app.b', 'app.a'), from app.b line 2 (guarded import of app.a)"),
        (Kind.DELAYED, ""),
        (Kind.TYPE_ONLY, ""),
    ],
)
def test_a_new_loop_among_the_modules_of_a_known_one_is_reported(kind: Kind, said: str) -> None:
    known = [("app.a", "app.b"), ("app.b", "app.c"), ("app.c", "app.a")]
    imports = [Import(source, 1, target, Kind.PLAIN) for source, target in known]
    imports.append(Import("app.b", 2, "app.a", kind))
    assert list(loops(imports)) == [("app.a", "app.b", "app.c")]
    assert differences(loop_imports(imports), known) == said


def test_a_package_loads_with_the_modules_inside_it() -> None:
    files = {
        "app/__init__.py": "",
        "app/a.py": "import app.p.inner",
        "app/p/__init__.py": "from app.p import inner\nimport app.a",
        "app/p/inner.py": "from app.p import other",
        "app/p/other.py": "",
    }
    imports = read(files).imports
    assert list(loops(imports)) == [("app.a", "app.p")]
    assert set(loop_imports(imports)) == {("app.a", "app.p"), ("app.p", "app.a")}


def test_a_delay_hides_no_direction_and_a_type_is_no_dependency() -> None:
    def made_up(text: str) -> tuple[Import, ...]:
        files = {
            "app/__init__.py": "",
            "app/clock.py": text,
            "app/routers/__init__.py": "",
            "app/routers/files.py": "import app.clock",
        }
        return read(files).imports

    delayed = made_up("def call():\n    from app.routers import files")
    assert list(entry_imports(delayed)) == [("app.clock", "app.routers.files")]
    assert list(outward_imports(delayed)) == [("app.clock", "app.routers.files")]
    assert list(two_way(delayed)) == [("clock", "routers")]
    typed = made_up(
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from app.routers import files"
    )
    assert not entry_imports(typed) and not outward_imports(typed) and not two_way(typed)


# -- what is named as text ---------------------------------------------------------------

# The brief's jobs come after the ones whose work it tells, and where the files stand is
# read last.
JOB_ORDER = (
    "app.guide.spotting:read_changed",
    "app.clearance.window:open_windows",
    "app.clearance.window:lapse_clearances",
    "app.clearance.letters:make_effective",
    "app.outside.sanctions:keep_lists",
    "app.clearance.sanctions:screen_due",
    "app.tick.brief:write_briefs",
    "app.clearance.brief:add_to_briefs",
    "app.triage.memo:refresh_stale",
    "app.triage.memo:weekly_job",
    "app.followups.job:follow_up_job",
    "app.risk.summary:rewrite_stale",
    "app.handoff.no_outcome:no_outcome_job",
    "app.tick.standing:standing_job",
)
STAGE_TARGETS = tuple(f"app.workflow.{name}:actions" for name in workflow.STAGE_FILES)
# Each event's list, by the function it calls in a module that listens.
LISTENERS = {"on_stage": workflow.STAGE_LISTENERS, "on_facts": decisions.FACT_LISTENERS}
LISTENER_TARGETS = (*workflow.STAGE_LISTENERS, *decisions.FACT_LISTENERS)
NAMED_TARGETS = (*STAGE_TARGETS, *LISTENER_TARGETS, *tick.JOBS)


def _stage_actions(target: str) -> Callable[..., Any]:
    module, _, name = target.partition(":")
    loaded: Callable[..., Any] = getattr(import_module(module), name)
    return loaded


def unusable(targets: Iterable[str], load: Callable[[str], Any], arguments: int) -> str:
    """Each name that does not load, or does not take what its caller passes, and why."""
    problems = []
    for target in targets:
        try:
            inspect.signature(load(target)).bind(*range(arguments))
        except Exception as error:
            problems.append(f"{target}: {type(error).__name__}: {error}")
    return "\n".join(problems)


def misnamed(event: str, names: Iterable[str], callbacks: Iterable[str]) -> str:
    """Each function `names` does not hold as often as it should: once for a callback of
    this event, never for any other."""
    found, right = Counter(names), Counter(callbacks)
    return "\n".join(
        f"{event}: {name} is named {found[name]} times, not {right[name]}"
        for name in sorted(found | right)
        if found[name] != right[name]
    )


def defined(source: Modules, name: str) -> set[str]:
    return {
        f"{module}:{node.name}"
        for module, tree in source.trees.items()
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    }


def test_every_name_loads_and_takes_what_its_caller_passes() -> None:
    problems = [
        unusable(STAGE_TARGETS, _stage_actions, 1),  # the submission
        unusable(LISTENER_TARGETS, listeners.resolve, 3),  # and what changed
        unusable(tick.JOBS, tick._job, 3),  # the organisation and the day
    ]
    assert not any(problems), "\n".join(filter(None, problems))


def test_every_listener_and_stage_file_is_named(source: Modules) -> None:
    stages = {name for name in defined(source, "actions") if name.startswith("app.workflow.")}
    problems = [
        misnamed("actions", STAGE_TARGETS, stages),
        *(misnamed(event, names, defined(source, event)) for event, names in LISTENERS.items()),
    ]
    assert not any(problems), "\n".join(filter(None, problems))


@pytest.mark.parametrize(("event", "other"), [("on_stage", "on_facts"), ("on_facts", "on_stage")])
def test_a_listener_for_the_other_event_is_reported(
    source: Modules, event: str, other: str
) -> None:
    callbacks = defined(source, event)
    right, wrong = f"app.guide.spotting:{event}", f"app.guide.spotting:{other}"
    names = [*(callbacks - {right}), wrong]
    assert not unusable(names, listeners.resolve, 3)  # both events pass three
    assert set(misnamed(event, names, callbacks).splitlines()) == {
        f"{event}: {right} is named 0 times, not 1",
        f"{event}: {wrong} is named 1 times, not 0",
    }


@pytest.mark.parametrize(
    ("names", "said"),
    [
        (["app.a:on_facts", "app.b:on_facts"], ""),
        (
            ["app.a:on_facts", "app.b:on_facts", "app.a:on_facts"],
            "on_facts: app.a:on_facts is named 2 times, not 1",
        ),
        (["app.a:on_facts"], "on_facts: app.b:on_facts is named 0 times, not 1"),
    ],
)
def test_a_listener_named_twice_or_left_out_is_reported(names: list[str], said: str) -> None:
    assert misnamed("on_facts", names, ["app.a:on_facts", "app.b:on_facts"]) == said


def test_the_jobs_run_in_the_recorded_order() -> None:
    assert tick.JOBS == JOB_ORDER


@pytest.mark.parametrize(
    ("target", "why"),
    [
        ("app.nowhere:on_facts", "ModuleNotFoundError"),
        ("app.triage.run:on_nothing", "AttributeError"),
        ("app.clock:today", "TypeError"),  # takes two
    ],
)
def test_a_name_that_would_fail_is_reported(target: str, why: str) -> None:
    for load in (listeners.resolve, tick._job):
        assert unusable([target], load, 3).startswith(f"{target}: {why}")


# -- what each customer package holds ----------------------------------------------------


@dataclass(frozen=True)
class Package:
    script: str
    root: str  # the folder, in what the script assembles, that holds `api`
    auth_mode: str
    left_out: Mapping[str, str]  # a module, or every module of a package as "package.*"
    delayed: Mapping[tuple[str, str], str]  # imports of what it leaves out


INVENTED = "invented records and people"
DEVELOPMENT = "development only"
IN_DATABRICKS = "runs only in a Databricks app"
INSTALL_COMMAND = "a command of the customer install"
SAMPLES = "the sample inbox, which no package turns on"

CUSTOMER_INSTALL = Package(
    script="build-install.py",
    root=".",
    auth_mode="gateway",
    left_out={
        "app.databricks.*": IN_DATABRICKS,
        "app.outside.custody": IN_DATABRICKS,
        "app.seed.*": INVENTED,
        "app.routers.auth_demo": INVENTED,
        "app.development": DEVELOPMENT,
    },
    delayed={
        ("app.agent.foundry", "app.databricks.serving"): IN_DATABRICKS,
        ("app.agent.work", "app.databricks.serving"): IN_DATABRICKS,
        ("app.agent.work", "app.databricks.workspace"): IN_DATABRICKS,
        ("app.db", "app.databricks.database"): IN_DATABRICKS,
        ("app.db", "app.databricks.workspace"): IN_DATABRICKS,
        ("app.installation.recovery", "app.databricks.custody"): IN_DATABRICKS,
        ("app.storage", "app.databricks.volume"): IN_DATABRICKS,
        ("app.storage", "app.databricks.workspace"): IN_DATABRICKS,
        ("app.intake.startup", "uw_synth.cli"): SAMPLES,
    },
)
DATABRICKS_APP = Package(
    script="build-databricks.py",
    root="app_source",
    auth_mode="databricks",
    left_out={
        "app.seed.*": INVENTED,
        "app.routers.auth_demo": INVENTED,
        "app.development": DEVELOPMENT,
        "app.databricks.operator": "ships beside the app, as maintenance_actions.py",
        "app.installation.__main__": INSTALL_COMMAND,
        "app.installation.cluster": INSTALL_COMMAND,
        "app.installation.profile": INSTALL_COMMAND,
        "app.installation.service": INSTALL_COMMAND,
        "app.installation.stores": INSTALL_COMMAND,
        "app.installation.windows": INSTALL_COMMAND,
        "app.installation.wizard": INSTALL_COMMAND,
    },
    delayed={
        ("app.routers.auth", "app.installation.service"): "redeems a customer install's code",
        ("app.intake.startup", "uw_synth.cli"): SAMPLES,
    },
)
# The generator stays behind: a package takes only the invented sanctions list, which stands
# in while the real lists are off.
SHIPPED_SYNTH = {"uw_synth", "uw_synth.sanctions"}
# Neither package holds these, and neither reaches the import: the guard asks first.
GUARDED_AWAY = {
    ("app.config", "app.development", Kind.GUARDED): "skipped where there is a manifest.json",
    ("app.routers.auth", "app.routers.auth_demo", Kind.GUARDED): "skipped unless signing in as dev",
}
COMMITTED = "Read from the last commit, so commit a change before trusting this result."


class WithoutUv:
    """`subprocess` for a build script, with its `uv` calls answered by nothing."""

    @staticmethod
    def check_output(args: Any, **options: Any) -> Any:
        return "" if args[0] == "uv" else subprocess.check_output(args, **options)

    @staticmethod
    def run(args: Any, **options: Any) -> Any:
        return None if args[0] == "uv" else subprocess.run(args, **options)


@dataclass(frozen=True)
class Layout:
    package: Package
    root: Path
    committed: frozenset[str]
    modules: Modules

    @property
    def shipped(self) -> set[str]:
        return set(self.modules.trees)


@pytest.fixture(
    scope="module",
    params=[CUSTOMER_INSTALL, DATABRICKS_APP],
    ids=["customer-install", "databricks-app"],
)
def layout(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Layout:
    """What the package's own script assembles, short of the web build and the lockfile."""
    package: Package = request.param
    stage = runpy.run_path(str(REPO / "scripts" / package.script))["stage"]
    names = stage.__globals__
    names["subprocess"] = WithoutUv
    names.get("shared", names)["build_web"] = lambda *args, **options: None
    folder = tmp_path_factory.mktemp("package")
    stage(folder / "source", folder / "release", "HEAD")
    root = folder / "release" / package.root
    if package is CUSTOMER_INSTALL:
        (root / "manifest.json").touch()  # `bundle` writes it here, after `stage`
    listed = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", "HEAD", "--", "api/app", "synth/uw_synth"],
        cwd=REPO,
        text=True,
    )
    committed = frozenset(
        module_name(path.partition("/")[2]) for path in listed.splitlines() if path.endswith(".py")
    )
    files = python_files(root / "api", "app") | python_files(root / "api", "uw_synth")
    return Layout(package, root, committed, read(files, committed))


def test_a_package_leaves_out_only_what_is_recorded(layout: Layout) -> None:
    def named(module: str, entry: str) -> bool:
        return within(module, entry[:-2]) if entry.endswith(".*") else module == entry

    ours = {module for module in layout.committed if within(module, "app")}
    entries = layout.package.left_out
    expected = {module for module in ours if any(named(module, entry) for entry in entries)}
    absent = dict.fromkeys(sorted(ours - layout.shipped), layout.package.script)
    problems = differences(absent, expected)
    assert not problems, f"{COMMITTED}\n{problems}"
    stale = [entry for entry in entries if not any(named(module, entry) for module in absent)]
    assert not stale, f"no module is left out by {stale}"
    assert {name for name in layout.shipped if within(name, "uw_synth")} == SHIPPED_SYNTH
    assert not (layout.root / "api/uw_synth/__init__.py").read_text()


def test_a_package_holds_every_module_it_loads(layout: Layout) -> None:
    missing = {
        (one.source, module, one.kind): one
        for one in layout.modules.imports
        if one.kind in AT_LOAD
        for module in loaded_by(one)
        if module not in layout.shipped
    }
    problems = differences(missing, GUARDED_AWAY)
    assert not problems, f"{COMMITTED}\n{problems}"


def test_a_package_delays_only_recorded_imports_of_what_it_leaves_out(layout: Layout) -> None:
    missing = {
        (one.source, one.target): one
        for one in layout.modules.imports
        if one.kind is Kind.DELAYED and not layout.shipped.issuperset(loaded_by(one))
    }
    problems = differences(missing, layout.package.delayed)
    assert not problems, f"{COMMITTED}\n{problems}"


def test_a_package_holds_every_named_target(layout: Layout) -> None:
    missing = [name for name in NAMED_TARGETS if name.partition(":")[0] not in layout.shipped]
    assert not missing, f"{COMMITTED}\n{layout.package.script} leaves out {missing}"


def test_a_package_puts_its_files_where_the_app_looks(layout: Layout) -> None:
    """The settings find the manifest two folders above their own, and the migrations
    beside `app`."""
    for name in ("manifest.json", "api/app/config.py", "api/alembic.ini", "api/migrations/env.py"):
        assert (layout.root / name).is_file(), name


START = """
import json, sys
auth_mode, api, packages = sys.argv[1:]
sys.path[:0] = [api]
sys.path.append(packages)
from app.config import ROOT, activate
from app.installation.base import Installed

activate(
    Installed(
        auth_mode=auth_mode,
        installed_org="00000000-0000-4000-8000-000000000001",
        session_secret="placeholder",
        database_url="postgresql+psycopg://nobody@127.0.0.1:1/nothing",
        model_name="",
    )
)
import app.main

ours = [m.__file__ for n, m in sys.modules.items() if n.partition(".")[0] in ("app", "uw_synth")]
print(json.dumps({"root": str(ROOT), "path": sys.path, "loaded": ours}))
"""


def test_a_package_starts_on_its_own(layout: Layout) -> None:
    """In a process that sees the package and the installed libraries, and no source: `-S`
    leaves out the links that put this repository on the path. The database address
    answers nobody, so a start that asks for one fails."""
    packages = sysconfig.get_path("purelib")
    seen = [layout.package.auth_mode, str(layout.root / "api"), packages]
    started = subprocess.run(
        [sys.executable, "-I", "-S", "-c", START, *seen],
        cwd=layout.root,
        env={},
        capture_output=True,
        text=True,
        timeout=100,
    )
    assert started.returncode == 0, f"{COMMITTED}\n{started.stderr[-3000:]}"
    found = json.loads(started.stdout)
    root = layout.root.resolve()
    assert Path(found["root"]) == root
    assert len(found["loaded"]) > 100
    assert all(Path(file).is_relative_to(root) for file in found["loaded"])
    assert not [
        entry for entry in found["path"] if Path(entry).is_relative_to(REPO) and entry != packages
    ]
