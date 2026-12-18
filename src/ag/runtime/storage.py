"""Storage composition from runtime settings.

What: `archive_client` composes the archive client from filesystem and optional S3
adapters.

How: `Settings.object_store` determines whether `StorageRouter` receives an S3 client;
the router selects by location scheme.

Why: storage adapters are selected in the runtime composition root, separately from the
processing ports assembled into a `Toolbox` (ADR-0018 AR-D11, AR-D25).
"""

from __future__ import annotations

from ag.adapters.storage.filesystem import FilesystemArchiveClient
from ag.adapters.storage.router import StorageRouter
from ag.adapters.storage.s3 import S3_SCHEME, S3ArchiveClient
from ag.ports.archive import ArchiveClient
from ag.runtime.env import PAYLOAD_ROOT, RUN_SCRATCH_ROOT, Settings
from ag.runtime.errors import SettingsError


def archive_client(settings: Settings) -> ArchiveClient:
    """Composes storage adapters from settings; the router selects by location scheme."""
    object_store = settings.object_store
    if object_store is None:
        for name, root in (
            (PAYLOAD_ROOT, settings.roots.payloads),
            (RUN_SCRATCH_ROOT, settings.roots.run_scratch),
        ):
            if root.startswith(S3_SCHEME):
                raise SettingsError(
                    f"{name} uses an {S3_SCHEME} root but object-store settings "
                    "are not configured."
                )
        return StorageRouter(filesystem=FilesystemArchiveClient())
    return StorageRouter(
        filesystem=FilesystemArchiveClient(),
        s3=S3ArchiveClient(
            endpoint=object_store.endpoint,
            access_key=object_store.access_key,
            secret_key=object_store.secret_key,
            secure=object_store.secure,
        ),
    )
