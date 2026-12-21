"""Cases for the storage adapters: scheme routing and the row-8 vendor boundary."""

from __future__ import annotations

from ..engine import Case, tests_in

ROUTER = "src/ag/adapters/storage/router.py"
T_ROUTER = "tests/unit/adapters/storage/test_router.py"
T_S3 = "tests/unit/adapters/storage/test_s3.py"
T_CONTRACTS = "tests/static/test_import_contracts.py"
ROW_8 = f"{T_CONTRACTS}::test_contract_is_kept[row-08-vendor-libraries]"

CASES: tuple[Case, ...] = (
    Case(
        "A1",
        "an S3 location routed to the filesystem client",
        ROUTER,
        (
            (
                "        if not location.startswith(S3_SCHEME):\n",
                "        if True:\n",
            ),
        ),
        tests_in(T_ROUTER, "test_s3_locations_use_the_composed_s3_client"),
    ),
    Case(
        "A2",
        "minio imported outside the S3 adapter",
        ROUTER,
        (("", "\nimport minio  # probe\n"),),
        (ROW_8,),
    ),
    Case(
        "A3",
        "urllib3 transport failures leave the S3 adapter untranslated",
        "src/ag/adapters/storage/s3.py",
        (
            (
                "        except (MinioException, HTTPError, OSError) as error:\n"
                "            raise _storage_error(\n"
                '                method=method, tool="fput_object", error=error\n',
                "        except (MinioException, OSError) as error:\n"
                "            raise _storage_error(\n"
                '                method=method, tool="fput_object", error=error\n',
            ),
            (
                "        except (MinioException, HTTPError, OSError) as error:\n"
                "            raise _storage_error(\n"
                '                method=method, tool="fget_object", error=error\n',
                "        except (MinioException, OSError) as error:\n"
                "            raise _storage_error(\n"
                '                method=method, tool="fget_object", error=error\n',
            ),
        ),
        tests_in(T_S3, "test_object_store_failures_are_translated_with_context"),
    ),
)

SUITE: tuple[str, ...] = ("tests/unit/adapters/storage", "tests/static")
