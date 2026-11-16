"""Where new email comes from, behind one small interface.

The central submissions mailbox is a Microsoft 365 mailbox read through Microsoft
Graph (`GraphMailbox`); brokers' emails are sent or forwarded there. Without one
(`INTAKE_MAILBOX` unset), `DirectoryMailbox` stands in: `.eml` files dropped into a
folder are taken in and moved aside, enough to run polling end to end on a laptop.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote

import httpx


@dataclass(frozen=True)
class MailboxMessage:
    key: str  # the mailbox's own name for the message
    raw: bytes  # the message as RFC 822 bytes, attachments included


class Mailbox(Protocol):
    @property
    def address(self) -> str:
        """What people know the mailbox by: an email address, or the folder."""
        ...

    def fetch(self) -> Iterator[MailboxMessage]:
        """Messages that have not been acknowledged yet."""
        ...

    def acknowledge(self, message: MailboxMessage) -> None:
        """Mark a message as taken in, so it is not fetched again."""
        ...


class DirectoryMailbox:
    """A folder of .eml files. Acknowledged files move to a `processed` subfolder."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    @property
    def address(self) -> str:
        return f"folder {self._directory}"

    def fetch(self) -> Iterator[MailboxMessage]:
        if not self._directory.is_dir():
            return
        for path in sorted(self._directory.glob("*.eml")):
            yield MailboxMessage(key=path.name, raw=path.read_bytes())

    def acknowledge(self, message: MailboxMessage) -> None:
        done = self._directory / "processed"
        done.mkdir(parents=True, exist_ok=True)
        (self._directory / message.key).replace(done / message.key)


class GraphMailbox:
    """A Microsoft 365 mailbox read through Microsoft Graph.

    Signs in as an app registration with a client secret (kept in Key Vault, reaching
    the app as a Container Apps secret). Exchange limits that app to this one mailbox
    (`infra/azure/setup-mailbox.sh`), so it can read nothing else in the tenant.

    fetch lists what is in the Inbox, oldest first, and downloads each message as MIME
    (``/messages/{id}/$value``): the same bytes an uploaded .eml has. acknowledge moves
    the message to a "Taken in" folder, so whatever is left in the Inbox is what has not
    been taken in yet, and a person can see both in Outlook.
    """

    GRAPH = "https://graph.microsoft.com/v1.0"
    DONE_FOLDER = "Taken in"
    PAGE = 25

    def __init__(
        self,
        address: str,
        token: Callable[[], str],
        transport: httpx.BaseTransport | None = None,
        limit: int = 100,
    ) -> None:
        self.address = address
        self._token = token
        self._limit = limit
        self._client = httpx.Client(base_url=self.GRAPH, transport=transport, timeout=60)
        self._done_folder: str | None = None

    @classmethod
    def with_client_secret(
        cls, address: str, tenant_id: str, client_id: str, client_secret: str
    ) -> GraphMailbox:
        from azure.identity import ClientSecretCredential

        credential = ClientSecretCredential(tenant_id, client_id, client_secret)
        return cls(
            address,
            lambda: credential.get_token("https://graph.microsoft.com/.default").token,
        )

    def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        response = self._client.request(
            method, url, headers={"Authorization": f"Bearer {self._token()}"}, **kwargs
        )
        if response.status_code >= 400:
            detail = response.text[:300]
            raise MailboxError(f"Microsoft Graph answered {response.status_code}: {detail}")
        return response

    def _user(self) -> str:
        return f"/users/{quote(self.address)}"

    def fetch(self) -> Iterator[MailboxMessage]:
        url: str | None = (
            f"{self._user()}/mailFolders/inbox/messages"
            f"?$select=id&$orderby=receivedDateTime asc&$top={self.PAGE}"
        )
        seen = 0
        while url and seen < self._limit:
            page = self._request("GET", url).json()
            for item in page.get("value", []):
                raw = self._request("GET", f"{self._user()}/messages/{item['id']}/$value").content
                seen += 1
                yield MailboxMessage(key=item["id"], raw=raw)
                if seen >= self._limit:
                    return
            url = page.get("@odata.nextLink")

    def _folder(self) -> str:
        if self._done_folder is None:
            name = self.DONE_FOLDER.replace("'", "''")
            found = self._request(
                "GET", f"{self._user()}/mailFolders?$filter=displayName eq '{name}'"
            ).json()
            if found.get("value"):
                self._done_folder = str(found["value"][0]["id"])
            else:
                made = self._request(
                    "POST", f"{self._user()}/mailFolders", json={"displayName": self.DONE_FOLDER}
                ).json()
                self._done_folder = str(made["id"])
        return self._done_folder

    def acknowledge(self, message: MailboxMessage) -> None:
        try:
            self._request(
                "POST",
                f"{self._user()}/messages/{message.key}/move",
                json={"destinationId": self._folder()},
            )
        except MailboxError as exc:
            # Another check already moved it; the same bytes are never stored twice.
            if "404" not in str(exc):
                raise


class MailboxError(RuntimeError):
    """The mailbox could not be read."""


def from_settings() -> Mailbox:
    """The mailbox the settings name: Microsoft Graph when one is configured, otherwise
    the local folder stand-in."""
    from app.config import get_settings

    settings = get_settings()
    if settings.intake_mailbox:
        missing = [
            name
            for name in ("graph_tenant_id", "graph_client_id", "graph_client_secret")
            if not getattr(settings, name)
        ]
        if missing:
            raise MailboxError(f"INTAKE_MAILBOX is set but {', '.join(missing)} is not")
        return GraphMailbox.with_client_secret(
            settings.intake_mailbox,
            settings.graph_tenant_id,
            settings.graph_client_id,
            settings.graph_client_secret,
        )
    return DirectoryMailbox(Path(settings.mailbox_dir))
