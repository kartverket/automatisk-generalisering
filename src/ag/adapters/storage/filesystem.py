"""`FilesystemArchiveClient`: `ArchiveClient` over a filesystem this process can reach.

What: a location is a path on a filesystem, the developer's disk in a local run and the
transfer volume's mount in a pod; `upload` copies a file or a directory tree from the
local path to the location and `download` the reverse. A destination that exists is
replaced.

How: a location carrying a URL scheme, such as `s3://`, is refused as a contract error
before anything is created, since a root set to an object-store location would otherwise
make a local directory named for the scheme. A missing source is a contract error as
well. The destination's parents are made; an existing destination is removed first, so a
retried attempt leaves the later copy and never a merge of two (ADR-0021 ST-D26).

Why: the filesystem is the storage for local runs and the volume (ADR-0018 AR-D5), and a
geodatabase is a directory tree, so the copy is the transfer and nothing is packed.
"""

from __future__ import annotations

import os
import re
import shutil
from typing import TYPE_CHECKING

from ag.core.errors import ErrorContext, fill_context
from ag.core.types import Location
from ag.ports.errors import PortContractError, StorageError

SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
"""A URL scheme at the start of a location, which no filesystem path carries."""


class FilesystemArchiveClient:
    """Copies files and directory trees between a local path and a filesystem location."""

    def upload(self, *, local_path: str, location: Location) -> None:
        _copy(source=local_path, target=_path_of(location), method="upload")

    def download(self, *, location: Location, local_path: str) -> None:
        _copy(source=_path_of(location), target=local_path, method="download")


def _path_of(location: Location, /) -> str:
    """`location` as a path; a location with a URL scheme is refused."""
    if SCHEME.match(location) is not None:
        raise PortContractError(
            f"location {location!r} carries a URL scheme; the filesystem client serves "
            "paths only.",
            context=ErrorContext(handle=location),
        )
    return location


def _copy(*, source: str, target: str, method: str) -> None:
    """`source`, a file or a directory tree, copied to `target`, which is replaced."""
    if not os.path.lexists(source):
        raise PortContractError(
            f"nothing is at {source!r}; a transfer needs a file or a directory there.",
            context=ErrorContext(handle=source),
        )
    try:
        _remove(target)
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)
        if os.path.isdir(source):
            shutil.copytree(source, target, symlinks=True)
        else:
            shutil.copy2(source, target)
    except (OSError, shutil.Error) as error:
        storage_error = StorageError(f"Filesystem copy failed: {error}")
        fill_context(
            storage_error,
            method=method,
            tool="copy",
            tool_messages=str(error),
        )
        raise storage_error from error


def _remove(path: str, /) -> None:
    """Whatever is at `path`, gone; nothing there is fine."""
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


if TYPE_CHECKING:
    from ag.ports.archive import ArchiveClient

    _conformance: ArchiveClient = FilesystemArchiveClient()
