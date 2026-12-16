"""Unity Catalog Files v2 on a dedicated volume, one installation per pair."""

import re
from typing import Literal
from urllib.parse import quote
from uuid import UUID

import httpx

from app.databricks.workspace import Workspace
from app.installation.base import Refused

CLAIM = "installation.id"
COMPLETE = "installation.complete"


def checked(response: httpx.Response) -> httpx.Response:
    if not response.is_success:
        raise Refused("Check access and the selected volume.")
    return response


def component(name: str) -> bool:
    return bool(re.fullmatch(r"[\w.-]+", name)) and name not in (".", "..")


class Volume:
    def __init__(self, workspace: Workspace):
        self.ws = workspace
        t = workspace.target
        self.root = t.volume
        self.org = str(t.organisation)
        self.marker = "\n".join(
            (self.org, t.workspace, t.endpoint, t.database, t.volume, str(t.volume_id))
        ).encode()

    def _key(self, key: str) -> str:
        parts = key.split("/")
        if len(parts) < 3 or parts[0] != self.org or not all(map(component, parts)):
            raise Refused("Invalid original file key.")
        self._registered()
        return key

    def _url(self, key: str, *, directory: bool = False) -> str:
        kind = "directories" if directory else "files"
        return "/api/2.0/fs/" + kind + self.root + ("/" + quote(key) if key else "")

    def get(self, key: str) -> bytes:
        return checked(self.ws.request("GET", self._url(self._key(key)))).content

    def _create(self, key: str, data: bytes) -> None:
        path = self._url(key)
        result = self.ws.request("PUT", path, params={"overwrite": "false"}, content=data)
        if result.status_code == 409:
            if checked(self.ws.request("GET", path)).content != data:
                raise Refused("An original already exists with different content.")
        else:
            checked(result)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        parent = self._key(key).rsplit("/", 1)[0]
        checked(self.ws.request("PUT", self._url(parent, directory=True)))
        self._create(key, data)

    def delete(self, key: str) -> None:
        path = self._url(self._key(key))
        result = self.ws.request("DELETE", path)
        if result.status_code != 404:
            checked(result)
        if self.ws.request("GET", path).status_code != 404:
            raise Refused("Could not verify removal of the original.")

    def _list(self, folder: str) -> list[tuple[str, bool]]:
        entries = []
        seen: set[str] = set()
        params: dict[str, str] = {}
        while True:
            result = self.ws.request("GET", self._url(folder, directory=True), params=params)
            if folder and result.status_code == 404 and not seen:
                return []
            body = checked(result).json()
            for item in body.get("contents", []):
                name = item["name"]
                key = folder + "/" + name if folder else name
                if (
                    not component(name)
                    or item["path"].rstrip("/") != self.root + "/" + key
                    or type(item.get("is_directory", False)) is not bool
                ):
                    raise Refused("Unexpected directory entry.")
                entries.append((key, item.get("is_directory", False)))
            token = body.get("next_page_token")
            if not token:
                return entries
            if token in seen or len(seen) >= 1000:
                raise Refused("Volume listing incomplete.")
            seen.add(token)
            params = {"page_token": token}

    def files(self) -> set[str]:
        """List every object before reopening a stopped pair, including unreferenced files."""
        self._registered()
        files = set()
        todo = [""]
        seen = set()
        while todo:
            folder = todo.pop()
            for key, directory in self._list(folder):
                if key in seen or key.count("/") > 16:
                    raise Refused("Ambiguous directory inventory.")
                seen.add(key)
                if directory:
                    todo.append(key)
                elif key not in (CLAIM, COMPLETE):
                    files.add(key)
        return files

    def delete_prefix(self, prefix: str) -> None:
        parts = prefix.split("/")
        if (
            len(parts) != 4
            or parts[:2] != [self.org, "emails"]
            or parts[3]
            or not re.fullmatch("[0-9a-f-]{36}", parts[2])
            or str(UUID(parts[2])) != parts[2]
        ):
            raise Refused("Expected one email folder.")

        # Finish each listing before deletion, so the next page cannot shift.
        def remove(folder: str, depth: int) -> None:
            if depth > 16:
                raise Refused("Unexpected nested folders.")
            for key, is_dir in self._list(folder):
                if is_dir:
                    remove(key, depth + 1)
                else:
                    self.delete(key)
            result = self.ws.request("DELETE", self._url(folder, directory=True))
            if result.status_code != 404:
                checked(result)

        self._registered()
        remove(prefix[:-1], 0)
        if self._list(prefix[:-1]):
            raise Refused("The email folder still contains objects.")

    def _registered(self) -> None:
        name = self.root.removeprefix("/Volumes/").replace("/", ".")
        info = checked(self.ws.request("GET", "/api/2.1/unity-catalog/volumes/" + name)).json()
        if info["full_name"] != name or info["volume_id"] != str(self.ws.target.volume_id):
            raise Refused("Check the registered volume identity.")

    def state(self) -> Literal["empty", "pending", "complete"]:
        self._registered()
        for marker in (CLAIM, COMPLETE):
            result = self.ws.request("GET", self._url(marker))
            if result.status_code == 404:
                names = self._list("")
                if marker == CLAIM and not names:
                    return "empty"
                if marker == COMPLETE and names == [(CLAIM, False)]:
                    return "pending"
                raise Refused("Unrecognised volume. Check the paired backup.")
            if checked(result).content != self.marker:
                raise Refused("Wrong installation volume.")
        return "complete"

    def reserve(self) -> None:
        self._registered()
        self._create(CLAIM, self.marker)

    def finish(self) -> None:
        self._registered()
        self._create(COMPLETE, self.marker)
