"""Synthetic cleared applications and approved interface doubles for the installed Apps test."""

import json
import time
from datetime import date, timedelta
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

ENDPOINT = {
    "name": "test-route",
    "endpoint_id": "test-endpoint",
    "config_version": 7,
    "model": "gpt-5-2025-08-07",
    "azure_host": "synthetic.openai.azure.com",
    "deployment": "approved",
    "effort": "low",
    "input_rate": "0.25",
    "output_rate": "1",
}

CASES = {
    "property": ("Elm Harbour Glass", "23 Grove Drive", "Akron", "OH", "44301"),
    "commercial_auto": ("Lake Iris Transit", "47 Valley Road", "Reno", "NV", "89501"),
}


def application(line):
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "Application"
    sheet.append(("Field", "Value"))
    for field, value in zip(
        ("legal_name", "street", "city", "state", "postal_code"), CASES[line], strict=True
    ):
        sheet.append(("insured." + field, value))
    sheet.append(("insured.employees", 14))
    sheet.append(("submission.lines", line))
    sheet.append(("submission.effective_date", (date.today() + timedelta(days=14)).isoformat()))
    output = BytesIO()
    book.save(output)
    message = EmailMessage()
    message["From"] = "Invented Broker <mail@broker.example>"
    message["To"] = "reader@carrier.example"
    message["Subject"] = "Synthetic application for " + CASES[line][0]
    message["Message-ID"] = f"<{line}@broker.example>"
    message.set_content("Simulated application. Employees reported: 19.")
    message.add_attachment(
        output.getvalue(),
        maintype="application",
        subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=f"{line}.xlsx",
    )
    return message.as_bytes()


def endpoint():
    a = ENDPOINT
    return {
        "id": a["endpoint_id"],
        "name": a["name"],
        "state": {"ready": "READY", "config_update": "NOT_UPDATING"},
        "config": {
            "config_version": a["config_version"],
            "served_entities": [
                {
                    "external_model": {
                        "provider": "openai",
                        "task": "llm/v1/chat",
                        "name": a["model"],
                        "openai_config": {
                            "openai_api_type": "azure",
                            "openai_api_base": "https://" + a["azure_host"],
                            "openai_deployment_name": a["deployment"],
                        },
                    }
                }
            ],
        },
    }


def prepare(state, keys, org):
    from app.assurance import canonical
    from cryptography.hazmat.primitives import serialization

    for name, key in keys.items():
        (state / (name + ".pem")).write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
    for line in (*CASES, "portions"):
        raw = application(line) if line in CASES else sources()
        (state / (line + ".eml")).write_bytes(raw)
        import hashlib

        proof = {
            "purpose": "uw-workbench-v1",
            "owners": list(keys),
            "expires": int(time.time()) + 900,
            "scope": {
                "operation": "clear-email",
                "organisation": org,
                "sha256": hashlib.sha256(raw).hexdigest(),
            },
        }
        proof["signatures"] = {k: key.sign(canonical(proof)).hex() for k, key in keys.items()}
        (state / (line + ".ticket")).write_text(json.dumps(proof))


def call(name, number, **inputs):
    return {
        "type": "function_call",
        "call_id": f"c{number}",
        "id": f"fc_{number}",
        "status": "completed",
        "name": name,
        "arguments": json.dumps(inputs),
    }


def respond(state, data, *, deployment=ENDPOINT["name"]):
    assert data["store"] is False
    assert data["model"] == deployment
    assert {t["name"] for t in data["tools"]} == {
        "list_skills",
        "read_skill",
        "get_standing",
        "list_documents",
        "read_page",
        "get_facts",
        "get_losses",
        "get_conflicts",
        "record_finding",
        "get_playbook_flags",
    }
    line = "property" if "property underwriter" in data["instructions"] else "commercial_auto"
    assert ("property" if line == "property" else "casualty") + " underwriter" in data[
        "instructions"
    ]
    done = [item["call_id"] for item in data["input"] if item.get("type") == "function_call_output"]
    with (state / "turns").open("a") as log:
        print(line, len(done), file=log)
    if not done:
        output = [call("list_skills", 1), call("get_standing", 2), call("list_documents", 3)]
    elif "c4" not in done:
        output = [
            call("read_skill", 4, skill="recording-findings"),
            call("read_page", 5, document="D1", page=1),
            call("read_page", 6, document="D2", page=1),
        ]
        if (state / "omit").exists():
            output.pop()
        topics = (
            "insured",
            "named_insureds",
            "coverages",
            "exposure",
            "vehicles",
            "premises",
            "excess_policies",
            "other",
        )
        output.extend(call("get_facts", 20 + i, topic=topic) for i, topic in enumerate(topics))
        output.extend([call("get_losses", 31), call("get_conflicts", 32)])
    elif "c7" not in done and (state / "omit").exists():
        output = [call("get_playbook_flags", 7)]
    elif "c7" not in done:
        output = [
            call(
                "record_finding",
                7,
                kind="disagreement",
                line=line,
                sides=[
                    {
                        "label": "Broker email",
                        "value": 19,
                        "document": "D1",
                        "page": 1,
                        "quote": "Employees reported: 19",
                    },
                    {
                        "label": "Application",
                        "value": 14,
                        "document": "D2",
                        "page": 1,
                        "quote": "insured.employees\t14",
                    },
                ],
                statement="The two sources give different employee counts.",
            ),
            call("get_playbook_flags", 8),
        ]
    else:
        output = [
            {
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": "Finished.", "annotations": []}],
            }
        ]
    return {
        "model": ENDPOINT["model"],
        "status": "completed",
        "id": "synthetic",
        "output": output,
        "usage": {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100},
    }


