"""The skill files as a kind of version (depth contract section 17, A7 to A9).

A version of kind `skill_files` holds both agents' skills: under each agent's folder
(`casualty`, `property`) a folder for each skill, with one `SKILL.md` and Markdown files
under `references/`. It is loaded whole, from the repository's folder by the seed or from
one zip a person uploads, as a draft; it is submitted and approved through the one
approval code (`app.approval`), and there is no editor.

Loading refuses, in words that name the file, anything that is not Markdown, a file
outside a skill's folder, a file over 100,000 characters, a skill with no `SKILL.md`, a
`SKILL.md` whose first lines give no name or no one-line description, and a top folder
that is neither agent's (A8). A `README.md` beside the two folders is for people and is
not loaded. What an operating system leaves when it packs a folder (`__MACOSX/`,
`.DS_Store`) is not a skill's file and is passed over.

The lines that hold a figure with a unit (a currency amount, a percentage, points) are
listed for the draft's readers, worded by code; nothing is refused for them, since a
method may mention a figure (A8).

`list_skills` and `read_skill` are what the agent's two tools call (A9). They read the
`skill_file` rows of the version they are given and nothing else: never this
repository's folder.
"""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
import zlib
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity
from app.enums import AgentKind, ConfigKind, VersionOrigin, VersionStatus
from app.models import ConfigVersion, SkillFile, User
from app.models.agent import SKILL_FILE_MAX_CHARS
from app.rules.loader import current_version, next_number

MAIN = "SKILL.md"
REFERENCES = "references"
README = "README.md"
# Point 6 of section 17's amendments: one zip, at most this many files and this many bytes
# unpacked.
ZIP_MAX_FILES = 500
ZIP_MAX_MB = 5
ZIP_MAX_BYTES = ZIP_MAX_MB * 1024 * 1024
# Stored or deflated, as every common tool writes a zip; other methods are refused in words.
ZIP_METHODS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
# The columns' limits (`skill_file.skill`, `skill_file.path`).
SKILL_NAME_MAX = 100
PATH_MAX = 200
# `read_skill` answers in pages of at most this many characters, cut between lines.
PAGE_CHARS = 8_000
# How far into a `SKILL.md` its name and description are looked for.
FRONT_MATTER_LINES = 40

AGENT_FOLDERS = tuple(kind.value for kind in AgentKind)


class SkillsRefused(ValueError):
    """Why a tree of skill files cannot be loaded: one problem a line, each naming its file."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


class SkillNotFound(LookupError):
    """A skill, a file or a page the version does not hold, in words."""


@dataclass(frozen=True)
class TreeFile:
    """One file of a tree that passed the checks: `path` is within its skill's folder."""

    agent: AgentKind
    skill: str
    path: str
    content: str


# -- reading a tree --------------------------------------------------------------------


def _noise(name: str) -> bool:
    """What an operating system leaves when it packs a folder: never a skill's file."""
    parts = PurePosixPath(name).parts
    return bool(parts) and (parts[0] == "__MACOSX" or parts[-1] == ".DS_Store")


def front_matter(content: str) -> dict[str, str]:
    """The keys of a `SKILL.md`'s opening block (`---` lines), each on its own line. A value
    that runs on to later lines (`>` or `|`) is not one line, so it is not taken."""
    lines = content.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    found: dict[str, str] = {}
    for line in lines[1:FRONT_MATTER_LINES]:
        if line.strip() == "---":
            return found
        key, colon, value = line.partition(":")
        if not colon or line[:1].isspace():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1].strip()
        if value and value not in {">", "|", ">-", "|-", ">+", "|+"}:
            found[key.strip()] = value
    return {}  # never closed: no front matter


def _placed(name: str, problems: list[str]) -> tuple[AgentKind, str, str] | None:
    """Where a file sits: its agent, its skill and its path within the skill's folder, or
    None with the problem said."""
    parts = PurePosixPath(name).parts
    if not name.endswith(".md"):
        problems.append(f"{name}: not Markdown. A skill holds only .md files")
        return None
    if len(parts) < 2:
        problems.append(f"{name}: outside the agents' folders (casualty/, property/)")
        return None
    if parts[0] not in AGENT_FOLDERS:
        problems.append(
            f"{name}: {parts[0]}/ is neither agent's folder. The top folders are"
            " casualty/ and property/"
        )
        return None
    within = parts[2:]
    if len(parts) < 3 or not (within == (MAIN,) or (len(within) == 2 and within[0] == REFERENCES)):
        problems.append(
            f"{name}: outside a skill's folder. A skill is a folder holding its {MAIN}"
            f" and Markdown files under {REFERENCES}/"
        )
        return None
    skill, path = parts[1], "/".join(within)
    if len(skill) > SKILL_NAME_MAX or len(path) > PATH_MAX:
        problems.append(f"{name}: the name is too long")
        return None
    return AgentKind(parts[0]), skill, path


