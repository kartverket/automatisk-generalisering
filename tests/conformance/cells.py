"""The cell registry: which shared conformance case drives which port method, and how.

What: one registry per ids axis, keyed by the Protocol's own method objects. `CARRY`
maps a method to its `CarryCall`s, each a seeded case, the 1-based positions of the
input rows the output must hold, and the call that drives the method; `MINT` maps a
method to its `MintCall`s, each a seeded case, the expected parentage as child counts
per input position, the positions a non-dense seeding removes, and the call. Both say
whether the shared field case applies, `keeps_fields`, true unless changing fields is
the method's purpose. `FOREIGN`
holds the methods registered for that axis; no such method is on the surface, so the
call type and the shared case arrive with the first one. `BY_IDS` is the three keyed by
`Ids`, for the completeness check. The shared cases in `test_cells.py` run every entry;
`tests/static/test_cell_registry.py` holds the registry to the surface both ways: every
method whose row shape declares a cell is registered for its axis, and no entry names a
method that does not declare it. ADR-0017 RS-D1, ADR-0019 PC-D28.

How: a call takes the adapter under test, the seeded input and the output handles, and
drives the Protocol directly, never a facade, with the arguments that make the case
meaningful: `select` with a predicate that drops rows, so the kept positions are a real
subset. The expected parentage names the positions that get children; a method that
drops a parent, `clip` for one, registers the positions it keeps. A `GROUP + MINT`
method needs a parentage shaped as groups, which arrives with the first such method, as
does the entry type for `ONE + MINT`, a legal cell with no method yet. The word is
parentage, not partition, because a partition is a stage's spatial division of its
inputs and this is how one method's children divide among their parents.
The output handle's `DataType` is the case's: a method whose output kind differs from
its input's brings that field with it.

Why: the shared cases are the port's contract per cell, written once; the registry is
what makes them run for a method the day it is declared, and the completeness check is
what makes forgetting to register one a failing test rather than a silent gap.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass

from ag.core.handles import ScratchHandle
from ag.ports import Attr, Comparison
from ag.ports.capabilities import PortMethod
from ag.ports.geometry_ops import GeometryOps
from ag.ports.row_shape import Ids
from tests.conformance.conftest import Adapter
from tests.support.cases import (
    DatasetCase,
    Seeded,
    multilines,
    multilines_children,
    multipoints,
    multipoints_children,
    roads,
)

CarryRun = Callable[[Adapter, Seeded, ScratchHandle], None]
"""Drives a `CARRY` method: the adapter, the seeded input, the output handle."""
MintRun = Callable[[Adapter, Seeded, ScratchHandle, ScratchHandle | None], None]
"""Drives a `MINT` method: as `CarryRun`, plus the parents handle or None."""


@dataclass(frozen=True)
class CarryCall:
    """One `CARRY` method on one seeded case."""

    case: Callable[[], DatasetCase]
    keeps: frozenset[int]
    """The 1-based positions of the input rows the output holds."""
    run: CarryRun
    keeps_fields: bool = True
    """Whether every input field is on the output with its name, type and length. False
    for a method whose purpose is to change fields, `map_fields` for one; the method's
    own cases then say what the output holds."""


@dataclass(frozen=True)
class MintCall:
    """One `MINT` method on one seeded case."""

    case: Callable[[], DatasetCase]
    children: Mapping[int, int]
    """The expected parentage: input position to the number of children it gets."""
    drop: frozenset[int]
    """The positions the non-dense seeding removes. At least one row must remain, and
    the kept positions must not be 1 to n: the engine deletes in place and keeps the
    other rows' indices, so only a drop that leaves a gap makes the input non-dense.
    `tests/static/test_cell_registry.py` holds every entry to this."""
    run: MintRun
    keeps_fields: bool = True
    """As `CarryCall.keeps_fields`."""


def _select_rank_two_or_more(
    adapter: Adapter, seeded: Seeded, output: ScratchHandle
) -> None:
    adapter.geometry_ops.select(
        input=seeded.handle,
        where=Attr.cmp("rank", Comparison.GE, 2),
        output=output,
    )


def _explode(
    adapter: Adapter,
    seeded: Seeded,
    output: ScratchHandle,
    parents: ScratchHandle | None,
) -> None:
    adapter.geometry_ops.explode_multipart(
        input=seeded.handle, output=output, parents=parents
    )


def _child_counts(parentage: Mapping[int, Collection[object]]) -> Mapping[int, int]:
    return {position: len(children) for position, children in parentage.items()}


CARRY: Mapping[PortMethod, tuple[CarryCall, ...]] = {
    GeometryOps.select: (
        CarryCall(case=roads, keeps=frozenset({3, 4}), run=_select_rank_two_or_more),
    ),
}

MINT: Mapping[PortMethod, tuple[MintCall, ...]] = {
    GeometryOps.explode_multipart: (
        MintCall(
            case=multilines,
            children=_child_counts(multilines_children()),
            drop=frozenset({2}),
            run=_explode,
        ),
        MintCall(
            case=multipoints,
            children=_child_counts(multipoints_children()),
            drop=frozenset({1}),
            run=_explode,
        ),
    ),
}

FOREIGN: frozenset[PortMethod] = frozenset()
"""No `FOREIGN` method is declared yet; the first brings its call type and shared case."""

BY_IDS: Mapping[Ids, Collection[PortMethod]] = {
    Ids.CARRY: CARRY.keys(),
    Ids.MINT: MINT.keys(),
    Ids.FOREIGN: FOREIGN,
}
"""The registered methods per ids axis, for the completeness check."""
