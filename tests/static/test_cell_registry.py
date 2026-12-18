"""The cell registry matches the port surface both ways: ADR-0017 RS-D1, RS-D14.

What: every method of every Protocol under `ag.ports` whose row shape declares a cell is
registered in `tests/conformance/cells.py` for that cell's ids axis, so the shared cases
run for it; and every registered method declares the axis it is registered under, so a
stale or misplaced entry fails as loudly as a missing one. `FOREIGN` is covered by the
first rule with no method on the surface yet; the first such method fails it until it
is registered. And every `MINT` entry's non-dense drop leaves a gap in the kept
positions, since an engine that deletes in place keeps the other rows' indices and a
drop of the trailing positions hands the positions back as indices.

Why: a port method that passes review without its shared cases is the gap the registry
exists to close, and a registry only checked one way lets an entry outlive the method or
the cell it was written for. The drop rule runs here because the fake's non-dense
seeding shifts every index and so cannot show a dense drop; only the engine could, and
it did once. Each rule is broken once in `tools/break_once/cases/conformance.py`.
"""

from __future__ import annotations

import inspect

import pytest

from ag.ports.capabilities import PortMethod
from ag.ports.geometry_ops import GeometryOps
from ag.ports.row_shape import Ids, declared_rows
from tests.conformance import cells
from tests.support.ports import port_protocols

RULES = ("every-cell-registered", "no-stale-entry", "non-dense-drop-leaves-a-gap")


def declared_cells() -> dict[PortMethod, set[Ids]]:
    """Every Protocol method with a row shape, and the ids axes its outputs declare."""
    found: dict[PortMethod, set[Ids]] = {}
    for _, protocol in port_protocols():
        for name, member in vars(protocol).items():
            if not inspect.isfunction(member) or name.startswith("_"):
                continue
            rows = declared_rows(member)
            if rows:
                found[member] = {row.ids for row in rows.values()}
    return found


def every_cell_registered() -> list[str]:
    bad: list[str] = []
    for method, axes in declared_cells().items():
        for ids in sorted(axes, key=lambda i: i.name):
            if method not in cells.BY_IDS[ids]:
                bad.append(
                    f"{method.__qualname__} declares {ids.name} and has no entry in "
                    f"tests/conformance/cells.py for it"
                )
    return bad


def no_stale_entry() -> list[str]:
    declared = declared_cells()
    bad: list[str] = []
    for ids, methods in cells.BY_IDS.items():
        for method in methods:
            if ids not in declared.get(method, set()):
                bad.append(
                    f"{method.__qualname__} is registered for {ids.name} and declares "
                    f"no such output"
                )
    return bad


def non_dense_drop_leaves_a_gap() -> list[str]:
    bad: list[str] = []
    for method, calls in cells.MINT.items():
        for call in calls:
            case = call.case()
            kept = [p for p in range(1, len(case.rows) + 1) if p not in call.drop]
            if not kept or kept == list(range(1, len(kept) + 1)):
                bad.append(
                    f"{method.__qualname__} on {case.name}: drop={sorted(call.drop)} "
                    f"keeps positions {kept}, which an in-place deletion leaves dense"
                )
    return bad


CHECKS = {
    "every-cell-registered": every_cell_registered,
    "no-stale-entry": no_stale_entry,
    "non-dense-drop-leaves-a-gap": non_dense_drop_leaves_a_gap,
}


def test_the_surface_is_seen() -> None:
    """The scan is not vacuous: the two declared methods are found with their axes."""
    found = declared_cells()
    assert found[GeometryOps.select] == {Ids.CARRY}
    assert found[GeometryOps.explode_multipart] == {Ids.MINT}


@pytest.mark.parametrize("rule", RULES, ids=RULES)
def test_rule_holds(rule: str) -> None:
    failures = CHECKS[rule]()
    assert not failures, "\n".join(failures)
