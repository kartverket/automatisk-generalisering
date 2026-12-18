"""The entry module names in `runtime/pod.py` are the entries' own names."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ag.runtime import local, pod, pod_entry

ROOT = Path(__file__).resolve().parents[3]


IMPORT_ORDER = """\
import logging
import sys
from types import SimpleNamespace

import ag.runtime.pod_entry as pod_entry

assert "pyexpat" in sys.modules
assert "minio" in sys.modules
assert "arcpy" not in sys.modules

def open_session():
    assert "pyexpat" in sys.modules
    assert "minio" in sys.modules
    assert "arcpy" not in sys.modules
    return object()

pod_entry.read_settings = lambda: SimpleNamespace(log_level=logging.INFO)
pod_entry.resolve = lambda reference: object()
pod_entry.arcpy_ports = open_session
pod_entry.build_toolbox = lambda *, ports: object()
pod_entry.run_stage = lambda *args, **kwargs: None
pod_entry.archive_client = lambda settings: None
pod_entry.main(["--stage", "example:stage"])
"""


def test_each_entry_name_is_its_module_name() -> None:
    assert pod_entry.__name__ == pod.POD_ENTRY
    assert local.__name__ == pod.LOCAL_ENTRY


def test_storage_dependencies_load_before_opening_the_session() -> None:
    result = subprocess.run(
        [sys.executable, "-c", IMPORT_ORDER],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
