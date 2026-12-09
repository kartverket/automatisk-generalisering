"""The stage function: what runs inside a pod, with the dispatch loop and the output sweep.

What: `run_stage` runs one `Stage` on the toolbox and settings it is handed: a fresh
scratch root under the configured one, the scratch manager at partition index 0, the
operations, the scratch dump and the root's removal. `run_operations` is `prepare`, which
materialises every declared handle and creates the workspaces, followed by
`run_prepared`, which checks that the stage inputs are present, runs the operations in
listed order and sweeps each one's outputs. `scratch_manager` builds the manager for a
stage over a root, so a test seeds inputs at the paths the run will read. `SUPPLIERS`
maps each `Injected` kind to what builds it.

How: one materialisation for the whole stage, since a declared handle lives in the stage
workspace so that operation B reads what operation A wrote; `materialize` is idempotent,
so both halves call it and the second call validates nothing new. The two halves are
separate functions because nothing here places a stage input yet: a test that runs a
stage on an engine creates the workspaces through `prepare`, seeds the inputs into the
stage workspace, and continues with `run_prepared`. Dispatch is a keyword
splat: `@operation` resolved the parameter names at import, including what each
operation calls its scratch scope and its toolbox, and `_supply` builds the value of each
kind from `SUPPLIERS`; a kind without a supplier is an `InjectionError`. One scope and
one materialiser per call, bound through `ScratchFileManager.scope_for` with the call
identity as the namespace, so two calls of one operation get two workspaces. The sweep
after each operation asks `TableOps.exists` and `data_type_of` for every declared output,
through the port and never the engine, and raises `OutputMissing` naming the call: a
tool that completes having written nothing, or written another kind, is the one failure
nothing earlier can see, and sweeping per operation names the operation that caused it.
An `AgError` leaving an operation gets the call identity filled into its context. A stage
input absent from the stage workspace before the first operation is `StageInputMissing`,
since nothing in this module puts it there. The root `<scratch root>/<run id>` must not
exist, because a scratch root starts empty. The dump runs whether the operations
succeeded or failed, and the root is deleted afterwards unless the settings keep it.

Why: the toolbox is a parameter and not built here, so a harness drives this function
with the fake and a pod drives it with the engine through the same code (ADR-0018 AR-D4,
AR-D25; ADR-0020 OP-3, OP-D15; ADR-0021 ST-D26).
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import TypeAlias

from ag.core.errors import AgError, ErrorContext, InjectionError, fill_context
from ag.core.handles import ScratchHandle, ScratchScope
from ag.core.injection import Injected
from ag.core.operations import OperationCall
from ag.core.pipeline import Stage
from ag.core.types import CallIdentity, PodRole
from ag.ports.archive import ArchiveClient
from ag.ports.table_ops import TableOps
from ag.ports.toolbox import Toolbox
from ag.runtime.env import Settings
from ag.runtime.errors import OutputMissing, StageInputMissing, StageRunError
from ag.staging.scratch import ScratchFileManager
from ag.staging.transfer import ScratchDumpPolicy, dump_scratch

PARTITION_INDEX = 0
"""The one partition of an unpartitioned run: the pod stem every run here renders."""

Materialized: TypeAlias = Mapping[ScratchHandle, ScratchHandle]
"""Declared handle to the same handle materialised into the stage workspace."""

Supplier: TypeAlias = Callable[[CallIdentity, ScratchFileManager, Toolbox], Injected]
"""Builds the runtime-supplied value of one `Injected` kind for one call."""


def _scope(
    identity: CallIdentity, manager: ScratchFileManager, tb: Toolbox
) -> Injected:
    return manager.scope_for(identity)


def _toolbox(
    identity: CallIdentity, manager: ScratchFileManager, tb: Toolbox
) -> Injected:
    return tb


SUPPLIERS: Mapping[type[Injected], Supplier] = MappingProxyType(
    {ScratchScope: _scope, Toolbox: _toolbox}
)
"""Every `Injected` kind against what supplies it; a unit test holds this to the subclasses."""


def scratch_manager(stage: Stage, *, root: str, table: TableOps) -> ScratchFileManager:
    """The manager `run_stage` uses for `stage` under `root`: the calls in declaration
    order, at the one partition index."""
    return ScratchFileManager(
        root=root,
        stage=stage.qualified_name,
        calls=tuple(stage.call_identities().values()),
        role=PodRole.POD,
        partition_index=PARTITION_INDEX,
        table=table,
    )


def run_stage(
    stage: Stage, *, settings: Settings, toolbox: Toolbox, archive: ArchiveClient
) -> None:
    """One stage, start to finish, on what the entry composed; see the module docstring."""
    root = os.path.join(settings.scratch_root, settings.run_id)
    try:
        os.makedirs(root)
    except FileExistsError as error:
        raise StageRunError(
            f"scratch root {root!r} exists; a run's scratch root starts empty. Remove it "
            "or run under another run id."
        ) from error
    manager = scratch_manager(stage, root=root, table=toolbox.table)
    failed = True
    try:
        run_operations(stage, manager, toolbox)
        failed = False
    finally:
        dump_scratch(
            manager=manager,
            roots=settings.roots,
            run_id=settings.run_id,
            policy=ScratchDumpPolicy(),
            failed=failed,
            archive=archive,
        )
        if not settings.keep_scratch:
            shutil.rmtree(root)


def run_operations(stage: Stage, manager: ScratchFileManager, toolbox: Toolbox) -> None:
    """The stage's work between root creation and the dump: `prepare`, then
    `run_prepared`."""
    prepare(stage, manager)
    run_prepared(stage, manager, toolbox)


def prepare(stage: Stage, manager: ScratchFileManager) -> None:
    """Materialises every declared handle, which refuses two names the engine would treat
    as one before anything is created, then creates the workspaces. Nothing goes through a
    port, so a caller that places the stage inputs itself does so after this and before
    `run_prepared`."""
    materialize(stage, manager)
    manager.create_workspaces()


def run_prepared(stage: Stage, manager: ScratchFileManager, toolbox: Toolbox) -> None:
    """After `prepare`: checks the inputs, then runs the operations in listed order,
    sweeping each one's outputs."""
    identities = stage.call_identities()
    materialized = materialize(stage, manager)
    check_inputs(stage, materialized=materialized, table=toolbox.table)
    for call in stage.operations:
        identity = identities[call]
        kwargs: dict[str, object] = {
            name: materialized[declared] for name, declared in call.inputs.items()
        }
        kwargs |= {
            name: materialized[declared] for name, declared in call.outputs.items()
        }
        kwargs |= {
            name: _supply(kind, identity=identity, manager=manager, toolbox=toolbox)
            for kind, name in call.injected.items()
        }
        try:
            call.fn(**kwargs, **call.parameters)
        except AgError as error:
            fill_context(error, operation=identity)
            raise
        sweep_outputs(
            call, identity=identity, materialized=materialized, table=toolbox.table
        )


