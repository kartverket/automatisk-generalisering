"""Minimal declarations for the core tests: sources, a product, derived objects, portless
operations and two clean pipelines whose registry validates with no findings.

What: `ROAD_N100` thins raw roads with a lookup table as context, smooths the result and
publishes it as `N100_ROAD`; `BUILDING_N100` reads that identity as context while it
displaces raw buildings. Between them they exercise both ways an edge arises, a
non-spatial context input, a published identity, and a restricted root tainting what a
stage produces. The operations have no body: the tests read declarations only.
"""

from __future__ import annotations

from ag.core.data_objects import Derived, ExternalSource, ProductIdentity
from ag.core.handles import In, Out, handle
from ag.core.operations import operation
from ag.core.pipeline import (
    Pipeline,
    Publish,
    Stage,
    StageInput,
    StageOutput,
    StageRegistry,
    flatten,
)
from ag.core.policy import ClassificationRule, ScaleRanking
from ag.core.types import Classification, DataType, InputRole, ObjectName, Scale

ROADS_RAW = ExternalSource(
    dataset="Road",
    scale=Scale.RAW,
    location="/archive/roads",
    classification=Classification.CLOUD_OK,
)
ROAD_NAMES = ExternalSource(
    dataset="RoadNames",
    scale=Scale.RAW,
    location="/archive/road_names",
    classification=Classification.CLOUD_OK,
    data_type=DataType.TABLE,
)
BUILDINGS_RAW = ExternalSource(
    dataset="Building",
    scale=Scale.RAW,
    location="/archive/buildings",
    classification=Classification.PREM_ONLY,
)

N100_ROAD = ProductIdentity(
    scale=Scale.N100, dataset="Road", location="/products/n100/road"
)

THINNED = Derived("thinned_roads", origin=(ROADS_RAW,))
SMOOTHED = Derived("smoothed_roads", origin=(ROADS_RAW,))
DISPLACED = Derived("displaced_buildings", origin=(BUILDINGS_RAW,))


@operation
def thin(*, roads: In, names: In, output: Out) -> None: ...


@operation
def smooth(*, roads: In, output: Out) -> None: ...


@operation
def displace(*, buildings: In, roads: In, output: Out) -> None: ...


class Thinning:
    roads = handle()
    names = handle(DataType.TABLE)
    thinned = handle()


class Smoothing:
    thinned = handle()
    smoothed = handle()


class Displacement:
    buildings = handle()
    roads = handle()
    displaced = handle()


THIN_ROADS = Stage(
    name="thin_roads",
    scale=Scale.N100,
    object_name=ObjectName.ROAD,
    handles=Thinning,
    inputs=(
        StageInput(obj=ROADS_RAW, handle=Thinning.roads, role=InputRole.PROCESSING),
        StageInput(obj=ROAD_NAMES, handle=Thinning.names, role=InputRole.CONTEXT),
    ),
    outputs=(StageOutput(obj=THINNED, handle=Thinning.thinned),),
    operations=(
        thin(roads=Thinning.roads, names=Thinning.names, output=Thinning.thinned),
    ),
    context_radius_m=500.0,
)

SMOOTH_ROADS = Stage(
    name="smooth_roads",
    scale=Scale.N100,
    object_name=ObjectName.ROAD,
    handles=Smoothing,
    inputs=(
        StageInput(obj=THINNED, handle=Smoothing.thinned, role=InputRole.PROCESSING),
    ),
    outputs=(StageOutput(obj=SMOOTHED, handle=Smoothing.smoothed),),
    operations=(smooth(roads=Smoothing.thinned, output=Smoothing.smoothed),),
    context_radius_m=0.0,
)

DISPLACE_BUILDINGS = Stage(
    name="displace_buildings",
    scale=Scale.N100,
    object_name=ObjectName.BUILDING,
    handles=Displacement,
    inputs=(
        StageInput(
            obj=BUILDINGS_RAW,
            handle=Displacement.buildings,
            role=InputRole.PROCESSING,
        ),
        StageInput(obj=N100_ROAD, handle=Displacement.roads, role=InputRole.CONTEXT),
    ),
    outputs=(StageOutput(obj=DISPLACED, handle=Displacement.displaced),),
    operations=(
        displace(
            buildings=Displacement.buildings,
            roads=Displacement.roads,
            output=Displacement.displaced,
        ),
    ),
    context_radius_m=1500.0,
)

ROAD_N100 = Pipeline(
    scale=Scale.N100,
    object_name=ObjectName.ROAD,
    stages=(THIN_ROADS, SMOOTH_ROADS),
    publishes=(Publish(obj=SMOOTHED, identity=N100_ROAD),),
)

BUILDING_N100 = Pipeline(
    scale=Scale.N100,
    object_name=ObjectName.BUILDING,
    stages=(DISPLACE_BUILDINGS,),
)

RANKING = ScaleRanking(order=(Scale.N10, Scale.N25, Scale.N50, Scale.N100, Scale.N250))

RULES = (
    ClassificationRule(scale=None, dataset="Building", gives=Classification.PREM_ONLY),
    ClassificationRule(scale=Scale.RAW, dataset=None, gives=Classification.CLOUD_OK),
)


def registry() -> StageRegistry:
    """The two pipelines flattened; a fresh registry per test."""
    return flatten((ROAD_N100, BUILDING_N100))
