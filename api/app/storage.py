"""Object storage for original files: Azure Blob Storage, or a local directory.

Emails and their attachments are written once and never changed. Production
and Docker Compose use Blob Storage (the Azurite emulator locally). With no
connection string configured, a directory on disk stands in, so the API and its
tests run without any storage service.
"""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path
from typing import Any, Protocol

from azure.core.exceptions import AzureError, ResourceExistsError, ResourceNotFoundError
from azure.identity import ManagedIdentityCredential
from azure.storage.blob import BlobServiceClient, ContainerClient, ContentSettings

from app.config import get_settings

log = logging.getLogger(__name__)


class Store(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    # Only for deleting a received email at a person's request (app.intake.deletion).
    def delete(self, key: str) -> None: ...


class BlobStore:
    def __init__(self, container: ContainerClient) -> None:
        self._container = container

    def put(self, key: str, data: bytes, content_type: str) -> None:
        # Never overwrite: a stored original is the record of what was received.
        try:
            self._container.upload_blob(
                key, data, content_settings=ContentSettings(content_type=content_type)
            )
        except ResourceExistsError:
            log.info("blob %s already stored", key)

    def get(self, key: str) -> bytes:
        return self._container.download_blob(key).readall()

    def delete(self, key: str) -> None:
        with contextlib.suppress(ResourceNotFoundError):
            self._container.delete_blob(key, delete_snapshots="include")


class LocalStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root.resolve()):
            raise ValueError(f"storage key escapes the store: {key}")
        return path

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        if path.exists():
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


def get_container() -> ContainerClient | None:
    settings = get_settings()
    options: dict[str, Any] = {"connection_timeout": 3, "read_timeout": 30, "retry_total": 1}
    if settings.azure_storage_connection_string:
        service = BlobServiceClient.from_connection_string(
            settings.azure_storage_connection_string, **options
        )
    elif settings.azure_storage_account_url:
        # The app signs in as its own managed identity: no storage key anywhere.
        credential = ManagedIdentityCredential(client_id=settings.azure_client_id or None)
        service = BlobServiceClient(
            settings.azure_storage_account_url, credential=credential, **options
        )
    else:
        return None
    return service.get_container_client(settings.azure_storage_container)


def get_store() -> Store:
    container = get_container()
    if container is not None:
        return BlobStore(container)
    return LocalStore(Path(get_settings().local_storage_dir))


def safe_name(filename: str) -> str:
    """A filename that is safe inside a storage key."""
    cleaned = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename).strip("._")
    return cleaned[:150] or "file"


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
    """ "ok", "unavailable" or "local", for the health endpoint."""
    container = get_container()
    if container is None:
        return "local"
    try:
        return "ok" if container.exists() else "unavailable"
    except AzureError:
        return "unavailable"
