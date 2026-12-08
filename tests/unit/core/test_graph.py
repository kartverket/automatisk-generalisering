"""Dependency derivation over the example registry.

What: the order is Kahn's with position as the tie-break and a cycle raises; both ways
an edge arises are found and a stage never depends on itself; the operation order is the
call identities as listed; internal handles are the written and unexported ones; the
edge scope follows from the tags.
"""

from __future__ import annotations

import pytest

from ag.core.graph import (
    derive_stage_dependencies,
    edge_scope,
    internal_handles,
    operation_order,
    topological_order,
)
from ag.core.handles import handle
from ag.core.pipeline import Stage, StageInput, StageOutput
from ag.core.types import InputRole, ObjectName, Scale, StorageScope
from tests.unit.core import example_stages as ex


def test_topological_order_breaks_ties_by_position() -> None:
    nodes = ("c", "b", "a", "d")
    dependencies: dict[str, frozenset[str]] = {
        "c": frozenset({"a"}),
        "b": frozenset({"a"}),
        "d": frozenset(),
    }
    assert topological_order(nodes, dependencies) == ("a", "d", "c", "b")


def test_topological_order_raises_on_a_cycle() -> None:
    with pytest.raises(ValueError, match="cycle among"):
        topological_order(("a", "b"), {"a": frozenset({"b"}), "b": frozenset({"a"})})


def test_both_ways_an_edge_arises_are_found() -> None:
    """Smoothing reads the very `Derived` thinning produces; displacement reads the
    identity the road pipeline publishes, which is a different object."""
    assert derive_stage_dependencies(ex.registry()) == {
        ex.THIN_ROADS.qualified_name: frozenset(),
        ex.SMOOTH_ROADS.qualified_name: frozenset({ex.THIN_ROADS.qualified_name}),
        ex.DISPLACE_BUILDINGS.qualified_name: frozenset(
            {ex.SMOOTH_ROADS.qualified_name}
        ),
    }


def test_the_operation_order_is_the_call_identities_as_listed() -> None:
    assert operation_order(ex.THIN_ROADS) == ("n100/road/thin_roads:thin",)


def test_internal_handles_are_written_and_not_exported() -> None:
    class Twice:
        roads = handle()
        between = handle()
        smoothed = handle()

    stage = Stage(
        name="smooth_twice",
        scale=Scale.N100,
        object_name=ObjectName.ROAD,
        handles=Twice,
        inputs=(
            StageInput(obj=ex.THINNED, handle=Twice.roads, role=InputRole.PROCESSING),
        ),
        outputs=(StageOutput(obj=ex.SMOOTHED, handle=Twice.smoothed),),
        operations=(
            ex.smooth(roads=Twice.roads, output=Twice.between),
            ex.smooth(roads=Twice.between, output=Twice.smoothed),
        ),
        context_radius_m=0.0,
    )
    assert internal_handles(stage) == frozenset({Twice.between})


def test_the_edge_scope_follows_from_the_tags() -> None:
    assert edge_scope(ex.THIN_ROADS, ex.THIN_ROADS) is StorageScope.POD_LOCAL
    assert edge_scope(ex.THIN_ROADS, ex.SMOOTH_ROADS) is StorageScope.RUN_SCRATCH
    assert edge_scope(ex.SMOOTH_ROADS, ex.DISPLACE_BUILDINGS) is StorageScope.ARCHIVE
