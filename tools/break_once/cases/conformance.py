"""Cases for the cell registry: `tests/static/test_cell_registry.py` holds
`tests/conformance/cells.py` to the port surface both ways, so each way they can part is
broken once here: a `CARRY` method with no entry, a `MINT` method with no entry, an
entry for a cell the method does not declare, and a `MINT` entry whose non-dense drop
leaves the kept positions dense.
"""

from __future__ import annotations

from ..engine import Case, tests_in

CELLS = "tests/conformance/cells.py"
T_REGISTRY = "tests/static/test_cell_registry.py"

SELECT_ENTRY = (
    "    GeometryOps.select: (\n"
    "        CarryCall(case=roads, keeps=frozenset({3, 4}), run=_select_rank_two_or_more),\n"
    "    ),\n"
)
EXPLODE_ENTRY = (
    "    GeometryOps.explode_multipart: (\n"
    "        MintCall(\n"
    "            case=multilines,\n"
    "            children=_child_counts(multilines_children()),\n"
    "            drop=frozenset({2}),\n"
    "            run=_explode,\n"
    "        ),\n"
    "        MintCall(\n"
    "            case=multipoints,\n"
    "            children=_child_counts(multipoints_children()),\n"
    "            drop=frozenset({1}),\n"
    "            run=_explode,\n"
    "        ),\n"
    "    ),\n"
)
MULTIPOINTS_DROP = (
    "            case=multipoints,\n"
    "            children=_child_counts(multipoints_children()),\n"
    "            drop=frozenset({1}),\n"
)
DENSE_DROP = MULTIPOINTS_DROP.replace("frozenset({1})", "frozenset({2})")
MINT_HEAD = "MINT: Mapping[PortMethod, tuple[MintCall, ...]] = {\n"
STALE_SELECT = (
    "    GeometryOps.select: (\n"
    "        MintCall(case=roads, children={}, drop=frozenset({2}), run=_explode),\n"
    "    ),\n"
)

CASES: tuple[Case, ...] = (
    Case(
        "C1",
        "a CARRY method with no registry entry",
        CELLS,
        ((SELECT_ENTRY, ""),),
        tests_in(T_REGISTRY, "test_rule_holds[every-cell-registered]"),
    ),
    Case(
        "C2",
        "a MINT method with no registry entry",
        CELLS,
        ((EXPLODE_ENTRY, ""),),
        tests_in(T_REGISTRY, "test_rule_holds[every-cell-registered]"),
    ),
    Case(
        "C3",
        "an entry for a cell the method does not declare",
        CELLS,
        ((MINT_HEAD, MINT_HEAD + STALE_SELECT),),
        tests_in(T_REGISTRY, "test_rule_holds[no-stale-entry]"),
    ),
    Case(
        "C4",
        "a MINT entry whose drop of the last position leaves the kept positions dense",
        CELLS,
        ((MULTIPOINTS_DROP, DENSE_DROP),),
        tests_in(T_REGISTRY, "test_rule_holds[non-dense-drop-leaves-a-gap]"),
    ),
)

SUITE: tuple[str, ...] = (T_REGISTRY, "tests/conformance")
