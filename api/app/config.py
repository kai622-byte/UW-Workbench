"""Settings, read from environment variables (see .env.example)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# The repository root (or /app in the container image), so paths do not depend on where
# a command is run from.
ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # The repository's .env, wherever a command is run from (`make api` runs in api/).
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://workbench:workbench@localhost:5432/workbench"

    # "dev" enables the development login. M8 adds "oidc" (Microsoft Entra ID).
    auth_mode: Literal["dev"] = "dev"
    session_secret: str = "dev-only-secret-change-me-in-any-shared-environment"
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
    anthropic_api_key: str = ""
    model_name: str = "claude-opus-5-5"
    model_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    # "live" calls the API. "replay" answers only from recorded responses, for tests and
    # CI. "record" calls the API and saves each response for later replay.
    model_mode: Literal["live", "replay", "record"] = "live"
    model_recordings_dir: str = str(ROOT / "evals" / "recordings")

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

    # A review link only (depth contract DP17): an administrator may move "today" forward
    # for the organisation, and the scheduled work runs for each day passed. Off by
    # default and at work; `infra/azure/deploy-review.sh` switches it on for review links.
    allow_set_date: bool = False
    # Run the scheduled work (`app.tick`) from a job; off by default, like the mailbox job.
    tick_on_schedule: bool = False

    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
