"""The local runner: the command line becomes settings overrides, the stage runs through
the same stage function on the fake, and a stage with inputs stops at the input check.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import ModuleType

import pytest

from ag.adapters.fakes.memory.store import MemoryStore
from ag.core.locations import scratch_dump_location
from ag.runtime import env, local, stage_entry, stage_ref
from ag.runtime.errors import StageInputMissing
from ag.staging.workspace import MANIFEST_FILE_NAME
from tests.unit.runtime import example_stage as example

PROBE_MODULE = f"{stage_ref.ALLOWED_PREFIX}pipelines.probe"


@pytest.fixture
def reference(monkeypatch: pytest.MonkeyPatch) -> str:
    module = ModuleType(PROBE_MODULE)
    vars(module).update(STAGE=example.STAGE)
    monkeypatch.setitem(sys.modules, PROBE_MODULE, module)
    return f"{PROBE_MODULE}:STAGE"


def test_the_command_line_becomes_overrides(tmp_path: Path) -> None:
    options = local.parse(["--stage", "m:S", "--root", str(tmp_path), "--keep-scratch"])

    assert local.overrides(options) == {
        env.SCRATCH_ROOT: str(tmp_path / local.SCRATCH_DIR),
        env.PAYLOAD_ROOT: str(tmp_path / local.PAYLOADS_DIR),
        env.RUN_SCRATCH_ROOT: str(tmp_path / local.RUN_SCRATCH_DIR),
        env.RUN_ID: local.DEFAULT_RUN_ID,
        env.KEEP_SCRATCH: env.TRUE,
    }


def test_the_flags_default_to_the_run_id_local_and_no_kept_scratch(
    tmp_path: Path,
) -> None:
    options = local.parse(["--stage", "m:S", "--root", str(tmp_path), "--run-id", "r2"])

    assert options.run_id == "r2"
    assert local.overrides(options)[env.KEEP_SCRATCH] == env.FALSE


def test_a_stage_with_inputs_stops_at_the_input_check_and_dumps(
    tmp_path: Path, reference: str
) -> None:
    with pytest.raises(StageInputMissing, match="'roads'"):
        local.main(["--stage", reference, "--root", str(tmp_path)])

    settings = env.read_settings(
        local.overrides(local.parse(["--stage", reference, "--root", str(tmp_path)]))
    )
    root = os.path.join(settings.scratch_root, settings.run_id)
    assert not os.path.exists(root)
    manager = stage_entry.scratch_manager(
        example.STAGE, root=root, table=local.memory_ports(MemoryStore()).table
    )
    dumped = scratch_dump_location(
        settings.roots, settings.run_id, example.STAGE.qualified_name, manager.pod_stem
    )
    assert os.path.isfile(os.path.join(dumped, MANIFEST_FILE_NAME))


def test_keep_scratch_keeps_the_root(tmp_path: Path, reference: str) -> None:
    with pytest.raises(StageInputMissing):
        local.main(["--stage", reference, "--root", str(tmp_path), "--keep-scratch"])

    root = tmp_path / local.SCRATCH_DIR / local.DEFAULT_RUN_ID
    assert (root / MANIFEST_FILE_NAME).is_file()
