# Libraries

import arcpy

from composition_configs import core_config, logic_config
from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools import file_utilities
from custom_tools.general_tools.partition_iterator import PartitionIterator
from file_manager.n100.file_manager_roads import Road_N100
from generalization.n100.road.ramps import correct_ramp_id_after_merge_divided_roads


##########################
# Constants
##########################


MERGE_DIVIDED_ROADS_ALTERATIVE = False


##########################
# Functionality
##########################


@timing_decorator
def merge_divided_roads(obj_lim: int, radius: int):
    file_utilities.reclassify_value(
        input_table=Road_N100.data_preparation___thin_road_sti_output___n100_road.value,
        target_field="merge_divided_id",
        target_value="-99",
        replace_value="0",
        reference_field="VEGNUMMER",
    )

    # Exclude anleggsveier from merge
    arcpy.management.CalculateField(
        in_table=Road_N100.data_preparation___thin_road_sti_output___n100_road.value,
        field="merge_divided_id",
        expression="0 if !vegstatus! == 'A' else !merge_divided_id!",
        expression_type="PYTHON3",
    )

    if MERGE_DIVIDED_ROADS_ALTERATIVE:
        define_character_field = """def Reclass(TYPEVEG):
            if TYPEVEG == 'rundkjøring':
                return 0
            elif TYPEVEG in 'kanalisertVeg':
                return 1
            elif TYPEVEG == 'enkelBilveg':
                return 1
            elif TYPEVEG == 'rampe':
                return 2
            else: 
                return 1
        """

        arcpy.management.CalculateField(
            in_table=Road_N100.ramps__generalized_ramps__n100_road.value,
            field="character",
            expression="Reclass(!TYPEVEG!)",
            expression_type="PYTHON3",
            code_block=define_character_field,
        )

    road = "road"
    merged_road = "merged_road"

    merge_road_input_config = core_config.PartitionInputConfig(
        entries=[
            core_config.InputEntry.processing_input(
                object=road,
                path=Road_N100.data_preparation___thin_road_sti_output___n100_road.value,
            )
        ]
    )

    merge_road_output_config = core_config.PartitionOutputConfig(
        entries=[
            core_config.OutputEntry.vector_output(
                object=road,
                tag=merged_road,
                path=Road_N100.data_preparation___merge_divided_roads___n100_road.value,
            )
        ]
    )

    merge_road_io_config = core_config.PartitionIOConfig(
        input_config=merge_road_input_config,
        output_config=merge_road_output_config,
        documentation_directory=Road_N100.merge_divided_roads_docu___n100_road.value,
    )

    # The displacement features and merge table stay per-partition work files: the
    # merge table's object ids only hold within one partition, and neither is read later.
    merge_road_func_config = core_config.FuncMethodEntryConfig(
        func=merge_divided_roads_with_ramp_ids,
        params=logic_config.MergeDividedRoadsKwargs(
            input_road_line=core_config.InjectIO(object=road, tag="input"),
            output_road_line=core_config.InjectIO(object=road, tag=merged_road),
            output_displacement_features=core_config.InjectIO(
                object=road, tag="merge_displacement"
            ),
            output_merge_table=core_config.InjectIO(object=road, tag="merge_table"),
            merge_field="merge_divided_id",
            merge_distance_m=150,
            character_field="character",
        ),
    )

    merge_road_method_config = core_config.MethodEntriesConfig(
        entries=[merge_road_func_config]
    )

    merge_road_run_config = core_config.PartitionRunConfig(
        max_elements_per_partition=obj_lim,
        context_radius_meters=radius,
        run_partition_optimization=False,
    )

    PartitionIterator(
        partition_io_config=merge_road_io_config,
        partition_method_inject_config=merge_road_method_config,
        partition_iterator_run_config=merge_road_run_config,
        work_file_manager_config=core_config.WorkFileConfig(
            root_file=Road_N100.data_preparation___merge_divided_roads_partition_root___n100_road.value
        ),
    ).run()


def merge_divided_roads_with_ramp_ids(
    merge_config: logic_config.MergeDividedRoadsKwargs,
) -> None:
    """
    What:
        Merges divided roads into single centrelines and restores the ramp ids of every
        merged input road on the merged output.

    Why:
        The ramp id correction joins the merge table, the merge input and the merge
        output by object id. Those ids are only consistent within one run of
        MergeDividedRoads, so the correction must run directly after it on the same
        data, which keeps both steps inside one partition iteration.
    """
    arcpy.cartography.MergeDividedRoads(
        in_features=merge_config.input_road_line,
        merge_field=merge_config.merge_field,
        merge_distance=f"{merge_config.merge_distance_m} Meters",
        out_features=merge_config.output_road_line,
        out_displacement_features=merge_config.output_displacement_features,
        character_field=merge_config.character_field,
        out_table=merge_config.output_merge_table,
    )

    correct_ramp_id_after_merge_divided_roads(
        merge_input=merge_config.input_road_line,
        merge_output=merge_config.output_road_line,
        merge_out_table=merge_config.output_merge_table,
    )
