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
from collections.abc import Callable, Mapping, Set
from pathlib import Path
from typing import Annotated, Any

import pytest
from app.main import app
from fastapi import FastAPI, Form, Header, Query, Response, UploadFile
from pydantic import BaseModel, Field, computed_field

REPO = Path(__file__).resolve().parents[2]
READER = Path(__file__).with_name("web_contract.cjs")

# -- the lists -----------------------------------------------------------------------------

# What a failure says to do about each kind of difference, in the order they are told.
FIRST = "Put this right first: until then, what is listed behind it also reads as no longer so."
DO = {
    "no such address": (
        "The API has no route with this method and address. Write the method in capitals, as in "
        f"PUT. {FIRST}"
    ),
    "cannot be read": (
        "Write it as the calls in web/src/lib/api are written, with its address, method, options "
        "and form fields spelled out in the call, and a form sent with request, never as JSON. If "
        "it is in a new function of client.ts, name that function in METHOD in web_contract.cjs. "
        f"{FIRST}"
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
        why = f", {one['why']}" if one.get("why") else ""
        found[f"{one['kind']}: {one['name']}"].add(one["web"] + server + why)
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
        "may be empty: Flag.word": "calls.ts:3, API Flag",
        "no such address: GET /flag": "calls.ts:9",
    }
    assert not problems(found, found.keys())
    assert problems(found, {"web only: Flag.words", "web only: Flag.is_"}).splitlines() == [
        f"no such address: GET /flag (calls.ts:9). {DO['no such address']}",
        f"may be empty: Flag.word (calls.ts:3, API Flag). {DO['may be empty']}",
        "no longer so: web only: Flag.is_. Take it off the list.",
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
    with pytest.raises(BaseException, match="run make install") as stopped:
        read(app, REPO / "web/src/main.tsx")
    assert stopped.type is pytest.fail.Exception  # skipped, it would look as if it had passed


def test_without_the_calls_the_check_fails(tmp_path: Path) -> None:
    """It would otherwise say that every listed difference is gone."""
    with pytest.raises(AssertionError, match="which every call goes through"):
        read(app, tmp_path / "moved.tsx")


# -- a sample for each rule ----------------------------------------------------------------


class Base(BaseModel):
    id: str


class Flag(Base):
    colour: str | None
    is_: str = Field(alias="is")

    @computed_field
    def word(self) -> str:
        return self.is_


class Bigger(Flag):
    extra: int


class Page(BaseModel):
    items: list[Flag]
    by_line: dict[str, Flag]
    parent: Page | None
    free: dict[str, Any]


class Change(BaseModel):
    note: str
    why: str | None = None


def nothing() -> None:
    """The sample's routes are only published, never called."""


api = FastAPI()
api.get("/api/page", response_model=Page)(nothing)
api.get("/api/flags/{flag_id}", response_model=Flag)(nothing)
api.get("/api/either", response_model=Flag | Change)(nothing)
api.get("/api/other", response_model=Flag, responses={202: {"model": Bigger}})(nothing)
api.get("/api/last", response_model=Flag | None)(nothing)
api.get("/api/next", response_model=Flag | None)(nothing)
api.get("/api/file", response_class=Response)(nothing)
api.post("/api/start", status_code=204)(nothing)
api.post("/api/stop", status_code=204)(nothing)
api.delete("/api/flags/{flag_id}/notes/{note_id}", status_code=204)(nothing)
api.get("/elsewhere")(nothing)


@api.get("/api/names", response_model=list[str | None])
def names(
    line: str = "",
    state: Annotated[str, Query(alias="in")] = "",
    lines: Annotated[str, Header()] = "",
) -> None: ...


@api.patch("/api/flags", status_code=204)
@api.put("/api/flags")
def change(body: Change) -> None: ...


@api.post("/api/files", status_code=204)
def load(file: UploadFile, note: Annotated[str, Form()] = "") -> None: ...


CLIENT = """
async function send(path: string, init?: RequestInit) { return fetch(`/api${path}`, init); }
export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  return (await send(path, init)).json();
}
export async function download(path: string) { return (await send(path)).arrayBuffer(); }
export async function postReading(path: string) { await send(path, { method: "POST" }); }
export function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, { method: "POST", body: JSON.stringify(body) });
}
export function queryString(params: object) { return `?${params}`; }
"""
START = """import { download, post, postReading, queryString, request } from "./client";
interface Base { id: string }
interface Flag extends Base { is: string; word: string; colour?: string | null }
"""
Web = Callable[..., dict[str, str]]


@pytest.fixture
def web(tmp_path: Path) -> Web:
    """What the reader finds between the sample API and a web app that holds these calls."""
    folder = tmp_path / "lib/api"
    folder.mkdir(parents=True)

    def found(calls: str, client: str = "") -> dict[str, str]:
        (folder / "client.ts").write_text(CLIENT + client)
        (folder / "calls.ts").write_text(START + calls)
        return read(api, folder / "calls.ts")

    return found


def test_a_renamed_field_is_reported(web: Web) -> None:
    """Also one that the API inherits, publishes under another name or works out."""
    found = web("""
interface Wrong { ident: string; is_: string; words: string; colour: string | null }
export const right = (id: string) => request<Flag>(`/flags/${id}`);
export const wrong = (id: string) => request<Wrong>(`/flags/${id}`);
export const less = (id: string) => request<Omit<Flag, "word">>(`/flags/${id}`);
""")
    assert found.keys() == {
        "web only: Wrong.ident",
        "server only: Wrong.id",
        "web only: Wrong.is_",
        "server only: Wrong.is",
        "web only: Wrong.words",
        "server only: Wrong.word",
        "server only: GET /flags/{}.word",
    }
    for one in ("web only: Wrong.words", "server only: Wrong.word"):
        assert found[one].endswith("lib/api/calls.ts:5, API Flag")


def test_a_value_that_may_be_empty_is_reported(web: Web) -> None:
    """A field that may be left out (`?`) does not say that it may be null."""
    found = web("""
interface Never extends Base { is: string; word: string; colour: string }
interface LeftOut extends Base { is: string; word: string; colour?: string }
export const never = (id: string) => request<Never>(`/flags/${id}`);
export const leftOut = (id: string) => request<LeftOut>(`/flags/${id}`);
export const names = () => request<string[]>("/names");
export const last = () => request<Flag>("/last");
""")
    assert found.keys() == {
        "may be empty: Never.colour",
        "may be empty: LeftOut.colour",
        "may be empty: GET /names[]",
        "may be empty: GET /last",
    }
    assert found["may be empty: Never.colour"].endswith("lib/api/calls.ts:5, API Flag")
    assert found["may be empty: GET /last"].endswith("lib/api/calls.ts:10, API Flag")


def test_lists_maps_and_shapes_are_followed(web: Web) -> None:
    """Also a shape that holds itself, which would have no end."""
    assert web("""
type Item = Flag & { a: 1 };
interface Value extends Flag { b: 1 }
interface Page {
  items: Flag[] | Item[]; by_line: Record<string, Value>; parent: Parent | null; free: unknown;
}
interface Parent extends Page { c: 1 }
export const page = () => request<Page>("/page");
""").keys() == {"web only: Item.a", "web only: Value.b", "web only: Parent.c"}


def test_a_type_is_compared_with_every_class_it_meets(web: Web) -> None:
    assert web("""
export const one = (id: string) => request<Flag>(`/flags/${id}`);
export const other = () => request<Flag>("/other");
""").keys() == {"server only: Flag.extra"}


def test_a_place_where_one_side_names_no_fields_is_reported(web: Web) -> None:
    """So is one that both name in different forms, and an answer of one of two classes."""
    found = web("""
interface Unnamed { items: unknown; by_line: unknown; parent: unknown; free: string[] }
interface Named {
  items: Flag; by_line: Record<string, Flag> | Flag[]; parent: Named | null;
  free: string[] | Free[];
}
interface Free { a: string; [other: string]: unknown }
export const unnamed = () => request<Unnamed>("/page");
export const named = () => request<Named>("/page");
export const either = () => request<Flag>("/either");
""")
    assert found.keys() == {
        "not compared: Unnamed.items",
        "not compared: Unnamed.by_line",
        "not compared: Unnamed.parent",
        "not compared: Named.items",
        "not compared: Named.by_line",
        "not compared: Named.free",
        "not compared: GET /either",
    }
    for name, place in {
        "Unnamed.items": "5, API Page, the web names no fields",
        "Named.free": "8, API Page, the API names no fields",
        "Named.items": "7, API Page, both name fields, in different forms",
        "GET /either": "13, API Flag, both name fields, in different forms",
    }.items():
        assert found[f"not compared: {name}"].endswith(f"lib/api/calls.ts:{place}")


def test_an_answer_the_web_app_does_not_look_at_is_reported(web: Web) -> None:
    """When it names fields. One that brings nothing, or a file, stays quiet. Only `void` alone
    is not looked at: beside a type it does not say that the value may be null."""
    assert web("""
interface OrVoid extends Base { is: string; word: string; colour: string | void }
export const thrownAway = () => request<void>("/last");
export const orVoid = () => request<Flag | void>("/next");
export const field = (id: string) => request<OrVoid>(`/flags/${id}`);
export const asAFile = () => download("/page");
export const noAnswer = () => post<void>("/start");
export const file = () => download("/file");
""").keys() == {
        "not compared: GET /last",
        "may be empty: GET /next",
        "may be empty: OrVoid.colour",
        "not compared: GET /page",
    }


def test_what_is_sent_is_compared(web: Web) -> None:
    """In every call to one address. A body of one of two shapes sends what either names, and
    whether the web may send a value empty is not asked."""
    assert web("""
interface Note { note: string }
interface Why { why: string }
interface Reason { why: string; reason: string }
interface Cause { why: string; cause: string }
export const right = (body: Note | Why) =>
  request<void>("/flags", { method: "PATCH", body: JSON.stringify(body) });
export const wrong = (body: Reason | Cause) =>
  request<void>("/flags", { method: "PUT", body: JSON.stringify(body) });
export const inPlace = () =>
  request<void>("/flags", { method: "PUT", body: JSON.stringify({ note: "", why: "", text: "" }) });
export const tooLittle = () => request<void>("/flags", { method: "PUT" });
export const tooMuch = () => post<void>("/stop", { note: "" });
export const nothing = () => post<void>("/start", {});
""").keys() == {
        "web only: PUT /flags body.reason",
        "web only: PUT /flags body.cause",
        "server only: PUT /flags body.note",
        "web only: PUT /flags body.text",
        "not compared: PUT /flags body",
        "not compared: POST /stop body",
    }


def test_the_names_in_a_form_are_compared(web: Web) -> None:
    """Those it is filled with, not those that are looked up or taken out."""
    assert web("""
export const right = (file: File) => {
  const body = new FormData();
  body.append("file", file);
  body.append("note", "");
  return request<void>("/files", { method: "POST", body });
};
export const wrong = (file: File, other: FormData) => {
  const form = new FormData();
  form.append("file", file);
  form.set("notes", "");
  if (form.get("note")) form.delete("note");
  other.append("note", "");
  return request<void>("/files", { method: "POST", body: form });
};
""").keys() == {"web only: POST /files body.notes", "server only: POST /files body.note"}


def test_a_filter_the_route_does_not_take_is_reported(web: Web) -> None:
    """Wherever it stands among the others, and also when the route takes it as a header. A query
    that does not name its filters is a place that is not compared."""
    found = web("""
type Names = (string | null)[];
interface Right { line: string; in: string }
interface Wrong { line: string; ins: string }
const ofLine = (chosen: object) => `?${chosen}`;
export const right = (chosen: Right) => request<Names>(`/names${queryString(chosen)}`);
export const wrong = (chosen: Right | Wrong) => request<Names>(`/names${queryString(chosen)}`);
export const rightSpread = (chosen: { in: string }) =>
  request<Names>(`/names${queryString({ ...chosen, line: 1 })}`);
export const wrongSpread = (chosen: { lines: string }) =>
  request<Names>(`/names${queryString({ line: 1, ...chosen })}`);
export const byHand = (id: string, query: string) => request<Flag>(`/flags/${id}${query}`);
export const byAnother = () => download(`/file${ofLine({ line: 1 })}`);
export const free = (all: Record<string, string>) => post<void>(`/start${queryString(all)}`);
export const more = (all: Record<string, string>) =>
  post<void>(`/stop${queryString({ line: 1, ...all, in: "" })}`);
""")
    assert found.keys() == {
        "web only: GET /names?ins",
        "web only: GET /names?lines",
        "not compared: GET /flags/{}?",
        "not compared: GET /file?",
        "not compared: POST /start?",
        "not compared: POST /stop?",
    }
    assert found["not compared: POST /stop?"].endswith("the web does not name every filter")


def test_a_call_to_no_route_is_reported(web: Web) -> None:
    """Also when a function of the web app's own writes the address, or the start of it."""
    found = web("""
const flag = (id: string) => `/flags/${id}`;
export const right = (id: string) => request<Flag>(flag(id));
export const twoValues = (id: string, note: string) =>
  request<void>(`${flag(id)}/notes/${note}`, { method: "DELETE" });
export const address = (id: string) => request<Flag>(`${flag(id)}/more`);
export const method = (id: string) => post<Flag>(`/flags/${id}`);
export const outsideApi = () => request<void>("/elsewhere");
export const outsideAgain = () => request<void>("/elsewhere");
export const bytes = () => download("/files");
export const rightBytes = () => download("/file");
export const reading = () => postReading("/start");
""")
    assert found.keys() == {
        "no such address: GET /flags/{}/more",
        "no such address: POST /flags/{}",
        "no such address: GET /elsewhere",
        "no such address: GET /files",
    }
    assert found["no such address: GET /elsewhere"].count("lib/api/calls.ts:") == 2


def test_a_method_is_read_as_the_browser_sends_it(web: Web) -> None:
    """It puts a method into capitals by itself, but not `patch`."""
    found = web("""
export const right = () =>
  request<void>("/flags", { method: "put", body: JSON.stringify({ note: "", why: "" }) });
export const wrong = () =>
  request<void>("/flags", { method: "Put", body: JSON.stringify({ note: "", whys: "" }) });
export const others = (id: string) => [
  request<Flag>(`/flags/${id}`, { method: "get" }),
  request<void>("/start", { method: "post" }),
  request<void>(`/flags/${id}/notes/${id}`, { method: "delete" }),
];
export const patch = () => request<void>("/flags", { method: "patch" });
""")
    assert found.keys() == {
        "web only: PUT /flags body.whys",
        "server only: PUT /flags body.why",
        "no such address: patch /flags",
    }
    assert "in capitals" in problems(found, set())


def test_a_call_that_cannot_be_read_is_reported(web: Web) -> None:
    calls = [
        "request<Flag>(id)",
        "request<Flag>(flag(id))",
        'request<void>("/page?line=1")',
        "request<Flag>(`/flags/${id}`, init)",
        'request<void>("/flags", { ...init, method: "PUT" })',
        "request<Flag>(`/flags/${id}`, { method: id })",
        'request<void>("/flags", { method: "PUT", body: id })',
        'request<void>("/flags", { method: "PUT", body: String({ note: "", why: "" }) })',
        'fetch("/api/flags")',
        "new XMLHttpRequest()",
        "[id].map(request)",
    ]
    text = f"export const calls = (id: string, init: RequestInit) => [{', '.join(calls)}];"
    others = """
import outlines from "./outlines.json?url";
export const ownFile = () => fetch(outlines);
const own = { send: (id: string) => id, fetch: (id: string) => id };
export const ownFunctions = () => [own.send(""), own.fetch("")];
function flag(id: string) { return `/flags/${id}`; }
export const handedOn = { request };
"""
    assert web(others + text).keys() == {f"cannot be read: {call}" for call in [*calls, "request"]}


def test_a_form_that_is_sent_as_json_is_reported(web: Web) -> None:
    """It arrives empty, whatever the route takes."""
    assert web("""
export const toAForm = (file: File) => {
  const body = new FormData();
  body.append("file", file);
  body.append("note", "");
  return post<void>("/files", body);
};
export const perhaps = (file: File, form?: FormData) => {
  if (form) form.append("file", file);
  if (form) form.append("note", "");
  return post<void>("/files", form);
};
export const toNothing = (form: FormData) => post<void>("/start", form);
export const toJson = (form: FormData) =>
  request<void>("/flags", {
    method: "PUT",
    body: JSON.stringify(form),
  });
""").keys() == {
        'cannot be read: post<void>("/files", body)',
        'cannot be read: post<void>("/files", form)',
        'cannot be read: post<void>("/start", form)',
        'cannot be read: request<void>("/flags", { method: "PUT", body: JSON.stringify(form), })',
    }


def test_a_form_that_is_not_filled_where_it_is_sent_is_reported(web: Web) -> None:
    """The reader looks for the names in an arrow function, as every form is written. The function
    here only shares its name with one of client.ts."""
    assert web("""
export function send(file: File) {
  const body = new FormData();
  body.append("file", file);
  return request<void>("/files", { method: "POST", body });
}
""").keys() == {'cannot be read: request<void>("/files", { method: "POST", body })'}


def test_a_new_function_of_the_client_is_reported(web: Web) -> None:
    """However it is written, for the reader does not know what it sends."""
    client = """
export function plain<T>(method: string, path: string) { return request<T>(path, { method }); }
export const arrow = <T>(url: string) => request<T>(url, { method: "PUT" });
export const direct = (url: string) => fetch(url);
export const renamed = request;
"""
    assert web("", client).keys() == {
        "cannot be read: request<T>(path, { method })",
        'cannot be read: request<T>(url, { method: "PUT" })',
        "cannot be read: fetch(url)",
        "cannot be read: renamed = request",
    }
