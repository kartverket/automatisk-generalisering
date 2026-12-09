"""Every fixture module imports with `arcpy` blocked: 02-runtime §2.6's first half.

What: a subprocess installs a meta path finder that raises on any import of `arcpy` or a
module under it, imports every module under `tests/fixtures/example_pipelines`, and
prints how many; the test holds that count to the modules it finds itself, so a module
the subprocess skipped would show. A second subprocess shows the finder bites, since a
guard that never fires is not known to work. The filesystem half of §2.6 is not enforced
here.

Why: the declarations are read by derivation, classification and validation without
running anything, so constructing one must need no engine; the fixtures are the
declarations this repository has. A separate process, because this one may already hold
the engine or the fake under its name. A case in `tools/break_once/cases/example_pipelines.py`
adds an `import arcpy` to a fixture module and this test must then fail.
"""

from __future__ import annotations

import pkgutil
import subprocess
import sys
from pathlib import Path

import tests.fixtures.example_pipelines as fixtures

ROOT = Path(__file__).resolve().parents[2]

BLOCK_ARCPY = """\
import importlib
import importlib.abc
import sys


class Refuse(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name == "arcpy" or name.startswith("arcpy."):
            raise ImportError(f"{name} is blocked: a declaration must import without the engine")
        return None


sys.meta_path.insert(0, Refuse())
"""

IMPORT_EVERY_MODULE = (
    BLOCK_ARCPY
    + f"""\
import pkgutil

import {fixtures.__name__} as fixtures

count = 0
for found in pkgutil.walk_packages(fixtures.__path__, prefix=fixtures.__name__ + "."):
    importlib.import_module(found.name)
    count += 1
print(count)
"""
)

PROBE_THE_BLOCK = BLOCK_ARCPY + "import arcpy\n"


def _run(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_every_fixture_module_imports_with_arcpy_blocked() -> None:
    expected = sum(
        1
        for _ in pkgutil.walk_packages(
            fixtures.__path__, prefix=fixtures.__name__ + "."
        )
    )

    result = _run(IMPORT_EVERY_MODULE)

    assert result.returncode == 0, result.stderr
    assert int(result.stdout.strip()) == expected
    assert expected > 0


def test_the_block_refuses_the_engine_import() -> None:
    result = _run(PROBE_THE_BLOCK)

    assert result.returncode != 0
    assert "arcpy is blocked" in result.stderr
