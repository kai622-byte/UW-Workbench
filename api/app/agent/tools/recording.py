"""`record_finding` and `record_web_finding`: what an agent writes, after the checks
(A12, A14). Nothing written here is a fact."""

from __future__ import annotations

from typing import Any

from app.agent import checks, findings
from app.agent.tools.base import Refused, Tool, ToolContext, schema, text
from app.auth.permissions import Permission
from app.enums import AgentFindingKind, Evidence, Line
from app.models import AgentRun
from app.outside import web


def _run(ctx: ToolContext) -> AgentRun:
    run = ctx.db.get(AgentRun, ctx.run_id)
    if run is None:
        raise Refused("This run is no longer held")
    return run


def record_finding(ctx: ToolContext, args: dict[str, Any]) -> str:
    user = ctx.user(Permission.AGENT_RUN)
    ctx.submission(user)
    try:
        finding, sides = findings.record(ctx.db, _run(ctx), ctx.ledger, args, ctx.model)
    except findings.Refused as exc:
        raise Refused(str(exc)) from None
    failed = [
        f"side {n} ({side.label}): {side.why}"
        for n, side in enumerate(sides, start=1)
        if side.evidence != Evidence.VERIFIED
    ]
    answer: dict[str, Any] = {"recorded": True, "evidence": str(finding.evidence)}
    if failed:
        answer["did_not_check"] = failed
        answer["note"] = (
            "Source not found: the finding is kept, shown apart, and counts for nothing"
        )
    if checks.is_premium_finding(finding.field, sides):
        answer["premium"] = "shown as the submission reports it"
    return text(answer)


def record_web_finding(ctx: ToolContext, args: dict[str, Any]) -> str:
    user = ctx.user(Permission.AGENT_RUN)
    ctx.submission(user)
    if not ctx.web_enabled:
        raise Refused("The web search is off for this run")
    try:
        finding, words = web.record(ctx.db, _run(ctx), ctx.ledger, args)
    except web.Refused as exc:
        raise Refused(str(exc)) from None
    answer: dict[str, Any] = {"recorded": True, "words": words}
    if finding is not None:
        ref = ctx.ledger.issue(
            "web",
            str(finding.id),
            f"web: {finding.source_reference}",
            record_id=finding.id,
            value=finding.details.get("quote"),
            synthetic=False,
            source="web",
            evidence=finding.details.get("evidence"),
        )
        answer["web_finding"] = ref
        answer["evidence"] = finding.details["evidence"]
    return text(answer)


_SIDE = {
    "type": "object",
    "properties": {
        "label": {
            "type": "string",
            "maxLength": 120,
            "description": "Its source and what it holds, in a few plain words; never a "
            "decision or a step to take",
        },
        "value": {"description": "The value this side shows, as its source prints it"},
        "document": {"type": "string", "description": "A document's reference (D2) for a quote"},
        "page": {"type": "integer", "minimum": 1},
        "quote": {"type": "string", "description": "Exact words copied from that page"},
        "reference": {
            "type": "string",
            "description": "Or: the reference of a fact, earlier value, outside finding, "
            "grade, loss total or web finding (F7, E2, O3, G1, L4, W1)",
        },
        "part": {"type": "string", "description": "Which part of a reference that holds several"},
    },
    "required": ["label"],
    "additionalProperties": False,
}

TOOLS = (
    Tool(
        "record_finding",
        "Record a finding: two or more sides set against each other, each with its source, "
        "and one plain sentence. Code checks every side against what this run was given; a "
        "side that does not check makes the finding source not found.",
        schema(
            {
                "kind": {"type": "string", "enum": [k.value for k in AgentFindingKind]},
                "line": {"type": "string", "enum": [line.value for line in Line]},
                "field": {
                    "type": "string",
                    "description": "The field it concerns, where one applies",
                },
                "sides": {"type": "array", "items": _SIDE, "minItems": 2},
                "statement": {"type": "string"},
            },
            ("kind", "sides", "statement"),
        ),
        2,
        record_finding,
    ),
    Tool(
        "record_web_finding",
        "Record what a web page says (outcome found: the address, its title, the exact words "
        "from what the page reading returned, the name the page is about, whether that is the "
        "insured, one sentence), or that a question searched on found nothing for this "
        "insured (nothing_found), or that a source was not reached (not_reached).",
        schema(
            {
                "outcome": {"type": "string", "enum": list(web.OUTCOMES)},
                "question": {"type": "string", "description": "The question searched on"},
                "url": {"type": "string"},
                "title": {"type": "string"},
                "quote": {"type": "string"},
                "about": {"type": "string", "description": "The name the page is about"},
                "is_insured": {"type": "boolean"},
                "statement": {"type": "string"},
            },
            ("outcome", "question"),
        ),
        2,
        record_web_finding,
        web=True,
    ),
)
