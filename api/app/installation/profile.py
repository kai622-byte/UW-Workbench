"""The installation has one source of settings. Shell and development defaults cannot opt in."""

import os
import re
import secrets
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource
from sqlalchemy import URL

from app import llm
from app.agent import foundry, package
from app.config import Settings, check_connections


class Refused(Exception):
    """Safe for the operator. Never include a value supplied by a driver or form."""


class Installed(Settings):
    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,62}$")]
Email = Annotated[str, Field(max_length=254, pattern=r"^[a-z0-9._+'-]+@[a-z0-9.-]+\.[a-z]{2,}$")]


class Customer(Record):
    host: str = Field(max_length=253, pattern=r"^[a-z0-9.-]+$")
    database: Name
    runtime: Name
    migrator: Name
    account: str = Field(pattern=r"^[a-z0-9]{3,24}$")
    container: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")
    tenant: UUID
    admin: UUID
    underwriter: UUID
    admin_email: Email
    underwriter_email: Email

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if (
            "." not in self.host
            or any(
                not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in self.host.split(".")
            )
            or self.host.split(".")[-1].isdigit()
        ):
            raise ValueError("Enter the database DNS name without a port or scheme")
        if self.runtime == self.migrator:
            raise ValueError("Use separate database roles")
        if "--" in self.container:
            raise ValueError("Remove consecutive hyphens in the container name")
        if self.admin == self.underwriter or self.admin_email == self.underwriter_email:
            raise ValueError("Use two different identities and email addresses")
        if not all(x.int for x in (self.admin, self.underwriter, self.tenant)):
            raise ValueError("Use nonzero identifiers")
        return self


class Foundry(Record):
    endpoint: str
    deployment: str
    effort: Literal["minimal", "low", "medium", "high", "xhigh"]
    input_rate: str
    output_rate: str

    def options(self, key: str) -> dict[str, Any]:
        return {
            "model_name": self.deployment,
            "model_effort": self.effort,
            "foundry_openai_base_url": self.endpoint,
            "foundry_api_key": key,
            "agent_input_usd_per_million": self.input_rate,
            "agent_output_usd_per_million": self.output_rate,
        }

    @model_validator(mode="after")
    def supported(self) -> Self:
        try:
            foundry.validate_settings(
                Installed(model_route="foundry-gpt", **self.options("validation-only"))
            )
        except llm.ModelUnavailable as exc:
            raise ValueError(str(exc)) from None
        return self


def private(path: Path) -> None:
    try:
        info = path.lstat()
        if (
            info.st_uid == os.getuid()
            and not (info.st_mode & 0o077)
            and (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode))
        ):
            return
    except OSError:
        pass
    raise Refused(f"Check ownership and private permissions on {path.name}.")


def secret(root: Path, name: str) -> str:
    path = root / name
    private(path)
    if not path.is_file():
        raise Refused(f"Use a regular file for {name}.")
    value = path.read_text().removesuffix("\n")
    if not re.fullmatch(r"[!-~]{1,4096}", value):
        raise Refused(f"Check the single-line value in {name}.")
    return value


class Profile(Record):
    version: Literal[1] = 1
    organisation: UUID = Field(default_factory=uuid4)
    customer: Customer | None = None
    ai: Foundry | None = None
    tick: StrictBool = False
    reference: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def target(self) -> Self:
        if not self.customer and self.ai:
            raise ValueError("Rehearsal cannot send data to a provider")
        return self

    def database(self, root: Path, *, migrate: bool = False) -> URL:
        c = self.customer
        if not c:
            return URL.create(
                "postgresql+psycopg",
                username="installer" if migrate else "workbench",
                database="postgres",
                query={"host": str(root), "connect_timeout": "5"},
            )
        ca = root / "postgres.pem"
        private(ca)
        if not ca.is_file():
            raise Refused("Supply the trusted CA bundle postgres.pem.")
        return URL.create(
            "postgresql+psycopg",
            username=c.migrator if migrate else c.runtime,
            password=secret(root, "migrator.password" if migrate else "runtime.password"),
            host=c.host,
            port=5432,
            database=c.database,
            query={"sslrootcert": str(ca), "sslmode": "verify-full", "connect_timeout": "5"},
        )

    def resolve(self, root: Path) -> Settings:
        c = self.customer
        options: dict[str, Any] = (
            self.ai.options(secret(root, "foundry.key")) if self.ai else {"model_name": ""}
        )
        settings = Installed(
            database_url=self.database(root).render_as_string(hide_password=False),
            session_secret=secrets.token_urlsafe(48),
            session_ttl_minutes=60,
            auth_mode="gateway" if c else "rehearsal",
            installed_org=str(self.organisation),
            installed_tenant=str(c.tenant) if c else "",
            cors_origins=[],
            azure_storage_account_url=f"https://{c.account}.blob.core.windows.net" if c else "",
            azure_storage_container=c.container if c else "documents",
            local_storage_dir=str(root / "originals"),
            tick_on_schedule=self.tick,
            model_route="foundry-gpt",
            agent_runner="foundry-gpt",
            **options,
        )
        check_connections(settings)
        if self.ai:
            foundry.validate_settings(settings)
        return settings

    def summary(self, root: Path) -> dict[str, str]:
        c = self.customer
        ai = self.ai
        return {
            "Records": f"{c.host}:5432 / {c.database} · TLS verify-full"
            if c
            else f"Private PostgreSQL · {root}/database",
            "Source files": f"https://{c.account}.blob.core.windows.net/{c.container}"
            if c
            else str(root / "originals"),
            "Sign-in": f"Entra gateway · tenant …{str(c.tenant)[-6:]}"
            if c
            else "Synthetic accounts · one-use codes",
            "People": f"Admin …{str(c.admin)[-6:]} · Underwriting …{str(c.underwriter)[-6:]}"
            if c
            else "Two synthetic users",
            "AI": f"Foundry GPT · {ai.endpoint} · {ai.deployment} · {ai.effort} effort"
            if ai
            else "Off · no document or agent requests",
            "Agent rates": f"USD {ai.input_rate} input / {ai.output_rate} output per million tokens"
            if ai
            else "Off",
            "Background work": "2 intake, 2 background and 4 agent threads · no startup replay",
            "Daily brief": "Enabled · schedule the hourly tick separately" if self.tick else "Off",
            "Outside services": "Mailbox, suggestion mail, live lists and public lookups off",
            "UW Intelligence": "Offline check only" if self.reference else "Off",
        }


class WindowsProfile(Profile):
    @model_validator(mode="after")
    def offline(self) -> Self:
        if self.customer or self.ai or self.tick or self.reference:
            raise ValueError("Windows supports only local rehearsal with all optional services off")
        return self

    def summary(self, root: Path) -> dict[str, str]:
        return super().summary(root) | {
            "Records": f"Private PostgreSQL · 127.0.0.1 · {root / 'database'}"
        }


def validate(profile: Profile, root: Path) -> str:
    if not profile.reference:
        return "Off"
    try:
        path = root / "reference.json"
        if path.is_symlink():
            raise Refused("Use a regular file for reference.json.")
        release = package.verify(package.read(path), profile.reference, datetime.now(UTC).date())
    except (package.PackageError, OSError):
        raise Refused("Check reference.json, its digest, rights and review dates.") from None
    if release.organisation_id and release.organisation_id != profile.organisation:
        raise Refused("The release belongs to another organisation.")
    return f"Verified {len(release.references)} {release.kind} notes · offline only"
