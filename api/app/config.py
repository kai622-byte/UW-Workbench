"""Settings, read from environment variables (see .env.example)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://workbench:workbench@localhost:5432/workbench"

    # "dev" enables the development login. M8 adds "oidc" (Microsoft Entra ID).
    auth_mode: Literal["dev"] = "dev"
    session_secret: str = "dev-only-secret-change-me-in-any-shared-environment"
    session_ttl_minutes: int = 12 * 60

    # Azure Blob Storage for original documents (the Azurite emulator in development).
    # Leave the connection string empty to run without storage; uploads arrive in M1.
    azure_storage_connection_string: str = ""
    azure_storage_container: str = "documents"

    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