def read_tree(files: Mapping[str, bytes]) -> list[TreeFile]:
    """Check a tree of files, given as paths relative to the folder above the two agents'
    folders, and return what a draft holds. Raises `SkillsRefused` with every problem
    found, each naming its file; then nothing is loaded."""
    problems: list[str] = []
    tree: list[TreeFile] = []
    landed: dict[tuple[AgentKind, str, str], str] = {}
    for name in sorted(files):
        if name == README or _noise(name):
            continue
        placed = _placed(name, problems)
        if placed is None:
            continue
        if placed in landed:
            problems.append(f"{name}: the same file as {landed[placed]}")
            continue
        landed[placed] = name
        try:
            content = files[name].decode("utf-8").lstrip("\ufeff")
        except UnicodeDecodeError:
            problems.append(f"{name}: not text in UTF-8")
            continue
        if len(content) > SKILL_FILE_MAX_CHARS:
            problems.append(
                f"{name}: {len(content):,} characters. A file holds at most"
                f" {SKILL_FILE_MAX_CHARS:,}"
            )
            continue
        if "\x00" in content:
            problems.append(f"{name}: not text (it holds a null character)")
            continue
        tree.append(TreeFile(*placed, content=content))

    skills: dict[tuple[AgentKind, str], dict[str, str]] = defaultdict(dict)
    for file in tree:
        skills[(file.agent, file.skill)][file.path] = file.content
    for (agent, skill), held in sorted(skills.items()):
        where = f"{agent}/{skill}"
        if MAIN not in held:
            problems.append(f"{where}: the skill has no {MAIN}")
            continue
        said = front_matter(held[MAIN])
        if not said.get("name"):
            problems.append(f"{where}/{MAIN}: its first lines give no name")
        elif said["name"] != skill:
            problems.append(
                f"{where}/{MAIN}: its first lines name it {said['name']!r}, not its folder's"
                f" name {skill!r}"
            )
        if not said.get("description"):
            problems.append(f"{where}/{MAIN}: its first lines give no one-line description")
    if not tree and not problems:
        problems.append("It holds no skill file")
    if problems:
        raise SkillsRefused(problems)
    return tree


def files_from_folder(root: Path) -> dict[str, bytes]:
    """Every file under `root`, by its path relative to `root`."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _leaves(name: str) -> bool:
    """A path that would land outside the archive's folder when unpacked."""
    path = PurePosixPath(name.replace("\\", "/"))
    return (
        path.is_absolute()
        or ".." in path.parts
        or bool(re.match(r"^[A-Za-z]:", name))
        or name.startswith("\\")
    )


def files_from_zip(raw: bytes) -> dict[str, bytes]:
    """The files of one zip, opened with the standard library. Refused for a path that
    leaves the archive, more than 500 files, or more than 5 MB unpacked. Where every file
    sits under one folder that is not an agent's (a folder zipped whole), that folder is
    taken as the top.

    The unpacked size is the sum the archive declares: the standard library reads no
    more of an entry than its declared size, and an entry whose bytes do not match is
    refused as damaged."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError):
        raise SkillsRefused(["The file is not a zip archive that can be opened"]) from None
    with archive:
        entries = [info for info in archive.infolist() if not info.is_dir()]
        if len(entries) > ZIP_MAX_FILES:
            raise SkillsRefused(
                [f"The archive holds {len(entries)} files. At most {ZIP_MAX_FILES} are loaded"]
            )
        leaving = [
            f"{i.filename}: the path leaves the archive" for i in entries if _leaves(i.filename)
        ]
        if leaving:
            raise SkillsRefused(leaving)
        if sum(info.file_size for info in entries) > ZIP_MAX_BYTES:
            raise SkillsRefused([f"Unpacked, the archive is larger than {ZIP_MAX_MB} MB"])
        # A name as its parts give it, so `./x`, `x//y` and `x/./y` land where they point.
        kept = [
            (info, "/".join(PurePosixPath(info.filename.replace("\\", "/")).parts))
            for info in entries
        ]
        kept = [(info, name) for info, name in kept if name and not _noise(name)]
        tops = {PurePosixPath(name).parts[0] for _, name in kept}
        if len(tops) == 1 and all(len(PurePosixPath(n).parts) > 1 for _, n in kept):
            (top,) = tops
            if top not in AGENT_FOLDERS:
                kept = [(info, name[len(top) + 1 :]) for info, name in kept]

        files: dict[str, bytes] = {}
        problems: list[str] = []
        for info, name in kept:
            if name in files:
                problems.append(f"{name}: in the archive twice")
                continue
            if info.compress_type not in ZIP_METHODS:
                problems.append(
                    f"{name}: packed by a method that is not read here. Zip it stored or"
                    " deflated, as the usual tools do"
                )
                continue
            try:
                with archive.open(info) as handle:
                    files[name] = handle.read()
            except (RuntimeError, NotImplementedError, zipfile.BadZipFile, zlib.error, EOFError):
                problems.append(f"{name}: could not be unpacked (encrypted or damaged)")
        if problems:
            raise SkillsRefused(problems)
        return files


# -- the figure lines ------------------------------------------------------------------

_NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?"
_START = r"(?<![\w.,])"
_SCALE = r"(?:\s?(?:k|m|bn|thousand|million|billion))?"
_WORD = (
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty"
    r"|twenty-five|thirty|forty|fifty|sixty|seventy|eighty|ninety|a hundred|one hundred)"
)
FIGURES: dict[str, re.Pattern[str]] = {
    "currency": re.compile(
        rf"[$£€]\s?{_NUMBER}|{_START}{_NUMBER}{_SCALE}\s?(?:dollars?|usd)\b", re.IGNORECASE
    ),
    "percentage": re.compile(
        rf"(?:{_START}{_NUMBER}|\b{_WORD})\s?(?:%|per\s?cent\b|percent\b)", re.IGNORECASE
    ),
    "points": re.compile(rf"{_START}{_NUMBER}\s?(?:points?|pts?)\b", re.IGNORECASE),
}
FIGURE_WORDS = {"currency": "a currency amount", "percentage": "a percentage", "points": "points"}


@dataclass(frozen=True)
class FigureLine:
    """A line that holds a figure with a unit, for the draft's readers (A8)."""

    agent: str
    skill: str
    path: str
    line: int
    text: str
    kinds: tuple[str, ...]

    @property
    def words(self) -> str:
        held = " and ".join(FIGURE_WORDS[kind] for kind in self.kinds)
        return (
            f"The {self.agent} agent, skill {self.skill}, {self.path}, line {self.line}"
            f" holds {held}: {self.text}"
        )


