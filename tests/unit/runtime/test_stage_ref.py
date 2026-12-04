"""`stage_ref.resolve`: the refusals before the import, checked with a finder that
records any import attempt; the refusals after it; and the one accepted form.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from importlib.machinery import ModuleSpec
from types import ModuleType

import pytest

from ag.core.pipeline import Stage
from ag.runtime import stage_ref
from ag.runtime.errors import StageRunError
from tests.unit.runtime import example_stage as example

PROBE_MODULE = f"{stage_ref.ALLOWED_PREFIX}pipelines.probe"
"""A module name under the allowed prefix; the tests put a synthetic module there."""


class Recorder:
    """A meta path finder that records every name the import system asks it for."""

    def __init__(self) -> None:
        self.names: list[str] = []

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: ModuleType | None = None,
    ) -> ModuleSpec | None:
        self.names.append(fullname)
        return None


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    found = Recorder()
    monkeypatch.setattr(sys, "meta_path", [found, *sys.meta_path])
    return found


@pytest.fixture
def probe(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    module = ModuleType(PROBE_MODULE)
    vars(module).update(STAGE=example.STAGE, NOT_A_STAGE=42)
    monkeypatch.setitem(sys.modules, PROBE_MODULE, module)
    return module


@pytest.mark.parametrize(
    ("reference", "why"),
    [
        pytest.param(
            "tests.unit.runtime.example_stage:STAGE", "only from", id="outside"
        ),
        pytest.param("ag.generalization:STAGE", "only from", id="package-itself"),
        pytest.param("ag.generalizationx.m:STAGE", "only from", id="sibling-prefix"),
        pytest.param(
            f"{stage_ref.FAKES_PREFIX}memory.store:MemoryStore",
            "fake adapter",
            id="fakes",
        ),
        pytest.param(
            f"{stage_ref.RUNTIME_PREFIX}local:main", "runtime module", id="runtime"
        ),
        pytest.param("ag.generalization.pipelines.x", "form", id="no-separator"),
        pytest.param("ag.generalization.pipelines.x:", "form", id="no-attribute"),
        pytest.param(":STAGE", "form", id="no-module"),
    ],
)
def test_a_refused_reference_imports_nothing(
    recorder: Recorder, reference: str, why: str
) -> None:
    with pytest.raises(StageRunError, match=why):
        stage_ref.resolve(reference)

    assert recorder.names == []


def test_the_prefix_check_carries_the_trailing_dot() -> None:
    assert stage_ref.ALLOWED_PREFIX.endswith(".")
    assert stage_ref.FAKES_PREFIX.endswith(".")
    assert stage_ref.RUNTIME_PREFIX.endswith(".")


def test_a_stage_under_the_allowed_prefix_resolves(probe: ModuleType) -> None:
    assert stage_ref.resolve(f"{PROBE_MODULE}:STAGE") is example.STAGE


def test_a_missing_attribute_is_refused(probe: ModuleType) -> None:
    with pytest.raises(StageRunError, match="no attribute 'MISSING'"):
        stage_ref.resolve(f"{PROBE_MODULE}:MISSING")


def test_an_attribute_that_is_not_a_stage_is_refused(probe: ModuleType) -> None:
    with pytest.raises(StageRunError, match=f"names a int, not a {Stage.__name__}"):
        stage_ref.resolve(f"{PROBE_MODULE}:NOT_A_STAGE")


def test_the_imported_module_name_is_checked_again(probe: ModuleType) -> None:
    probe.__name__ = f"{stage_ref.RUNTIME_PREFIX}probe"

    with pytest.raises(StageRunError, match="runtime module"):
        stage_ref.resolve(f"{PROBE_MODULE}:STAGE")