def materialize(stage: Stage, manager: ScratchFileManager) -> Materialized:
    """Every declared handle of `stage` materialised into the stage workspace, once each;
    the same handle again gets the same path, so `prepare` and `run_prepared` both call
    this and agree."""
    return {
        declared: manager.handle(declared)
        for declared in dict.fromkeys(stage.all_handles())
    }


def _supply(
    kind: type[Injected],
    *,
    identity: CallIdentity,
    manager: ScratchFileManager,
    toolbox: Toolbox,
) -> Injected:
    """The runtime-supplied value of `kind` for the call `identity`."""
    supplier = SUPPLIERS.get(kind)
    if supplier is None:
        raise InjectionError(
            f"{identity} declares an injected parameter of kind {kind.__name__}, which "
            "the stage entry has no supplier for; every subclass of Injected needs one in "
            "SUPPLIERS.",
            context=ErrorContext(operation=identity),
        )
    return supplier(identity, manager, toolbox)


def check_inputs(stage: Stage, *, materialized: Materialized, table: TableOps) -> None:
    """Every stage input is in the stage workspace, else `StageInputMissing`."""
    for stage_input in stage.inputs:
        actual = materialized[stage_input.handle]
        path = os.fspath(actual)
        if not table.exists(input=actual):
            raise StageInputMissing(
                f"stage {stage.qualified_name} input {stage_input.handle.name!r}, "
                f"declared from {stage_input.obj!r}, is not at {path!r}; the stage entry "
                "puts nothing there.",
                context=ErrorContext(handle=path),
            )


def sweep_outputs(
    call: OperationCall,
    *,
    identity: CallIdentity,
    materialized: Materialized,
    table: TableOps,
) -> None:
    """After one operation: each declared output exists, with the declared kind."""
    for name, declared in call.outputs.items():
        actual = materialized[declared]
        path = os.fspath(actual)
        if not table.exists(input=actual):
            raise OutputMissing(
                f"{identity} declared {name}={declared.name!r} but nothing exists at "
                f"{path!r}: the tool completed without writing, and an empty selection "
                "and a silent no-op look the same from here.",
                context=ErrorContext(operation=identity, handle=path),
            )
        found = table.data_type_of(input=actual)
        if found is not declared.data_type:
            raise OutputMissing(
                f"{identity} declared {name}={declared.name!r} as "
                f"{declared.data_type.value} but produced {found.value} at {path!r}.",
                context=ErrorContext(operation=identity, handle=path),
            )
