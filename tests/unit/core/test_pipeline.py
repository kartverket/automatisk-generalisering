"""Stage construction: the guards that fire at import, the call identities, and what a
stage and a registry answer.

What: a non-spatial PROCESSING input is refused and nothing else about role, spatiality
or radius is; an undeclared handle on stage IO is refused; two calls of one operation get
two identities carrying the stage's qualified name; one call object listed twice and two
functions sharing a short name are refused; a declared handle and an internal handle with
one short name are different values; the registry's lookups answer by symbol.
"""

from __future__ import annotations

import pytest

from ag.core.handles import In, Out, ScratchScope, handle
from ag.core.operations import OperationCall, operation
from ag.core.pipeline import CALL_SEPARATOR, Stage, StageInput, StageOutput
from ag.core.types import DataType, InputRole, ObjectName, Scale
from tests.unit.core import example_stages as ex


def _stage(operations: tuple[OperationCall, ...]) -> Stage:
    """The thinning stage over any operation list."""
    return Stage(
        name=ex.THIN_ROADS.name,
        scale=ex.THIN_ROADS.scale,
        object_name=ex.THIN_ROADS.object_name,
        handles=ex.Thinning,
        inputs=ex.THIN_ROADS.inputs,
        outputs=ex.THIN_ROADS.outputs,
        operations=operations,
        context_radius_m=ex.THIN_ROADS.context_radius_m,
    )


def _thin() -> OperationCall:
    return ex.thin(
        roads=ex.Thinning.roads, names=ex.Thinning.names, output=ex.Thinning.thinned
    )


def _materialize(trail: tuple[str, ...], leaf: str, data_type: DataType) -> str:
    """A scratch manager stand-in: a path, and nothing about identity."""
    return f"/scratch/{'__'.join((*trail, leaf))}"


# ---------------------------------------------------------------------------
# Stage IO
# ---------------------------------------------------------------------------


def test_a_non_spatial_processing_input_is_refused() -> None:
    with pytest.raises(TypeError, match="not spatial"):
        StageInput(
            obj=ex.ROAD_NAMES, handle=ex.Thinning.names, role=InputRole.PROCESSING
        )


def test_a_non_spatial_context_input_and_a_zero_radius_are_legal() -> None:
    """The one guard is the role on a non-spatial object; a table as context and a
    stage at 0 m are both declarations the model accepts."""
    table = StageInput(
        obj=ex.ROAD_NAMES, handle=ex.Thinning.names, role=InputRole.CONTEXT
    )
    assert table.role is InputRole.CONTEXT
    assert ex.SMOOTH_ROADS.context_radius_m == 0.0


def test_an_undeclared_handle_on_stage_io_is_refused() -> None:
    with pytest.raises(TypeError, match="undeclared"):
        StageInput(obj=ex.ROADS_RAW, handle=handle(), role=InputRole.PROCESSING)
    with pytest.raises(TypeError, match="undeclared"):
        StageOutput(obj=ex.THINNED, handle=handle())


def test_a_stage_answers_its_key_name_io_and_handles() -> None:
    stage = ex.THIN_ROADS
    assert stage.key == (Scale.N100, ObjectName.ROAD)
    assert stage.qualified_name == "n100/road/thin_roads"
    assert repr(stage) == "Stage(n100/road/thin_roads)"
    assert stage.consumes() == (ex.ROADS_RAW, ex.ROAD_NAMES)
    assert stage.produces() == (ex.THINNED,)
    assert stage.processing_inputs() == (stage.inputs[0],)
    assert stage.all_handles() == (
        ex.Thinning.roads,
        ex.Thinning.names,
        ex.Thinning.thinned,
        ex.Thinning.roads,
        ex.Thinning.names,
        ex.Thinning.thinned,
    )


# ---------------------------------------------------------------------------
# Call identities
# ---------------------------------------------------------------------------


def test_two_calls_of_one_operation_get_two_identities() -> None:
    first = _thin()
    second = _thin()
    stage = _stage((first, second))
    prefix = f"{stage.qualified_name}{CALL_SEPARATOR}"
    assert stage.call_identities() == {
        first: f"{prefix}thin",
        second: f"{prefix}thin_2",
    }
    assert tuple(stage.call_identities()) == (first, second)


