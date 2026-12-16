"""Pins come from a separately controlled profile. Bindings come from Apps."""

import re
from collections.abc import Mapping
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from app.installation.base import Name, Record, Refused

Principal = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,19}$")]


class Approval(Record):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
    endpoint_id: str = Field(pattern=r"^[a-zA-Z0-9-]{1,48}$")
    config_version: int = Field(strict=True, gt=0, le=2147483647)
    model: Literal["gpt-5-2025-08-07"]
    azure_host: str = Field(pattern=r"^[a-z0-9-]{2,63}\.openai\.azure\.com$")
    deployment: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")
    effort: Literal["minimal", "low", "medium", "high"]
    input_rate: str
    output_rate: str


class Custody(Record):
    deployment: UUID
    host: str = Field(
        max_length=253, pattern=r"^[a-z0-9][a-z0-9-]*(?:\.[a-z0-9][a-z0-9-]*)+\.[a-z]{2,}$"
    )
    key: str = Field(pattern=r"^[0-9a-f]{64}$")


class Target(Record):
    custody: Custody | None = None
    job: UUID | None = None
    ai: Approval | None = None
    organisation: UUID
    workspace: Principal
    host: str
    app: str = Field(pattern=r"^[a-z][a-z0-9-]{1,62}$")
    origin: str
    runtime: UUID
    migrator: UUID
    endpoint: str = Field(pattern=r"^projects/[a-z0-9-]+/branches/[a-z0-9-]+/endpoints/[a-z0-9-]+$")
    pg_host: str = Field(max_length=253, pattern=r"^ep-[a-z0-9-]+(?:\.[a-z0-9-]+)+$")
    database: Name
    volume_id: UUID
    volume: str = Field(pattern=r"^/Volumes/[a-z0-9_-]+/[a-z0-9_-]+/[a-z0-9_-]+$")

    @model_validator(mode="after")
    def pins(self) -> Self:
        if not re.fullmatch(
            rf"https://adb-{self.workspace}\.[0-9]+\.azuredatabricks\.net", self.host
        ):
            raise ValueError("Expected the per-workspace Azure URL")
        if not re.fullmatch(
            rf"https://{self.app}-{self.workspace}(?:\.[a-z0-9-]+)*\.azure\.databricksapps\.com",
            self.origin,
        ):
            raise ValueError("Expected the Azure app origin")
        if (
            not all(u.int for u in (self.runtime, self.migrator, self.organisation, self.volume_id))
            or self.runtime == self.migrator
        ):
            raise ValueError("Supply distinct service principals and a nonzero organisation")
        if self.job is not None and (not self.job.int or self.job in (self.migrator, self.runtime)):
            raise ValueError("The job needs its own service principal")
        if "-pooler" in self.pg_host:
            raise ValueError("Use the direct host")
        return self

    def check_app(self, env: Mapping[str, str]) -> int:
        expected = {
            "DATABRICKS_APP_NAME": self.app,
            "DATABRICKS_WORKSPACE_ID": self.workspace,
            "DATABRICKS_APP_URL": self.origin,
            "DATABRICKS_HOST": self.host,
            "DATABRICKS_CLIENT_ID": str(self.runtime),
            "UW_VOLUME": self.volume,
            "UW_ENDPOINT": self.endpoint,
            "PGHOST": self.pg_host,
            "PGPORT": "5432",
            "PGUSER": str(self.runtime),
            "PGDATABASE": self.database,
        }
        if self.ai:
            expected["UW_MODEL"] = self.ai.name
        for key, value in expected.items():
            if env.get(key) != value:
                raise Refused(f"Check the Apps resource binding for {key}.")
        port = env.get("DATABRICKS_APP_PORT", "")
        if not re.fullmatch("[1-9][0-9]{0,4}", port) or int(port) > 65535:
            raise Refused("Check the Apps port.")
        if any(key.startswith("UW_") and key not in {*expected, "UW_PROFILE"} for key in env):
            raise Refused("Unexpected Workbench setting.")
        return int(port)
