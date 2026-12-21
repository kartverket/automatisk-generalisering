"""The static checks over the example registry and over one broken stage per check.

What: the clean registry validates with no findings, which is what catches a check that
fires on every stage; each implemented check reports its one defect and names the call
identity, or the stage and the handle; the three unimplemented checks say so; a finding
renders as severity, where and message.
"""

from __future__ import annotations

import pytest

from ag.core.data_objects import Derived, ExternalSource, ProductIdentity
from ag.core.findings import Finding, Severity
from ag.core.handles import In, handle, namespace_of
from ag.core.operations import OperationCall, operation
from ag.core.pipeline import (
    CALL_SEPARATOR,
    Pipeline,
    Publish,
    Stage,
    StageInput,
    StageOutput,
    flatten,
)
from ag.core.types import Classification, InputRole, ObjectName, Scale
from ag.core.validation import (
    check_derived_names_unique,
    check_no_coarser_input,
    check_no_self_read,
    check_one_producer,
    check_one_publisher_per_identity,
    check_one_writer_per_handle,
    check_operation_order,
    check_operations_produce_something,
    check_origin_is_reachable,
    check_publications,
    check_stage_graph_acyclic,
    check_stage_io_is_wired,
    check_stage_tags_match_pipeline,
    check_stage_uses_own_handles,
    check_unique_locations,
    validate,
    warn_unused_handles,
)
from tests.unit.core import example_stages as ex

THIN = ex.THIN_ROADS.qualified_name


def _thin() -> OperationCall:
    return ex.thin(
        roads=ex.Thinning.roads, names=ex.Thinning.names, output=ex.Thinning.thinned
    )


def _stage(
    *,
    operations: tuple[OperationCall, ...],
    inputs: tuple[StageInput, ...] = ex.THIN_ROADS.inputs,
    outputs: tuple[StageOutput, ...] = ex.THIN_ROADS.outputs,
    handles: type[object] = ex.Thinning,
    name: str = ex.THIN_ROADS.name,
    scale: Scale = Scale.N100,
) -> Stage:
    """The thinning stage with one thing changed."""
    return Stage(
        name=name,
        scale=scale,
        object_name=ObjectName.ROAD,
        handles=handles,
        inputs=inputs,
        outputs=outputs,
        operations=operations,
        context_radius_m=0.0,
    )


def _smoothing_stage(name: str, produces: Derived) -> Stage:
    return Stage(
        name=name,
        scale=Scale.N100,
        object_name=ObjectName.ROAD,
        handles=ex.Smoothing,
        inputs=(
            StageInput(
                obj=ex.THINNED, handle=ex.Smoothing.thinned, role=InputRole.PROCESSING
            ),
        ),
        outputs=(StageOutput(obj=produces, handle=ex.Smoothing.smoothed),),
        operations=(
            ex.smooth(roads=ex.Smoothing.thinned, output=ex.Smoothing.smoothed),
        ),
        context_radius_m=0.0,
    )


def _road_pipeline(*stages: Stage, publishes: tuple[Publish, ...] = ()) -> Pipeline:
    return Pipeline(
        scale=Scale.N100,
        object_name=ObjectName.ROAD,
        stages=stages,
        publishes=publishes,
    )


def test_validate_on_the_clean_registry_reports_nothing() -> None:
    assert validate(ex.registry(), ex.RANKING, ex.RULES) == []


def test_a_finding_renders_its_severity_where_and_message() -> None:
    finding = Finding(Severity.WARNING, "n100/road/thin_roads", "dead work")
    assert str(finding) == "warning: n100/road/thin_roads: dead work"


# ---------------------------------------------------------------------------
# Inside a stage
# ---------------------------------------------------------------------------


def test_an_operation_with_no_output_is_reported_under_its_call_identity() -> None:
    @operation
    def look(*, roads: In) -> None: ...

    stage = _stage(operations=(_thin(), look(roads=ex.Thinning.thinned)))
    [finding] = check_operations_produce_something(stage)
    assert finding.severity is Severity.ERROR
    assert finding.where == f"{THIN}{CALL_SEPARATOR}look"
    assert "declares no output" in finding.message


