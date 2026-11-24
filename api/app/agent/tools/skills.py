"""`list_skills` and `read_skill`: the skill files of the version the run started under,
served by the workbench (A9). Nothing is uploaded to the platform as a skill."""

from __future__ import annotations

from typing import Any

from app.agent import skills
from app.agent.tools.base import Refused, Tool, ToolContext, schema, text
from app.auth.permissions import Permission


def list_skills(ctx: ToolContext, args: dict[str, Any]) -> str:
    ctx.user(Permission.AGENT_RUN)
    version = ctx.skill_version()
    found = skills.list_skills(ctx.db, version, ctx.agent)
    return text(
        {
            "skill_files_version": version.number,
            "skills": [
                {"skill": s.name, "description": s.description, "files": s.files} for s in found
            ],
        }
    )


def read_skill(ctx: ToolContext, args: dict[str, Any]) -> str:
    ctx.user(Permission.AGENT_RUN)
    version = ctx.skill_version()
    try:
        page = skills.read_skill(
            ctx.db,
            version,
            ctx.agent,
            str(args.get("skill", "")),
            str(args.get("path") or skills.MAIN),
            int(args.get("page") or 1),
        )
    except skills.SkillNotFound as exc:
        raise Refused(str(exc)) from None
    return text(
        {
            "skill": page.skill,
            "path": page.path,
            "page": page.page,
            "pages": page.pages,
            "text": page.text,
        }
    )


TOOLS = (
    Tool(
        "list_skills",
        "Your skills in the approved version this run started under: each skill's name, its "
        "one line saying when to open it, and its files. Call it first.",
        schema({}),
        None,
        list_skills,
    ),
    Tool(
        "read_skill",
        "One file of one of your skills, a page at a time. `path` is SKILL.md or a file "
        "under references/.",
        schema(
            {
                "skill": {"type": "string"},
                "path": {"type": "string", "description": "SKILL.md, or references/<name>.md"},
                "page": {"type": "integer", "minimum": 1},
            },
            ("skill",),
        ),
        None,
        read_skill,
    ),
)