def configure(request, session):
    owner, approver = session("459"), session("460")

    def post(url, auth, body=None, *, form=None, expected=200):
        data = json.dumps(body or {})
        if form:
            file, raw, kind = form
            auth = {**auth, "Content-Type": "multipart/form-data; boundary=package"}
            data = (
                b'--package\r\nContent-Disposition: form-data; name="kind"\r\n\r\n'
                b"appetite_rules\r\n"
                if kind
                else b""
            )
            data += (
                (
                    '--package\r\nContent-Disposition: form-data; name="file"; '
                    f'filename="{file}"\r\n'
                    "Content-Type: application/octet-stream\r\n\r\n"
                ).encode()
                + raw
                + b"\r\n--package--\r\n"
            )
        code, data = request("/api/" + url, auth, data)
        assert code == expected, (url, code, data[:260])
        return json.loads(data)

    skills = BytesIO()
    with ZipFile(skills, "w") as archive:
        for agent in ("property", "casualty"):
            archive.writestr(
                agent + "/recording-findings/SKILL.md",
                "---\nname: recording-findings\ndescription: Compare supplied sources.\n---\n\n"
                "Record differences with both page references and exact quotations.\n",
            )
    version = post(
        "agent/skill-files", owner, form=("skills.zip", skills.getvalue(), False), expected=201
    )
    assert not version["blockers"]
    rules = Path(__file__).resolve().parents[1] / "synth/uw_synth/inputs/appetite-rules.xlsx"
    appetite = post(
        "config/versions/load", owner, form=("rules.xlsx", rules.read_bytes(), True), expected=201
    )
    post("config/versions/" + appetite["id"] + "/decide-all", owner, {"decision": "confirmed"})
    score = post("triage/settings", owner, expected=201)["waiting"]["version"]
    for item in (version, appetite, score):
        path = "config/versions/" + item["id"]
        submitted = post(path + "/submit", owner)
        assert submitted["status"] == "submitted"
        [pending] = [row for row in submitted["approvals"] if row["decision"] == "pending"]
        decision = {"round": pending["round"]}
        post(path + "/approve", owner, decision, expected=403)
        assert post(path + "/approve", approver, decision)["status"] == "approved"
    print("Separate approvals for current appetite, score settings and skills passed")


def sources():
    from openpyxl import Workbook
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

    message = EmailMessage()
    message["From"] = "Synthetic Broker <mail@broker.example>"
    message["To"] = "reader@carrier.example"
    message["Message-ID"] = "<portions@broker.example>"
    message["Subject"] = "Additional synthetic documents"
    message.set_content("Simulated follow-up. Check all sources.")

    def attach(name, data, media="application/octet-stream"):
        main, sub = media.split("/")
        message.add_attachment(data, maintype=main, subtype=sub, filename=name)

    book = Workbook()
    sheet = book.active
    sheet["A1"] = "First value"
    sheet["A2000"] = "At boundary"
    sheet["A2001"] = "Above boundary"
    sheet["AA2001"] = "Wide hidden cell"
    sheet.row_dimensions[2001].hidden = True
    sheet.column_dimensions["AA"].hidden = True
    other = book.create_sheet("Second")
    other.sheet_state = "hidden"
    other["C2"] = "Hidden sheet"
    output = BytesIO()
    book.save(output)
    attach("rows.xlsx", output.getvalue())
    second = Workbook()
    second.active["A1"] = "Nonempty cell"
    second.active["B2"] = "=1+3"
    second.create_sheet("Missing")["A1"] = "=2+2"
    output = BytesIO()
    second.save(output)
    attach("mixed.xlsx", output.getvalue())

    pdf = PdfWriter()

    def props(**items):
        return DictionaryObject(
            {
                NameObject("/" + k): NameObject("/" + v)
                if isinstance(v, str)
                else NumberObject(v)
                if isinstance(v, int)
                else v
                for k, v in items.items()
            }
        )

    image = DecodedStreamObject()
    image.update(
        props(
            Type="XObject",
            Subtype="Image",
            ColorSpace="DeviceGray",
            Width=1,
            Height=1,
            BitsPerComponent=8,
        )
    )
    image.set_data(bytes([128]))
    font = props(Type="Font", Subtype="Type1", BaseFont="Helvetica")
    for text, scan in ((True, False), (False, False), (True, True), (False, True)):
        page = pdf.add_blank_page(width=200, height=200)
        if not (text or scan):
            continue
        page[NameObject("/Resources")] = props(
            Font=props(F1=font), XObject=props(Im=pdf._add_object(image))
        )
        stream = DecodedStreamObject()
        stream.set_data(
            (b"BT /F1 11 Tf 25 150 Td (Partial sample) Tj ET\n" if text else b"")
            + (b"q 20 0 0 20 20 15 cm /Im Do Q\n" if scan else b"")
        )
        page[NameObject("/Contents")] = pdf._add_object(stream)
    output = BytesIO()
    pdf.write(output)
    attach("pages.pdf", output.getvalue(), "application/pdf")
    attach("wrong.pdf", b"Not actually a PDF", "application/pdf")
    attach("binary.bin", bytes([1, 2, 3]))
    attach("empty.txt", b"   ", "text/plain")
    return message.as_bytes()


