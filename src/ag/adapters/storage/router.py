"""`StorageRouter`: routes finished archive locations to their storage adapters."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ag.adapters.storage.filesystem import FilesystemArchiveClient
from ag.adapters.storage.s3 import S3_SCHEME
from ag.core.errors import fill_context
from ag.core.types import Location
from ag.ports.archive import ArchiveClient
from ag.ports.errors import StorageError


class StorageRouter:
    """Routes S3 locations to the object store and all others to the filesystem."""

    def __init__(self, *, s3: ArchiveClient | None = None) -> None:
        self._s3 = s3
        self._filesystem = FilesystemArchiveClient()

    def upload(self, *, local_path: str, location: Location) -> None:
        """Uploads through the adapter selected by `location`."""
        self._client_for(location, method="upload").upload(
            local_path=local_path, location=location
        )

    def download(self, *, location: Location, local_path: str) -> None:
        """Downloads through the adapter selected by `location`."""
        self._client_for(location, method="download").download(
            location=location, local_path=local_path
        )

    def _client_for(self, location: Location, *, method: str) -> ArchiveClient:
        if not location.startswith(S3_SCHEME):
            return self._filesystem
        if self._s3 is None:
            error = StorageError(
                "The S3 location requires object-store settings at composition."
            )
            fill_context(
                error,
                method=method,
                tool="object-store configuration",
                tool_messages="No object-store settings were supplied.",
            )
            raise error
        return self._s3


if TYPE_CHECKING:
    _conformance: ArchiveClient = StorageRouter()
