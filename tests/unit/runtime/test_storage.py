"""Storage composition rejects S3 roots without settings before a run starts."""

from __future__ import annotations

import logging

import pytest

from ag.adapters.storage.router import StorageRouter
from ag.adapters.storage.s3 import S3_SCHEME
from ag.core.locations import StorageRoots
from ag.runtime.env import (
    PAYLOAD_ROOT,
    RUN_SCRATCH_ROOT,
    ObjectStoreSettings,
    Settings,
)
from ag.runtime.errors import SettingsError
from ag.runtime.storage import archive_client


@pytest.mark.parametrize(
    ("name", "payloads", "run_scratch"),
    [
        (PAYLOAD_ROOT, f"{S3_SCHEME}payloads", "/run_scratch"),
        (RUN_SCRATCH_ROOT, "/payloads", f"{S3_SCHEME}run_scratch"),
    ],
)
def test_s3_roots_require_object_store_settings(
    name: str, payloads: str, run_scratch: str
) -> None:
    settings = Settings(
        scratch_root="/scratch",
        keep_scratch=False,
        log_level=logging.INFO,
        run_id="run_1",
        roots=StorageRoots(payloads=payloads, run_scratch=run_scratch),
    )

    with pytest.raises(SettingsError, match=name):
        archive_client(settings)


def test_s3_root_composes_when_object_store_settings_are_present() -> None:
    settings = Settings(
        scratch_root="/scratch",
        keep_scratch=False,
        log_level=logging.INFO,
        run_id="run_1",
        roots=StorageRoots(
            payloads=f"{S3_SCHEME}payloads",
            run_scratch="/run_scratch",
        ),
        object_store=ObjectStoreSettings(
            endpoint="localhost:9000",
            access_key="access",
            secret_key="secret",
            secure=False,
        ),
    )

    assert isinstance(archive_client(settings), StorageRouter)
