"""Stage, Pipeline, and the binding between the two IO vocabularies.

What: `StageInput` is a `DataObject`, the `ScratchHandle` it materialises into and its
role; `StageOutput` is a `Derived` and the handle it is produced in; `Stage` is the
partitioned envelope the runtime schedules, with its handle class, its IO, its operations
in listed order and its context radius; `Publish` promotes a `Derived` to a
`ProductIdentity` at the pipeline boundary; `Pipeline` is the stage membership and the
publication list of one (scale, object); `StageRegistry` and `flatten` are where the
pipeline stops existing.

How: the stage is the only place the two vocabularies meet. Everything between its
inputs and its outputs is handles, and an operation output no `StageOutput` names never
leaves the pod, because nothing uploads it. `Stage` gives each `OperationCall` a call
identity at construction and refuses, at import, two functions that share a short name
and one call object listed twice.

Why: a pipeline is real for development, where it is sequenced and tuned, and absent at
runtime, where scale and object survive as tags on each stage; nothing walks a hierarchy.
ADR-0021 ST-1, ST-2; ADR-0020 OP-D8.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ag.core.data_objects import DataObject, Derived, ProductIdentity
from ag.core.handles import ScratchHandle
from ag.core.operations import OperationCall
from ag.core.types import (
    CallIdentity,
    Classification,
    InputRole,
    ObjectName,
    OperationName,
    PipelineKey,
    Scale,
    StageName,
)

CALL_SEPARATOR = ":"
"""Between the stage's qualified name and the operation's short name in a call identity.
Not a legal character in a layer name or a module path, so a call identity never equals a
declared handle's namespace, and the scratch manager renders it away."""


def _check_declared(handle: ScratchHandle, where: str) -> None:
    """Refuses a handle created outside a class body: `__set_name__` never fired, so it
    has no name and would render a path ending in a separator. ADR-0020 OP-D8."""
    if not handle.namespace:
        raise TypeError(
            f"{where}: received an undeclared handle. handle() is only legal as a class "
            "attribute; outside a class body __set_name__ never fires, so the handle has "
            "no name and would render a path ending in a separator."
        )


def _call_identities(
    stage: str, operations: tuple[OperationCall, ...]
) -> dict[OperationCall, CallIdentity]:
    """Each call's identity in declaration order: the stage, `CALL_SEPARATOR` and the
    operation's short name, with `_2`, `_3`, ... on repeats and the first unnumbered,
    the first-unused rule `ScratchScope.child` applies. Refuses two functions that share
    a short name but differ in qualified name, since the rendered workspace would carry
    one name for two bodies, and one call object listed twice, since one object is one
    call. ADR-0020 OP-D2."""
    identities: dict[OperationCall, CallIdentity] = {}
    qualified: dict[OperationName, str] = {}
    issued: set[str] = set()
    for call in operations:
        if call in identities:
            raise TypeError(
                f"{stage}: {identities[call]!r} is listed twice in operations. One "
                "OperationCall object is one call; declare the operation again to run "
                "it again."
            )
        other = qualified.setdefault(call.operation, call.qualified_name)
        if other != call.qualified_name:
            raise TypeError(
                f"{stage}: {other} and {call.qualified_name} share the short name "
                f"{call.operation!r}, which names the call's workspace; rename one."
            )
        short = call.operation
        count = 1
        while short in issued:
            count += 1
            short = f"{call.operation}_{count}"
        issued.add(short)
        identities[call] = f"{stage}{CALL_SEPARATOR}{short}"
    return identities


