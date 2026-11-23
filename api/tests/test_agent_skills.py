"""The skill files as a kind of version (depth contract section 17, A7 to A9; lane
`m5l-agent`, first pull request): loading a tree or a zip, every refusal naming its file,
the figure lines, approval by two people, the two functions the agent's tools call, the
routes, and the seed."""

from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Callable

import pytest
from app import approval
from app.agent import skills
from app.enums import AgentKind, ConfigKind, RoleKey, VersionOrigin, VersionStatus
from app.models import (
    ActivityEvent,
    AgentDefinition,
    AgentFinding,
    AgentRun,
    AgentSettings,
    ConfigVersion,
    SkillFile,
    User,
)
from app.seed.agent import SKILLS
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

Person = Callable[[RoleKey], User]
SignIn = Callable[[str], dict[str, str]]


def _main(name: str, description: str = "Open when a test calls for it.") -> bytes:
    return f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n".encode()


def _tree() -> dict[str, bytes]:
    """The smallest tree a version can hold: one skill for each agent."""
    return {
        "casualty/reading/SKILL.md": _main("reading"),
        "casualty/reading/references/by-line.md": b"# By line\n\nRead each line.\n",
        "property/occupancy/SKILL.md": _main("occupancy"),
    }


def _zip(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return out.getvalue()


def _refused(files: dict[str, bytes]) -> list[str]:
    with pytest.raises(skills.SkillsRefused) as refused:
        skills.read_tree(files)
    return refused.value.problems


def _approved(db: Session) -> ConfigVersion | None:
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.SKILL_FILES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    )
    return found


# -- loading ---------------------------------------------------------------------------


def test_the_repository_s_skill_files_load_whole_and_the_readme_is_not_loaded(
    db: Session, person: Person
) -> None:
    on_disk = {
        p.relative_to(SKILLS).as_posix(): p.read_text("utf-8")
        for p in SKILLS.rglob("*.md")
        if p.name != "README.md" or p.parent != SKILLS
    }
    version = skills.load_folder(db, person(RoleKey.CONFIGURATION_OWNER), SKILLS)
    rows = skills.files_of(db, version)
    loaded = {f"{r.agent}/{r.skill}/{r.path}": r for r in rows}
    assert set(loaded) == set(on_disk)
    assert (SKILLS / "README.md").exists() and "README.md" not in {r.path for r in rows}
    for name, row in loaded.items():
        assert row.content == on_disk[name]
        assert row.sha256 == hashlib.sha256(on_disk[name].encode()).hexdigest()
    assert {r.agent for r in rows} == set(AgentKind)
    assert version.status == VersionStatus.DRAFT and version.origin == VersionOrigin.SEED
    assert approval.READY[ConfigKind.SKILL_FILES](db, version) == []


@pytest.mark.parametrize(
    ("name", "data", "said"),
    [
        ("casualty/reading/references/count.py", b"print(1)\n", "not Markdown"),
        ("casualty/reading/references/exposure.xlsx", b"PK\x03\x04", "not Markdown"),
        ("casualty/notes.md", b"# Notes\n", "outside a skill's folder"),
        ("casualty/reading/extra.md", b"# Extra\n", "outside a skill's folder"),
        ("casualty/reading/references/deep/x.md", b"# Deep\n", "outside a skill's folder"),
        ("notes.md", b"# Notes\n", "outside the agents' folders"),
        ("marine/cargo/SKILL.md", _main("cargo"), "neither agent's folder"),
        ("casualty/reading/references/long.md", b"x" * 100_001, "100,000"),
        ("casualty/reading/references/latin.md", "caf\xe9".encode("latin-1"), "UTF-8"),
    ],
)
def test_each_refusal_names_the_file(name: str, data: bytes, said: str) -> None:
    problems = _refused({**_tree(), name: data})
    assert len(problems) == 1, problems
    assert problems[0].startswith(name) and said in problems[0]


