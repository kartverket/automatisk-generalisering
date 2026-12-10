"""The stage function on the fake: one materialisation pass, one scope per call, the
output sweep, the input check, the suppliers, the two halves of the run, the dump and the
root's lifetime.
"""

from __future__ import annotations

import importlib
import json
import logging
import os
import pkgutil
from collections.abc import Iterable
from pathlib import Path

import pytest

import ag
from ag.adapters.fakes.memory.store import MemoryStore
from ag.adapters.storage.filesystem import FilesystemArchiveClient
from ag.core.errors import InjectionError
from ag.core.handles import In, Out, ScratchHandle, handle
from ag.core.injection import Injected
from ag.core.locations import StorageRoots, scratch_dump_location
from ag.core.operations import operation
from ag.core.pipeline import Stage, StageInput, StageOutput
from ag.core.types import DataType, InputRole, ObjectName, Scale
from ag.ports import Row, Toolbox
from ag.ports.attributes import FieldName
from ag.ports.errors import PortContractError
from ag.ports.table_ops import TableOps
from ag.ports.workspace_format import WorkspaceFormat
from ag.runtime import stage_entry
from ag.runtime.compose import build_toolbox
from ag.runtime.env import Settings
from ag.runtime.errors import OutputMissing, StageInputMissing, StageRunError
from ag.runtime.local import memory_ports
from ag.runtime.stage_entry import SUPPLIERS, run_operations, run_stage
from ag.staging.errors import WorkspaceError
from ag.staging.workspace import MANIFEST_FILE_NAME
from tests.support.cases import multilines
from tests.unit.runtime import example_stage as example

RUN_ID = "run_1"


def toolbox_over(store: MemoryStore) -> Toolbox:
    return build_toolbox(ports=memory_ports(store))


def seed_input(
    stage: Stage, *, root: str, store: MemoryStore, table: TableOps
) -> ScratchHandle:
    """The stage's input written to the store at the path the run will read."""
    manager = stage_entry.scratch_manager(stage, root=root, table=table)
    roads = manager.handle(example.Handles.roads)
    case = multilines()
    store.write(roads, schema=case.schema, rows=case.rows)
    return roads


def settings_under(tmp_path: Path, *, keep_scratch: bool = False) -> Settings:
    return Settings(
        scratch_root=str(tmp_path / "scratch"),
        keep_scratch=keep_scratch,
        log_level=logging.INFO,
        run_id=RUN_ID,
        roots=StorageRoots(
            payloads=str(tmp_path / "payloads"),
            run_scratch=str(tmp_path / "run_scratch"),
        ),
    )


def test_two_calls_of_one_operation_get_two_workspaces_and_unequal_handles(
    tmp_path: Path,
) -> None:
    store = MemoryStore()
    tb = toolbox_over(store)
    manager = stage_entry.scratch_manager(
        example.STAGE, root=str(tmp_path), table=tb.table
    )
    seed_input(example.STAGE, root=str(tmp_path), store=store, table=tb.table)
    example.created.clear()

    run_operations(example.STAGE, manager, tb)

    first, second = manager.calls
    assert manager.operation_workspace(first) != manager.operation_workspace(second)
    one, two = example.created
    assert one != two
    assert one.name == two.name == "exploded"
    assert (one.namespace, two.namespace) == (first, second)
    assert os.fspath(one) != os.fspath(two)
    assert set(manager.manifest()) == {os.fspath(one), os.fspath(two)}
    assert store.present(os.fspath(manager.handle(example.Handles.twice)))


def test_an_operation_that_skips_an_output_fails_the_sweep(tmp_path: Path) -> None:
    store = MemoryStore()
    tb = toolbox_over(store)
    manager = stage_entry.scratch_manager(
        example.SKIPPING, root=str(tmp_path), table=tb.table
    )
    seed_input(example.SKIPPING, root=str(tmp_path), store=store, table=tb.table)
    (identity,) = manager.calls

    with pytest.raises(OutputMissing, match="nothing exists") as info:
        run_operations(example.SKIPPING, manager, tb)

    assert identity in str(info.value)
    assert "single='once'" in str(info.value)
    assert info.value.context.operation == identity


