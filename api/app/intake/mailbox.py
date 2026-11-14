"""Where new email comes from, behind one small interface.

In production this is a Microsoft 365 mailbox read through Microsoft Graph.
No such mailbox is available yet, so `GraphMailbox` is only the outline of what
is left to build. `DirectoryMailbox` is the local stand-in: `.eml` files dropped
into a folder are taken in and moved aside, which is enough to run polling end
to end on a laptop.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class MailboxMessage:
    key: str  # the mailbox's own name for the message
    raw: bytes  # the message as RFC 822 bytes, attachments included


class Mailbox(Protocol):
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
    """A Microsoft 365 shared mailbox through Microsoft Graph. Not built yet.

    What is left (milestone 8, when a tenant and mailbox exist):

    - sign in with a managed identity (or client credentials) holding Mail.ReadWrite
      on the one submissions mailbox, restricted by an application access policy;
    - fetch: list unread messages in the inbox folder (delta query, so nothing is
      missed between polls) and download each as MIME with ``/messages/{id}/$value``,
      which gives the same bytes an uploaded .eml has;
    - acknowledge: mark the message read and move it to a "Processed" folder;
    - a change-notification subscription can later replace the polling loop.

    Nothing downstream changes: `app.intake.poll` only sees the `Mailbox` interface.
    """

    def __init__(self, mailbox_address: str) -> None:
        self._mailbox_address = mailbox_address

    def fetch(self) -> Iterator[MailboxMessage]:
        raise NotImplementedError("Microsoft Graph polling is not built yet (milestone 8)")

    def acknowledge(self, message: MailboxMessage) -> None:
        raise NotImplementedError("Microsoft Graph polling is not built yet (milestone 8)")
