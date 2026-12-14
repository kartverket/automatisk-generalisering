"""The `ArchiveClient` Protocol: storage transport, one local path at a time.

What: `upload` moves what is at a local path to a location; `download` the reverse. A
local path is a `str`, a file or a directory on every adapter; what a location is, a
directory on a volume or an object in a store, and how a directory is stored at one, is
the adapter's (ADR-0021 ST-D26).

Why: the system writes to a filesystem for local runs and the transfer volume and to an
object store for stage inputs and outputs, so the second implementation exists and this
is a port (ADR-0018 AR-D5). No path is built here: every remote path comes from
`ag.core.locations`, and `ag.staging.transfer` is where a scratch path meets a location.
Archived logs travel through this port as well (ADR-0018 AR-D18).
"""

from __future__ import annotations

from typing import Protocol

from ag.core.types import Location


class ArchiveClient(Protocol):
    """Storage transport. Local paths are plain `str`, never handles: a handle names a
    slot under a join rule only `ag.staging` knows, and what crosses to storage is a
    file or a directory."""

    def upload(self, *, local_path: str, location: Location) -> None: ...

    def download(self, *, location: Location, local_path: str) -> None: ...
