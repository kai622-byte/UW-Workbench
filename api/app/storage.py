"""Object storage for original documents: Azure Blob Storage (Azurite in development).

M0 only makes sure the container exists and reports whether storage is reachable.
Uploads arrive with intake in M1.
"""

from __future__ import annotations

import logging

from azure.core.exceptions import AzureError, ResourceExistsError
from azure.storage.blob import BlobServiceClient, ContainerClient

from app.config import get_settings

log = logging.getLogger(__name__)


def get_container() -> ContainerClient | None:
    settings = get_settings()
    if not settings.azure_storage_connection_string:
        return None
    service = BlobServiceClient.from_connection_string(
        settings.azure_storage_connection_string,
        connection_timeout=3,
        read_timeout=5,
        retry_total=1,
    )
    return service.get_container_client(settings.azure_storage_container)


def ensure_container() -> None:
    """Create the documents container if it is missing. Safe to call on every start."""
    container = get_container()
    if container is None:
        return
    try:
        container.create_container()
        log.info("created storage container %s", container.container_name)
    except ResourceExistsError:
        pass


def status() -> str:
    """ "ok", "unavailable" or "not_configured", for the health endpoint."""
    container = get_container()
    if container is None:
        return "not_configured"
    try:
        return "ok" if container.exists() else "unavailable"
    except AzureError:
        return "unavailable"
