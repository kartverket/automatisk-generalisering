"""Shared `ArchiveClient` cases, run over each storage adapter."""

from __future__ import annotations

from pathlib import Path

import pytest

from ag.ports.errors import PortContractError, StorageError
from tests.conformance.conftest import ArchiveAdapter


def directory_tree(root: Path) -> Path:
    (root / "database.gdb" / "nested").mkdir(parents=True)
    (root / "database.gdb" / "nested" / "feature").write_text(
        "feature data", encoding="utf-8"
    )
    (root / "database.gdb" / "table").write_text("table data", encoding="utf-8")
    return root / "database.gdb"


def listing(root: Path) -> set[str]:
    return {path.relative_to(root).as_posix() for path in root.rglob("*")}


def test_file_transfer_preserves_contents(
    archive_adapter: ArchiveAdapter, tmp_path: Path
) -> None:
    source = tmp_path / "source" / "manifest.json"
    source.parent.mkdir()
    source.write_bytes(b'{"version": 1}')
    restored = tmp_path / "restored" / "manifest.json"
    location = archive_adapter.location("manifest.json")

    archive_adapter.client.upload(local_path=str(source), location=location)
    archive_adapter.client.download(location=location, local_path=str(restored))

    assert restored.read_bytes() == b'{"version": 1}'


def test_directory_transfer_preserves_tree(
    archive_adapter: ArchiveAdapter, tmp_path: Path
) -> None:
    source = directory_tree(tmp_path / "source")
    restored = tmp_path / "restored" / "database.gdb"
    location = archive_adapter.location("database.gdb")

    archive_adapter.client.upload(local_path=str(source), location=location)
    archive_adapter.client.download(location=location, local_path=str(restored))

    assert listing(restored) == listing(source)
    assert listing(restored) == {"nested", "nested/feature", "table"}


def test_downloading_a_missing_location_is_a_contract_error(
    archive_adapter: ArchiveAdapter, tmp_path: Path
) -> None:
    location = archive_adapter.location("missing")

    with pytest.raises(PortContractError) as caught:
        archive_adapter.client.download(
            location=location, local_path=str(tmp_path / "restored")
        )

    assert caught.value.context.handle == location


def test_upload_storage_failure_preserves_cause(
    archive_adapter: ArchiveAdapter, tmp_path: Path
) -> None:
    source = tmp_path / "source" / "manifest.json"
    source.parent.mkdir()
    source.write_text("data", encoding="utf-8")
    location = archive_adapter.location("manifest.json")
    failure = OSError("disk full")
    archive_adapter.fail_upload(failure)

    with pytest.raises(StorageError) as caught:
        archive_adapter.client.upload(local_path=str(source), location=location)

    assert caught.value.__cause__ is failure
    assert caught.value.context.method == "upload"
    assert caught.value.context.tool is not None
    assert caught.value.context.tool_messages == ("disk full",)