def figure_lines(files: Iterable[TreeFile | SkillFile]) -> list[FigureLine]:
    """Every line of `files` that holds a currency amount, a percentage or points, in the
    order of agent, skill, path and line."""
    found: list[FigureLine] = []
    for file in sorted(files, key=lambda f: (str(f.agent), f.skill, f.path)):
        for number, text in enumerate(file.content.splitlines(), start=1):
            kinds = tuple(kind for kind, pattern in FIGURES.items() if pattern.search(text))
            if kinds:
                found.append(
                    FigureLine(str(file.agent), file.skill, file.path, number, text.strip(), kinds)
                )
    return found


# -- loading a draft -------------------------------------------------------------------


def load(
    db: Session,
    user: User,
    files: Mapping[str, bytes],
    *,
    origin: VersionOrigin,
    source: str,
) -> ConfigVersion:
    """Load a tree of files (see `read_tree`) as a new draft version of the skill files,
    as `user`, logged. Raises `SkillsRefused`, and then nothing is written."""
    tree = read_tree(files)
    org = user.organisation_id
    based_on = current_version(db, org, ConfigKind.SKILL_FILES)
    version = ConfigVersion(
        organisation_id=org,
        kind=ConfigKind.SKILL_FILES,
        number=next_number(db, org, ConfigKind.SKILL_FILES),
        status=VersionStatus.DRAFT,
        origin=origin,
        based_on_version_id=based_on.id if based_on else None,
        created_by_user_id=user.id,
    )
    db.add(version)
    db.flush()
    db.add_all(
        SkillFile(
            organisation_id=org,
            version_id=version.id,
            agent=file.agent,
            skill=file.skill,
            path=file.path,
            content=file.content,
            sha256=hashlib.sha256(file.content.encode("utf-8")).hexdigest(),
        )
        for file in tree
    )
    db.flush()
    skills = len({(file.agent, file.skill) for file in tree})
    figures = len(figure_lines(tree))
    held = f"{skills} skills in {len(tree)} files"
    if figures:
        held += f"; {figures} lines hold a figure with a unit"
    activity.record(
        db,
        organisation_id=org,
        action="config.drafted",
        subject_type="config_version",
        subject_id=version.id,
        summary=f"Loaded {source} as skill files version {version.number}, a draft: {held}",
        user=user,
        details={
            "kind": ConfigKind.SKILL_FILES.value,
            "number": version.number,
            "skills": skills,
            "files": len(tree),
            "figure_lines": figures,
        },
    )
    return version


def load_folder(
    db: Session, user: User, root: Path, origin: VersionOrigin = VersionOrigin.SEED
) -> ConfigVersion:
    """Load a folder of skill files (the repository's, for the seed) as a draft."""
    return load(db, user, files_from_folder(root), origin=origin, source=f"the folder {root.name}")


