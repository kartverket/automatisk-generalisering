"""The shared conformance cases, one per row-shape cell, over every registered method.

What: for every entry of the cell registry in `cells.py`, on every adapter: the output
exists with its declared `DataType` and the input's native indices are unchanged by the
call. For every entry that keeps its fields, every field of the input is on the output
with its name, type and length. A `CARRY` method holds the rows at the positions its
entry names, with their attribute values. A `MINT` method, when the adapter's capability
record names it, reports the parentage its entry declares, which input row each child
came from, through the parents table's native indices; on a
non-dense input it reports the pre-call indices and leaves them unchanged; and it writes
the same output whether or not parents were asked for. An adapter whose record omits the
method raises `ParentsUnavailableError` when parents are asked for. ADR-0017 RS-D1,
RS-D16, ADR-0019 PC-D28, PC-D29.

How: the expected parents are the positions the entry's parentage names, mapped through
the seeded indices, so a method that drops a parent declares a parentage without it and
the same assertion holds. On a non-dense seeding the kept positions, in order, map onto
the seeded indices. Fields are compared as a set of `Field`s present by name: a field a
tool adds is allowed, a field it drops, retypes or shortens is not; an entry whose
`keeps_fields` is false, a method that exists to change fields, is left to its own
cases, since the cell fixes how identity moves and not which fields survive. Method-specific
facts, the children's geometry and attributes for `explode_multipart` among them, stay
in the port's own module.

Why: a method registered for a cell gets the cell's contract tested without a case being
written, and a case written here runs on every adapter, so one port method cannot pass
the fake and fail the engine for a contract reason the fake hid.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence

import pytest

from ag.core.handles import ScratchHandle
from ag.core.types import DataType
from ag.ports import CHILD_ID, PARENT_ID, Row
from ag.ports.attributes import Field, FieldName
from ag.ports.capabilities import PortMethod
from ag.ports.errors import ParentsUnavailableError
from tests.conformance import cells
from tests.conformance.conftest import Adapter
from tests.support.cases import DatasetCase, Seeded

CARRY_ENTRIES = [
    (method, call) for method, calls in cells.CARRY.items() for call in calls
]
MINT_ENTRIES = [
    (method, call) for method, calls in cells.MINT.items() for call in calls
]
EVERY_ENTRY = CARRY_ENTRIES + MINT_ENTRIES
FIELD_KEEPING_ENTRIES = [(m, c) for m, c in EVERY_ENTRY if c.keeps_fields]


def _ids(
    entries: Sequence[tuple[PortMethod, cells.CarryCall | cells.MintCall]],
) -> list[str]:
    return [f"{method.__qualname__}-{call.case().name}" for method, call in entries]


def _field_names(case: DatasetCase) -> tuple[FieldName, ...]:
    return tuple(field.name for field in case.schema.fields)


def _rows(
    adapter: Adapter, handle: ScratchHandle, fields: tuple[FieldName, ...]
) -> list[Row]:
    return list(adapter.table_ops.read_rows(input=handle, fields=fields))


def _attributes(rows: list[Row]) -> Counter[frozenset[tuple[str, object]]]:
    return Counter(frozenset(row.attributes.items()) for row in rows)


def _pairs(adapter: Adapter, handle: ScratchHandle) -> set[tuple[int, int]]:
    found: set[tuple[int, int]] = set()
    for row in _rows(adapter, handle, (PARENT_ID, CHILD_ID)):
        parent, child = row.attributes[PARENT_ID], row.attributes[CHILD_ID]
        assert isinstance(parent, int) and isinstance(child, int)
        found.add((parent, child))
    return found


def _assert_fields_survive(
    adapter: Adapter, case: DatasetCase, output: ScratchHandle
) -> None:
    """Every declared field is on the output as declared; an added field is allowed."""
    on_output: dict[FieldName, Field] = {
        field.name: field for field in adapter.schema(output).fields
    }
    for field in case.schema.fields:
        assert on_output.get(field.name) == field, field.name


def _assert_parentage(
    adapter: Adapter,
    parents: ScratchHandle,
    children: Mapping[int, int],
    index_at: Mapping[int, int],
) -> None:
    """The pairs name the declared parents through native indices and nothing else."""
    pairs = _pairs(adapter, parents)
    present = {
        position: count for position, count in children.items() if position in index_at
    }
    assert len(pairs) == sum(present.values())
    assert {parent for parent, _ in pairs} == {index_at[p] for p in present}
    for position, count in present.items():
        assert sum(1 for parent, _ in pairs if parent == index_at[position]) == count


def _kept_index_at(
    case: DatasetCase, seeded: Seeded, drop: frozenset[int]
) -> dict[int, int]:
    """Position to native index after a non-dense seeding dropped `drop`."""
    kept = [p for p in range(1, len(case.rows) + 1) if p not in drop]
    return dict(zip(kept, seeded.indices, strict=True))


def _run_mint(
    adapter: Adapter,
    method: PortMethod,
    call: cells.MintCall,
    seeded: Seeded,
    output: ScratchHandle,
) -> ScratchHandle | None:
    """Runs the method with a parents handle, or asserts the refusal and returns None."""
    parents = adapter.handle("pairs", DataType.TABLE)
    if method not in adapter.capabilities.parents_for:
        with pytest.raises(ParentsUnavailableError):
            call.run(adapter, seeded, output, parents)
        return None
    call.run(adapter, seeded, output, parents)
    return parents


def _run_without_parents(
    adapter: Adapter,
    call: cells.CarryCall | cells.MintCall,
    seeded: Seeded,
    output: ScratchHandle,
) -> None:
    if isinstance(call, cells.CarryCall):
        call.run(adapter, seeded, output)
    else:
        call.run(adapter, seeded, output, None)


@pytest.mark.parametrize(("method", "call"), EVERY_ENTRY, ids=_ids(EVERY_ENTRY))
def test_every_method_writes_the_declared_kind_and_leaves_the_input_indices(
    adapter: Adapter, method: PortMethod, call: cells.CarryCall | cells.MintCall
) -> None:
    case = call.case()
    seeded = adapter.seed(case)
    output = adapter.handle("output", case.schema.data_type)
    _run_without_parents(adapter, call, seeded, output)
    assert adapter.table_ops.exists(input=output)
    assert adapter.table_ops.data_type_of(input=output) is output.data_type
    assert adapter.indices(seeded.handle) == seeded.indices


@pytest.mark.parametrize(
    ("method", "call"), FIELD_KEEPING_ENTRIES, ids=_ids(FIELD_KEEPING_ENTRIES)
)
def test_a_method_that_keeps_its_fields_has_every_input_field_on_the_output(
    adapter: Adapter, method: PortMethod, call: cells.CarryCall | cells.MintCall
) -> None:
    case = call.case()
    seeded = adapter.seed(case)
    output = adapter.handle("output", case.schema.data_type)
    _run_without_parents(adapter, call, seeded, output)
    _assert_fields_survive(adapter, case, output)


@pytest.mark.parametrize(("method", "call"), CARRY_ENTRIES, ids=_ids(CARRY_ENTRIES))
def test_a_carry_method_holds_the_rows_its_entry_keeps_with_their_attributes(
    adapter: Adapter, method: PortMethod, call: cells.CarryCall
) -> None:
    case = call.case()
    seeded = adapter.seed(case)
    output = adapter.handle("output", case.schema.data_type)
    call.run(adapter, seeded, output)
    rows = _rows(adapter, output, _field_names(case))
    assert len(rows) == len(call.keeps)
    expected = [case.rows[position - 1] for position in sorted(call.keeps)]
    assert _attributes(rows) == _attributes(expected)


@pytest.mark.parametrize(("method", "call"), MINT_ENTRIES, ids=_ids(MINT_ENTRIES))
def test_a_mint_method_reports_the_declared_parentage_through_native_indices(
    adapter: Adapter, method: PortMethod, call: cells.MintCall
) -> None:
    case = call.case()
    seeded = adapter.seed(case)
    output = adapter.handle("output", case.schema.data_type)
    parents = _run_mint(adapter, method, call, seeded, output)
    if parents is None:
        return
    index_at = {p: seeded.index_of(p) for p in range(1, len(case.rows) + 1)}
    _assert_parentage(adapter, parents, call.children, index_at)
    assert adapter.indices(seeded.handle) == seeded.indices


@pytest.mark.parametrize(("method", "call"), MINT_ENTRIES, ids=_ids(MINT_ENTRIES))
def test_a_mint_method_on_a_non_dense_input_reports_the_pre_call_indices_unchanged(
    adapter: Adapter, method: PortMethod, call: cells.MintCall
) -> None:
    case = call.case()
    seeded = adapter.seed_non_dense(case, drop=call.drop)
    assert set(seeded.indices) != set(range(1, len(seeded.indices) + 1)), (
        "the setup must not hand positions back"
    )
    output = adapter.handle("output", case.schema.data_type)
    parents = _run_mint(adapter, method, call, seeded, output)
    if parents is None:
        return
    _assert_parentage(
        adapter, parents, call.children, _kept_index_at(case, seeded, call.drop)
    )
    assert adapter.indices(seeded.handle) == seeded.indices


@pytest.mark.parametrize(("method", "call"), MINT_ENTRIES, ids=_ids(MINT_ENTRIES))
def test_a_mint_method_writes_the_same_output_with_or_without_parents(
    adapter: Adapter, method: PortMethod, call: cells.MintCall
) -> None:
    case = call.case()
    seeded = adapter.seed(case)
    fields = _field_names(case)
    without = adapter.handle("without", case.schema.data_type)
    call.run(adapter, seeded, without, None)
    assert len(_rows(adapter, without, fields)) == sum(call.children.values())
    with_parents = adapter.handle("with", case.schema.data_type)
    if _run_mint(adapter, method, call, seeded, with_parents) is None:
        return
    assert _attributes(_rows(adapter, with_parents, fields)) == _attributes(
        _rows(adapter, without, fields)
    )
    assert adapter.indices(seeded.handle) == seeded.indices
