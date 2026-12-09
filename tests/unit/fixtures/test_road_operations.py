"""How an operation is tested: its declaration, and its function called directly.

What: calling a decorated operation builds an `OperationCall` from its signature with no
data and no engine, which is what collection and the graph derivation rely on; a
misspelled keyword, an undeclared handle and a scratch scope passed at the declaration
site fail there; a config validates its own values. The last test calls the function
behind `thin_road_network` with handles materialised under a plain directory and the
recording spy as its toolbox, and asserts the order of its port calls: a real test of
the operation's logic, since the order is a decision someone could break.

Why: an operation takes handles, which are paths, so a test materialises them against a
directory and calls the function; no cluster, no plan, no scratch manager, no engine, no
monkeypatching. The same function runs in a pod unchanged. ADR-0020 OP-3, OP-D8.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

import tests.fixtures.example_pipelines.pipelines.road.n100 as pipeline
from ag.adapters.fakes.recording import recording_toolbox
from ag.core.handles import handle
from tests.fixtures.example_pipelines.operations.road import (
    ThinRoadConfig,
    thin_road_network,
)
from tests.support.local_scope import local, local_scope

ROOT = "scratch"
"""A root nothing is created under: the spy writes nothing."""


def test_declaration_records_the_signature() -> None:
    call = thin_road_network(
        roads=pipeline.Network.merged,
        ranks=pipeline.Network.ranks,
        merge_report=pipeline.Network.merge_report,
        output=pipeline.Network.thinned,
        dropped=pipeline.Network.dropped,
        config=ThinRoadConfig(
            minimum_length_m=400.0, weights=pipeline.tuning.NETWORK_WEIGHTS
        ),
    )

    assert call.operation == "thin_road_network"
    assert set(call.inputs) == {"roads", "ranks", "merge_report"}
    assert set(call.outputs) == {"output", "dropped"}
    assert set(call.parameters) == {"config"}
    assert call.wants_scratch is True


def test_a_misspelled_keyword_fails_at_declaration() -> None:
    with pytest.raises(TypeError, match="roads"):
        thin_road_network(
            road=pipeline.Network.merged,  # pyright: ignore[reportCallIssue]
            output=pipeline.Network.thinned,
        )


def test_an_undeclared_handle_is_rejected() -> None:
    with pytest.raises(TypeError, match="undeclared handle"):
        thin_road_network(
            roads=handle(),
            ranks=pipeline.Network.ranks,
            merge_report=pipeline.Network.merge_report,
            output=pipeline.Network.thinned,
            dropped=pipeline.Network.dropped,
            config=pipeline.tuning.THIN_ROAD,
        )


def test_a_scratch_scope_may_not_be_passed_at_declaration() -> None:
    with pytest.raises(TypeError, match="declaration site"):
        thin_road_network(
            roads=pipeline.Network.merged,
            ranks=pipeline.Network.ranks,
            merge_report=pipeline.Network.merge_report,
            output=pipeline.Network.thinned,
            dropped=pipeline.Network.dropped,
            config=pipeline.tuning.THIN_ROAD,
            scratch=local_scope(ROOT),
        )


def test_config_validates_itself() -> None:
    with pytest.raises(ValueError, match="minimum_length_m"):
        replace(pipeline.tuning.THIN_ROAD, minimum_length_m=-1.0)


def test_the_operation_runs_against_the_spy_in_the_declared_order() -> None:
    toolbox, recorder = recording_toolbox()
    call = thin_road_network(
        roads=pipeline.Network.merged,
        ranks=pipeline.Network.ranks,
        merge_report=pipeline.Network.merge_report,
        output=pipeline.Network.thinned,
        dropped=pipeline.Network.dropped,
        config=pipeline.tuning.THIN_ROAD,
    )

    call.fn(
        roads=local(pipeline.Network.merged, ROOT),
        ranks=local(pipeline.Network.ranks, ROOT),
        merge_report=local(pipeline.Network.merge_report, ROOT),
        output=local(pipeline.Network.thinned, ROOT),
        dropped=local(pipeline.Network.dropped, ROOT),
        config=pipeline.tuning.THIN_ROAD,
        tb=toolbox,
        scratch=local_scope(ROOT),
    )

    sequence = [f"{c.port}.{c.method}" for c in recorder.calls]
    assert sequence[0] == "geometry.dissolve"
    assert sequence.count("geometry.extract_vertices") == 2, (
        "the topology helper is called twice, which is the case ScratchScope.child indexes"
    )
    assert sequence[-1] == "cartographic.select_network"
