"""Settings, read from environment variables (see .env.example)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://workbench:workbench@localhost:5432/workbench"

    # "dev" enables the development login. M7 adds "oidc".
    auth_mode: Literal["dev"] = "dev"
    session_secret: str = "dev-only-secret-change-me-in-any-shared-environment"
    session_ttl_minutes: int = 12 * 60

    # S3-compatible object storage for original documents (MinIO in development).
    # Leave the endpoint empty to run without storage; uploads arrive in M1.
    s3_endpoint_url: str = ""
    s3_access_key: str = "workbench"
    s3_secret_key: str = "workbench-secret"
    s3_bucket: str = "documents"
    s3_region: str = "us-east-1"

    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
