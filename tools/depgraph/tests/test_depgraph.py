from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.depgraph.analyze import RULES as REPO_RULES
from tools.depgraph.analyze import ImportRule, PackageRule, analyze, format_text
from tools.depgraph.render import render_html

REPO = Path(__file__).resolve().parents[3]


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def edges(report) -> set[tuple[str, str, str]]:  # type: ignore[no-untyped-def]
    return {(e.source, e.target, e.kind) for e in report.edges}


# -- Python imports ------------------------------------------------------------------------


def test_python_imports_are_resolved_to_modules(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "api/app/__init__.py": "",
            "api/app/config.py": "import os\nimport pydantic\n",
            "api/app/models/__init__.py": "from app.models.base import Base\n",
            "api/app/models/base.py": "from ..config import X\n",
            "api/app/seed.py": (
                "from app import config\n"  # a submodule imported by name
                "from app.models import Base\n"  # a name from a package
                "import app.models.base\n"  # a dotted module
            ),
        },
    )
    report = analyze(tmp_path)
    assert edges(report) == {
        ("api/app/models/__init__.py", "api/app/models/base.py", "runtime"),
        ("api/app/models/base.py", "api/app/config.py", "runtime"),  # relative import
        ("api/app/seed.py", "api/app/config.py", "runtime"),
        ("api/app/seed.py", "api/app/models/__init__.py", "runtime"),
        ("api/app/seed.py", "api/app/models/base.py", "runtime"),
    }
    assert report.externals == {"api/app/config.py": ["pydantic"]}  # os is standard library


def test_type_checking_and_function_level_imports_are_marked(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "api/app/__init__.py": "",
            "api/app/a.py": "from app import b\n",
            "api/app/b.py": (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n"
                "    from app import a\n"
                "def f():\n"
                "    from app import c\n"
            ),
            "api/app/c.py": "",
        },
    )
    report = analyze(tmp_path)
    assert edges(report) == {
        ("api/app/a.py", "api/app/b.py", "runtime"),
        ("api/app/b.py", "api/app/a.py", "type"),
        ("api/app/b.py", "api/app/c.py", "lazy"),
    }


def test_the_strongest_kind_wins_when_a_module_is_imported_twice(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "api/app/__init__.py": "",
            "api/app/a.py": "from app import b\ndef f():\n    from app import b\n",
            "api/app/b.py": "",
        },
    )
    assert edges(analyze(tmp_path)) == {("api/app/a.py", "api/app/b.py", "runtime")}


# -- cycles --------------------------------------------------------------------------------


def test_import_time_cycles_are_found_and_deferred_ones_are_kept_apart(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "api/app/__init__.py": "",
            "api/app/a.py": "from app import b\n",
            "api/app/b.py": "from app import c\n",
            "api/app/c.py": "from app import a\n",  # a -> b -> c -> a
            "api/app/x.py": "from app import y\n",
            "api/app/y.py": "def f():\n    from app import x\n",  # only when called
            "api/app/p.py": "from app import q\n",
            "api/app/q.py": (
                "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from app import p\n"
            ),
        },
    )
    report = analyze(tmp_path)
    assert report.cycles == [["api/app/a.py", "api/app/b.py", "api/app/c.py"]]
    assert report.soft_cycles == [
        ["api/app/p.py", "api/app/q.py"],
        ["api/app/x.py", "api/app/y.py"],
    ]
    assert not report.ok


def test_layers_put_importers_before_what_they_import(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "api/app/__init__.py": "",
            "api/app/top.py": "from app import mid, low\n",
            "api/app/mid.py": "from app import low\n",
            "api/app/low.py": "",
        },
    )
    report = analyze(tmp_path)
    layer = {n: m.layer for n, m in report.metrics.items()}
    assert layer["api/app/top.py"] == 0
    assert layer["api/app/mid.py"] == 1
    assert layer["api/app/low.py"] == 2  # the longer path wins
    assert report.chain == ["api/app/top.py", "api/app/mid.py", "api/app/low.py"]
    low = report.metrics["api/app/low.py"]
    assert (low.fan_in, low.fan_out, low.dependents, low.instability) == (2, 0, 2, 0.0)


# -- TypeScript imports --------------------------------------------------------------------


def test_typescript_imports(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "web/src/App.tsx": (
                'import "./index.css";\n'
                'import { useState } from "react";\n'
                'import { Query } from "@tanstack/react-query";\n'
                "import {\n  a,\n  b,\n} from '@/lib/api';\n"
                'import type { Thing } from "./lib/types";\n'
                'export { x } from "./lib/index-less";\n'
                '// import { gone } from "./lib/commented";\n'
                'const lazy = () => import("./pages/Lazy");\n'
                'import { y } from "node:fs";\n'
            ),
            "web/src/index.css": "",
            "web/src/lib/api.ts": "export const a = 1;\n",
            "web/src/lib/types.ts": "export type Thing = number;\n",
            "web/src/lib/index-less/index.ts": "export const x = 1;\n",
            "web/src/pages/Lazy.tsx": "",
        },
    )
    report = analyze(tmp_path)
    assert edges(report) == {
        ("web/src/App.tsx", "web/src/lib/api.ts", "runtime"),
        ("web/src/App.tsx", "web/src/lib/types.ts", "type"),
        ("web/src/App.tsx", "web/src/lib/index-less/index.ts", "runtime"),
        ("web/src/App.tsx", "web/src/pages/Lazy.tsx", "lazy"),
    }
    assert report.externals == {"web/src/App.tsx": ["@tanstack/react-query", "react"]}


