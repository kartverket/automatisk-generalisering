"""The surface-completeness run: every fixture stage executed through the stage entry
against the recording spy, after the derivations printed beside the declarations.

What: `main` flattens the two worked pipelines, prints what is derived rather than
declared (the stage graph, the topological order, exported against internal handles,
origin against classification, the publications), then runs every stage through
`run_prepared` on a recording toolbox and prints, per operation, its port calls and the
methods among them that no Protocol declares. `run_every_stage` returns the same as
values, one `OperationRun` per call identity, for the test beside this module.

How: the scratch manager is the real one, since materialising handles touches no disk;
`prepare`, which would create the workspaces, is not called, and `run_prepared` is. The
stage inputs are marked present on the recorder first, because the entry checks them and
nothing places them. Operation boundaries are read back from the recorder: the sweep
calls the two catalog methods after every operation, so a run of catalog calls ends a
group, and the input check's catalog calls before the first operation start none. The
group count is held to the operation count, so an operation that calls a catalog method
itself fails here loudly rather than printing wrong groups. Run as
`python -m tools.run_example`.

Why: pyright says each call type-checks; this says each stage runs to completion, and
lists what the ports still have to declare for it to run on an adapter (ADR-0020 OP-3).
The derivation printout is the drift detector between the design documents and the
declarations: nothing in a pipeline module states an ordering, an edge or the
classification of a derived object.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ag.adapters.fakes.recording import PORT_PROTOCOLS, PortCall, recording_toolbox
from ag.core.graph import derive_stage_dependencies, internal_handles, topological_order
from ag.core.pipeline import Pipeline, Stage, StageRegistry, flatten
from ag.core.policy import classification_of
from ag.core.types import CallIdentity
from ag.ports.table_ops import TableOps
from ag.runtime import stage_entry
from tests.fixtures.example_pipelines.classification_rules import RULES
from tests.fixtures.example_pipelines.pipelines.building.n100_stages import (
    BUILDING_N100,
)
from tests.fixtures.example_pipelines.pipelines.road.n100 import ROAD_N100

PIPELINES: tuple[Pipeline, ...] = (ROAD_N100, BUILDING_N100)

ROOT = "surface_completeness"
"""The scratch root the paths are rendered under; nothing is created there."""

TABLE_PORT = next(name for name, proto in PORT_PROTOCOLS.items() if proto is TableOps)
SWEEP_METHODS = frozenset({TableOps.exists.__name__, TableOps.data_type_of.__name__})
"""What the output sweep and the input check call: the entry's business, not the
operation's, so hidden from the per-operation listing and read as the group boundary."""


@dataclass(frozen=True)
class OperationRun:
    """One operation's port calls under the spy, and those no Protocol declares."""

    identity: CallIdentity
    calls: tuple[PortCall, ...]

    @property
    def undeclared(self) -> tuple[str, ...]:
        """`port.method` for each call to a method no Protocol declares, in order,
        once each."""
        return tuple(
            dict.fromkeys(
                f"{c.port}.{c.method}"
                for c in self.calls
                if not _declared(c.port, c.method)
            )
        )


def _declared(port: str, method: str) -> bool:
    from ag.adapters.fakes.recording import declares

    return declares(port, method)


def short(name: str) -> str:
    """`N100/building/displacement` to `building/displacement`."""
    return "/".join(name.split("/")[1:])