def portions(state, request, session, admin):
    file = json.loads((state / "cases.json").read_text())["property"]
    actor = session("456")
    path = "/api/submissions/" + file["submission"]

    def get(url):
        code, raw = request(url, actor, method="GET")
        assert code == 200, (code, raw[:120])
        return json.loads(raw)

    before = (state / "turns").read_bytes()
    mail = (
        b'--part\r\nContent-Disposition: form-data; name="file"; filename="portions.eml"'
        b"\r\nContent-Type: message/rfc822\r\n\r\n"
        + (state / "portions.eml").read_bytes()
        + b"\r\n--part--\r\n"
    )
    delivery = "/api/intake/emails"
    code, body = request(
        delivery,
        {
            **actor,
            "Content-Type": "multipart/form-data; boundary=part",
            "X-Workbench-Clearance": (state / "portions.ticket").read_text(),
        },
        mail,
    )
    assert code == 201, (code, body[:120])
    route = delivery + "/" + json.loads(body)["id"]

    def settled():
        for _ in range(300):
            if not admin("select id from inbound_email where status in ('received','processing')"):
                return
            time.sleep(0.1)
        raise AssertionError("Unfinished follow-up")

    settled()
    code, raw = request(
        route + "/resolve",
        actor,
        json.dumps({"kind": "follow_up", "submission_id": file["submission"]}),
    )
    assert code == 200, (code, raw[:150])
    settled()
    files = {doc["filename"]: doc for doc in get(route)["documents"]}
    expected = {
        "rows.xlsx": ["read", "read"],
        "mixed.xlsx": ["partial", "skipped"],
        "pages.pdf": ["read", "empty", "partial", "skipped"],
        "binary.bin": ["unsupported"],
        "wrong.pdf": ["failed"],
        "empty.txt": ["empty"],
    }
    assert files.keys() == expected.keys(), files.keys()
    for name, doc in files.items():
        url = "/api/documents/" + doc["id"]
        coverage = get(url + "/coverage")
        assert coverage["source"] == doc["id"]
        assert coverage["complete"] == (name == "rows.xlsx"), (name, coverage)
        parts = coverage["portions"]
        assert [p["status"] for p in parts] == expected[name], (name, coverage)
        assert [p["number"] for p in parts] == (
            [None] if name in ("wrong.pdf", "binary.bin") else list(range(1, len(parts) + 1))
        )
        assert not any(
            word in str(coverage) for word in ("sample", "First value", "Hidden", "Nonempty", name)
        )
        if name == "mixed.xlsx":
            assert [p["cells"] for p in parts] == [["B2"], ["A1"]]
        if name == "rows.xlsx":
            rows, hidden = get(url + "/sheets")
            assert rows["rows"][0][0] == "First value" and rows["rows"][1999][0] == "At boundary"
            assert (
                rows["rows"][2000][0] == "Above boundary"
                and rows["rows"][2000][26] == "Wide hidden cell"
            )
            assert hidden["rows"][1][2] == "Hidden sheet"
            assert request(url + "/coverage", session("458"), method="GET")[0] == 404
    code, reason = request(path + "/agent/review-scope", actor, method="GET")
    assert code == 409 and b"Complete the document reading" in reason, (code, reason[:140])
    actor["X-Submission-Version"] = str(get(path)["version"])
    check = json.dumps(
        {"parts": ["property"], "seen": get(path + "/ai-check")["id"], "again": True}
    )
    assert request(path + "/ai-check", actor, check)[0] == 409
    assert (state / "turns").read_bytes() == before
    assert [r["id"] for r in get(path + "/agent")["agents"][0]["runs"] if r["is_current"]] == [
        file["run"]
    ]
    print("Page, file and sheet coverage, isolation and prior evidence passed")
