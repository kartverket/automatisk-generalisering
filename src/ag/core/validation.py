"""Static validation: no cluster, no credentials, no data, no engine.

What: one entry point, `validate`, run in CI and again at orchestrator startup, and the
checks it runs, split by vocabulary: inside a stage at the handle level, across stages at
the data-object level. The acyclicity, coarser-input and publication checks are specified
by their docstrings and not yet implemented; `validate` runs the implemented checks, and
each of the three joins it when it is written.

How: findings accumulate rather than raise, so one run reports everything wrong at once.
A finding about one call names the call identity, so two calls of one operation report
apart; a finding about one handle names the stage's qualified name and the handle's name.
The own-handles check compares a handle's namespace with `namespace_of` the stage's
handle class, which is what `__set_name__` stamps.

Why: nothing that can fail at import may be deferred to plan, and nothing that can fail
at plan may be deferred to the pod, so this module holds exactly what cannot be made
structural or checked at import, and each check's docstring says why it is here. Two
claims about data are not checkable here at all, that the operations in a stage share a
partitioning and that the context radius is wide enough; both are tested by running a
stage at two partition counts and diffing. ADR-0021 ST-D4, ST-D10.
"""

from __future__ import annotations

from collections.abc import Sequence

from ag.core.data_objects import (
    Derived,
    ExternalSource,
    OriginRoot,
    ProductIdentity,
    origin_roots,
)
from ag.core.findings import Finding, Severity
from ag.core.handles import ScratchHandle, namespace_of
from ag.core.pipeline import Stage, StageRegistry
from ag.core.policy import ClassificationRule, ScaleRanking
from ag.core.types import CallIdentity, Location, PipelineKey


def _error(where: str, message: str) -> Finding:
    return Finding(Severity.ERROR, where, message)


def _warning(where: str, message: str) -> Finding:
    return Finding(Severity.WARNING, where, message)


def validate(
    registry: StageRegistry,
    ranking: ScaleRanking,
    rules: Sequence[ClassificationRule],
) -> list[Finding]:
    """Every implemented static check, in one pass.

    Takes the registry rather than one pipeline: over half these invariants are
    cross-pipeline, and a per-pipeline entry point could only check the other half.
    `ranking` and `rules` are taken now so that every caller already passes what the
    coarser-input and publication checks will read.
    """
    del ranking, rules
    findings: list[Finding] = []
    for stage in registry.stages:
        findings.extend(check_operations_produce_something(stage))
        findings.extend(check_one_writer_per_handle(stage))
        findings.extend(check_operation_order(stage))
        findings.extend(check_stage_io_is_wired(stage))
        findings.extend(check_stage_uses_own_handles(stage))
        findings.extend(warn_unused_handles(stage))
    findings.extend(check_stage_tags_match_pipeline(registry))
    findings.extend(check_derived_names_unique(registry))
    findings.extend(check_one_producer(registry))
    findings.extend(check_one_publisher_per_identity(registry))
    findings.extend(check_unique_locations(registry))
    findings.extend(check_origin_is_reachable(registry))
    findings.extend(check_no_self_read(registry))
    return findings


# ---------------------------------------------------------------------------
# Inside a stage: the handle level
# ---------------------------------------------------------------------------


def check_operations_produce_something(stage: Stage) -> list[Finding]:
    """Every operation declares at least one output.

    Not structural: an operation with no `Out` parameter is a legal function, and only
    its use in a stage makes the omission a defect. One that consumes and produces nothing
    is dead code or an undeclared in-place mutation, which anything deriving dependencies
    from declared IO would schedule as a leaf, possibly beside a writer of the same data.
    """
    return [
        _error(
            identity,
            "operation declares no output; either dead code or an undeclared in-place "
            "mutation of one of its inputs",
        )
        for call, identity in stage.call_identities().items()
        if not call.outputs
    ]


def check_one_writer_per_handle(stage: Stage) -> list[Finding]:
    """Each handle is written by at most one operation in the stage.

    Not structural: it is a property of the operation list, which is data. Two writers is
    the intra-stage form of in-place mutation, and makes the second one's effect invisible
    to anything reading the declarations. Reading is unconstrained.
    """
    writers: dict[ScratchHandle, list[CallIdentity]] = {}
    for call, identity in stage.call_identities().items():
        for handle in call.writes():
            writers.setdefault(handle, []).append(identity)
    return [
        _error(
            f"{stage.qualified_name}/{handle.name}",
            f"written by more than one operation: {sorted(calls)}",
        )
        for handle, calls in writers.items()
        if len(calls) > 1
    ]


