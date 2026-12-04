"""`open_session` on the fake engine: the first import, the containment of `__main__`
and the refusal (ADR-0018 AR-D27).

How: `engine_import` serves the fake for `import arcpy` and writes into `__main__` what
the engine writes, so the real `open_session` runs end to end here; the same context
restores `sys.modules` and `__main__` afterwards, so a test that breaks the restoration
on purpose still leaves the process clean. No test here is marked.
"""

from __future__ import annotations

import sys

import pytest

from ag.adapters.arcpy.session import ENVIRONMENT, MAIN_MODULE, open_session
from ag.adapters.errors import AdapterDefectError
from tests.support.fake_arcpy import ENGINE_ADDS, FakeEngine, engine_import


def main_namespace() -> dict[str, object]:
    return vars(sys.modules[MAIN_MODULE])


def test_open_session_imports_the_engine_and_builds_the_session_on_it() -> None:
    engine = FakeEngine()
    with engine_import(engine):
        session = open_session()

        assert sys.modules[engine.__name__] is engine
    assert session.environment is ENVIRONMENT
    assert engine.env.overwriteOutput is True


def test_a_name_bound_before_is_the_same_object_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marker = object()
    monkeypatch.setitem(main_namespace(), "datetime", marker)
    with engine_import(FakeEngine()):
        open_session()

        assert main_namespace()["datetime"] is marker


def test_a_name_the_import_added_is_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = FakeEngine()
    for name in (*ENGINE_ADDS, engine.__name__):
        monkeypatch.delitem(main_namespace(), name, raising=False)
    with engine_import(engine):
        open_session()

        assert all(name not in main_namespace() for name in ENGINE_ADDS)
        assert engine.__name__ not in main_namespace()


def test_refuses_when_the_engine_is_already_imported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, FakeEngine().__name__, FakeEngine())

    with pytest.raises(AdapterDefectError, match="already imported"):
        open_session()
