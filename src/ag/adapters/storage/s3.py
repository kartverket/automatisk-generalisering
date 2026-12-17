"""`S3ArchiveClient`: `ArchiveClient` over an S3-compatible service through MinIO.

What: a location is `s3://<bucket>/<key>`; files occupy one object and directories are
packed into one object.

How: upload stores files directly and packs directory contents into a ZIP object.
Download writes non-ZIP objects as files and extracts ZIP objects as directory trees.

Why: the supplied location is complete, and its bucket is part of the location rather
than adapter configuration (ADR-0021 ST-D26).
"""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

from minio import Minio
from minio.error import MinioException

from ag.core.errors import ErrorContext, fill_context
from ag.core.types import Location
from ag.ports.errors import PortContractError, StorageError

S3_SCHEME = "s3://"
"""The scheme that routes a location to the object store."""


class S3ArchiveClient:
    """Moves files and directory trees to and from an S3-compatible object store."""

    def __init__(
        self,
        *,
        endpoint: str,
        access_key: str,
        secret_key: str,
        secure: bool,
    ) -> None:
        """Initializes the MinIO client from the supplied connection settings."""
        self.client = Minio(
            endpoint=endpoint,
            access_key=access_key,
            secret_key=secret_key,
            secure=secure,
        )

    def upload(self, *, local_path: str, location: Location) -> None:
        """Uploads a file directly or packs a directory into one object."""
        bucket, object_name = _bucket_and_object(location)
        source = Path(local_path)
        if not source.exists():
            raise PortContractError(
                f"nothing is at {local_path!r}; an upload needs a file or directory.",
                context=ErrorContext(handle=local_path),
            )

        try:
            if source.is_dir():
                with tempfile.TemporaryDirectory() as temporary_directory:
                    archive_path = shutil.make_archive(
                        base_name=str(Path(temporary_directory) / "directory"),
                        format="zip",
                        root_dir=str(source),
                    )
                    self.client.fput_object(
                        bucket,
                        object_name,
                        archive_path,
                    )
            else:
                self.client.fput_object(bucket, object_name, local_path)
        except MinioException as error:
            raise _storage_error(
                method="upload", tool="fput_object", error=error
            ) from error
        except (OSError, shutil.Error) as error:
            raise _storage_error(
                method="upload", tool="fput_object", error=error
            ) from error

    def download(self, *, location: Location, local_path: str) -> None:
        """Downloads one object and unpacks it when the object is a ZIP archive."""
        bucket, object_name = _bucket_and_object(location)
        try:
            with tempfile.TemporaryDirectory() as temporary_directory:
                downloaded = Path(temporary_directory) / "object"
                self.client.fget_object(bucket, object_name, str(downloaded))
                target = Path(local_path)
                if zipfile.is_zipfile(downloaded):
                    extracted = Path(temporary_directory) / "directory"
                    extracted.mkdir()
                    shutil.unpack_archive(str(downloaded), str(extracted), format="zip")
                    _remove_local(target)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(extracted), str(target))
                else:
                    _remove_local(target)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(downloaded, target)
        except (MinioException, OSError, shutil.Error, zipfile.BadZipFile) as error:
            raise _storage_error(
                method="download", tool="fget_object", error=error
            ) from error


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

    _conformance: ArchiveClient = S3ArchiveClient(
        endpoint="example:9000",
        access_key="access-key",
        secret_key="secret-key",
        secure=True,
    )