def test_a_skill_needs_its_skill_md_with_a_name_and_a_one_line_description() -> None:
    tree = _tree()
    del tree["property/occupancy/SKILL.md"]
    tree["property/occupancy/references/x.md"] = b"# x\n"
    assert _refused(tree) == ["property/occupancy: the skill has no SKILL.md"]

    for main, said in [
        (b"# reading\n\nNo opening block.\n", "no name"),
        (b"---\nname: reading\n---\n", "no one-line description"),
        (b"---\nname: reading\ndescription: >\n  runs on\n---\n", "no one-line description"),
        (b"---\ndescription: Open it.\n---\n", "no name"),
        (_main("reader"), "not its folder's name"),
    ]:
        problems = _refused({**_tree(), "casualty/reading/SKILL.md": main})
        assert all(p.startswith("casualty/reading/SKILL.md: ") for p in problems)
        assert any(said in p for p in problems), problems


def test_every_problem_is_said_at_once_and_nothing_is_loaded(db: Session, person: Person) -> None:
    before = db.scalar(select(func.count()).select_from(ConfigVersion))
    tree = {**_tree(), "a.txt": b"", "casualty/x/references/y.md": b""}
    with pytest.raises(skills.SkillsRefused) as refused:
        skills.load(
            db, person(RoleKey.CONFIGURATION_OWNER), tree, origin=VersionOrigin.UPLOAD, source="t"
        )
    assert len(refused.value.problems) == 2
    assert db.scalar(select(func.count()).select_from(ConfigVersion)) == before


def test_an_empty_tree_is_refused() -> None:
    assert _refused({"README.md": b"# For people\n"}) == ["It holds no skill file"]


# -- the zip ---------------------------------------------------------------------------