def test_two_writers_of_one_handle_are_reported_by_call_identity() -> None:
    stage = _stage(operations=(_thin(), _thin()))
    [finding] = check_one_writer_per_handle(stage)
    assert finding.where == f"{THIN}/thinned"
    assert f"{THIN}{CALL_SEPARATOR}thin'" in finding.message
    assert f"{THIN}{CALL_SEPARATOR}thin_2'" in finding.message


def test_a_read_before_its_writer_is_reported() -> None:
    class Twice:
        roads = handle()
        between = handle()
        smoothed = handle()

    stage = _stage(
        handles=Twice,
        inputs=(
            StageInput(obj=ex.THINNED, handle=Twice.roads, role=InputRole.PROCESSING),
        ),
        outputs=(StageOutput(obj=ex.SMOOTHED, handle=Twice.smoothed),),
        operations=(
            ex.smooth(roads=Twice.between, output=Twice.smoothed),
            ex.smooth(roads=Twice.roads, output=Twice.between),
        ),
    )
    [finding] = check_operation_order(stage)
    assert finding.where == f"{THIN}{CALL_SEPARATOR}smooth"
    assert "reads 'between' before anything writes it" in finding.message


def test_unread_inputs_and_unwritten_outputs_are_reported_by_handle() -> None:
    stage = _stage(operations=())
    findings = check_stage_io_is_wired(stage)
    assert [f.where for f in findings] == [
        f"{THIN}/roads",
        f"{THIN}/names",
        f"{THIN}/thinned",
    ]
    assert all(f.severity is Severity.ERROR for f in findings)


def test_handles_from_another_class_are_reported_and_own_handles_are_not() -> None:
    assert check_stage_uses_own_handles(ex.THIN_ROADS) == []
    stage = _stage(handles=ex.Smoothing, operations=(_thin(),))
    [finding] = check_stage_uses_own_handles(stage)
    assert finding.where == THIN
    assert namespace_of(ex.Thinning) in finding.message
    assert namespace_of(ex.Smoothing) in finding.message
    assert "['names', 'roads', 'thinned']" in finding.message


def test_a_handle_written_read_by_nothing_and_unexported_is_a_warning() -> None:
    class Twice:
        roads = handle()
        between = handle()
        smoothed = handle()

    stage = _stage(
        handles=Twice,
        inputs=(
            StageInput(obj=ex.THINNED, handle=Twice.roads, role=InputRole.PROCESSING),
        ),
        outputs=(StageOutput(obj=ex.SMOOTHED, handle=Twice.smoothed),),
        operations=(
            ex.smooth(roads=Twice.roads, output=Twice.between),
            ex.smooth(roads=Twice.roads, output=Twice.smoothed),
        ),
    )
    [finding] = warn_unused_handles(stage)
    assert finding.severity is Severity.WARNING
    assert finding.where == f"{THIN}/between"
    assert f"written by {THIN}{CALL_SEPARATOR}smooth " in finding.message


# ---------------------------------------------------------------------------
# Across stages
# ---------------------------------------------------------------------------


def test_a_stage_tagged_unlike_its_pipeline_is_reported() -> None:
    mistagged = Pipeline(
        scale=Scale.N50, object_name=ObjectName.ROAD, stages=(ex.THIN_ROADS,)
    )
    [finding] = check_stage_tags_match_pipeline(flatten((mistagged,)))
    assert finding.where == THIN
    assert "listed by the pipeline (n50, road)" in finding.message


def test_two_derived_objects_sharing_a_name_in_one_pipeline_are_reported() -> None:
    first = Derived("same", origin=(ex.ROADS_RAW,))
    second = Derived("same", origin=(ex.ROADS_RAW,))
    pipeline = _road_pipeline(
        _smoothing_stage("first", first), _smoothing_stage("second", second)
    )
    [finding] = check_derived_names_unique(flatten((pipeline,)))
    assert finding.where == "n100/road/same"
    assert "['n100/road/first', 'n100/road/second']" in finding.message


def test_two_producers_of_one_derived_object_are_reported() -> None:
    pipeline = _road_pipeline(
        _smoothing_stage("first", ex.SMOOTHED), _smoothing_stage("second", ex.SMOOTHED)
    )
    [finding] = check_one_producer(flatten((pipeline,)))
    assert finding.where == repr(ex.SMOOTHED)
    assert "['n100/road/first', 'n100/road/second']" in finding.message


