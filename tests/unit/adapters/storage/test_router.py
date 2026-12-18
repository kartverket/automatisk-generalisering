"""`StorageRouter`: location schemes select the explicitly composed archive client."""

from __future__ import annotations

import pytest

from ag.adapters.storage.router import StorageRouter
from ag.core.types import Location
from ag.ports.errors import StorageError


class RecordingArchiveClient:
    """Records archive requests without accessing a filesystem or object store."""

    def __init__(self) -> None:
        self.uploads: list[tuple[str, Location]] = []
        self.downloads: list[tuple[Location, str]] = []

    def upload(self, *, local_path: str, location: Location) -> None:
        self.uploads.append((local_path, location))

    def download(self, *, location: Location, local_path: str) -> None:
        self.downloads.append((location, local_path))


@pytest.mark.parametrize(
    "location",
    [
        "/archive/output",
        "/archive/output/",
        "s3:/bucket/output",
        "S3://bucket/output",
    ],
)
def test_non_s3_locations_use_the_composed_filesystem_client(
    location: Location,
) -> None:
    filesystem = RecordingArchiveClient()
    s3 = RecordingArchiveClient()
    router = StorageRouter(filesystem=filesystem, s3=s3)

    router.upload(local_path="/tmp/input", location=location)
    router.download(location=location, local_path="/tmp/output")

    assert filesystem.uploads == [("/tmp/input", location)]
    assert filesystem.downloads == [(location, "/tmp/output")]
    assert s3.uploads == []
    assert s3.downloads == []


@pytest.mark.parametrize("location", ["s3://bucket/output", "s3://bucket/"])
def test_s3_locations_use_the_composed_s3_client(location: Location) -> None:
    filesystem = RecordingArchiveClient()
    s3 = RecordingArchiveClient()
    router = StorageRouter(filesystem=filesystem, s3=s3)

    router.upload(local_path="/tmp/input", location=location)
    router.download(location=location, local_path="/tmp/output")

    assert s3.uploads == [("/tmp/input", location)]
    assert s3.downloads == [(location, "/tmp/output")]
    assert filesystem.uploads == []
    assert filesystem.downloads == []


def test_s3_locations_without_a_composed_client_raise_the_guard_error() -> None:
    router = StorageRouter(filesystem=RecordingArchiveClient())

    with pytest.raises(StorageError, match="requires object-store settings"):
        router.upload(local_path="/tmp/input", location="s3://bucket/output")
    with pytest.raises(StorageError, match="requires object-store settings"):
        router.download(location="s3://bucket/input", local_path="/tmp/output")
