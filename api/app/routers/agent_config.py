"""The configuration owner's routes for the underwriter agents (lane `m5l-agent`; depth
contract section 17, A7 to A9, A11, A14): the versions of the skill files, one version
with its skills, files and figure lines, uploading a draft, and the agent's settings.

Reading needs `config:read`; uploading and changing the settings need `config:edit`.
Submitting, approving, returning and discarding a version use the routes every version
uses (`app/routers/config.py`) and the one approval code.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import settings as agent_settings
from app.agent import skills
from app.auth.deps import DbSession, require
from app.auth.permissions import Permission, has_permission
from app.enums import AgentKind, ConfigKind
from app.models import ConfigVersion, User
from app.people import user_summary
from app.routers.common import no_store
from app.rules import shapes
from app.schemas import UserSummary

router = APIRouter(prefix="/agent", tags=["agent"], dependencies=[Depends(no_store)])

Reader = Annotated[User, Depends(require(Permission.CONFIG_READ))]
Editor = Annotated[User, Depends(require(Permission.CONFIG_EDIT))]

# A zip of Markdown is small; this is the most a request may carry.
MAX_UPLOAD_MB = skills.ZIP_MAX_MB + 1
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024


# -- shapes ------------------------------------------------------------------------------


class SkillFileOut(BaseModel):
    path: str
    content: str
    sha256: str
    characters: int


class SkillOut(BaseModel):
    name: str
    description: str
    files: list[SkillFileOut]


class AgentSkillsOut(BaseModel):
    agent: AgentKind
    skills: list[SkillOut]


class FigureLineOut(BaseModel):
    agent: AgentKind
    skill: str
    path: str
    line: int
    text: str
    kinds: list[str]
    words: str


class SkillVersionSummary(shapes.VersionDetail):
    skills: int
    files: int


class SkillVersionOut(SkillVersionSummary):
    figure_lines: int
    agents: list[AgentSkillsOut]
    figures: list[FigureLineOut]


class AgentSettingsOut(BaseModel):
    run_cap: Decimal
    web_enabled: bool
    run_cap_minimum: Decimal
    run_cap_maximum: Decimal
    run_cap_default: Decimal
    web_enabled_default: bool
    changed_by: UserSummary | None
    changed_at: datetime | None
    can_edit: bool


class AgentSettingsIn(BaseModel):
    # In dollars and cents, as a string or a number; checked, in words, by
    # `settings.checked_cap`.
    run_cap: Decimal | str | None = None
    web_enabled: bool | None = None


# -- helpers -----------------------------------------------------------------------------


def _skill_version(db: Session, user: User, version_id: uuid.UUID) -> ConfigVersion:
    """A version of the skill files of the person's organisation, or 404."""
    found = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.id == version_id,
            ConfigVersion.organisation_id == user.organisation_id,
            ConfigVersion.kind == ConfigKind.SKILL_FILES,
        )
    )
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such version of the skill files")
    return found


def _version_out(db: Session, version: ConfigVersion) -> SkillVersionOut:
    files = skills.files_of(db, version)
    agents: list[AgentSkillsOut] = []
    for agent in AgentKind:
        held = [f for f in files if f.agent == agent]
        names = sorted({f.skill for f in held})
        agents.append(
            AgentSkillsOut(
                agent=agent,
                skills=[
                    SkillOut(
                        name=name,
                        description=next(
                            (
                                skills.front_matter(f.content).get("description", "")
                                for f in held
                                if f.skill == name and f.path == skills.MAIN
                            ),
                            "",
                        ),
                        files=[
                            SkillFileOut(
                                path=f.path,
                                content=f.content,
                                sha256=f.sha256,
                                characters=len(f.content),
                            )
                            for f in held
                            if f.skill == name
                        ],
                    )
                    for name in names
                ],
            )
        )
    figures = skills.figure_lines(files)
    return SkillVersionOut(
        **shapes.version_detail(db, version).model_dump(),
        skills=len({(f.agent, f.skill) for f in files}),
        files=len(files),
        figure_lines=len(figures),
        agents=agents,
        figures=[
            FigureLineOut(
                agent=AgentKind(f.agent),
                skill=f.skill,
                path=f.path,
                line=f.line,
                text=f.text,
                kinds=list(f.kinds),
                words=f.words,
            )
            for f in figures
        ],
    )


