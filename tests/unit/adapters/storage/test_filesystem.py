"""`FilesystemArchiveClient`: files and trees copied both ways, an existing destination
replaced, a location with a URL scheme refused before anything is created, a missing
source refused.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from ag.adapters.storage import filesystem
from ag.adapters.storage.filesystem import FilesystemArchiveClient
from ag.ports.errors import PortContractError, StorageError


def tree(root: Path) -> Path:
    (root / "a.gdb" / "inner").mkdir(parents=True)
    (root / "a.gdb" / "inner" / "x").write_text("x", encoding="utf-8")
    (root / "a.gdb" / "y").write_text("y", encoding="utf-8")
    return root / "a.gdb"


def listing(root: Path) -> set[str]:
    """Relative paths with the forward slash on every platform."""
    return {path.relative_to(root).as_posix() for path in root.rglob("*")}


def test_a_file_uploads_into_a_made_parent_and_downloads_back(tmp_path: Path) -> None:
    source = tmp_path / "manifest.json"
    source.write_text("{}", encoding="utf-8")
    location = str(tmp_path / "dump" / "deep" / "manifest.json")
    client = FilesystemArchiveClient()

    client.upload(local_path=str(source), location=location)
    client.download(location=location, local_path=str(tmp_path / "back.json"))

    assert Path(location).read_text(encoding="utf-8") == "{}"
    assert (tmp_path / "back.json").read_text(encoding="utf-8") == "{}"


def test_a_directory_tree_uploads_as_a_tree(tmp_path: Path) -> None:
    source = tree(tmp_path / "scratch")
    target = tmp_path / "dump" / "a.gdb"

    FilesystemArchiveClient().upload(local_path=str(source), location=str(target))

    assert listing(target) == listing(source)
    assert listing(source) == {"inner", "inner/x", "y"}


def test_an_existing_destination_is_replaced_not_merged(tmp_path: Path) -> None:
    source = tree(tmp_path / "scratch")
    target = tmp_path / "dump" / "a.gdb"
    (target / "inner").mkdir(parents=True)
    (target / "inner" / "stale").write_text("old", encoding="utf-8")
    (tmp_path / "dump" / "file").write_text("old", encoding="utf-8")

    client = FilesystemArchiveClient()
    client.upload(local_path=str(source), location=str(target))
    client.upload(
        local_path=str(source / "y"), location=str(tmp_path / "dump" / "file")
    )
    client.upload(local_path=str(source), location=str(tmp_path / "dump" / "file"))

    assert listing(target) == listing(source)
    assert listing(tmp_path / "dump" / "file") == listing(source)


@pytest.mark.parametrize("location", ["s3://bucket/run", "gs://bucket/run", "S3://x"])
def test_a_location_with_a_url_scheme_is_refused_before_anything_is_made(
    tmp_path: Path, location: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "f"
    source.write_text("f", encoding="utf-8")

    with pytest.raises(PortContractError, match="URL scheme"):
        FilesystemArchiveClient().upload(local_path=str(source), location=location)
    with pytest.raises(PortContractError, match="URL scheme"):
        FilesystemArchiveClient().download(
            location=location, local_path=str(tmp_path / "g")
        )

    assert sorted(path.name for path in tmp_path.iterdir()) == ["f"]


def test_a_missing_source_is_refused(tmp_path: Path) -> None:
    with pytest.raises(PortContractError, match="nothing is at"):
        FilesystemArchiveClient().upload(
            local_path=str(tmp_path / "absent"), location=str(tmp_path / "t")
        )

    assert not (tmp_path / "t").exists()


@pytest.mark.parametrize("method", ["upload", "download"])
@pytest.mark.parametrize(
    ("is_directory", "error_type", "message"),
    [
        (False, OSError, "disk full"),
        (True, shutil.Error, "copy failed"),
    ],
)
def test_copy_errors_are_reported_as_storage_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    is_directory: bool,
    error_type: type[OSError],
    message: str,
) -> None:
    source = tmp_path / "source"
    if is_directory:
        source.mkdir()
    else:
        source.write_text("data", encoding="utf-8")
    target = tmp_path / "destination"
    failure = error_type(message)

    def fail_copy(_source: str, _target: str, **_kwargs: object) -> str:
        raise failure

    copy_function = "copytree" if is_directory else "copy2"
    monkeypatch.setattr(filesystem.shutil, copy_function, fail_copy)
    client = FilesystemArchiveClient()

    with pytest.raises(StorageError) as caught:
        if method == "upload":
            client.upload(local_path=str(source), location=str(target))
        else:
            client.download(location=str(source), local_path=str(target))

    assert caught.value.__cause__ is failure
    assert caught.value.context.method == method
    assert caught.value.context.tool == "copy"
    assert caught.value.context.tool_messages == (message,)


@pytest.mark.parametrize("operation", ["remove_target", "make_parent"])
def test_local_destination_preparation_errors_are_storage_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    source = tmp_path / "source"
    source.write_text("data", encoding="utf-8")
    target = tmp_path / "missing-parent" / "destination"
    failure = OSError("disk unavailable")

    if operation == "remove_target":

        def fail_remove(_path: str) -> None:
            raise failure

        monkeypatch.setattr(filesystem, "_remove", fail_remove)
    else:

        def fail_makedirs(_path: str, **_kwargs: object) -> None:
            raise failure

        monkeypatch.setattr(filesystem.os, "makedirs", fail_makedirs)

    with pytest.raises(StorageError) as caught:
        FilesystemArchiveClient().upload(local_path=str(source), location=str(target))

    assert caught.value.__cause__ is failure
    assert caught.value.context.method == "upload"
    assert caught.value.context.tool == "copy"
    assert caught.value.context.tool_messages == ("disk unavailable",)
