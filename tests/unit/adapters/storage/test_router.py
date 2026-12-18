"""`StorageRouter`: location schemes select the explicitly composed archive client."""

from __future__ import annotations

from ag.adapters.storage.router import StorageRouter
from ag.core.types import Location


class RecordingArchiveClient:
    """Records archive requests without accessing a filesystem or object store."""

    def __init__(self) -> None:
        self.uploads: list[tuple[str, Location]] = []
        self.downloads: list[tuple[Location, str]] = []

    def upload(self, *, local_path: str, location: Location) -> None:
        self.uploads.append((local_path, location))

    def download(self, *, location: Location, local_path: str) -> None:
        self.downloads.append((location, local_path))


def test_non_s3_locations_use_the_composed_filesystem_client() -> None:
    filesystem = RecordingArchiveClient()
    s3 = RecordingArchiveClient()
    router = StorageRouter(filesystem=filesystem, s3=s3)

    router.upload(local_path="/tmp/input", location="/archive/output")
    router.download(location="/archive/input", local_path="/tmp/output")

    assert filesystem.uploads == [("/tmp/input", "/archive/output")]
    assert filesystem.downloads == [("/archive/input", "/tmp/output")]
    assert s3.uploads == []
    assert s3.downloads == []


def test_s3_locations_use_the_composed_s3_client() -> None:
    filesystem = RecordingArchiveClient()
    s3 = RecordingArchiveClient()
    router = StorageRouter(filesystem=filesystem, s3=s3)

    router.upload(local_path="/tmp/input", location="s3://bucket/output")
    router.download(location="s3://bucket/input", local_path="/tmp/output")

    assert s3.uploads == [("/tmp/input", "s3://bucket/output")]
    assert s3.downloads == [("s3://bucket/input", "/tmp/output")]
    assert filesystem.uploads == []
    assert filesystem.downloads == []
