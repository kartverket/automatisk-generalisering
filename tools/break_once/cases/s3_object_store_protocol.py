"""Cases for the S3 object-store Protocol and its keyword-named transfer methods."""

from __future__ import annotations

from ..engine import Case, tests_in

FAKE_MINIO = "tests/support/fake_minio.py"
T_S3 = "tests/unit/adapters/storage/test_s3.py"

CASES: tuple[Case, ...] = (
    Case(
        "s3-object-store-protocol",
        "FakeMinio's upload parameter name disagrees with ObjectStore",
        FAKE_MINIO,
        (
            (
                "    def fput_object(self, bucket_name: str, object_name: str, file_path: str) -> None:",
                "    def fput_object(self, bucket: str, object_name: str, file_path: str) -> None:",
            ),
        ),
        tests_in(T_S3, "test_location_is_split_into_bucket_and_key"),
    ),
)

SUITE: tuple[str, ...] = ("tests/unit/adapters/storage",)
