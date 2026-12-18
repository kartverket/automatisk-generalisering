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


def test_upload_replaces_an_existing_location(
    archive_adapter: ArchiveAdapter, tmp_path: Path
) -> None:
    source = tmp_path / "source" / "manifest.json"
    source.parent.mkdir()
    source.write_text("first version", encoding="utf-8")
    restored = tmp_path / "restored" / "manifest.json"
    location = archive_adapter.location("manifest.json")
    archive_adapter.client.upload(local_path=str(source), location=location)

    source.write_text("replacement", encoding="utf-8")
    archive_adapter.client.upload(local_path=str(source), location=location)
    archive_adapter.client.download(location=location, local_path=str(restored))

    assert restored.read_text(encoding="utf-8") == "replacement"


@pytest.mark.parametrize("download_directory", [False, True], ids=["file", "directory"])
def test_download_replaces_an_existing_local_path_of_the_other_kind(
    archive_adapter: ArchiveAdapter,
    tmp_path: Path,
    download_directory: bool,
) -> None:
    location = archive_adapter.location("transfer")
    source = (
        directory_tree(tmp_path / "source")
        if download_directory
        else (tmp_path / "source" / "transfer")
    )
    if download_directory:
        source.parent.mkdir(parents=True, exist_ok=True)
    else:
        source.parent.mkdir(parents=True)
        source.write_text("file contents", encoding="utf-8")
    archive_adapter.client.upload(local_path=str(source), location=location)

    target = tmp_path / "restored" / "transfer"
    target.parent.mkdir(parents=True)
    if download_directory:
        target.write_text("stale file", encoding="utf-8")
    else:
        (target / "stale").mkdir(parents=True)
        (target / "stale" / "file").write_text("stale", encoding="utf-8")

    archive_adapter.client.download(location=location, local_path=str(target))

    if download_directory:
        assert target.is_dir()
        assert listing(target) == {"nested", "nested/feature", "table"}
    else:
        assert target.is_file()
        assert target.read_text(encoding="utf-8") == "file contents"


def test_uploading_a_missing_local_path_is_a_contract_error(
    archive_adapter: ArchiveAdapter, tmp_path: Path
) -> None:
    source = tmp_path / "missing"

    with pytest.raises(PortContractError) as caught:
        archive_adapter.client.upload(
            local_path=str(source), location=archive_adapter.location("missing")
        )

    assert caught.value.context.handle == str(source)


def test_downloading_a_missing_location_is_a_contract_error(
    archive_adapter: ArchiveAdapter, tmp_path: Path
) -> None:
    location = archive_adapter.location("missing")

    with pytest.raises(PortContractError) as caught:
        archive_adapter.client.download(
            location=location, local_path=str(tmp_path / "restored")
        )

    assert caught.value.context.handle == location


def test_other_clients_location_form_is_a_contract_error(
    archive_adapter: ArchiveAdapter, tmp_path: Path
) -> None:
    source = tmp_path / "source"
    source.write_text("data", encoding="utf-8")
    location = archive_adapter.foreign_location("object")

    with pytest.raises(PortContractError) as upload_error:
        archive_adapter.client.upload(local_path=str(source), location=location)
    with pytest.raises(PortContractError) as download_error:
        archive_adapter.client.download(
            location=location, local_path=str(tmp_path / "restored")
        )

    assert upload_error.value.context.handle == location
    assert download_error.value.context.handle == location


@pytest.mark.parametrize("method", ["upload", "download"])
def test_storage_failure_preserves_cause(
    archive_adapter: ArchiveAdapter, tmp_path: Path, method: str
) -> None:
    source = tmp_path / "source" / "manifest.json"
    source.parent.mkdir()
    source.write_text("data", encoding="utf-8")
    location = archive_adapter.location("manifest.json")
    if method == "download":
        archive_adapter.client.upload(local_path=str(source), location=location)

    failure = OSError("disk full")
    if method == "upload":
        archive_adapter.fail_upload(failure)
    else:
        archive_adapter.fail_download(failure)

    with pytest.raises(StorageError) as caught:
        if method == "upload":
            archive_adapter.client.upload(local_path=str(source), location=location)
        else:
            archive_adapter.client.download(
                location=location, local_path=str(tmp_path / "restored")
            )

    assert caught.value.__cause__ is failure
    assert caught.value.context.method == method
    assert caught.value.context.tool is not None
    assert caught.value.context.tool_messages == ("disk full",)