def test_a_repeat_takes_the_first_unused_number_like_a_child_label() -> None:
    """A function spelled like a numbered repeat keeps that as its own short name, and
    the repeat of the other function takes the next unused number, as a child label
    does."""

    @operation
    def thin_2(*, roads: In, output: Out) -> None: ...

    numbered = thin_2(roads=ex.Thinning.roads, output=ex.Thinning.thinned)
    stage = _stage((_thin(), numbered, _thin()))
    assert tuple(stage.call_identities().values()) == (
        f"{stage.qualified_name}{CALL_SEPARATOR}thin",
        f"{stage.qualified_name}{CALL_SEPARATOR}thin_2",
        f"{stage.qualified_name}{CALL_SEPARATOR}thin_3",
    )


def test_the_same_call_object_listed_twice_is_refused() -> None:
    call = _thin()
    with pytest.raises(TypeError, match="listed twice"):
        _stage((call, call))


def test_two_functions_sharing_a_short_name_are_refused_naming_both() -> None:
    @operation
    def thin(*, roads: In, output: Out) -> None: ...

    other = thin(roads=ex.Thinning.roads, output=ex.Thinning.thinned)
    assert thin.qualified_name != ex.thin.qualified_name
    with pytest.raises(TypeError) as caught:
        _stage((_thin(), other))
    message = str(caught.value)
    assert ex.thin.qualified_name in message
    assert thin.qualified_name in message
    assert "'thin'" in message


def test_the_same_operation_in_two_stages_is_two_unrelated_identities() -> None:
    assert ex.SMOOTH_ROADS.call_identities() == {
        ex.SMOOTH_ROADS.operations[0]: "n100/road/smooth_roads:smooth"
    }
    elsewhere = Stage(
        name="smooth_again",
        scale=Scale.N50,
        object_name=ObjectName.ROAD,
        handles=ex.Smoothing,
        inputs=ex.SMOOTH_ROADS.inputs,
        outputs=ex.SMOOTH_ROADS.outputs,
        operations=(
            ex.smooth(roads=ex.Smoothing.thinned, output=ex.Smoothing.smoothed),
        ),
        context_radius_m=0.0,
    )
    assert tuple(elsewhere.call_identities().values()) == (
        "n50/road/smooth_again:smooth",
    )


def test_a_declared_handle_and_an_internal_handle_with_one_short_name_differ() -> None:
    """Both meet in handle-keyed maps. The scope's namespace is the call identity, which
    carries the stage's qualified name and so can never equal a declared handle's
    namespace, a dotted module path."""
    stage = ex.THIN_ROADS
    identity = stage.call_identities()[stage.operations[0]]
    scope = ScratchScope(namespace=identity, trail=(), materialize=_materialize)
    internal = scope("thinned")
    declared = ex.Thinning.thinned
    assert internal.name == declared.name
    assert internal != declared
    assert len({internal, declared}) == 2
    assert "/" in identity
    assert CALL_SEPARATOR in identity
    assert "/" not in declared.namespace
    assert CALL_SEPARATOR not in declared.namespace


# ---------------------------------------------------------------------------
# The registry
# ---------------------------------------------------------------------------


def test_flatten_lists_every_stage_and_keys_pipelines_by_scale_and_object() -> None:
    made = ex.registry()
    assert made.stages == (ex.THIN_ROADS, ex.SMOOTH_ROADS, ex.DISPLACE_BUILDINGS)
    assert made.pipelines == {
        (Scale.N100, ObjectName.ROAD): ex.ROAD_N100,
        (Scale.N100, ObjectName.BUILDING): ex.BUILDING_N100,
    }
    assert made.pipeline_of(ex.DISPLACE_BUILDINGS) is ex.BUILDING_N100


def test_the_registry_answers_producers_and_publications_by_symbol() -> None:
    made = ex.registry()
    assert made.producer_of() == {
        ex.THINNED: ex.THIN_ROADS,
        ex.SMOOTHED: ex.SMOOTH_ROADS,
        ex.DISPLACED: ex.DISPLACE_BUILDINGS,
    }
    assert made.published() == frozenset({ex.SMOOTHED})
    assert made.identity_producer() == {ex.N100_ROAD: ex.SMOOTH_ROADS}
    assert made.publish_of() == {ex.N100_ROAD: ex.ROAD_N100.publishes[0]}
