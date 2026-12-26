"""Whether the web app and the API name the same fields, filters and addresses.

`web_contract.cjs` follows every call the web app makes to the route it reaches and finds
where the two differ. What is known to differ is on one of the two lists below: a new
difference fails, and so does a listed one that is gone. Names and values that may be empty
are compared, kinds of values are not. Nothing here needs a database.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections import defaultdict
from collections.abc import Mapping, Set
from pathlib import Path

import pytest
from app.main import app
from fastapi import FastAPI

REPO = Path(__file__).resolve().parents[2]
READER = Path(__file__).with_name("web_contract.cjs")

# -- the lists -----------------------------------------------------------------------------

# What a failure says to do about each kind of difference, in the order they are told.
FIRST = "Put this right first: until then, what is listed behind it also reads as no longer so."
DO = {
    "no such address": f"The API has no such route. {FIRST}",
    "cannot be read": (
        "Write it as the calls in web/src/lib/api are written, with its address, method, options "
        f"and form fields spelled out in the call. {FIRST}"
    ),
    "web only": "The API does not know it. Rename or remove it on the web, or add it to the API.",
    "server only": "The web leaves it out. Add it there, or list it in KNOWN with the reason.",
    "may be empty": "The API may send null. Add `| null` on the web and handle it on the screen.",
    "not compared": (
        "The names cannot be laid side by side here. Name the same fields on both sides (filters: "
        "with queryString), or list it in NOT_COMPARED."
    ),
}

# Each difference as a failure names it, and why it stands.
KNOWN = {
    "may be empty: PlaybookFlag.colour": "the Triage topic already draws a flag with no colour",
    "server only: AgentFinding.hidden_by.id": "the screen shows only the person's name",
    "server only: AgentFinding.hidden_by.title": "the screen shows only the person's name",
    "server only: AgentRun.requested_by.id": "the screen shows only the person's name",
    "server only: AgentRun.requested_by.title": "the screen shows only the person's name",
    "server only: ClaimInput.policy_period_end": "the form for a claim does not ask for it",
    "server only: ClaimInput.policy_period_start": "the form for a claim does not ask for it",
    "server only: GET /health.database": "the web reads only whether suggestions are emailed",
    "server only: GET /health.model": "the web reads only whether suggestions are emailed",
    "server only: GET /health.model_route": "the web reads only whether suggestions are emailed",
    "server only: GET /health.status": "the web reads only whether suggestions are emailed",
    "server only: GET /health.storage": "the web reads only whether suggestions are emailed",
    "server only: POST /submissions/{}/triage/restore-line body.reason": "the API ignores it there",
    "server only: Premium.confirmed": "the table of tiers does not say which is unconfirmed",
    "server only: ReplayRow.reasons": "the page of a replay does not show them",
    "server only: ResolveEmail.effective_date": "the form for an email does not ask for it",
    "server only: ResolveEmail.lines": "the form for an email does not ask for them",
    "server only: Session.token_type": "it is always the same word",
    "server only: TierReading.unconfirmed": "the sentence above the table gives the count",
}
# Where the names cannot be laid side by side: a field renamed inside one goes unnoticed.
NOT_COMPARED = {
    # The web names the fields and the API publishes none.
    "AgentRun.definition",
    "AgentRun.steps",
    "AgentSide.source",
    "AgentView.not_started[]",
    "Brief.standing",
    "CalibrationMemo.sections[]",
    "DeliveryRow.findings[]",
    "DocumentInfo.classification",
    "Drafts.templates[]",
    "EmailDetail.reading",
    "FiredRule.facts[]",
    "FiredRule.passage",
    "GradeCard.spread",
    "GuideNote.passage",
    "ImportRow.candidates[]",
    "LikelihoodToBind.model",
    "ModelVersion.fitted_on",
    "ModelVersion.hit_ratio",
    "OutcomeInput.line_premiums",
    "PlaybookFlag.passage",
    "ReplayRun.counts",
    "SubmissionDetail.dropped_lines[]",
    "SubmissionDetail.originating_email",
    "SubmissionDetail.requested_coverage",
    "WaitingView.parties[]",
    # The API names the fields and the web sends a free map.
    "PUT /clearance/settings body",
    "PUT /tick/settings body",
    # The API publishes a map and the web names its keys.
    "InsuredValues.measures",
    # The web writes the filters by hand.
    "GET /guide?",
    "GET /intake/emails?",
    "POST /guide/upload?",
}


def read(api: FastAPI, entry: Path) -> dict[str, str]:
    """Each difference between `api` and the web app that starts at `entry`, and where it is."""
    if not shutil.which("node") or not (REPO / "web/node_modules/typescript").is_dir():
        pytest.fail("Node or the web app's packages are missing: run make install", pytrace=False)
    schema = json.dumps(api.openapi())
    run = subprocess.run(["node", READER, entry], input=schema, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    found: defaultdict[str, set[str]] = defaultdict(set)
    for one in json.loads(run.stdout):
        server = f", API {one['server'].replace('__', '.')}" if one.get("server") else ""
        found[f"{one['kind']}: {one['name']}"].add(one["web"] + server)
    return {name: "; ".join(sorted(places)) for name, places in found.items()}


def problems(found: Mapping[str, str], listed: Set[str]) -> str:
    """What is new and what is gone, one to a line; empty when nothing is."""
    kinds = list(DO)
    new = sorted((kinds.index(name.partition(":")[0]), name) for name in found.keys() - listed)
    gone = sorted(listed - found.keys())
    return "\n".join(
        [f"{name} ({found[name]}). {DO[kinds[kind]]}" for kind, name in new]
        + [f"no longer so: {name}. Take it off the list." for name in gone]
    )


def test_the_web_app_and_the_api_agree() -> None:
    found = read(app, REPO / "web/src/main.tsx")
    said = problems(found, KNOWN.keys() | {f"not compared: {name}" for name in NOT_COMPARED})
    if said:
        here = Path(__file__).relative_to(REPO)
        pytest.fail(
            "The web app and the API do not describe the same data. "
            f"The lists of what is known are in {here}.\n{said}",
            pytrace=False,
        )


def test_a_failure_says_what_is_new_and_what_is_gone() -> None:
    found = {
        "server only: Flag.word": "calls.ts:3, API Flag",
        "no such address: GET /flag": "calls.ts:9",
    }
    assert not problems(found, found.keys())
    assert problems(found, {"web only: Flag.words"}).splitlines() == [
        f"no such address: GET /flag (calls.ts:9). {DO['no such address']}",
        f"server only: Flag.word (calls.ts:3, API Flag). {DO['server only']}",
        "no longer so: web only: Flag.words. Take it off the list.",
    ]


@pytest.mark.parametrize("missing", ["node", "typescript"])
def test_without_its_tools_the_check_fails(
    missing: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if missing == "node":
        monkeypatch.setenv("PATH", str(tmp_path))
    else:
        monkeypatch.setitem(globals(), "REPO", tmp_path)
    with pytest.raises(pytest.fail.Exception, match="run make install"):
        read(app, REPO / "web/src/main.tsx")
