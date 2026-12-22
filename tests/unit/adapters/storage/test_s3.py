"""`S3ArchiveClient`: object transfers, directory packing and translated failures."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from minio.error import MinioException, S3Error
from urllib3.response import HTTPResponse

import ag.adapters.storage.s3 as s3
from ag.adapters.storage.s3 import S3ArchiveClient
from ag.ports.errors import PortContractError, StorageError
from tests.support.fake_minio import FakeMinio


@pytest.fixture
def fake_minio() -> FakeMinio:
    return FakeMinio()


@pytest.fixture
def archive_client(fake_minio: FakeMinio) -> S3ArchiveClient:
    return S3ArchiveClient(store=fake_minio)


def test_location_is_split_into_bucket_and_key(
    archive_client: S3ArchiveClient, fake_minio: FakeMinio, tmp_path: Path
) -> None:
    source = tmp_path / "manifest.json"
    source.write_text("data", encoding="utf-8")
    location = "s3://products/run/manifest.json"

    archive_client.upload(local_path=str(source), location=location)
    archive_client.download(location=location, local_path=str(tmp_path / "restored"))

    assert fake_minio.upload_calls == [("products", "run/manifest.json")]
    assert fake_minio.download_calls == [("products", "run/manifest.json")]


def test_zip_file_upload_downloads_as_a_directory(
    archive_client: S3ArchiveClient, fake_minio: FakeMinio, tmp_path: Path
) -> None:
    source = tmp_path / "report.xlsx"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("workbook.xml", "workbook data")
    downloaded = tmp_path / "restore" / "report.xlsx"

    archive_client.upload(
        local_path=str(source), location="s3://products/run/report.xlsx"
    )
    archive_client.download(
        location="s3://products/run/report.xlsx", local_path=str(downloaded)
    )

    assert downloaded.is_dir()
    assert (downloaded / "workbook.xml").read_text(encoding="utf-8") == "workbook data"
    assert fake_minio.objects[("products", "run/report.xlsx")] == source.read_bytes()


def test_download_extracts_root_level_geodatabase_entries(
    archive_client: S3ArchiveClient, fake_minio: FakeMinio, tmp_path: Path
) -> None:
    source = tmp_path / "roads.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("a00000001.gdbtable", "table data")
        archive.writestr("a00000001.gdbtablx", "index data")
    fake_minio.objects[("products", "run/roads.gdb")] = source.read_bytes()
    target = tmp_path / "restore" / "roads.gdb"

    archive_client.download(
        location="s3://products/run/roads.gdb", local_path=str(target)
    )

    assert {path.name for path in target.iterdir()} == {
        "a00000001.gdbtable",
        "a00000001.gdbtablx",
    }
    assert (target / "a00000001.gdbtable").read_text(encoding="utf-8") == "table data"


def test_directory_upload_packs_one_zip_object(
    archive_client: S3ArchiveClient, fake_minio: FakeMinio, tmp_path: Path
) -> None:
    source = tmp_path / "scratch" / "database.gdb"
    (source / "nested").mkdir(parents=True)
    (source / "nested" / "feature").write_text("feature data", encoding="utf-8")
    (source / "table").write_text("table data", encoding="utf-8")

    archive_client.upload(
        local_path=str(source), location="s3://products/run/database.gdb"
    )

    packed = fake_minio.objects[("products", "run/database.gdb")]
    archive = tmp_path / "packed.zip"
    archive.write_bytes(packed)
    assert zipfile.is_zipfile(archive)
    with zipfile.ZipFile(archive) as zipped:
        assert set(zipped.namelist()) == {"nested/", "nested/feature", "table"}


@pytest.mark.parametrize(
    "location",
    [
        "s3://",
        "s3:///object",
        "s3://products",
        "s3://products/",
    ],
)
def test_invalid_locations_are_rejected_before_storage_calls(
    archive_client: S3ArchiveClient,
    fake_minio: FakeMinio,
    tmp_path: Path,
    location: str,
) -> None:
    source = tmp_path / "source"
    source.write_text("data", encoding="utf-8")

    with pytest.raises(PortContractError) as upload_error:
        archive_client.upload(local_path=str(source), location=location)
    with pytest.raises(PortContractError) as download_error:
        archive_client.download(location=location, local_path=str(tmp_path / "target"))

    assert upload_error.value.context.handle == location
    assert download_error.value.context.handle == location
    assert fake_minio.upload_calls == []
    assert fake_minio.download_calls == []


def test_downloading_a_missing_object_is_a_contract_error(
    archive_client: S3ArchiveClient, fake_minio: FakeMinio, tmp_path: Path
) -> None:
    location = "s3://products/run/missing"

    with pytest.raises(PortContractError) as caught:
        archive_client.download(location=location, local_path=str(tmp_path / "target"))

    assert caught.value.context.handle == location
    assert isinstance(caught.value.__cause__, S3Error)
    assert caught.value.__cause__.code == "NoSuchKey"


@pytest.mark.parametrize(
    ("operation", "expected_method", "expected_tool"),
    [
        ("upload", "upload", "fput_object"),
        ("download", "download", "fget_object"),
    ],
)
def test_object_store_failures_are_translated_with_context(
    archive_client: S3ArchiveClient,
    fake_minio: FakeMinio,
    tmp_path: Path,
    operation: str,
    expected_method: str,
    expected_tool: str,
) -> None:
    failure = MinioException("service unavailable")
    source = tmp_path / "source"
    source.write_text("data", encoding="utf-8")

    if operation == "upload":
        fake_minio.upload_error = failure
        call = lambda: archive_client.upload(
            local_path=str(source), location="s3://products/run/object"
        )
    else:
        fake_minio.download_error = failure
        call = lambda: archive_client.download(
            location="s3://products/run/object", local_path=str(tmp_path / "target")
        )

    with pytest.raises(StorageError) as caught:
        call()

    assert caught.value.__cause__ is failure
    assert caught.value.context.method == expected_method
    assert caught.value.context.tool == expected_tool
    assert caught.value.context.tool_messages == ("service unavailable",)


def test_other_s3_errors_are_storage_errors(
    archive_client: S3ArchiveClient, fake_minio: FakeMinio, tmp_path: Path
) -> None:
    failure = S3Error(
        response=HTTPResponse(),
        code="AccessDenied",
        message="Access denied.",
        resource="/products/run/object",
        request_id="",
        host_id="",
    )
    fake_minio.download_error = failure

    with pytest.raises(StorageError) as caught:
        archive_client.download(
            location="s3://products/run/object", local_path=str(tmp_path / "target")
        )

    assert caught.value.__cause__ is failure
    assert caught.value.context.method == "download"
    assert caught.value.context.tool == "fget_object"


def test_local_archive_failure_is_translated(
    archive_client: S3ArchiveClient,
    fake_minio: FakeMinio,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    source = tmp_path / "scratch" / "database.gdb"
    source.mkdir(parents=True)
    (source / "table").write_text("table data", encoding="utf-8")
    failure = OSError("disk full")

    def fail_to_archive(*args: object, **kwargs: object) -> str:
        raise failure

    monkeypatch.setattr(s3.shutil, "make_archive", fail_to_archive)

    with pytest.raises(StorageError) as caught:
        archive_client.upload(
            local_path=str(source), location="s3://products/run/database.gdb"
        )

    assert caught.value.__cause__ is failure
    assert caught.value.context.method == "upload"
    assert caught.value.context.tool == "make_archive"
    assert caught.value.context.tool_messages == ("disk full",)
    assert fake_minio.upload_calls == []


@pytest.mark.parametrize(
    ("operation", "expected_tool"),
    [
        ("extracted_mkdir", "mkdir"),
        ("remove_target", "prepare_destination"),
        ("destination_mkdir", "prepare_destination"),
    ],
)
def test_local_destination_failures_are_translated(
    archive_client: S3ArchiveClient,
    fake_minio: FakeMinio,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    operation: str,
    expected_tool: str,
) -> None:
    if operation == "extracted_mkdir":
        archive = tmp_path / "archive.zip"
        with zipfile.ZipFile(archive, "w") as zipped:
            zipped.writestr("table", "table data")
        fake_minio.objects[("products", "run/object")] = archive.read_bytes()
    else:
        fake_minio.objects[("products", "run/object")] = b"data"
    target = tmp_path / "restore" / "object"
    failure = OSError("disk unavailable")

    if operation == "remove_target":

        def fail_remove(_path: Path) -> None:
            raise failure

        monkeypatch.setattr(s3, "_remove_local", fail_remove)
    else:
        original_mkdir = Path.mkdir

        def fail_mkdir(
            path: Path,
            mode: int = 0o777,
            parents: bool = False,
            exist_ok: bool = False,
        ) -> None:
            is_extraction = operation == "extracted_mkdir" and path.name == "directory"
            is_destination = operation == "destination_mkdir" and path == target.parent
            if is_extraction or is_destination:
                raise failure
            original_mkdir(path, mode=mode, parents=parents, exist_ok=exist_ok)

        monkeypatch.setattr(Path, "mkdir", fail_mkdir)

    with pytest.raises(StorageError) as caught:
        archive_client.download(
            location="s3://products/run/object", local_path=str(target)
        )

    assert caught.value.__cause__ is failure
    assert caught.value.context.method == "download"
    assert caught.value.context.tool == expected_tool
    assert caught.value.context.tool_messages == ("disk unavailable",)


def test_corrupt_archive_failure_is_reported_as_unpacking(
    archive_client: S3ArchiveClient, fake_minio: FakeMinio, tmp_path: Path
) -> None:
    archive = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("table", "table data")
    damaged = bytearray(archive.read_bytes())
    damaged[damaged.index(b"table data")] ^= 0xFF
    fake_minio.objects[("products", "run/database.gdb")] = bytes(damaged)

    with pytest.raises(StorageError) as caught:
        archive_client.download(
            location="s3://products/run/database.gdb",
            local_path=str(tmp_path / "restore"),
        )

    assert caught.value.context.method == "download"
    assert caught.value.context.tool == "unpack_archive"
