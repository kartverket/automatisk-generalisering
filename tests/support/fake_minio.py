"""In-memory fake for the MinIO methods used by the S3 archive adapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class FakeMinio:
    """Stores object bytes locally and can raise injected transport failures."""

    objects: dict[tuple[str, str], bytes] = field(
        default_factory=dict[tuple[str, str], bytes]
    )
    upload_calls: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])
    download_calls: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])
    upload_error: Exception | None = None
    download_error: Exception | None = None
    constructor_arguments: tuple[str, str, str, bool] | None = None

    def fput_object(self, bucket: str, object_name: str, file_path: str) -> None:
        self.upload_calls.append((bucket, object_name))
        if self.upload_error is not None:
            raise self.upload_error
        self.objects[(bucket, object_name)] = Path(file_path).read_bytes()

    def fget_object(self, bucket: str, object_name: str, file_path: str) -> None:
        self.download_calls.append((bucket, object_name))
        if self.download_error is not None:
            raise self.download_error
        Path(file_path).write_bytes(self.objects[(bucket, object_name)])