def test_prepare_then_run_prepared_is_the_whole_run(tmp_path: Path) -> None:
    store = MemoryStore()
    tb = toolbox_over(store)
    manager = stage_entry.scratch_manager(
        example.STAGE, root=str(tmp_path), table=tb.table
    )

    stage_entry.prepare(example.STAGE, manager)
    assert store.is_workspace(manager.stage_workspace())
    seed_input(example.STAGE, root=str(tmp_path), store=store, table=tb.table)
    stage_entry.run_prepared(example.STAGE, manager, tb)

    assert store.present(os.fspath(manager.handle(example.Handles.twice)))


class Colliding:
    """Two handle names the engine treats as one."""

    once = handle()
    Once = handle()


COLLIDING = Stage(
    name="colliding_names",
    scale=Scale.N100,
    object_name=ObjectName.ROAD,
    handles=Colliding,
    inputs=(),
    outputs=(StageOutput(obj=example.SINGLE_PART, handle=Colliding.once),),
    operations=(example.forget(roads=Colliding.Once, single=Colliding.once),),
    context_radius_m=0.0,
)


def test_prepare_refuses_colliding_names_before_creating_a_workspace(
    tmp_path: Path,
) -> None:
    store = MemoryStore()
    tb = toolbox_over(store)
    manager = stage_entry.scratch_manager(COLLIDING, root=str(tmp_path), table=tb.table)

    with pytest.raises(WorkspaceError, match="without regard to case"):
        stage_entry.prepare(COLLIDING, manager)

    assert not store.is_workspace(manager.stage_workspace())


class KindStub:
    """A `TableOps` whose every dataset exists and is a table."""

    def read_rows(self, *, input: In, fields: tuple[FieldName, ...]) -> Iterable[Row]:
        return ()

    def exists(self, *, input: In) -> bool:
        return True

    def data_type_of(self, *, input: In) -> DataType:
        return DataType.TABLE

    def create_workspace(self, *, path: str, fmt: WorkspaceFormat) -> None:
        return None


def test_an_output_of_another_kind_fails_the_sweep(tmp_path: Path) -> None:
    table: TableOps = KindStub()
    manager = stage_entry.scratch_manager(
        example.SKIPPING, root=str(tmp_path), table=table
    )
    (call,) = example.SKIPPING.operations
    (identity,) = manager.calls
    materialized = {declared: manager.handle(declared) for declared in call.handles()}

    with pytest.raises(OutputMissing, match="as feature_class but produced table"):
        stage_entry.sweep_outputs(
            call, identity=identity, materialized=materialized, table=table
        )


def test_a_missing_stage_input_is_refused_before_the_first_operation(
    tmp_path: Path,
) -> None:
    tb = toolbox_over(MemoryStore())
    manager = stage_entry.scratch_manager(
        example.STAGE, root=str(tmp_path), table=tb.table
    )
    example.created.clear()

    with pytest.raises(StageInputMissing, match="'roads'") as info:
        run_operations(example.STAGE, manager, tb)

    assert repr(example.ROADS_RAW) in str(info.value)
    assert example.created == []


def test_an_ag_error_from_an_operation_carries_the_call_identity(
    tmp_path: Path,
) -> None:
    store = MemoryStore()
    tb = toolbox_over(store)
    manager = stage_entry.scratch_manager(
        example.FAILING, root=str(tmp_path), table=tb.table
    )
    seed_input(example.FAILING, root=str(tmp_path), store=store, table=tb.table)
    (identity,) = manager.calls

    with pytest.raises(PortContractError) as info:
        run_operations(example.FAILING, manager, tb)

    assert info.value.context.operation == identity
    assert info.value.context.method == "probe"


class Marker(Injected):
    """An injected kind the stage entry has no supplier for."""


@operation
def wants_marker(*, roads: In, single: Out, marker: Marker = Marker()) -> None: ...


UNSUPPLIED = Stage(
    name="unsupplied",
    scale=Scale.N100,
    object_name=ObjectName.ROAD,
    handles=example.Handles,
    inputs=(
        StageInput(
            obj=example.ROADS_RAW,
            handle=example.Handles.roads,
            role=InputRole.PROCESSING,
        ),
    ),
    outputs=(StageOutput(obj=example.SINGLE_PART, handle=example.Handles.once),),
    operations=(
        wants_marker(roads=example.Handles.roads, single=example.Handles.once),
    ),
    context_radius_m=0.0,
)


