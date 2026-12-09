"""The building selection stage end to end, on both adapters, through the stage entry.

What: `prepare` creates the workspaces; the test seeds the stage's two inputs, the
building polygons and the codes table, into the stage workspace; `run_prepared` checks
them, runs `data_selection` and `explode_buildings` and sweeps their outputs; the stage's
output holds one row per part of every building whose type the codes table lists. The
output sweep is shown failing by a break-it-once case that edits `explode_buildings` to
write nothing, which this test then reports as `OutputMissing` naming the call.

Why here: the conformance suite is where one test runs on both adapters, and the image
command runs `tests/conformance` and `tests/engine`, so an end-to-end stage test over the
three methods the port declares belongs here and nowhere else. The seeding sits between
the two halves of `run_operations` because nothing copies a stage input into the stage
workspace yet; the two inputs stand in for what fan-out will place there.
"""

from __future__ import annotations

from pathlib import Path

from ag.core.types import DataType
from ag.ports import (
    Field,
    FieldType,
    Geometry,
    GeometryFamily,
    GeometryKind,
    Row,
    Schema,
)
from ag.runtime import stage_entry
from ag.runtime.compose import build_toolbox
from tests.conformance.conftest import Adapter
from tests.fixtures.example_pipelines.operations.building import BUILDING_TYPE
from tests.fixtures.example_pipelines.pipelines.building.n100_stages import (
    SELECTION,
    Selection,
)
from tests.support.cases import CRS, DatasetCase, lookup


def buildings() -> DatasetCase:
    """Three building polygons: a single one of type 1, a two-part one of type 2 and a
    single one of type 3; `lookup()` lists the codes 1 and 2, so the stage keeps the first
    two and explodes the second."""
    schema = Schema(
        fields=(Field(BUILDING_TYPE, FieldType.SHORT),),
        geometry_crs=CRS,
        geometry_family=GeometryFamily.POLYGON,
    )
    square = ((0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0), (0.0, 0.0))
    east = ((6.0, 0.0), (7.0, 0.0), (7.0, 1.0), (6.0, 1.0), (6.0, 0.0))
    west = ((8.0, 0.0), (9.0, 0.0), (9.0, 1.0), (8.0, 1.0), (8.0, 0.0))
    far = ((20.0, 0.0), (21.0, 0.0), (21.0, 1.0), (20.0, 1.0), (20.0, 0.0))
    return DatasetCase(
        name="buildings",
        schema=schema,
        rows=(
            Row({BUILDING_TYPE: 1}, Geometry(GeometryKind.POLYGON, (square,), CRS)),
            Row(
                {BUILDING_TYPE: 2},
                Geometry(GeometryKind.MULTIPOLYGON, (east, west), CRS),
            ),
            Row({BUILDING_TYPE: 3}, Geometry(GeometryKind.POLYGON, (far,), CRS)),
        ),
    )


def types_at(
    adapter: Adapter, manager: stage_entry.ScratchFileManager, name: str
) -> list[int]:
    """The building types in the stage workspace dataset `name`, sorted."""
    handle = manager.handle(getattr(Selection, name))
    rows = adapter.table_ops.read_rows(input=handle, fields=(BUILDING_TYPE,))
    found: list[int] = []
    for row in rows:
        value = row.attributes[BUILDING_TYPE]
        assert isinstance(value, int)
        found.append(value)
    return sorted(found)


def test_the_selection_stage_runs_to_completion(
    adapter: Adapter, tmp_path: Path
) -> None:
    toolbox = build_toolbox(ports=adapter.ports)
    manager = stage_entry.scratch_manager(
        SELECTION, root=str(tmp_path), table=toolbox.table
    )

    stage_entry.prepare(SELECTION, manager)
    assert adapter.workspace_present(manager.stage_workspace())
    adapter.seed_at(manager.handle(Selection.raw_buildings), buildings())
    adapter.seed_at(manager.handle(Selection.municipality_codes), lookup())
    stage_entry.run_prepared(SELECTION, manager, toolbox)

    output = manager.handle(Selection.single_part)
    assert toolbox.table.exists(input=output)
    assert toolbox.table.data_type_of(input=output) is DataType.FEATURE_CLASS
    assert types_at(adapter, manager, "selected") == [1, 2]
    assert types_at(adapter, manager, "single_part") == [1, 2, 2]
