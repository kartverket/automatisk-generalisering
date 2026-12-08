# Libraries

import arcpy
import logging
import os

from typing import Callable

from custom_tools.decorators.timing_decorator import timing_decorator
from data_orchestrator.data_names import DataNames as dn
from data_orchestrator.orchestrator import InputDataOrchestrator
from env_setup import environment_setup
from file_manager import WorkFileManager
from file_manager.n100.file_manager_roads import Road_N100
from file_manager.n100.file_manager_buildings import Building_N100
from generalization.n100.road.pipeline_checkpoint import PipelineCheckpoint

# Pipeline:
from select_and_validate import data_selection_and_validation
from minor_road_transformers import (
    final_output,
    reclassify_medium,
    smooth_line,
)
from generalization.n100.road.major_road_crossings import (
    categories_major_road_crossings,
)
from generalization.n100.road.roundabouts import generalize_roundabouts
from generalization.n100.road.vegsperring import remove_roadblock
from trim_road_details import trim_road_details
from ramps_partition_call import ramp_partition
from admin_boarder import admin_boarder
from adding_fields import adding_fields
from collapse_road_detail import collapse_road_detail
from simplify_road import simplify_road
from thin_roads import thin_roads, thin_sti_and_forest_roads
from merge_divided_roads import merge_divided_roads
from custom_tools.generalization_tools.road.remove_road_triangles import (
    generalize_road_triangles,
)
from resolve_road_conflicts import pre_resolve_road_conflicts, resolve_road_conflicts
from generalization.n100.road.dam import generalize_dam
from generalization.n100.road.ramps import main_part_2 as ramps_part_2


##########################
# Constants
##########################


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

if os.environ.get("AREA"):
    AREA_SELECTOR = f"navn IN ('{os.environ.get('AREA')}')"
else:
    AREA_SELECTOR = "navn IN ('Hole')"
SCALE = dn.scale_n100

SEARCH_DISTANCE = 5000
OBJECT_LIMIT = 100_000

# Partition settings shared by simplify_road and merge_divided_roads. The context radius
# is well above the 150 m merge distance, so both carriageways of a divided road and the
# neighbours SimplifyLine checks for topology errors are present in every partition.
SIMPLIFY_AND_MERGE_OBJECT_LIMIT = 50_000
SIMPLIFY_AND_MERGE_CONTEXT_RADIUS_M = 2_000


##########################
# Functionality
##########################


@timing_decorator
def main(checkpoint: PipelineCheckpoint | None = None):
    environment_setup.main()
    arcpy.env.referenceScale = 100000

    data_orc = InputDataOrchestrator(map_scale=SCALE, pipeline=dn.object_veg_sti)
    area_data = data_orc.get_dataset(dn.area)
    building_data = data_orc.get_dataset(dn.building)

    def _write_workfile_count():
        with open(Building_N100.total_workfile_manager_files__n100.value, "w") as f:
            f.write(
                f"Total amount of work files created: "
                f"{WorkFileManager._build_file_counter}"
            )

    steps: list[tuple[str, Callable]] = [
        (
            "data_selection_and_validation",
            lambda: data_selection_and_validation(
                area_selection=AREA_SELECTOR, data_orc=data_orc
            ),
        ),
        ("reclassify_medium", reclassify_medium),
        ("categories_major_road_crossings", categories_major_road_crossings),
        ("generalize_roundabouts", generalize_roundabouts),
        ("remove_roadblock", lambda: remove_roadblock(data=area_data)),
        ("trim_road_details", trim_road_details),
        ("ramp_partition", ramp_partition),
        ("admin_boarder", admin_boarder),
        ("adding_fields", adding_fields),
        (
            "collapse_road_detail",
            lambda: collapse_road_detail(
                object_limit=OBJECT_LIMIT, search_distance=SEARCH_DISTANCE
            ),
        ),
        (
            "simplify_road",
            lambda: simplify_road(
                obj_lim=SIMPLIFY_AND_MERGE_OBJECT_LIMIT,
                radius=SIMPLIFY_AND_MERGE_CONTEXT_RADIUS_M,
            ),
        ),
        ("thin_roads", thin_roads),
        ("thin_sti_and_forest_roads", thin_sti_and_forest_roads),
        (
            "merge_divided_roads",
            lambda: merge_divided_roads(
                obj_lim=SIMPLIFY_AND_MERGE_OBJECT_LIMIT,
                radius=SIMPLIFY_AND_MERGE_CONTEXT_RADIUS_M,
            ),
        ),
        ("smooth_line", smooth_line),
        ("generalize_road_triangles", lambda: generalize_road_triangles(scale=SCALE)),
        ("pre_resolve_road_conflicts", pre_resolve_road_conflicts),
        ("resolve_road_conflicts", lambda: resolve_road_conflicts(data_orc=data_orc)),
        (
            "generalize_dam",
            lambda: generalize_dam(area_data=area_data, building_data=building_data),
        ),
        ("final_output", final_output),
        (
            "ramps_part_2",
            lambda: ramps_part_2(
                input_roads_fc=Road_N100.data_preparation___road_final_output___n100_road.value,
                input_points_fc=Road_N100.ramps__potential_points__n100_road.value,
                output_points_fc=Road_N100.ramps__final_points__n100_road.value,
            ),
        ),
        ("write_workfile_count", _write_workfile_count),
    ]

    last_completed = checkpoint.load() if checkpoint else None
    step_names = [name for name, _ in steps]
    start_index = 0
    if last_completed and last_completed in step_names:
        start_index = step_names.index(last_completed) + 1

    for name, fn in steps[start_index:]:
        fn()
        if checkpoint:
            checkpoint.save(name)

    if checkpoint:
        checkpoint.delete()


def run(checkpoint: PipelineCheckpoint | None = None):
    main(checkpoint=checkpoint)


if __name__ == "__main__":
    main()