def test_an_injected_kind_without_a_supplier_is_an_injection_error(
    tmp_path: Path,
) -> None:
    store = MemoryStore()
    tb = toolbox_over(store)
    manager = stage_entry.scratch_manager(
        UNSUPPLIED, root=str(tmp_path), table=tb.table
    )
    seed_input(UNSUPPLIED, root=str(tmp_path), store=store, table=tb.table)

    with pytest.raises(InjectionError, match="Marker"):
        run_operations(UNSUPPLIED, manager, tb)


def test_every_injected_subclass_in_ag_has_a_supplier() -> None:
    for found in pkgutil.walk_packages(ag.__path__, prefix=f"{ag.__name__}."):
        importlib.import_module(found.name)
    declared = {
        kind
        for kind in Injected.__subclasses__()
        if kind.__module__.startswith(f"{ag.__name__}.")
    }

    assert declared == set(SUPPLIERS)


def dump_dir(settings: Settings, stage: Stage, *, root: str, table: TableOps) -> Path:
    manager = stage_entry.scratch_manager(stage, root=root, table=table)
    return Path(
        scratch_dump_location(
            settings.roots, settings.run_id, stage.qualified_name, manager.pod_stem
        )
    )


def test_run_stage_dumps_the_root_with_its_manifest_and_deletes_it(
    tmp_path: Path,
) -> None:
    settings = settings_under(tmp_path)
    store = MemoryStore()
    tb = toolbox_over(store)
    root = os.path.join(settings.scratch_root, settings.run_id)
    seed_input(example.STAGE, root=root, store=store, table=tb.table)
    example.created.clear()

    run_stage(
        example.STAGE, settings=settings, toolbox=tb, archive=FilesystemArchiveClient()
    )

    assert not os.path.exists(root)
    dumped = dump_dir(settings, example.STAGE, root=root, table=tb.table)
    manager = stage_entry.scratch_manager(example.STAGE, root=root, table=tb.table)
    loose = os.path.basename(manager.loose_files())
    assert sorted(os.listdir(dumped)) == sorted([MANIFEST_FILE_NAME, loose])
    manifest = json.loads((dumped / MANIFEST_FILE_NAME).read_text(encoding="utf-8"))
    assert set(manifest) == {os.fspath(created) for created in example.created}
    assert {entry["call"] for entry in manifest.values()} == set(manager.calls)


def test_run_stage_keeps_the_root_when_asked(tmp_path: Path) -> None:
    settings = settings_under(tmp_path, keep_scratch=True)
    store = MemoryStore()
    tb = toolbox_over(store)
    root = os.path.join(settings.scratch_root, settings.run_id)
    seed_input(example.STAGE, root=root, store=store, table=tb.table)

    run_stage(
        example.STAGE, settings=settings, toolbox=tb, archive=FilesystemArchiveClient()
    )

    assert os.path.isfile(os.path.join(root, MANIFEST_FILE_NAME))


def test_run_stage_refuses_a_root_that_exists(tmp_path: Path) -> None:
    settings = settings_under(tmp_path)
    tb = toolbox_over(MemoryStore())
    os.makedirs(os.path.join(settings.scratch_root, settings.run_id))

    with pytest.raises(StageRunError, match="starts empty"):
        run_stage(
            example.STAGE,
            settings=settings,
            toolbox=tb,
            archive=FilesystemArchiveClient(),
        )


def test_run_stage_dumps_when_the_operations_fail(tmp_path: Path) -> None:
    settings = settings_under(tmp_path)
    store = MemoryStore()
    tb = toolbox_over(store)
    root = os.path.join(settings.scratch_root, settings.run_id)
    seed_input(example.SKIPPING, root=root, store=store, table=tb.table)

    with pytest.raises(OutputMissing):
        run_stage(
            example.SKIPPING,
            settings=settings,
            toolbox=tb,
            archive=FilesystemArchiveClient(),
        )

    dumped = dump_dir(settings, example.SKIPPING, root=root, table=tb.table)
    assert (dumped / MANIFEST_FILE_NAME).is_file()
    assert not os.path.exists(root)
