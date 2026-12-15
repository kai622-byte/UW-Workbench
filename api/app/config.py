"""Settings, read from environment variables (see .env.example)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# The repository root (or /app in the container image), so paths do not depend on where
# a command is run from.
ROOT = Path(__file__).resolve().parents[2]

# Other users of an API process's database pool, besides requests and background work:
# the threads that run fact listeners (`app.listeners`), the thread that carries on with
# half-worked emails at start-up (`app.intake.startup`), and the health check, which reads
# the database one call at a time (`app.main`).
LISTENER_THREADS = 2
START_UP_THREADS = 1
HEALTH_CHECKS = 1
OTHER_CONNECTIONS = LISTENER_THREADS + START_UP_THREADS + HEALTH_CHECKS


if (ROOT / "manifest.json").is_file():
    DEV_DATABASE = DEV_SESSION = ""
else:
    from app.development import DEV_DATABASE, DEV_SESSION


class Settings(BaseSettings):
    # The repository's .env, wherever a command is run from (`make api` runs in api/).
    # No input in an error message: a setting's value may be a secret.
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", extra="ignore", hide_input_in_errors=True
    )

    database_url: str = DEV_DATABASE
    # Database connections one API process keeps (pool) and may open beyond them when busy
    # (overflow). Several review links share one database server, so these stay small.
    db_pool_size: Annotated[int, Field(ge=1)] = 5
    # Never negative: SQLAlchemy reads a negative overflow as no limit at all.
    db_max_overflow: Annotated[int, Field(ge=0)] = 14
    # How many requests one API process lets hold a database session at once; the rest
    # wait for one without holding a thread (`app.auth.deps.DbSession` says why).
    max_concurrent_requests: Annotated[int, Field(ge=1)] = 7
    # Threads for the work an endpoint leaves to run after its response: a model call or
    # the intake lock can keep one for minutes, so this work has threads of its own and
    # never takes the ones requests need (`app.background`). Reading emails has its own
    # (one organisation's emails are read one at a time anyway), so a burst of uploads
    # cannot hold up a draft, an assistant reply or a replay.
    intake_threads: Annotated[int, Field(ge=1)] = 2
    background_threads: Annotated[int, Field(ge=1)] = 2
    # Runs of the underwriter agents have threads of their own, so two agents on one file
    # do not hold up the other background work (depth contract 17, A11). A run holds no
    # connection while the platform is awaited, but each tool call takes one.
    agent_threads: Annotated[int, Field(ge=1)] = 4

    # "dev" enables the development login.
    auth_mode: Literal["dev", "gateway", "rehearsal", "databricks"] = "dev"
    installed_org: str = ""
    installed_tenant: str = ""
    session_secret: str = DEV_SESSION
    session_ttl_minutes: int = 12 * 60

    # Azure Blob Storage for original documents (the Azurite emulator in development).
    # Either a connection string (Azurite in development), or an account URL reached with
    # the app's own managed identity, so no storage key exists (review links, production).
    # With neither, files are kept in a local directory instead.
    azure_storage_connection_string: str = ""
    azure_storage_account_url: str = ""
    azure_storage_container: str = "documents"
    # Which user-assigned managed identity to use, when the app has one.
    azure_client_id: str = ""
    local_storage_dir: str = str(ROOT / ".local" / "documents")

    # Language model (plan section 9). The key is the owner's own and is never committed.
    # The route (`docs/lanes/bg-foundry-route.md`, D1 and D2): Anthropic's API, or Claude or
    # a GPT model through Microsoft Foundry. Anthropic unless this names another; no route
    # ever stands in for another. Any other word stops the API at start.
    model_route: Literal["anthropic", "foundry-claude", "foundry-gpt"] = "anthropic"
    anthropic_api_key: str = ""
    # The Foundry resource's key, for either Foundry route, and the address each route
    # calls: https://<resource>.openai.azure.com/openai/v1 for foundry-gpt,
    # https://<resource>.services.ai.azure.com/anthropic for foundry-claude.
    foundry_api_key: str = ""
    foundry_openai_base_url: str = ""
    foundry_anthropic_base_url: str = ""
    # What the route calls: an Anthropic model, or a Foundry deployment's name. On
    # foundry-gpt it must be set outright: a deployment's name belongs to its resource.
    model_name: str = "claude-opus-5-5"
    # Passed as it is: a GPT deployment such as gpt-5-mini takes minimal, low, medium and
    # high; Claude takes low to max. A value the route's model refuses is the API's error.
    model_effort: Literal["minimal", "low", "medium", "high", "xhigh", "max"] = "high"
    # "live" calls the API. "replay" answers only from recorded responses, for tests and
    # CI. "record" calls the API and saves each response for later replay.
    model_mode: Literal["live", "replay", "record"] = "live"
    model_recordings_dir: str = str(ROOT / "evals" / "recordings")

    agent_runner: Literal["managed", "foundry-gpt"] = "managed"
    agent_input_usd_per_million: str = ""
    agent_output_usd_per_million: str = ""

    # Offline agent reference rehearsal. The bundle is synthetic and pinned to one
    # organisation and digest. It is not served to any live runner.
    intelligence_demo_enabled: bool = False
    intelligence_demo_organisation_id: str = ""
    intelligence_demo_bundle: str = ""
    intelligence_demo_bundle_sha256: str = ""

    # Which registered function fills each extraction slot (plan section 9a).
    # "builtin" is the workbench's own attempt; "in-house" holds the place of the
    # organisation's separately built, tuned capability.
    extraction_provider_submission_documents: str = "builtin"
    extraction_provider_loss_runs: str = "builtin"

    # On start, carry on with emails a restart or a sleeping app left half-worked.
    intake_resume_on_start: bool = False
    # On the first start of an empty intake, take in the synthetic sample inbox (the
    # emails `make inbox` renders), so a review link opens with read documents.
    sample_inbox_on_first_start: bool = False

    # Local stand-in for a mailbox: .eml files dropped here are taken in by `app.intake.poll`.
    mailbox_dir: str = str(ROOT / ".local" / "mailbox")
    # The central submissions mailbox, read through Microsoft Graph. Empty: use the folder.
    intake_mailbox: str = ""
    graph_tenant_id: str = ""
    graph_client_id: str = ""
    graph_client_secret: str = ""

    # Suggestion mail (`app.suggestions.mail`): each suggestion, as written, to the one
    # inbox named here, by SMTP submission. The inbox, the host, the user name, the
    # password and From are all set or none (`check_suggestion_mail`). With none, nothing
    # is sent, and the message is written to the outbox folder only when that is set.
    suggestion_inbox: str = ""
    suggestion_smtp_host: str = ""
    suggestion_smtp_port: int = 587
    suggestion_smtp_username: str = ""
    suggestion_smtp_password: str = ""
    suggestion_mail_from: str = ""
    suggestion_origin: str = ""  # what this copy of the workbench calls itself in the mail
    suggestion_outbox_dir: str = ""

    # A review link only (depth contract DP17): an administrator may move "today" forward
    # for the organisation, and the scheduled work runs for each day passed. Off by
    # default and at work; `infra/azure/deploy-review.sh` switches it on for review links.
    allow_set_date: bool = False
    # Run the scheduled work (`app.tick`) from a job; off by default, like the mailbox job.
    tick_on_schedule: bool = False
    live_hazard_grades: bool = False  # depth contract 16, H2: ask the public hazard services
    live_sanctions_lists: bool = False  # depth contract 21, OF2: OFAC's lists answer screening

    cors_origins: list[str] = ["http://localhost:5173"]


class SettingsError(ValueError):
    """Settings that cannot work together. It carries no setting's value."""