@dataclass(frozen=True)
class StageInput:
    """One thing the stage downloads, and where it lands.

    What: `role` is PROCESSING or CONTEXT, read by fan-out and never by an operation;
    spatiality is read from the object's data type. A non-spatial object with role
    PROCESSING is refused here, since there is nothing to partition. Nothing else is
    guarded: 0 m with spatial context is legal. ADR-0021 ST-D13, ST-D15.
    """

    obj: DataObject
    handle: ScratchHandle
    role: InputRole

    def __post_init__(self) -> None:
        where = f"StageInput({self.obj!r})"
        _check_declared(self.handle, where)
        if self.role is InputRole.PROCESSING and not self.obj.data_type.spatial:
            raise TypeError(
                f"{where}: a {self.obj.data_type.value} is not spatial and cannot be a "
                f"{InputRole.PROCESSING.value} input, since there is nothing to "
                f"partition. Declare it {InputRole.CONTEXT.value}; a non-spatial context "
                "input reaches every pod whole."
            )


@dataclass(frozen=True)
class StageOutput:
    """One thing the stage uploads, and where it was produced.

    `obj` is a `Derived` and only a `Derived`: a stage produces new objects, and
    promoting one to a published identity is a `Publish`, at the pipeline boundary.
    """

    obj: Derived
    handle: ScratchHandle

    def __post_init__(self) -> None:
        _check_declared(self.handle, f"StageOutput({self.obj!r})")


@dataclass(frozen=True)
class Stage:
    """The partitioned envelope, and the only thing the runtime schedules.

    What: a stage is the span between re-partitionings; operations belong together when
    they prefer the same partition size, which is a judgement about data. Operations run
    in listed order, with no intra-stage graph. `handles` is the class every handle the
    stage touches must come from, which is what makes a handle borrowed from another
    stage's class checkable.

    How: `call_identities` gives each `OperationCall` its identity in declaration order:
    the stage's qualified name, `CALL_SEPARATOR` and the operation's short name, with
    `_2`, `_3`, ... on repeats and the first unnumbered, the rule `ScratchScope.child`
    applies. The stage entry point binds one scratch scope per call with the identity as
    its namespace, and the scratch manager renders it into the call's workspace name.
    Construction refuses two functions that share a short name but differ in qualified
    name, and one call object listed twice. The qualified name's `/` keeps any call
    identity distinct from a declared handle's namespace, which is a dotted module path.

    Why: scale and object are tags, repeated on every stage rather than inherited, so a
    bare stage can say what it is; a validation check confirms each agrees with its
    pipeline, since a stage is constructed before the pipeline that lists it. ADR-0021
    ST-D10; ADR-0020 OP-D2, OP-D8.
    """

    name: StageName
    scale: Scale
    object_name: ObjectName
    handles: type[object]
    inputs: tuple[StageInput, ...]
    outputs: tuple[StageOutput, ...]
    operations: tuple[OperationCall, ...]
    context_radius_m: float
    """The halo: a stage parameter applied by fan-out, invisible to operations.

    Operations never see partitions, so this is the one place a stage author reasons
    about partition boundaries. The requirement is transitive and compounds across the
    operations in the stage, since each works on the last one's output, and it is not
    derivable from code: it is measured by running the stage at two partition counts and
    diffing. 0 m states that nothing in the stage consults a neighbour; the model does not
    guard it, so it is a claim about the logic that a reviewer can challenge. ADR-0021
    ST-D17; ADR-0019 PC-D2.
    """

    def __post_init__(self) -> None:
        _call_identities(self.qualified_name, self.operations)

    @property
    def key(self) -> PipelineKey:
        return (self.scale, self.object_name)

    @property
    def qualified_name(self) -> str:
        return f"{self.scale}/{self.object_name}/{self.name}"

    def call_identities(self) -> Mapping[OperationCall, CallIdentity]:
        """Each call's identity, in declaration order; see the class docstring."""
        return _call_identities(self.qualified_name, self.operations)

    def consumes(self) -> tuple[DataObject, ...]:
        return tuple(i.obj for i in self.inputs)

    def produces(self) -> tuple[Derived, ...]:
        return tuple(o.obj for o in self.outputs)

    def processing_inputs(self) -> tuple[StageInput, ...]:
        return tuple(i for i in self.inputs if i.role is InputRole.PROCESSING)

    def all_handles(self) -> tuple[ScratchHandle, ...]:
        """Every declared handle this stage touches, in declaration order."""
        return (
            tuple(i.handle for i in self.inputs)
            + tuple(o.handle for o in self.outputs)
            + tuple(h for call in self.operations for h in call.handles())
        )

    def __repr__(self) -> str:
        return f"Stage({self.qualified_name})"


