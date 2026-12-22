"""`S3ArchiveClient`: `ArchiveClient` over an S3-compatible service through MinIO.

What: a location is `s3://<bucket>/<key>`; files occupy one object and directories are
packed into one object.

How: upload stores files directly and packs directory contents into a ZIP object.
Download extracts ZIP objects into directories and writes every other object as a file.
Consequently, a file whose contents are ZIP-format (such as `.zip` or `.xlsx`) cannot
be transferred as a file: it downloads as a directory.

Why: the supplied location is complete, and its bucket is part of the location rather
than adapter configuration (ADR-0021 ST-D26).
"""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from minio import Minio
from minio.error import MinioException, S3Error

from ag.core.errors import ErrorContext, fill_context
from ag.core.types import Location
from ag.ports.errors import PortContractError, StorageError

S3_SCHEME = "s3://"
"""The scheme that routes a location to the object store."""


class ObjectStore(Protocol):
    """The object-transfer methods used by the S3 archive adapter."""

    def fput_object(
        self, bucket_name: str, object_name: str, file_path: str
    ) -> object: ...

    def fget_object(
        self, bucket_name: str, object_name: str, file_path: str
    ) -> object: ...


class S3ArchiveClient:
    """Moves files and directory trees to and from an S3-compatible object store."""

    def __init__(self, *, store: ObjectStore) -> None:
        """Initializes the archive client with an object store."""
        self.store = store

    def upload(self, *, local_path: str, location: Location) -> None:
        """Uploads a file directly or packs a directory into one object."""
        method = "upload"
        bucket, object_name = _bucket_and_object(location)
        source = Path(local_path)
        if not source.exists():
            raise PortContractError(
                f"nothing is at {local_path!r}; an upload needs a file or directory.",
                context=ErrorContext(handle=local_path),
            )

        if source.is_dir():
            with tempfile.TemporaryDirectory() as temporary_directory:
                archive_path = self._make_archive(
                    base_name=str(Path(temporary_directory) / "directory"),
                    format="zip",
                    root_dir=str(source),
                    method=method,
                )
                self._upload_object(
                    bucket=bucket,
                    object_name=object_name,
                    local_path=archive_path,
                    method=method,
                )
        else:
            self._upload_object(
                bucket=bucket,
                object_name=object_name,
                local_path=local_path,
                method=method,
            )

    def download(self, *, location: Location, local_path: str) -> None:
        """Downloads one object and unpacks it when the object is a ZIP archive."""
        method = "download"
        bucket, object_name = _bucket_and_object(location)

        with tempfile.TemporaryDirectory() as temporary_directory:
            downloaded = Path(temporary_directory) / "object"
            self._download_object(
                bucket=bucket,
                object_name=object_name,
                location=location,
                local_path=str(downloaded),
                method="download",
            )
            target = Path(local_path)
            if zipfile.is_zipfile(downloaded):
                extracted = Path(temporary_directory) / "directory"
                try:
                    extracted.mkdir()
                except OSError as error:
                    raise _storage_error(
                        method=method, tool="mkdir", error=error
                    ) from error
                self._unpack_archive(
                    filename=str(downloaded),
                    extract_dir=str(extracted),
                    format="zip",
                    method="download",
                )
                self._remove_and_move(extracted, target, method=method)
            else:
                self._remove_and_move(downloaded, target, method=method)

    def _upload_object(
        self, *, bucket: str, object_name: str, local_path: str, method: str
    ) -> None:
        try:
            self.store.fput_object(
                bucket_name=bucket,
                object_name=object_name,
                file_path=local_path,
            )
        except (MinioException, OSError) as error:
            raise _storage_error(
                method=method, tool="fput_object", error=error
            ) from error

    def _download_object(
        self,
        *,
        bucket: str,
        object_name: str,
        location: Location,
        local_path: str,
        method: str,
    ) -> None:
        try:
            self.store.fget_object(
                bucket_name=bucket,
                object_name=object_name,
                file_path=local_path,
            )
        except S3Error as error:
            if error.code == "NoSuchKey":
                raise PortContractError(
                    f"nothing is at {location!r}; a download needs an object there.",
                    context=ErrorContext(handle=location),
                ) from error
            raise _storage_error(
                method=method, tool="fget_object", error=error
            ) from error
        except (MinioException, OSError) as error:
            raise _storage_error(
                method=method, tool="fget_object", error=error
            ) from error

    def _make_archive(
        self, *, base_name: str, format: str, root_dir: str, method: str
    ) -> str:
        try:
            return shutil.make_archive(base_name, format, root_dir)
        except OSError as error:
            raise _storage_error(
                method=method, tool="make_archive", error=error
            ) from error

    def _unpack_archive(
        self, *, filename: str, extract_dir: str, format: str, method: str
    ) -> None:
        try:
            shutil.unpack_archive(filename, extract_dir, format)
        except (OSError, zipfile.BadZipFile) as error:
            raise _storage_error(
                method=method, tool="unpack_archive", error=error
            ) from error

    def _remove_and_move(self, src: Path, dst: Path, method: str) -> None:
        try:
            _remove_local(dst)
            dst.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise _storage_error(
                method=method, tool="prepare_destination", error=error
            ) from error
        try:
            shutil.move(src, dst)
        except OSError as error:
            raise _storage_error(method=method, tool="move", error=error) from error


def connect(
    *, endpoint: str, access_key: str, secret_key: str, secure: bool
) -> S3ArchiveClient:
    """Builds the real MinIO client and injects it into the S3 archive adapter."""
    return S3ArchiveClient(
        store=Minio(
            endpoint=endpoint,
            access_key=access_key,
            secret_key=secret_key,
            secure=secure,
        )
    )


def _bucket_and_object(location: Location) -> tuple[str, str]:
    """Splits a complete S3 location into its bucket and object name."""
    if not location.startswith(S3_SCHEME):
        raise PortContractError(
            f"S3ArchiveClient location must start with {S3_SCHEME!r}; "
            f"{location!r} does not.",
            context=ErrorContext(handle=location),
        )
    bucket, separator, object_name = location.removeprefix(S3_SCHEME).partition("/")
    if not bucket or not separator or not object_name:
        raise PortContractError(
            f"S3ArchiveClient location must name a bucket and object: {location!r}.",
            context=ErrorContext(handle=location),
        )
    return bucket, object_name


def _remove_local(local_path: Path) -> None:
    """Removes an existing local file or directory"""
    if local_path.is_dir() and not local_path.is_symlink():
        shutil.rmtree(local_path)
    elif local_path.exists() or local_path.is_symlink():
        local_path.unlink()


def _storage_error(*, method: str, tool: str, error: Exception) -> StorageError:
    """Creates a storage failure with the adapter's call context."""
    result = StorageError(f"Object-store {tool} failed: {error}")
    fill_context(
        result,
        method=method,
        tool=tool,
        tool_messages=str(error),
    )
    return result


if TYPE_CHECKING:
    from ag.ports.archive import ArchiveClient

    _minio_conformance: ObjectStore = Minio(
        endpoint="example:9000",
        access_key="access-key",
        secret_key="secret-key",
        secure=True,
    )
    _conformance: ArchiveClient = S3ArchiveClient(store=_minio_conformance)
