"""Storage composition rejects S3 roots without settings before a run starts."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from ag.adapters.storage.router import StorageRouter
from ag.adapters.storage.s3 import S3_SCHEME, S3ArchiveClient
from ag.core.locations import StorageRoots
from ag.ports.errors import StorageError
from ag.runtime import storage
from ag.runtime.env import (
    PAYLOAD_ROOT,
    RUN_SCRATCH_ROOT,
    ObjectStoreSettings,
    Settings,
)
from ag.runtime.errors import SettingsError
from ag.runtime.storage import archive_client
from tests.support.fake_minio import FakeMinio


def test_local_roots_compose_without_an_s3_client() -> None:
    settings = Settings(
        scratch_root="/scratch",
        keep_scratch=False,
        log_level=logging.INFO,
        run_id="run_1",
        roots=StorageRoots(payloads="/payloads", run_scratch="/run_scratch"),
    )

    router = archive_client(settings)

    assert isinstance(router, StorageRouter)
    with pytest.raises(StorageError, match="requires object-store settings"):
        router.upload(local_path="/tmp/input", location="s3://bucket/output")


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


def test_s3_root_composes_when_object_store_settings_are_present(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    store = FakeMinio()

    def connect(
        *, endpoint: str, access_key: str, secret_key: str, secure: bool
    ) -> S3ArchiveClient:
        return S3ArchiveClient(store=store)

    monkeypatch.setattr(storage, "connect", connect)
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

    router = archive_client(settings)

    assert isinstance(router, StorageRouter)
    source = tmp_path / "source"
    source.write_text("data", encoding="utf-8")
    destination = tmp_path / "destination"

    router.upload(local_path=str(source), location="s3://payloads/object")
    router.download(location="s3://payloads/object", local_path=str(destination))

    assert store.upload_calls == [("payloads", "object")]
    assert store.download_calls == [("payloads", "object")]
    assert destination.read_text(encoding="utf-8") == "data"