def _settings_out(db: Session, user: User) -> AgentSettingsOut:
    current = agent_settings.read(db, user.organisation_id)
    return AgentSettingsOut(
        run_cap=current.run_cap,
        web_enabled=current.web_enabled,
        run_cap_minimum=agent_settings.RUN_CAP_MIN,
        run_cap_maximum=agent_settings.RUN_CAP_MAX,
        run_cap_default=agent_settings.DEFAULT_RUN_CAP,
        web_enabled_default=agent_settings.DEFAULT_WEB_ENABLED,
        changed_by=user_summary(db, current.changed_by_user_id, user.organisation_id),
        changed_at=current.changed_at,
        can_edit=has_permission(user.role_keys, Permission.CONFIG_EDIT),
    )


# -- the skill files ---------------------------------------------------------------------


@router.get("/skill-files")
def list_skill_versions(db: DbSession, user: Reader) -> list[SkillVersionSummary]:
    """Every version of the skill files, newest first, with its counts."""
    found = db.scalars(
        select(ConfigVersion)
        .where(
            ConfigVersion.organisation_id == user.organisation_id,
            ConfigVersion.kind == ConfigKind.SKILL_FILES,
        )
        .order_by(ConfigVersion.number.desc())
    ).all()
    held = skills.counts(db, list(found))
    return [
        SkillVersionSummary(
            **shapes.version_detail(db, version).model_dump(),
            skills=held.get(version.id, (0, 0))[0],
            files=held.get(version.id, (0, 0))[1],
        )
        for version in found
    ]


@router.post("/skill-files", status_code=status.HTTP_201_CREATED)
def upload_skill_files(
    db: DbSession, user: Editor, file: Annotated[UploadFile, File()]
) -> SkillVersionOut:
    """Upload one zip of the two agents' folders as a new draft. Every problem is named
    with its file, and then nothing is loaded. Not `async`: opening and checking the zip
    runs in the thread pool, never on the event loop."""
    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"The file is larger than {MAX_UPLOAD_MB} MB"
        )
    try:
        version = skills.load_zip(db, user, raw, file.filename or "skill-files.zip")
    except skills.SkillsRefused as refused:
        count = len(refused.problems)
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "\n".join(
                [
                    f"The skill files were not loaded. {count} problem{'s' if count > 1 else ''}:",
                    *refused.problems,
                ]
            ),
        ) from None
    db.commit()  # before answering, so the next read sees it
    return _version_out(db, version)


@router.get("/skill-files/{version_id}")
def get_skill_version(db: DbSession, user: Reader, version_id: uuid.UUID) -> SkillVersionOut:
    """One version: the two agents' skills, each file whole, and the lines that hold a
    figure with a unit."""
    return _version_out(db, _skill_version(db, user, version_id))


# -- the agent's settings ----------------------------------------------------------------


@router.get("/settings")
def get_agent_settings(db: DbSession, user: Reader) -> AgentSettingsOut:
    """The cap on a run and the web switch, the defaults where never changed."""
    return _settings_out(db, user)


@router.put("/settings")
def put_agent_settings(db: DbSession, user: Editor, body: AgentSettingsIn) -> AgentSettingsOut:
    """Change the cap on a run or the web switch; logged, without approval. The next run
    reads them. To what they already are, nothing changes and nothing is logged."""
    try:
        agent_settings.change(db, user, run_cap=body.run_cap, web_enabled=body.web_enabled)
    except agent_settings.Refused as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    db.flush()
    return _settings_out(db, user)