def test_a_zip_loads_as_its_folders_do_wrapped_in_a_folder_or_not(
    db: Session, person: Person
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    noise = {"__MACOSX/._x": b"\x00", "casualty/.DS_Store": b"\x00\x01"}
    for files in (
        {**_tree(), **noise},
        {f"skills/{k}": v for k, v in {**_tree(), "README.md": b"# For people\n"}.items()},
    ):
        version = skills.load_zip(db, owner, _zip(files), "skills.zip")
        assert version.origin == VersionOrigin.UPLOAD
        assert {f"{r.agent}/{r.skill}/{r.path}" for r in skills.files_of(db, version)} == set(
            _tree()
        )


@pytest.mark.parametrize(
    "name", ["../casualty/reading/SKILL.md", "/etc/x.md", "casualty/../../x.md", "C:\\x.md"]
)
def test_a_zip_with_a_path_that_leaves_the_archive_is_refused(name: str) -> None:
    with pytest.raises(skills.SkillsRefused) as refused:
        skills.files_from_zip(_zip({**_tree(), name: b"# x\n"}))
    assert refused.value.problems == [f"{name}: the path leaves the archive"]


def test_a_zip_of_too_many_files_or_too_much_unpacked_is_refused() -> None:
    many = {f"casualty/reading/references/{i}.md": b"" for i in range(skills.ZIP_MAX_FILES)}
    with pytest.raises(skills.SkillsRefused, match="At most 500"):
        skills.files_from_zip(_zip({**_tree(), **many}))

    big = {"casualty/reading/references/big.md": b"a" * (skills.ZIP_MAX_BYTES + 1)}
    with pytest.raises(skills.SkillsRefused, match="larger than 5 MB"):
        skills.files_from_zip(_zip({**_tree(), **big}))


def test_a_zip_that_lies_about_its_size_is_stopped_at_the_limit() -> None:
    """The limit is on what is read, not only on what the archive declares."""
    raw = bytearray(_zip({**_tree(), "casualty/reading/references/big.md": b"a" * (6 << 20)}))
    declared = (6 << 20).to_bytes(4, "little")
    # Make every header declare a single byte for the large entry.
    raw = raw.replace(declared, (1).to_bytes(4, "little"))
    with pytest.raises(skills.SkillsRefused):
        skills.files_from_zip(bytes(raw))


def test_a_file_that_is_not_a_zip_is_refused() -> None:
    with pytest.raises(skills.SkillsRefused, match="not a zip"):
        skills.files_from_zip(b"just text")


# -- the figure lines ------------------------------------------------------------------


def test_the_figure_lines_are_listed_with_their_line() -> None:
    body = "\n".join(
        [
            "# Reading",  # 1
            "Set the loss against the exposure.",  # 2
            "A claim over $250,000 is large.",  # 3
            "Losses above 65% of premium.",  # 4
            "Add 10 points for a fleet.",  # 5
            "Ten per cent of the fleet, 2,500 dollars and 3 pts.",  # 6
            "No points and no percentage, step 2 of 5.",  # 7
        ]
    )
    tree = [
        skills.TreeFile(AgentKind.CASUALTY, "reading", "references/x.md", body),
        skills.TreeFile(AgentKind.PROPERTY, "occupancy", "SKILL.md", "Nothing here.\n"),
    ]
    found = skills.figure_lines(tree)
    assert [(f.line, f.kinds) for f in found] == [
        (3, ("currency",)),
        (4, ("percentage",)),
        (5, ("points",)),
        (6, ("currency", "percentage", "points")),
    ]
    assert found[0].words == (
        "The casualty agent, skill reading, references/x.md, line 3 holds a currency amount:"
        " A claim over $250,000 is large."
    )


def test_the_repository_s_skill_files_hold_no_figure_line(db: Session, person: Person) -> None:
    version = skills.load_folder(db, person(RoleKey.CONFIGURATION_OWNER), SKILLS)
    assert skills.figure_lines(skills.files_of(db, version)) == []


# -- approval --------------------------------------------------------------------------


def test_the_person_who_submitted_cannot_approve_and_a_second_approval_retires_the_first(
    db: Session, person: Person
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    approver = person(RoleKey.CONFIGURATION_APPROVER)
    seeded = _approved(db)
    assert seeded is not None
    version = skills.load(db, owner, _tree(), origin=VersionOrigin.UPLOAD, source="test")
    approval.submit(db, owner, version)
    with pytest.raises(approval.ApprovalRefused, match="someone else"):
        approval.approve(db, owner, version)
    approval.approve(db, approver, version)
    db.flush()
    db.refresh(seeded)
    assert seeded.status == VersionStatus.SUPERSEDED
    assert _approved(db) == version
    assert (db.scalar(select(func.count()).where(SkillFile.version_id == seeded.id)) or 0) > 0


# -- what the agent's tools call -------------------------------------------------------


def test_list_skills_and_read_skill_read_the_version_they_are_given(
    db: Session, person: Person
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    long = "".join(f"Line {i}: read the page and set it beside the other.\n" for i in range(400))
    first = skills.load(
        db,
        owner,
        {**_tree(), "casualty/reading/references/long.md": long.encode()},
        origin=VersionOrigin.UPLOAD,
        source="first",
    )
    second = skills.load(
        db,
        owner,
        {**_tree(), "casualty/reading/SKILL.md": _main("reading", "A later line.")},
        origin=VersionOrigin.UPLOAD,
        source="second",
    )

    listed = skills.list_skills(db, first, AgentKind.CASUALTY)
    assert [(s.name, s.description) for s in listed] == [
        ("reading", "Open when a test calls for it.")
    ]
    assert listed[0].files == ["SKILL.md", "references/by-line.md", "references/long.md"]
    assert skills.list_skills(db, second, AgentKind.CASUALTY)[0].description == "A later line."
    assert [s.name for s in skills.list_skills(db, first, AgentKind.PROPERTY)] == ["occupancy"]

    page = skills.read_skill(db, first, AgentKind.CASUALTY, "reading", "references/long.md")
    assert page.pages == len(skills.pages_of(long)) > 1
    assert page.page == 1 and page.text.startswith("Line 0:") and page.text.endswith("\n")
    pages = [
        skills.read_skill(db, first, AgentKind.CASUALTY, "reading", "references/long.md", n).text
        for n in range(1, page.pages + 1)
    ]
    assert "".join(pages) == long
    assert all(len(p) <= skills.PAGE_CHARS for p in pages)
    with pytest.raises(skills.SkillNotFound, match="no page"):
        skills.read_skill(db, first, AgentKind.CASUALTY, "reading", "references/long.md", 99)
    with pytest.raises(skills.SkillNotFound):  # not in the second version
        skills.read_skill(db, second, AgentKind.CASUALTY, "reading", "references/long.md")
    with pytest.raises(skills.SkillNotFound):  # the other agent's file is not served
        skills.read_skill(db, first, AgentKind.PROPERTY, "reading", "SKILL.md")
    with pytest.raises(skills.SkillNotFound):  # and not by a path of its own
        skills.read_skill(db, first, AgentKind.CASUALTY, "occupancy", "SKILL.md")


def test_list_skills_reads_only_a_version_of_the_skill_files(db: Session) -> None:
    other = db.scalar(select(ConfigVersion).where(ConfigVersion.kind == ConfigKind.PLAYBOOK))
    assert other is not None
    with pytest.raises(skills.SkillNotFound, match="not a version of the skill files"):
        skills.list_skills(db, other, AgentKind.CASUALTY)


def test_a_page_is_cut_between_lines_and_a_long_line_within_it() -> None:
    assert skills.pages_of("") == [""]
    line = "x" * (skills.PAGE_CHARS + 10)
    assert skills.pages_of(line) == ["x" * skills.PAGE_CHARS, "x" * 10]
    text = "a\n" * skills.PAGE_CHARS
    assert "".join(skills.pages_of(text)) == text
    assert all(p.endswith("\n") for p in skills.pages_of(text))


# -- the seed --------------------------------------------------------------------------


def test_the_seed_leaves_one_approved_version_and_no_run(db: Session) -> None:
    versions = db.scalars(
        select(ConfigVersion).where(ConfigVersion.kind == ConfigKind.SKILL_FILES)
    ).all()
    assert [(v.status, v.origin) for v in versions] == [
        (VersionStatus.APPROVED, VersionOrigin.SEED)
    ]
    for model in (AgentRun, AgentDefinition, AgentSettings, AgentFinding):
        assert db.scalar(select(func.count()).select_from(model)) == 0, model.__name__


# -- the routes ------------------------------------------------------------------------


def test_uploading_a_zip_makes_a_draft_with_its_figure_lines(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    owner = sign_in("margarethe")
    tree = {**_tree(), "casualty/reading/references/by-line.md": b"# By line\n\nOver $1,000.\n"}
    response = client.post(
        "/api/agent/skill-files",
        headers=owner,
        files={"file": ("skills.zip", _zip(tree), "application/zip")},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["kind"] == "skill_files" and body["status"] == "draft"
    assert (body["skills"], body["files"], body["figure_lines"]) == (2, 3, 1)
    assert body["blockers"] == []
    casualty = next(a for a in body["agents"] if a["agent"] == "casualty")
    assert [f["path"] for f in casualty["skills"][0]["files"]] == [
        "SKILL.md",
        "references/by-line.md",
    ]
    assert body["figures"][0]["words"].endswith("line 3 holds a currency amount: Over $1,000.")
    logged = db.scalar(
        select(ActivityEvent).where(
            ActivityEvent.subject_id == body["id"], ActivityEvent.action == "config.drafted"
        )
    )
    assert logged is not None and "skills.zip" in logged.summary

    listed = client.get("/api/agent/skill-files", headers=owner).json()
    assert [v["number"] for v in listed] == sorted((v["number"] for v in listed), reverse=True)
    assert listed[0]["id"] == body["id"]

    submitted = client.post(f"/api/config/versions/{body['id']}/submit", headers=owner, json={})
    assert submitted.status_code == 200, submitted.text
    refused = client.post(f"/api/config/versions/{body['id']}/approve", headers=owner, json={})
    assert refused.status_code == 403  # the approver's permission
    approver = sign_in("silas")
    approved = client.post(f"/api/config/versions/{body['id']}/approve", headers=approver, json={})
    assert approved.status_code == 200, approved.text
    assert (
        client.get(f"/api/agent/skill-files/{body['id']}", headers=approver).json()["status"]
        == "approved"
    )


def test_an_upload_holding_a_script_is_refused_and_says_why(
    client: TestClient, sign_in: SignIn
) -> None:
    tree = {**_tree(), "casualty/reading/references/count.py": b"print(1)\n"}
    response = client.post(
        "/api/agent/skill-files",
        headers=sign_in("margarethe"),
        files={"file": ("skills.zip", _zip(tree), "application/zip")},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "The skill files were not loaded. 1 problem:\n"
        "casualty/reading/references/count.py: not Markdown. A skill holds only .md files"
    )


def test_a_version_of_another_kind_is_not_found_here(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    other = db.scalar(select(ConfigVersion.id).where(ConfigVersion.kind == ConfigKind.PLAYBOOK))
    response = client.get(f"/api/agent/skill-files/{other}", headers=sign_in("margarethe"))
    assert response.status_code == 404