def check_connections(settings: Settings) -> None:
    """Every request holding a session, every background thread, the listeners, the
    start-up thread and the health check can each have a connection at once, so none of
    them waits on another for one. Checked outside pydantic's validation, whose error
    would carry every setting, secrets included, in its details."""
    needed = (
        settings.max_concurrent_requests
        + settings.intake_threads
        + settings.background_threads
        + settings.agent_threads
        + OTHER_CONNECTIONS
    )
    available = settings.db_pool_size + settings.db_max_overflow
    if needed > available:
        raise SettingsError(
            "MAX_CONCURRENT_REQUESTS + INTAKE_THREADS + BACKGROUND_THREADS + AGENT_THREADS, plus "
            f"{OTHER_CONNECTIONS} for listeners, start-up and the health check ({needed}), "
            f"is more than DB_POOL_SIZE + DB_MAX_OVERFLOW ({available}): "
            "raise the pool or lower them"
        )


SUGGESTION_MAIL_SETTINGS = (
    "suggestion_inbox",
    "suggestion_smtp_host",
    "suggestion_smtp_username",
    "suggestion_smtp_password",
    "suggestion_mail_from",
)


def check_suggestion_mail(settings: Settings) -> None:
    """Suggestion mail is set up in full or not at all, and is never sent to or from the
    central submissions mailbox, where every email is taken in as a submission. The
    message names settings, never their values."""
    missing = [name.upper() for name in SUGGESTION_MAIL_SETTINGS if not getattr(settings, name)]
    if missing and len(missing) < len(SUGGESTION_MAIL_SETTINGS):
        raise SettingsError(
            f"Suggestion mail is half set up; missing: {', '.join(missing)}. "
            f"Set all of {', '.join(name.upper() for name in SUGGESTION_MAIL_SETTINGS)}, "
            "or none of them"
        )
    intake = settings.intake_mailbox.strip().casefold()
    for name in ("suggestion_inbox", "suggestion_mail_from"):
        if intake and getattr(settings, name).strip().casefold() == intake:
            raise SettingsError(
                f"{name.upper()} is INTAKE_MAILBOX, the central submissions mailbox: "
                "suggestions are neither sent to it nor from it"
            )


_installed: Settings | None = None


def activate(settings: Settings) -> None:
    """The private launcher binds one profile before loading routers or workers."""
    global _installed
    if settings.auth_mode == "dev" or _installed is not None:
        raise SettingsError("Expected one installation per process")
    check_connections(settings)
    check_suggestion_mail(settings)
    _installed = settings
    get_settings.cache_clear()


@lru_cache
def get_settings() -> Settings:
    if _installed is not None:
        return _installed
    if (ROOT / "manifest.json").exists():
        raise SettingsError("Use the installation launcher")
    settings = Settings()
    if settings.auth_mode != "dev":
        raise SettingsError("Use the installation launcher")
    check_connections(settings)
    check_suggestion_mail(settings)
    return settings