def check_operation_order(stage: Stage) -> list[Finding]:
    """No operation reads a handle that a later operation writes.

    Operations run in listed order, so this is the whole correctness condition for the
    list, and the reason no intra-stage graph is needed: the author's order is checked,
    not derived. A stage input is available from the start; anything else must have been
    written by an earlier operation.
    """
    available = {stage_input.handle for stage_input in stage.inputs}
    findings: list[Finding] = []
    for call, identity in stage.call_identities().items():
        for handle in call.reads():
            if handle not in available:
                findings.append(
                    _error(
                        identity,
                        f"reads {handle.name!r} before anything writes it; either it is "
                        "missing from the stage inputs, or the operation list is out of "
                        "order",
                    )
                )
        available.update(call.writes())
    return findings


def check_stage_io_is_wired(stage: Stage) -> list[Finding]:
    """Declared stage IO is used: an input nothing reads downloads data for nothing, once
    per partition, and an output nothing writes fails at upload after all the work."""
    read = {handle for call in stage.operations for handle in call.reads()}
    written = {handle for call in stage.operations for handle in call.writes()}
    findings = [
        _error(
            f"{stage.qualified_name}/{si.handle.name}",
            f"declared as a stage input from {si.obj!r} but no operation reads it; "
            "this downloads data nothing uses, once per partition",
        )
        for si in stage.inputs
        if si.handle not in read
    ]
    findings.extend(
        _error(
            f"{stage.qualified_name}/{so.handle.name}",
            f"declared as the stage output for {so.obj!r} but no operation writes it; "
            "the stage would fail at upload after all its work",
        )
        for so in stage.outputs
        if so.handle not in written
    )
    return findings


def check_stage_uses_own_handles(stage: Stage) -> list[Finding]:
    """Every handle a stage touches comes from the handle class it declares.

    Not structural, and not catchable at import: a handle from another stage's class is
    a perfectly good `ScratchHandle` and type-checks wherever one is accepted, and it
    resolves to a path in a workspace this pod never creates. This is the check
    `Stage.handles` exists for. ADR-0020 OP-D8.
    """
    expected = namespace_of(stage.handles)
    seen: dict[str, set[str]] = {}
    for handle in stage.all_handles():
        if handle.namespace != expected:
            seen.setdefault(handle.namespace, set()).add(handle.name)
    return [
        _error(
            stage.qualified_name,
            f"uses handles from {namespace!r} ({sorted(names)}) but declares "
            f"handles={expected!r}. A handle from another stage's class resolves to "
            "a path in that stage's workspace, which this pod never creates.",
        )
        for namespace, names in seen.items()
    ]


def warn_unused_handles(stage: Stage) -> list[Finding]:
    """A handle written by an operation, read by nothing and named by no `StageOutput`.
    Legal, usually dead work, hence a warning."""
    read = {handle for call in stage.operations for handle in call.reads()}
    exported = {so.handle for so in stage.outputs}
    return [
        _warning(
            f"{stage.qualified_name}/{handle.name}",
            f"written by {identity} but read by nothing and named by no StageOutput; "
            "the work that produced it is discarded",
        )
        for call, identity in stage.call_identities().items()
        for handle in call.writes()
        if handle not in read and handle not in exported
    ]


# ---------------------------------------------------------------------------
# Across stages: the data-object level
# ---------------------------------------------------------------------------


def check_stage_tags_match_pipeline(registry: StageRegistry) -> list[Finding]:
    """Every stage agrees with its pipeline on scale and object.

    Cannot be an import-time check: a stage is constructed before the pipeline that
    lists it. A mismatch is not cosmetic, since the tags reach the scratch path, run
    selection and the job name, so a stage tagged with the wrong scale writes into
    another pipeline's prefix. ADR-0021 ST-D10.
    """
    return [
        _error(
            stage.qualified_name,
            f"tagged ({stage.scale}, {stage.object_name}) but listed by the "
            f"pipeline ({pipeline.scale}, {pipeline.object_name})",
        )
        for pipeline in registry.pipelines.values()
        for stage in pipeline.stages
        if stage.key != pipeline.key
    ]