def test_two_pipelines_publishing_one_identity_are_reported() -> None:
    other = Derived("other_roads", origin=(ex.ROADS_RAW,))
    n50 = Pipeline(
        scale=Scale.N50,
        object_name=ObjectName.ROAD,
        stages=(),
        publishes=(Publish(obj=other, identity=ex.N100_ROAD),),
    )
    [finding] = check_one_publisher_per_identity(flatten((ex.ROAD_N100, n50)))
    assert finding.where == repr(ex.N100_ROAD)
    assert "['n100/road', 'n50/road']" in finding.message


def test_an_origin_that_never_reaches_the_stage_is_reported() -> None:
    wrong = Derived("wrong", origin=(ex.BUILDINGS_RAW,))
    stage = _stage(
        outputs=(StageOutput(obj=wrong, handle=ex.Thinning.thinned),),
        operations=(_thin(),),
    )
    [finding] = check_origin_is_reachable(flatten((_road_pipeline(stage),)))
    assert finding.where == f"{THIN}/wrong"
    assert repr(ex.BUILDINGS_RAW) in finding.message


def test_a_pipeline_reading_what_it_publishes_is_reported() -> None:
    stage = _stage(
        inputs=(
            StageInput(
                obj=ex.N100_ROAD, handle=ex.Thinning.roads, role=InputRole.CONTEXT
            ),
        ),
        operations=(_thin(),),
    )
    pipeline = _road_pipeline(
        stage, publishes=(Publish(obj=ex.THINNED, identity=ex.N100_ROAD),)
    )
    [finding] = check_no_self_read(flatten((pipeline,)))
    assert finding.where == THIN
    assert "which this pipeline publishes" in finding.message


def _publishing(location: str, dataset: str = "Other") -> Pipeline:
    """A stage-less pipeline publishing a fresh identity at `location`."""
    identity = ProductIdentity(scale=Scale.N50, dataset=dataset, location=location)
    return Pipeline(
        scale=Scale.N50,
        object_name=ObjectName.ROAD,
        stages=(),
        publishes=(
            Publish(
                obj=Derived(f"{dataset}_d", origin=(ex.ROADS_RAW,)), identity=identity
            ),
        ),
    )


def test_two_products_at_one_location_are_reported_even_when_spelled_differently() -> (
    None
):
    registry = flatten((ex.ROAD_N100, _publishing("/Products/N100/road/")))
    [finding] = check_unique_locations(registry)
    assert finding.where == "/products/n100/road"
    assert "ProductIdentity(n50/Other)" in finding.message
    assert "ProductIdentity(n100/Road)" in finding.message


def test_a_product_at_a_sources_location_is_reported() -> None:
    registry = flatten((ex.ROAD_N100, _publishing("/archive/roads")))
    [finding] = check_unique_locations(registry)
    assert finding.where == "/archive/roads"
    assert repr(ex.ROADS_RAW) in finding.message


def test_two_sources_at_one_location_are_reported() -> None:
    duplicate = ExternalSource(
        dataset="RoadCopy",
        scale=Scale.RAW,
        location="/archive/roads",
        classification=Classification.PREM_ONLY,
    )
    stage = _stage(
        outputs=(
            StageOutput(
                obj=Derived("copy", origin=(duplicate,)), handle=ex.Thinning.thinned
            ),
        ),
        operations=(_thin(),),
    )
    registry = flatten((ex.ROAD_N100, ex.BUILDING_N100, _road_pipeline(stage)))
    [finding] = check_unique_locations(registry)
    assert repr(duplicate) in finding.message


def test_one_object_reached_several_ways_is_not_a_duplicate() -> None:
    assert check_unique_locations(ex.registry()) == []


def test_the_three_unimplemented_checks_say_so() -> None:
    made = ex.registry()
    with pytest.raises(NotImplementedError):
        check_stage_graph_acyclic(made)
    with pytest.raises(NotImplementedError):
        check_no_coarser_input(made, ex.RANKING)
    with pytest.raises(NotImplementedError):
        check_publications(made, ex.RULES)
