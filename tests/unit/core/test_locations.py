"""The remote path builders in `core/locations.py`, over the example stages."""

from __future__ import annotations

from ag.core import locations
from tests.unit.core import example_stages as example

ROOTS = locations.StorageRoots(payloads="/payloads", run_scratch="/run_scratch")
RUN = "run_42"
STAGE = example.THIN_ROADS


def test_declared_locations_are_returned_as_declared() -> None:
    assert locations.archive_location(example.N100_ROAD) == "/products/n100/road"
    assert locations.source_location(example.ROADS_RAW) == "/archive/roads"
    assert locations.source_location(example.N100_ROAD) == "/products/n100/road"


def test_a_stage_output_is_keyed_by_the_producing_stage() -> None:
    assert (
        locations.scratch_location(ROOTS, RUN, STAGE, example.THINNED)
        == f"/run_scratch/{RUN}/n100/road/thin_roads/thinned_roads"
    )


def test_a_payload_is_per_partition_or_shared() -> None:
    base = f"/payloads/{RUN}/n100/road/thin_roads"
    assert (
        locations.payload_location(ROOTS, RUN, STAGE, example.ROADS_RAW, 3)
        == f"{base}/part-00003/Road"
    )
    assert (
        locations.payload_location(ROOTS, RUN, STAGE, example.ROAD_NAMES, None)
        == f"{base}/shared/RoadNames"
    )
    assert (
        locations.payload_location(ROOTS, RUN, STAGE, example.THINNED, 0)
        == f"{base}/part-00000/thinned_roads"
    )


def test_a_scratch_dump_is_kept_apart_per_pod() -> None:
    assert (
        locations.scratch_dump_location(ROOTS, RUN, STAGE.qualified_name, "pod00003")
        == f"/run_scratch/{RUN}/n100/road/thin_roads/_scratch/pod00003"
    )
