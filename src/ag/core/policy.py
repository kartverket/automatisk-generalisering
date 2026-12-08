"""Classification: where an output may be stored, computed over the stage wiring.

What: `ScaleRanking` orders the scales for the coarser-feeds-finer check and the
scheduling tie-break; `ClassificationRule` is one line of the policy a security reviewer
writes, keyed on values; `external_classification` resolves a declared source against
the rules; `classification_of` is the join over every root that reached the stage
producing an object; `publication_classification` is that answer after any
reclassification.

Why: classification is computed over the wiring, not over `origin`. An object's geometry
can be determined by a restricted input that was never merged into it, so every root
that reaches a stage taints everything the stage produces, context included; the one
human judgement that generalization removed a restriction lives on `reclassify_to`.
Precedence is monotone: a declared source may be more restrictive than a rule, never
less, and nothing matching fails closed, so there is no "which source of truth wins".
ADR-0021 ST-D5, ST-D6.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ag.core.data_objects import (
    DataObject,
    Derived,
    ExternalSource,
    OriginRoot,
    ProductIdentity,
)
from ag.core.pipeline import StageRegistry
from ag.core.types import Classification, DatasetName, Scale


@dataclass(frozen=True)
class ScaleRanking:
    """Finest to coarsest: a ranking, not a sequence.

    Why: its only jobs are making "N25 must not read N100" checkable and supplying a
    deterministic tie-break when several stages are ready at once. It never orders
    execution, which derives from IO.
    """

    order: tuple[Scale, ...]

    def rank(self, scale: Scale) -> int:
        """`RAW` ranks below everything, so anything may read it."""
        return -1 if scale is Scale.RAW else self.order.index(scale)


@dataclass(frozen=True)
class ClassificationRule:
    """One line of the policy: a scale, a dataset name, or both, and what it gives.

    Why: rules live in one file apart from pipeline code, so a security reviewer reads the
    whole policy without reading a pipeline, and a change to it is a reviewable diff. A
    rule keys on values rather than symbols because it is written against a policy
    document and must be able to name a dataset that has no declaration here yet.
    """

    scale: Scale | None
    dataset: DatasetName | None
    gives: Classification

    def matches(self, root: OriginRoot) -> bool:
        return (self.scale is None or self.scale == root.scale) and (
            self.dataset is None or self.dataset == root.dataset
        )


def _from_rules(
    root: OriginRoot, rules: Sequence[ClassificationRule]
) -> Classification:
    """The join of every matching rule; nothing matching fails closed."""
    result = Classification.PREM_ONLY
    matched = [rule.gives for rule in rules if rule.matches(root)]
    if matched:
        result = matched[0]
        for other in matched[1:]:
            result = result.join(other)
    return result


def external_classification(
    source: ExternalSource,
    rules: Sequence[ClassificationRule],
) -> Classification:
    """A declared source against the rules, with monotone precedence: the declaration may
    be more restrictive than the matching rules, freely; less restrictive is not
    expressible here and raises, since declassification lives only on a `Publish`.

    Why: rules key on the source's scale, never the consuming pipeline's. A rule on the
    finest scale applies to that input and restricts the pipeline that reads it whatever
    scale the pipeline produces; evaluating against the pipeline's own scale would silently
    under-restrict. An over-broad rule costs nothing visible, so each rule is checked
    against what is genuinely restricted rather than adopted as a safe guess.
    ADR-0021 ST-D5.
    """
    from_rules = _from_rules(source, rules)
    if from_rules.permits(source.classification):
        return source.classification
    raise ValueError(
        f"{source!r} declares {source.classification.value} but the rules require "
        f"{from_rules.value}. Declassification is only expressible on a Publish, never "
        "on an ExternalSource; a mismatch is human error and is never auto-resolved."
    )


def classification_of(
    obj: DataObject,
    registry: StageRegistry,
    rules: Sequence[ClassificationRule],
    _memo: dict[int, Classification] | None = None,
) -> Classification:
    """The join over every root that reached the stage producing `obj`, walked backward
    through the stage wiring and never through `origin`; context inputs count.

    How: an `ExternalSource` is the rules joined with its declared legality. A
    `ProductIdentity` some pipeline here publishes is that stage's computation with the
    `Publish`'s `reclassify_to` applied, so a consumer reading a declassified product
    gets the declassified answer; one nobody here publishes falls back to the rules. A
    `Derived` is the join over its producing stage's inputs, and one with no producer
    fails closed. Memoised by object identity, since all three types are symbols.
    ADR-0021 ST-D5, ST-D6.
    """
    memo = {} if _memo is None else _memo
    key = id(obj)
    if key in memo:
        return memo[key]

    if isinstance(obj, ExternalSource):
        return external_classification(obj, rules)

    if isinstance(obj, ProductIdentity):
        stage = registry.identity_producer().get(obj)
        if stage is None:
            return _from_rules(obj, rules)
        memo[key] = Classification.PREM_ONLY
        computed = Classification.CLOUD_OK
        for stage_input in stage.inputs:
            computed = computed.join(
                classification_of(stage_input.obj, registry, rules, memo)
            )
        publish = registry.publish_of().get(obj)
        if publish is not None and publish.reclassify_to is not None:
            computed = publish.reclassify_to
        memo[key] = computed
        return computed

    producer = registry.producer_of().get(obj)
    if producer is None:
        return Classification.PREM_ONLY

    memo[key] = Classification.PREM_ONLY
    result = Classification.CLOUD_OK
    for stage_input in producer.inputs:
        result = result.join(classification_of(stage_input.obj, registry, rules, memo))
    memo[key] = result
    return result


def publication_classification(
    obj: Derived,
    registry: StageRegistry,
    rules: Sequence[ClassificationRule],
) -> Classification:
    """What a published object's classification is after any reclassification. Separate
    from `classification_of` so the computed value and the asserted value are both
    visible at the one point that matters, the check against the identity's location."""
    computed = classification_of(obj, registry, rules)
    for pipeline in registry.pipelines.values():
        for publish in pipeline.publishes:
            if publish.obj is obj and publish.reclassify_to is not None:
                return publish.reclassify_to
    return computed
