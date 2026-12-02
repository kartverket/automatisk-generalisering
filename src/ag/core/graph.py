"""Dependency derivation: one rule, applied to stages.

What: stage B depends on stage A when B's declared inputs include one of A's declared
outputs, as the `Derived` itself or as the `ProductIdentity` a `Publish` promotes it to.
`derive_stage_dependencies` builds that one graph over every stage; `topological_order`
orders any such graph deterministically; `operation_order`, `internal_handles` and
`edge_scope` read three facts off the declarations.

Why: nothing declares a dependency and nothing declares a sequence. Under the
one-producer rule a declared edge carries no ordering information the IO does not, and
IO must be declared anyway for the pod, for pinning and for classification; splitting a
stage in two leaves every consumer unchanged, because consumers depend on the data. The
one thing derivation cannot express is an order with no data reason, which the ban on
in-place mutation makes moot. ADR-0021 ST-D3, ST-D4.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence

from ag.core.data_objects import Derived, ProductIdentity
from ag.core.handles import ScratchHandle
from ag.core.pipeline import Stage, StageRegistry
from ag.core.types import CallIdentity, StorageScope


def topological_order[NodeT: Hashable](
    nodes: Sequence[NodeT],
    dependencies: Mapping[NodeT, frozenset[NodeT]],
) -> tuple[NodeT, ...]:
    """Kahn's algorithm, ties broken by position in `nodes`, so the result is
    deterministic and diffable across runs. Raises on a cycle; validation reports the
    members first, which is the better error."""
    position = {node: index for index, node in enumerate(nodes)}
    remaining = {node: set(dependencies.get(node, frozenset())) for node in nodes}
    ordered: list[NodeT] = []

    while remaining:
        ready = sorted(
            (node for node, deps in remaining.items() if not deps),
            key=lambda node: position[node],
        )
        if not ready:
            raise ValueError(f"cycle among: {sorted(str(n) for n in remaining)}")
        for node in ready:
            ordered.append(node)
            del remaining[node]
        for deps in remaining.values():
            deps.difference_update(ready)

    return tuple(ordered)


def derive_stage_dependencies(
    registry: StageRegistry,
) -> Mapping[str, frozenset[str]]:
    """One graph over all stages, keyed by qualified name: there is no pipeline-level
    graph, because there is no pipeline at runtime.

    How: an edge arises two ways. By object identity, when the consumer names the very
    `Derived` a stage produces, the intra-pipeline case; and by published identity, when
    the consumer names a `ProductIdentity` some pipeline publishes, the cross-pipeline
    case. Missing the second leaves two pipelines looking independent, so a product would
    be built against whatever its input happened to be in the archive, with no error
    anywhere. ADR-0021 ST-D4.
    """
    producer = registry.producer_of()
    by_identity = registry.identity_producer()

    def upstream(stage: Stage) -> frozenset[str]:
        names: set[str] = set()
        for obj in stage.consumes():
            if isinstance(obj, Derived) and obj in producer:
                names.add(producer[obj].qualified_name)
            elif isinstance(obj, ProductIdentity) and obj in by_identity:
                names.add(by_identity[obj].qualified_name)
        return frozenset(names) - {stage.qualified_name}

    return {stage.qualified_name: upstream(stage) for stage in registry.stages}


def operation_order(stage: Stage) -> tuple[CallIdentity, ...]:
    """The call identities in listed order. Exists only to make explicit that the list
    is the order: within one pod, in one workspace, a derived order would add a mechanism
    to reproduce what the author already wrote, and validation checks the list instead."""
    return tuple(stage.call_identities().values())


def internal_handles(stage: Stage) -> frozenset[ScratchHandle]:
    """Declared handles that live and die inside the pod: written by some operation and
    named by no `StageOutput`. Each is a round trip saved relative to giving its producer
    a stage of its own, which is most of why grouping pays."""
    exported = {out.handle for out in stage.outputs}
    written = {handle for call in stage.operations for handle in call.writes()}
    return frozenset(written - exported)


def edge_scope(producer: Stage, consumer: Stage) -> StorageScope:
    """Which namespace an edge crosses, derived from the tags and never declared: one
    stage is pod-local, one pipeline is run scratch, and a pipeline boundary goes through
    the archive even though no pipeline object exists at runtime."""
    if producer is consumer:
        return StorageScope.POD_LOCAL
    if producer.key == consumer.key:
        return StorageScope.RUN_SCRATCH
    return StorageScope.ARCHIVE