def check_derived_names_unique(registry: StageRegistry) -> list[Finding]:
    """Derived names are unique within a pipeline.

    Why: the name is a value, declared once, and the scratch location is built from it;
    `Derived` has identity equality, so two distinct objects sharing a name compute the
    same location and one silently overwrites the other, which the one-producer check
    cannot see. Per pipeline is stricter than the path scheme, which carries a stage
    segment, requires: regrouping operations across stages is meant to be a free edit,
    and a regroup that merges two stages would turn a latent duplicate into an overwrite.
    """
    producer = registry.producer_of()
    by_pipeline: dict[PipelineKey, dict[str, list[str]]] = {}
    for obj, stage in producer.items():
        names = by_pipeline.setdefault(stage.key, {})
        names.setdefault(obj.name, []).append(stage.qualified_name)

    return [
        _error(
            f"{scale}/{object_name}/{name}",
            f"more than one Derived declares the name {name!r} in this pipeline "
            f"(produced by {sorted(set(stages))}); these compute the same scratch "
            "location and would overwrite each other",
        )
        for (scale, object_name), names in by_pipeline.items()
        for name, stages in names.items()
        if len(stages) > 1
    ]


def check_one_producer(registry: StageRegistry) -> list[Finding]:
    """Exactly one stage produces each `Derived`: a precondition for derivation, not
    hygiene, since two producers make the edge ambiguous and derivation silently picks
    one."""
    producers: dict[Derived, list[str]] = {}
    for stage in registry.stages:
        for obj in stage.produces():
            producers.setdefault(obj, []).append(stage.qualified_name)
    return [
        _error(
            f"{obj!r}",
            f"produced by more than one stage: {sorted(stages)}; the dependency edge "
            "is ambiguous and derivation would silently pick one",
        )
        for obj, stages in producers.items()
        if len(stages) > 1
    ]


def check_one_publisher_per_identity(registry: StageRegistry) -> list[Finding]:
    """No two pipelines publish the same `ProductIdentity`.

    The cross-pipeline twin of the one-producer check, and not covered by it: two
    pipelines can publish two different `Derived` objects to one identity, so every
    object has one producer and the identity still has two, and the registry's lookups
    keep the first and drop the loser without a word.
    """
    publishers: dict[ProductIdentity, list[str]] = {}
    for pipeline in registry.pipelines.values():
        for publish in pipeline.publishes:
            publishers.setdefault(publish.identity, []).append(
                f"{pipeline.scale}/{pipeline.object_name}"
            )
    return [
        _error(
            f"{identity!r}",
            f"published by more than one pipeline: {sorted(pipelines)}",
        )
        for identity, pipelines in publishers.items()
        if len(pipelines) > 1
    ]


def _location_key(location: Location) -> str:
    """The form two locations are compared in: a trailing slash and letter case do not
    make a different location."""
    return location.rstrip("/").casefold()


def _declared_roots(registry: StageRegistry) -> list[OriginRoot]:
    """Every source and product the registry reaches, each object once."""
    roots: dict[OriginRoot, None] = {}
    for stage in registry.stages:
        for obj in stage.consumes():
            roots.update(dict.fromkeys(origin_roots(obj)))
        for produced in stage.produces():
            roots.update(dict.fromkeys(produced.origin))
    for pipeline in registry.pipelines.values():
        roots.update(dict.fromkeys(publish.identity for publish in pipeline.publishes))
    return list(roots)


def check_unique_locations(registry: StageRegistry) -> list[Finding]:
    """No two declared sources or products share a location.

    Why: `ExternalSource` and `ProductIdentity` have identity equality, so the
    one-publisher check cannot see two separately declared identities at one location,
    and the second stage to upload overwrites the first one's data with no lock and no
    error. Sources are compared too: a product at a source's location overwrites its
    input, and two sources there are one dataset declared twice, which can disagree on
    classification. Locations are compared without a trailing slash and without regard
    to case. Sees only what the registry reaches: a declaration nothing publishes or
    reads cannot be written to.
    """
    by_location: dict[str, list[OriginRoot]] = {}
    for root in _declared_roots(registry):
        by_location.setdefault(_location_key(root.location), []).append(root)
    return [
        _error(
            location,
            f"declared more than once at this location: {sorted(map(repr, roots))}; "
            "the second to be written would overwrite the first",
        )
        for location, roots in by_location.items()
        if len(roots) > 1
    ]