@dataclass(frozen=True)
class Publish:
    """Promotes a derived object to a published identity, at the pipeline boundary.

    Why: which outputs are products that external consumers depend on is a human
    decision, so it is declared. `reclassify_to` is the one place a human may assert a
    product is less restricted than what produced it; it takes effect at publication,
    one auditable point, and is per output so that a pipeline publishing a generalized
    product beside diagnostics that kept the detail cannot cover both with one word.
    ADR-0021 ST-D3, ST-D5.
    """

    obj: Derived
    identity: ProductIdentity
    reclassify_to: Classification | None = None


@dataclass(frozen=True)
class Pipeline:
    """One (scale, object): a development artifact, not a runtime one.

    What: `stages` is the membership list, not an order, since order derives from stage
    IO; `publishes` is the one genuinely underivable thing here. Locations and legality
    live on the declared sources and products, legality is computed per object over the
    wiring, and there is one environment, so a pipeline carries no list of external
    inputs. ADR-0021 ST-D5; ADR-0018 Direction 6.
    """

    scale: Scale
    object_name: ObjectName
    stages: tuple[Stage, ...]
    publishes: tuple[Publish, ...] = ()

    @property
    def key(self) -> PipelineKey:
        return (self.scale, self.object_name)


@dataclass(frozen=True)
class StageRegistry:
    """Every stage in the system, flat. What the runtime and every check see."""

    stages: tuple[Stage, ...]
    pipelines: Mapping[PipelineKey, Pipeline]

    def producer_of(self) -> Mapping[Derived, Stage]:
        """Which stage produces each derived object. The one-producer rule is what makes
        this a function rather than a relation; validation enforces it."""
        producer: dict[Derived, Stage] = {}
        for stage in self.stages:
            for obj in stage.produces():
                producer.setdefault(obj, stage)
        return producer

    def published(self) -> frozenset[Derived]:
        return frozenset(
            publish.obj
            for pipeline in self.pipelines.values()
            for publish in pipeline.publishes
        )

    def identity_producer(self) -> Mapping[ProductIdentity, Stage]:
        """Which stage produces each published identity: the link between pipelines.

        Why: a consumer names the identity, the producer names the `Derived` it
        promotes, and the two are different objects, so matching on the `Derived` alone
        would leave the two pipelines looking independent and schedulable in either
        order. An identity nothing here publishes has no entry; its consumers read its
        declared location. ADR-0021 ST-D4.
        """
        producer: dict[ProductIdentity, Stage] = {}
        produced_by = self.producer_of()
        for pipeline in self.pipelines.values():
            for publish in pipeline.publishes:
                stage = produced_by.get(publish.obj)
                if stage is not None:
                    producer.setdefault(publish.identity, stage)
        return producer

    def publish_of(self) -> Mapping[ProductIdentity, Publish]:
        """The `Publish` that promotes each identity; carries `reclassify_to`, which
        classification needs when one pipeline reads another's product."""
        return {
            publish.identity: publish
            for pipeline in self.pipelines.values()
            for publish in pipeline.publishes
        }

    def pipeline_of(self, stage: Stage) -> Pipeline:
        return self.pipelines[stage.key]


def flatten(pipelines: Sequence[Pipeline]) -> StageRegistry:
    """Where the pipeline stops existing."""
    return StageRegistry(
        stages=tuple(stage for pipeline in pipelines for stage in pipeline.stages),
        pipelines={pipeline.key: pipeline for pipeline in pipelines},
    )
