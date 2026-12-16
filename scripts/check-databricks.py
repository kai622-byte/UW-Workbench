"""Offline contract probe. Use databricks-sdk==0.176.0 and PyYAML==6.0.5."""

import io
import json
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

import yaml
from databricks.sdk.service import apps, catalog, files, iam, jobs, postgres, serving

ROOT = Path(__file__).resolve().parents[1] / "infra/databricks"


def read(name):
    return json.loads((ROOT / name).read_text())


class Capture:
    _cfg = SimpleNamespace(workspace_id="123")

    def do(self, method, path, **kwargs):
        self.last = (method, path)
        self.params = kwargs
        return {}


def check():
    if not __debug__:
        raise SystemExit("Run with assertions")
    print("Offline SDK", version("databricks-sdk"), "YAML", version("PyYAML"))
    app = read("resources.json")
    job = read("job.json")
    profile = read("profile.example.json")
    assert apps.App.from_dict(app).as_dict() == app
    assert jobs.JobSettings.from_dict(job).as_dict() == job
    assert job["schedule"]["pause_status"] == "PAUSED" and job["max_concurrent_runs"] == 1
    optional = {
        "name": "review",
        "serving_endpoint": {"name": "approved-review", "permission": "CAN_QUERY"},
    }
    assert apps.AppResource.from_dict(optional).as_dict() == optional
    config = yaml.safe_load((ROOT / "app.yaml").read_text())
    assert config["health_check"] == {"path": "/ready", "timeout_seconds": 60}
    assert set(config) == {"command", "env", "health_check"} and config["command"][-2:] == [
        "api/entry.py",
        "serve",
    ]
    bindings = {r["name"]: r for r in app["resources"]}
    mapping = {v["name"]: bindings[v["valueFrom"]] for v in config["env"]}
    assert len(mapping) == len(bindings) == len(config["env"]) == 6
    secrets = {
        "WORKBENCH_CUSTODY_TOKEN": "custody-client",
        "WORKBENCH_TRUST": "release-trust",
        "WORKBENCH_APPROVAL": "release-approval",
        "UW_PROFILE": "workbench-profile",
    }
    for variable, resource in secrets.items():
        assert mapping[variable] == bindings[resource]
        assert mapping[variable]["secret"]["permission"] == "READ"
    assert len({mapping[name]["secret"]["scope"] for name in secrets}) == len(secrets)
    database = mapping["UW_ENDPOINT"]["postgres"]
    assert database["branch"] == profile["endpoint"].split("/endpoints/")[0]
    assert database["database"] == database["branch"] + "/databases/" + profile["database"]
    volume = profile["volume"]
    name = mapping["UW_VOLUME"]["uc_securable"]["securable_full_name"]
    assert volume == "/Volumes/" + name.replace(".", "/")
    capture = Capture()
    iam.CurrentUserAPI(capture).me()
    assert capture.last == ("GET", "/api/2.0/preview/scim/v2/Me")
    db = postgres.PostgresAPI(capture)
    db.get_endpoint(profile["endpoint"])
    assert capture.last == ("GET", "/api/2.0/postgres/" + profile["endpoint"])
    db.generate_database_credential(profile["endpoint"])
    assert capture.last == ("POST", "/api/2.0/postgres/credentials")
    assert capture.params["body"] == {"endpoint": profile["endpoint"]}
    catalog.VolumesAPI(capture).read(name)
    assert capture.last == ("GET", "/api/2.1/unity-catalog/volumes/" + name)
    fs = files.FilesAPI(capture)
    fs.create_directory(volume + "/mail")
    assert capture.last == ("PUT", "/api/2.0/fs/directories" + volume + "/mail")
    fs.upload(volume + "/mail/file", io.BytesIO(b"synthetic"), overwrite=False)
    assert capture.last == ("PUT", "/api/2.0/fs/files" + volume + "/mail/file")
    assert capture.params["query"] == {"overwrite": False}
    assert capture.params["headers"]["Content-Type"] == "application/octet-stream"
    list(fs.list_directory_contents(volume, page_token="opaque"))
    assert capture.params["query"] == {"page_token": "opaque"}
    fs.delete(volume + "/mail/file")
    assert capture.last == ("DELETE", "/api/2.0/fs/files" + volume + "/mail/file")
    fs.delete_directory(volume + "/mail")
    assert capture.last == ("DELETE", "/api/2.0/fs/directories" + volume + "/mail")
    serving.ServingEndpointsAPI(capture).get("approved-review")
    assert capture.last == ("GET", "/api/2.0/serving-endpoints/approved-review")
    print("App and job SDK round trips, YAML references and REST paths passed")


if __name__ == "__main__":
    check()
