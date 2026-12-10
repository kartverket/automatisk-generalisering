"""Building generalization operations and their config types.

What: `data_selection` and `explode_buildings`, the two operations of the selection
stage, which run end to end on both adapters; `simplify_polygons`,
`build_displacement_feature` and `propagate_displacement`, the displacement stage's,
which call methods the port does not declare yet and run against the recording spy only.

How: an operation deals in handles, one config, the toolbox and a scratch scope, and
nothing else: no source, product, location, scale, role, radius, run id or partition
index appears here, and the toolbox adds capability, never context. Calling a decorated
operation builds its declaration and never runs the body, so the pipeline modules import
with no data and no engine. ADR-0020 OP-3.
"""

from __future__ import annotations

from dataclasses import dataclass

from ag.core.handles import INJECTED, In, Out, ScratchScope
from ag.core.operations import operation
from ag.ports import NOT_INJECTED, Attr, Toolbox
from tests.fixtures.example_pipelines.operations.pending_values import DissolveOption

BUILDING_TYPE = "byggtyp_nbr"
"""The building-type field of the source polygons: a column in data the project does not
own, so a value and not an identifier."""

CODE = "code"
"""The code column of the municipality codes table."""


@dataclass(frozen=True)
class SimplifyPolygonsConfig:
    tolerance_m: float

    def __post_init__(self) -> None:
        if self.tolerance_m <= 0:
            raise ValueError("tolerance_m must be positive")


@dataclass(frozen=True)
class DisplacementFeatureConfig:
    buffer_m: float


@operation
def data_selection(
    *, source: In, codes: In, output: Out, tb: Toolbox = NOT_INJECTED
) -> None:
    """Keeps the buildings whose type is listed in the codes table.

    How: the codes are read first, since a small lookup table is replicated whole to
    every pod, and the selection is `Attr.in_` over them; a subquery against the table
    would be a predicate no adapter compiles. Three handles and a toolbox, no config and
    no scratch: nothing here is tunable and nothing is kept between the two calls.
    """
    wanted = [
        row.attributes[CODE] for row in tb.table.read_rows(input=codes, fields=(CODE,))
    ]
    tb.geometry.select(
        input=source, where=Attr.in_(BUILDING_TYPE, wanted), output=output
    )


@operation
def explode_buildings(*, selected: In, output: Out, tb: Toolbox = NOT_INJECTED) -> None:
    """One footprint per part: a multipart building becomes one row per part, which is
    what displacement later moves one at a time."""
    tb.geometry.explode_multipart(input=selected, output=output)


@operation
def simplify_polygons(
    *,
    input: In,
    output: Out,
    config: SimplifyPolygonsConfig,
    tb: Toolbox = NOT_INJECTED,
    scratch: ScratchScope = INJECTED,
) -> None:
    """One `simplify` for lines and polygons alike: the geometry kind is a property of the
    input, not a choice the caller makes, so the port has one method and the adapter reads
    the kind."""
    densified = scratch("densified")
    tb.geometry.densify(  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
        input=input, output=densified, max_deviation_m=config.tolerance_m / 10.0
    )
    tb.cartographic.simplify(  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
        input=densified, output=output, tolerance_m=config.tolerance_m
    )


@operation
def build_displacement_feature(
    *,
    roads: In,
    generalized_roads: In,
    output: Out,
    config: DisplacementFeatureConfig,
    tb: Toolbox = NOT_INJECTED,
    scratch: ScratchScope = INJECTED,
) -> None:
    """The feature buildings are displaced from, built from road data alone."""
    buffered = scratch("buffered")
    merged = scratch("merged")
    tb.geometry.buffer(input=roads, output=buffered, distance_m=config.buffer_m)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
    tb.geometry.merge(inputs=(buffered, generalized_roads), output=merged)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
    tb.geometry.dissolve(input=merged, output=output, option=DissolveOption.SINGLE_PART)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]


@operation
def propagate_displacement(
    *,
    input: In,
    displacement: In,
    output: Out,
    tb: Toolbox = NOT_INJECTED,
    scratch: ScratchScope = INJECTED,
) -> None:
    """Moves the buildings away from the displacement feature.

    Why: the operation does not know it runs on a partition or how much halo surrounds
    it, and nothing on the toolbox could tell it. A feature that is centre-in for one
    partition and halo for another must be displaced identically in both, or fan-in
    stitches geometry that disagrees with itself.
    """
    prepared = scratch("prepared")
    tb.geometry.copy(input=input, output=prepared)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
    tb.cartographic.propagate_displacement(  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
        input=prepared, displacement=displacement, output=output
    )