def test_web_test_files_are_tests(tmp_path: Path) -> None:
    write(tmp_path, {"web/src/a.ts": "", "web/src/a.test.ts": "", "web/src/test/setup.ts": ""})
    areas = {n.id: n.area for n in analyze(tmp_path).nodes.values()}
    assert areas == {
        "web/src/a.ts": "web",
        "web/src/a.test.ts": "web-tests",
        "web/src/test/setup.ts": "web-tests",
    }


# -- rules ---------------------------------------------------------------------------------

RULES = (
    ImportRule(
        "no up", "models stay low", sources=("api/app/models/",), forbidden=("api/app/routers/",)
    ),
    ImportRule("no tests", "tests stay out", sources=("api/app/",), forbid_tests=True),
    PackageRule(
        "one door", "azure in storage only", packages=("azure",), allowed_in=("api/app/storage.py",)
    ),
)


def test_rules_report_who_imported_what(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "api/app/__init__.py": "",
            "api/app/models/__init__.py": "from app.routers import r\n",
            "api/app/routers/__init__.py": "",
            "api/app/routers/r.py": "",
            "api/tests/fixtures.py": "from app.routers import r\n",  # tests may import anything
            "api/app/storage.py": "import azure.storage.blob\n",  # the one allowed place
            "api/app/other.py": "from azure.core import x\n",
        },
    )
    report = analyze(tmp_path, rules=RULES)
    found = {(v.rule, v.source, v.target) for v in report.violations}
    assert found == {
        ("no up", "api/app/models/__init__.py", "api/app/routers/r.py"),
        ("one door", "api/app/other.py", "azure"),
    }
    assert not report.ok


def test_importing_a_test_file_is_flagged(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "web/src/lib/util.ts": 'import { fake } from "../test/setup";\n',
            "web/src/test/setup.ts": "",
        },
    )
    rules = (ImportRule("no tests", "x", sources=("web/src/",), forbid_tests=True),)
    report = analyze(tmp_path, rules=rules)
    assert [(v.source, v.target) for v in report.violations] == [
        ("web/src/lib/util.ts", "web/src/test/setup.ts")
    ]


# -- output --------------------------------------------------------------------------------


def test_report_serialises_and_renders(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "api/app/__init__.py": "",
            "api/app/a.py": "from app import b\n",
            "api/app/b.py": "from app import a\n",
        },
    )
    report = analyze(tmp_path)
    data = report.to_dict()
    assert json.loads(json.dumps(data))["cycles"] == [["api/app/a.py", "api/app/b.py"]]
    html = render_html(data)
    assert "__DATA__" not in html
    assert "api/app/a.py" in html
    assert "Import-time cycles:" in format_text(report)


def test_data_cannot_close_the_script_element(tmp_path: Path) -> None:
    write(tmp_path, {"api/app/__init__.py": "", "api/app/x.py": "# </script><b>\n"})
    html = render_html(analyze(tmp_path).to_dict())
    assert html.count("</script>") == 2  # the page's own two script elements


def test_syntax_errors_become_warnings(tmp_path: Path) -> None:
    write(tmp_path, {"api/app/__init__.py": "", "api/app/bad.py": "def (:\n"})
    assert "api/app/bad.py" in analyze(tmp_path).warnings[0]


# -- this repository -----------------------------------------------------------------------


@pytest.fixture(scope="module")
def repo_report():  # type: ignore[no-untyped-def]
    return analyze(REPO)


def test_this_repository_has_no_import_cycles(repo_report) -> None:  # type: ignore[no-untyped-def]
    assert repo_report.cycles == [], format_text(repo_report)


def test_this_repository_follows_its_own_layering_rules(repo_report) -> None:  # type: ignore[no-untyped-def]
    assert repo_report.violations == [], format_text(repo_report)


def test_the_graph_of_this_repository_is_not_empty(repo_report) -> None:  # type: ignore[no-untyped-def]
    # Guards the guards: if discovery or resolution broke, the two tests above would pass
    # on an empty graph.
    areas = {n.area for n in repo_report.nodes.values()}
    assert {"api", "synth", "web", "api-tests", "web-tests"} <= areas
    assert len(repo_report.nodes) > 40
    assert len(repo_report.edges) > 80
    assert ("api/app/routers/submissions.py", "api/app/workflow.py", "runtime") in edges(
        repo_report
    )
    assert ("web/src/pages/WorkQueue.tsx", "web/src/lib/api.ts", "runtime") in edges(repo_report)
    assert "azure" in repo_report.externals["api/app/storage.py"]
    assert repo_report.warnings == []
    assert len(REPO_RULES) >= 10