def print_derivations(registry: StageRegistry, order: Sequence[str]) -> None:
    dependencies = derive_stage_dependencies(registry)
    by_name = {stage.qualified_name: stage for stage in registry.stages}

    print("\n=== stage graph (derived from IO; nothing declares an edge) ===\n")
    for stage in registry.stages:
        deps = sorted(dependencies[stage.qualified_name])
        label = short(stage.qualified_name)
        if not deps:
            print(f"  {label:30} <- (external sources only)")
            continue
        for index, dep in enumerate(deps):
            cross = "   <-- cross-pipeline" if by_name[dep].key != stage.key else ""
            print(f"  {label if index == 0 else '':30} <- {short(dep)}{cross}")

    print("\n=== topological order ===\n")
    for index, name in enumerate(order, start=1):
        print(f"  {index}. {short(name)}")

    print("\n=== per stage: exported, and what never leaves the pod ===\n")
    for stage in registry.stages:
        internal = sorted(w.name for w in internal_handles(stage))
        exported = sorted(o.obj.name for o in stage.outputs)
        print(
            f"  {short(stage.qualified_name):32} radius={stage.context_radius_m:>7.0f}m"
        )
        print(f"  {'':32} exported : {exported}")
        print(f"  {'':32} internal : {internal}")

    print("\n=== origin (lineage) against classification (legality) ===\n")
    print(f"  {'object':24} {'origin':34} {'classification'}")
    for obj in registry.producer_of():
        origin = ", ".join(f"{s.dataset}/{s.scale}" for s in obj.origin)
        cls = classification_of(obj, registry, RULES).value
        print(f"  {obj.name:24} {origin:34} {cls}")

    print("\n=== publications ===\n")
    for pipeline in PIPELINES:
        for publish in pipeline.publishes:
            computed = classification_of(publish.obj, registry, RULES)
            effective = publish.reclassify_to or computed
            marker = "  <-- reclassified" if publish.reclassify_to else ""
            print(
                f"  {publish.identity.dataset:22} "
                f"computed={computed.value:10} effective={effective.value}{marker}"
            )


def run_stage(stage: Stage) -> tuple[OperationRun, ...]:
    """Every operation of `stage` through the stage entry on a recording toolbox."""
    toolbox, recorder = recording_toolbox()
    manager = stage_entry.scratch_manager(stage, root=ROOT, table=toolbox.table)
    recorder.written.update(manager.handle(i.handle) for i in stage.inputs)
    stage_entry.run_prepared(stage, manager, toolbox)
    groups = split_on_sweeps(recorder.calls)
    identities = tuple(stage.call_identities().values())
    if len(groups) != len(identities):
        raise AssertionError(
            f"{stage.qualified_name}: {len(groups)} call groups for {len(identities)} "
            "operations; an operation called a catalog method itself, which the sweep "
            "boundary rule does not allow for."
        )
    return tuple(
        OperationRun(identity=identity, calls=calls)
        for identity, calls in zip(identities, groups, strict=True)
    )


def run_every_stage(
    registry: StageRegistry, order: Sequence[str]
) -> list[OperationRun]:
    by_name = {stage.qualified_name: stage for stage in registry.stages}
    return [run for name in order for run in run_stage(by_name[name])]


def split_on_sweeps(calls: Sequence[PortCall]) -> list[tuple[PortCall, ...]]:
    """One group per operation, cut where the output sweep ran; the input check's
    catalog calls before the first operation start no group."""
    groups: list[tuple[PortCall, ...]] = []
    current: list[PortCall] = []
    sweeping = False
    for call in calls:
        if call.port == TABLE_PORT and call.method in SWEEP_METHODS:
            sweeping = bool(current)
            continue
        if sweeping:
            groups.append(tuple(current))
            current = []
            sweeping = False
        current.append(call)
    if current:
        groups.append(tuple(current))
    return groups


def print_runs(runs: Sequence[OperationRun]) -> None:
    print("\n=== port calls per operation, on the recording spy ===\n")
    print(
        "  Every line is a real dispatch through the stage entry; nothing is computed.\n"
    )
    for run in runs:
        print(f"  {run.identity}")
        for call in run.calls:
            print(f"      {call.render()}")
        listed = ", ".join(run.undeclared) if run.undeclared else "none"
        print(f"    undeclared: {listed}")
        print()
    methods = sorted({method for run in runs for method in run.undeclared})
    print(f"  {len(runs)} operations ran to completion.")
    print(f"  {len(methods)} methods no port declares yet: {methods}\n")


def main() -> int:
    registry = flatten(PIPELINES)
    order = topological_order(
        [s.qualified_name for s in registry.stages], derive_stage_dependencies(registry)
    )
    print_derivations(registry, order)
    print_runs(run_every_stage(registry, order))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
