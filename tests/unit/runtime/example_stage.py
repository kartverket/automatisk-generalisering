"""Purpose-built stages for the runtime tests: two calls of one operation over the two
port methods the fake implements, a stage whose operation writes nothing, and a stage
whose operation raises a port error.

What: `explode` explodes its input into internal scratch and selects everything into its
output; `STAGE` calls it twice, the second call over the first's output; `SKIPPING` runs
`forget`, which returns without writing; `FAILING` runs `fail`, which raises. `created`
records every internal handle `explode` made, in call order, so a test compares the two
calls' handles.
"""

from __future__ import annotations

from ag.core.data_objects import Derived, ExternalSource
from ag.core.errors import ErrorContext
from ag.core.handles import INJECTED, In, Out, ScratchHandle, ScratchScope, handle
from ag.core.operations import operation
from ag.core.pipeline import Stage, StageInput, StageOutput
from ag.core.types import Classification, InputRole, ObjectName, Scale
from ag.ports import NOT_INJECTED, Attr, Toolbox
from ag.ports.errors import PortContractError

ROADS_RAW = ExternalSource(
    dataset="Road",
    scale=Scale.RAW,
    location="/archive/roads",
    classification=Classification.CLOUD_OK,
)
SINGLE_PART = Derived("single_part_roads", origin=(ROADS_RAW,))

EVERYTHING = ~Attr.is_null("name")
"""A predicate every row of the `multilines` case satisfies."""

created: list[ScratchHandle] = []
"""Every internal handle `explode` created, in call order; a test clears it first."""


@operation
def explode(
    *,
    roads: In,
    single: Out,
    tb: Toolbox = NOT_INJECTED,
    scratch: ScratchScope = INJECTED,
) -> None:
    exploded = scratch("exploded")
    created.append(exploded)
    tb.geometry.explode_multipart(input=roads, output=exploded)
    tb.geometry.select(input=exploded, where=EVERYTHING, output=single)


@operation
def forget(*, roads: In, single: Out) -> None:
    """Returns without writing its output: what the sweep is for."""


@operation
def fail(*, roads: In, single: Out) -> None:
    raise PortContractError("the port refused", context=ErrorContext(method="probe"))


class Handles:
    roads = handle()
    once = handle()
    twice = handle()


STAGE = Stage(
    name="explode_twice",
    scale=Scale.N100,
    object_name=ObjectName.ROAD,
    handles=Handles,
    inputs=(
        StageInput(obj=ROADS_RAW, handle=Handles.roads, role=InputRole.PROCESSING),
    ),
    outputs=(StageOutput(obj=SINGLE_PART, handle=Handles.twice),),
    operations=(
        explode(roads=Handles.roads, single=Handles.once),
        explode(roads=Handles.once, single=Handles.twice),
    ),
    context_radius_m=0.0,
)

SKIPPING = Stage(
    name="skip_output",
    scale=Scale.N100,
    object_name=ObjectName.ROAD,
    handles=Handles,
    inputs=(
        StageInput(obj=ROADS_RAW, handle=Handles.roads, role=InputRole.PROCESSING),
    ),
    outputs=(StageOutput(obj=SINGLE_PART, handle=Handles.once),),
    operations=(forget(roads=Handles.roads, single=Handles.once),),
    context_radius_m=0.0,
)

FAILING = Stage(
    name="fail_in_port",
    scale=Scale.N100,
    object_name=ObjectName.ROAD,
    handles=Handles,
    inputs=(
        StageInput(obj=ROADS_RAW, handle=Handles.roads, role=InputRole.PROCESSING),
    ),
    outputs=(StageOutput(obj=SINGLE_PART, handle=Handles.once),),
    operations=(fail(roads=Handles.roads, single=Handles.once),),
    context_radius_m=0.0,
)
