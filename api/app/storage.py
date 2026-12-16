"""Object storage for original files: Azure Blob Storage, or a local directory.

Emails and their attachments are written once and never changed. Production
and Docker Compose use Blob Storage (the Azurite emulator locally). With no
connection string configured, a directory on disk stands in, so the API and its
tests run without any storage service.
"""

from __future__ import annotations

import contextlib
import hashlib
import logging
import shutil
import uuid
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
    # Everything stored under `prefix`, which ends with "/": files a pass wrote before it
    # was rolled back have no rows to name them.
    def delete_prefix(self, prefix: str) -> None: ...


class IntegrityError(ValueError):
    """The bytes at a write-once key differ from the expected contents."""


def verified(store: Store, key: str, expected: str) -> bytes:
    data = store.get(key)
    if hashlib.sha256(data).hexdigest() != expected:
        raise IntegrityError("Stored original failed integrity verification")
    return data


def email_prefix(organisation_id: uuid.UUID, email_id: uuid.UUID) -> str:
    """Where an email and every file taken from it are stored."""
    return f"{organisation_id}/emails/{email_id}/"


def _checked_prefix(prefix: str) -> str:
    if not prefix.endswith("/") or not prefix.strip("/") or prefix.startswith("/"):
        raise ValueError(f"not a storage folder: {prefix!r}")
    return prefix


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
            verified(self, key, hashlib.sha256(data).hexdigest())

    def get(self, key: str) -> bytes:
        return self._container.download_blob(key).readall()

    def delete(self, key: str) -> None:
        with contextlib.suppress(ResourceNotFoundError):
            self._container.delete_blob(key, delete_snapshots="include")
        if self._container.get_blob_client(key).exists():
            raise ValueError("Could not verify removal of the original")

    def delete_prefix(self, prefix: str) -> None:
        names = list(self._container.list_blob_names(name_starts_with=_checked_prefix(prefix)))
        for name in names:
            self.delete(name)
        if any(self._container.list_blob_names(name_starts_with=prefix)):
            raise ValueError("The email folder still contains objects")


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
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as stream:
                stream.write(data)
        except FileExistsError:
            verified(self, key, hashlib.sha256(data).hexdigest())

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def delete_prefix(self, prefix: str) -> None:
        folder = self._path(_checked_prefix(prefix))
        if folder == self._root.resolve():
            raise ValueError(f"not a storage folder: {prefix!r}")
        if folder.is_dir():
            shutil.rmtree(folder)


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
    if get_settings().auth_mode == "databricks":
        from app.databricks.volume import Volume
        from app.databricks.workspace import current

        return Volume(current())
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
    if get_settings().auth_mode == "databricks":
        from app.databricks.volume import Volume
        from app.databricks.workspace import current

        try:
            return "ok" if Volume(current()).state() == "complete" else "unavailable"
        except Exception:
            return "unavailable"
    container = get_container()
    if container is None:
        return "local"
    try:
        return "ok" if container.exists() else "unavailable"
    except AzureError:
        return "unavailable"