def check_origin_is_reachable(registry: StageRegistry) -> list[Finding]:
    """A `Derived`'s declared origin is reachable through the wiring.

    `origin` is a human judgement and cannot be derived, but every root it names must
    reach the producing stage, directly or transitively; this catches an object given the
    wrong origin, which matters because origin drives identity. The converse is not
    checked: a stage may read roots that are not in its output's origin, which is the
    point of separating origin from legality.
    """
    producer = registry.producer_of()
    findings: list[Finding] = []
    for obj, stage in producer.items():
        reachable = _reachable_roots(stage, registry, set())
        for root in obj.origin:
            if root not in reachable:
                findings.append(
                    _error(
                        f"{stage.qualified_name}/{obj.name}",
                        f"declares origin {root!r}, but that root never reaches this "
                        "stage through any input chain",
                    )
                )
    return findings


def _reachable_roots(
    stage: Stage,
    registry: StageRegistry,
    seen: set[str],
) -> frozenset[OriginRoot]:
    if stage.qualified_name in seen:
        return frozenset()
    seen.add(stage.qualified_name)
    producer = registry.producer_of()
    by_identity = registry.identity_producer()
    found: set[OriginRoot] = set()
    for stage_input in stage.inputs:
        obj = stage_input.obj
        if isinstance(obj, ExternalSource):
            found.add(obj)
        elif isinstance(obj, ProductIdentity):
            found.add(obj)
            upstream = by_identity.get(obj)
            if upstream is not None:
                found.update(_reachable_roots(upstream, registry, seen))
        else:
            found.update(origin_roots(obj))
            upstream = producer.get(obj)
            if upstream is not None:
                found.update(_reachable_roots(upstream, registry, seen))
    return frozenset(found)


def check_stage_graph_acyclic(registry: StageRegistry) -> list[Finding]:
    """The stage graph is acyclic, which does not follow from the operations being
    sensible: grouping is manual, so an operation sequence that is fine can put its first
    and third operations in one stage and the second in another, and the two stages
    deadlock. The main way a bad grouping fails, invisible unless checked, and the fix is
    always a regrouping, never a declaration change."""
    raise NotImplementedError(
        "Kahn over graph.derive_stage_dependencies; report the cycle members and, "
        "ideally, the object chain that induced it"
    )


def check_no_coarser_input(
    registry: StageRegistry,
    ranking: ScaleRanking,
) -> list[Finding]:
    """No input ranks coarser than the consuming stage's own scale. Free, because the
    ranking exists anyway; `RAW` ranks below everything, so it never trips."""
    raise NotImplementedError


def check_no_self_read(registry: StageRegistry) -> list[Finding]:
    """No pipeline reads an identity it publishes.

    Not covered by the one-producer check, since there is still exactly one producer. It
    is the failure mode of pointing a ladder input at the pipeline's own scale. A symbol
    comparison, so it also catches the case where the two would have been spelled
    differently. ADR-0021 ST-D4.
    """
    findings: list[Finding] = []
    for pipeline in registry.pipelines.values():
        published = {publish.identity for publish in pipeline.publishes}
        for stage in pipeline.stages:
            for obj in stage.consumes():
                if isinstance(obj, ProductIdentity) and obj in published:
                    findings.append(
                        _error(
                            stage.qualified_name,
                            f"reads {obj!r}, which this pipeline publishes; a ladder "
                            "input pointed at its own scale",
                        )
                    )
    return findings


def check_publications(
    registry: StageRegistry,
    rules: Sequence[ClassificationRule],
) -> list[Finding]:
    """Every publication destination is consistent with its classification.

    Must run before any pod is created: discovering at the end of a long run that fan-in
    may not write its output is the worst available failure mode. The destination comes
    from the `Publish`'s `ProductIdentity`, which is what makes this checkable for a
    product nobody consumes. Waits for a location that carries a storage classification.
    ADR-0021 ST-D5.
    """
    raise NotImplementedError(
        "for each Publish: policy.publication_classification(publish.obj, ...) must "
        "permit storage at publish.identity.location; a restricted object bound for a "
        "location its classification does not permit is the error to catch"
    )