def load_zip(db: Session, user: User, raw: bytes, filename: str) -> ConfigVersion:
    """Load one uploaded zip of the two agents' folders as a draft."""
    return load(db, user, files_from_zip(raw), origin=VersionOrigin.UPLOAD, source=filename[:200])


# -- what a version holds --------------------------------------------------------------


def counts(db: Session, versions: list[ConfigVersion]) -> dict[object, tuple[int, int]]:
    """For each version, how many skills and files it holds, counted without reading the
    files."""
    if not versions:
        return {}
    rows = db.execute(
        select(
            SkillFile.version_id,
            func.count(func.distinct(func.concat(SkillFile.agent, "/", SkillFile.skill))),
            func.count(),
        )
        .where(SkillFile.version_id.in_([v.id for v in versions]))
        .group_by(SkillFile.version_id)
    ).all()
    return {version_id: (skills, files) for version_id, skills, files in rows}


def files_of(db: Session, version: ConfigVersion) -> list[SkillFile]:
    """The version's files, by agent, skill and path, `SKILL.md` first in each skill."""
    rows = db.scalars(
        select(SkillFile).where(
            SkillFile.version_id == version.id,
            SkillFile.organisation_id == version.organisation_id,
        )
    ).all()
    return sorted(rows, key=lambda f: (str(f.agent), f.skill, f.path != MAIN, f.path))


@dataclass(frozen=True)
class SkillSummary:
    """A skill as `list_skills` gives it: its name, its one line, and its files."""

    name: str
    description: str
    files: list[str]


@dataclass(frozen=True)
class SkillPage:
    """One page of one file of one skill, as `read_skill` gives it."""

    agent: str
    skill: str
    path: str
    page: int
    pages: int
    text: str


# What an agent may read: the approved version, or one superseded while a run that
# started under it still reads it (A9). A draft, a version waiting or one discarded never.
SERVED = (VersionStatus.APPROVED, VersionStatus.SUPERSEDED)


def _of_skill_files(version: ConfigVersion) -> None:
    if version.kind != ConfigKind.SKILL_FILES:
        raise SkillNotFound(f"Version {version.number} is not a version of the skill files")
    if version.status not in SERVED:
        raise SkillNotFound(
            f"Skill files version {version.number} was never approved, so no agent reads it"
        )


def list_skills(db: Session, version: ConfigVersion, agent: AgentKind) -> list[SkillSummary]:
    """The names and one-line descriptions of `agent`'s skills in `version`, with each
    skill's files, by name (A9)."""
    _of_skill_files(version)
    rows = db.execute(
        select(SkillFile.skill, SkillFile.path, SkillFile.content).where(
            SkillFile.version_id == version.id,
            SkillFile.organisation_id == version.organisation_id,
            SkillFile.agent == agent,
        )
    ).all()
    files: dict[str, list[str]] = defaultdict(list)
    descriptions: dict[str, str] = {}
    for skill, path, content in rows:
        files[skill].append(path)
        if path == MAIN:
            descriptions[skill] = front_matter(content).get("description", "")
    return [
        SkillSummary(
            name=skill,
            description=descriptions.get(skill, ""),
            files=sorted(paths, key=lambda p: (p != MAIN, p)),
        )
        for skill, paths in sorted(files.items())
    ]


def pages_of(text: str) -> list[str]:
    """`text` cut into pages of at most `PAGE_CHARS` characters, between lines where it
    can be; a line longer than a page is cut within it. An empty file is one empty page."""
    pages: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > PAGE_CHARS and current:
            pages.append(current)
            current = ""
        while len(line) > PAGE_CHARS:
            pages.append(line[:PAGE_CHARS])
            line = line[PAGE_CHARS:]
        current += line
    if current or not pages:
        pages.append(current)
    return pages


def read_skill(
    db: Session, version: ConfigVersion, agent: AgentKind, skill: str, path: str, page: int = 1
) -> SkillPage:
    """One page of one file of one of `agent`'s skills in `version` (A9). Raises
    `SkillNotFound`, in words, for a skill, file or page the version does not hold for
    that agent."""
    _of_skill_files(version)
    content = db.scalar(
        select(SkillFile.content).where(
            SkillFile.version_id == version.id,
            SkillFile.organisation_id == version.organisation_id,
            SkillFile.agent == agent,
            SkillFile.skill == skill,
            SkillFile.path == path,
        )
    )
    if content is None:
        raise SkillNotFound(
            f"The {agent} agent has no file {path} in a skill {skill}. List the skills to"
            " see their files"
        )
    pages = pages_of(content)
    if not 1 <= page <= len(pages):
        raise SkillNotFound(f"{skill}/{path} has {len(pages)} pages; there is no page {page}")
    return SkillPage(
        agent=str(agent), skill=skill, path=path, page=page, pages=len(pages), text=pages[page - 1]
    )
