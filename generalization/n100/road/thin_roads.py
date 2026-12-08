# Libraries


import arcpy

from constants.n100_constants import FieldNames, NvdbAlias
from composition_configs import core_config, logic_config, type_defs
from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools import custom_arcpy, file_utilities
from custom_tools.general_tools.geometry_tools import GeometryValidator
from custom_tools.general_tools.partition_iterator import PartitionIterator
from custom_tools.generalization_tools.road.thin_road_network import ThinRoadNetwork
from file_manager.n100.file_manager_roads import Road_N100
from generalization.n100.road.resolve_road_conflict_preparation import (
    run_dissolve_with_intersections,
)


##########################
# Constants
##########################


# Temporary: thin roads runs twice with different partition sizes and context radii,
# (max_elements_per_partition, context_radius_meters), and a road is only dropped
# when both runs drop it. This damps the variance from differing context at seams.
THIN_ROAD_RUNS = ((100_000, 7_000), (100_000, 10_000))


##########################
# Main functions
##########################


@timing_decorator
def thin_roads():
    run_dissolve_with_intersections(
        input_line_feature=Road_N100.data_preparation___simplified_road___n100_road.value,
        output_processed_feature=Road_N100.data_preparation___dissolved_intersections_3___n100_road.value,
        dissolve_field_list=FieldNames.road_all_fields(),
    )

    road_data_validation = GeometryValidator(
        input_features={
            "roads": Road_N100.data_preparation___dissolved_intersections_3___n100_road.value
        },
        output_table_path=f"{Road_N100.data_preparation___geometry_validation___n100_road.value}_3",
    )
    road_data_validation.check_repair_sequence()

    road_hierarchy = """def Reclass(typeveg, vegkategori, vegklasse, er_kryssningspunkt):
        if typeveg == 'bilferje':
            return 0
        
        if vegklasse in (0, 1, 2, 3, 4):
            klasse = 1
        elif vegklasse == 5:
            klasse = 2
        elif vegklasse == 6:
            klasse = 3
        elif vegklasse == 7:
            klasse = 4
        else:
            klasse = 5
        
        if er_kryssningspunkt == 1:
            if vegkategori in ('E', 'R', 'F'):
                kryss = -3
            elif vegkategori in ('K'):
                kryss = -2
            else:
                kryss = -1
        else:
            kryss = 0
        
        hierarki = klasse + kryss
        
        if hierarki < 0:
            return 0
        elif hierarki > 5:
            return 5
        return hierarki
    """

    arcpy.management.CalculateField(
        in_table=Road_N100.data_preparation___dissolved_intersections_3___n100_road.value,
        field="hierarchy",
        expression="Reclass(!typeveg!, !vegkategori!, !vegklasse!, !er_kryssningspunkt!)",
        expression_type="PYTHON3",
        code_block=road_hierarchy,
    )

    calculate_boarder_road_hierarchy(
        input_road=Road_N100.data_preparation___dissolved_intersections_3___n100_road.value,
        root_file=Road_N100.data_preparation___root_calculate_boarder_hierarchy___n100_road.value,
        input_boarder_dagnle=Road_N100.data_preparation___boarder_road_dangle___n100_road.value,
        output_road=Road_N100.data_preparation___calculated_boarder_hierarchy___n100_road.value,
    )

    run_consensus_thin_roads(
        input_feature=Road_N100.data_preparation___calculated_boarder_hierarchy___n100_road.value,
        run_files=[
            (
                Road_N100.data_preparation___thin_road_partition_root___n100_road.value,
                Road_N100.data_preparation___thin_road_run_1_output___n100_road.value,
                Road_N100.thin_road_docu___n100_road.value,
            ),
            (
                Road_N100.data_preparation___thin_road_run_2_partition_root___n100_road.value,
                Road_N100.data_preparation___thin_road_run_2_output___n100_road.value,
                Road_N100.thin_road_run_2_docu___n100_road.value,
            ),
        ],
        consensus_feature=Road_N100.data_preparation___thin_road_consensus___n100_road.value,
        output_feature=Road_N100.data_preparation___thin_road_output___n100_road.value,
        min_length_m=1400,
    )


@timing_decorator
def thin_sti_and_forest_roads():
    run_dissolve_with_intersections(
        input_line_feature=Road_N100.data_preparation___thin_road_output___n100_road.value,
        output_processed_feature=Road_N100.data_preparation___dissolved_intersections_4___n100_road.value,
        dissolve_field_list=FieldNames.road_all_fields(),
    )
    road_data_validation = GeometryValidator(
        input_features={
            "roads": Road_N100.data_preparation___dissolved_intersections_4___n100_road.value
        },
        output_table_path=f"{Road_N100.data_preparation___geometry_validation___n100_road.value}_2",
    )
    road_data_validation.check_repair_sequence()

    # It seems from source code that having 2 as an else return is intended function if not revert to `otpional_sti_and_forest_hierarchy`
    sti_and_forest_hierarchy = f"""def Reclass(vegkategori, typeveg):
        if vegkategori  in ('{NvdbAlias.europaveg}', '{NvdbAlias.riksveg}', '{NvdbAlias.fylkesveg}', '{NvdbAlias.kommunalveg}', '{NvdbAlias.privatveg}', '{NvdbAlias.skogsveg}'):
            return 0
        elif typeveg == 'bilferje':
            return 0
        elif vegkategori in ('{NvdbAlias.traktorveg}', '{NvdbAlias.barmarksløype}'):
            return 1
        elif vegkategori in ('{NvdbAlias.sti_dnt}', '{NvdbAlias.sti_andre}'):
            return 2
        elif vegkategori == '{NvdbAlias.gang_og_sykkelveg}':
            return 3
        elif vegkategori == '{NvdbAlias.sti_umerket}':
            return 4
        else:
            return 4
        """
    arcpy.management.CalculateField(
        in_table=Road_N100.data_preparation___dissolved_intersections_4___n100_road.value,
        field="hierarchy",
        expression="Reclass(!vegkategori!, !typeveg!)",
        expression_type="PYTHON3",
        code_block=sti_and_forest_hierarchy,
    )

    run_consensus_thin_roads(
        input_feature=Road_N100.data_preparation___dissolved_intersections_4___n100_road.value,
        run_files=[
            (
                Road_N100.data_preparation___thin_sti_partition_root___n100_road.value,
                Road_N100.data_preparation___thin_sti_run_1_output___n100_road.value,
                Road_N100.thin_sti_docu___n100_road.value,
            ),
            (
                Road_N100.data_preparation___thin_sti_run_2_partition_root___n100_road.value,
                Road_N100.data_preparation___thin_sti_run_2_output___n100_road.value,
                Road_N100.thin_sti_run_2_docu___n100_road.value,
            ),
        ],
        consensus_feature=Road_N100.data_preparation___thin_sti_consensus___n100_road.value,
        output_feature=Road_N100.data_preparation___thin_road_sti_output___n100_road.value,
        min_length_m=1800,
    )


##########################
# Helper functions
##########################


def calculate_boarder_road_hierarchy(
    input_road: str,
    root_file: str,
    input_boarder_dagnle: str,
    output_road: str,
):
    boarder_intersecting_roads = f"{root_file}_1"
    boarder_intersecting_roads_inverted = f"{root_file}_2"

    custom_arcpy.select_location_and_make_permanent_feature(
        input_layer=input_road,
        overlap_type=custom_arcpy.OverlapType.INTERSECT.value,
        select_features=input_boarder_dagnle,
        output_name=boarder_intersecting_roads,
    )

    custom_arcpy.select_location_and_make_permanent_feature(
        input_layer=input_road,
        overlap_type=custom_arcpy.OverlapType.INTERSECT.value,
        select_features=input_boarder_dagnle,
        output_name=boarder_intersecting_roads_inverted,
        inverted=True,
    )

    arcpy.management.CalculateField(
        in_table=boarder_intersecting_roads,
        field="hierarchy",
        expression="0",
        expression_type="PYTHON3",
    )

    arcpy.management.Merge(
        inputs=[
            boarder_intersecting_roads,
            boarder_intersecting_roads_inverted,
        ],
        output=output_road,
    )


def run_consensus_thin_roads(
    input_feature: str,
    run_files: list[tuple[str, str, type_defs.SubdirectoryPath]],
    consensus_feature: str,
    output_feature: str,
    min_length_m: int,
) -> None:
    """
    What:
        Runs thin roads once per THIN_ROAD_RUNS setting on the same input, and keeps
        every input road that any run kept, so a road is only dropped when all runs
        drop it.

    How:
        ThinRoadNetwork dissolves its output, so its rows are not the input rows.
        The geometry is unchanged, so an input road counts as kept by a run when it
        shares a line segment with that run's output. The kept roads are dissolved
        with intersections into output_feature, as a single run's output is.

    Args:
        run_files: Per run, the partition root file, the run output and the
            documentation directory, in the order of THIN_ROAD_RUNS.
        consensus_feature: The kept input roads before the dissolve.
    """
    for (max_elements, context_radius_m), (root_file, run_output, docu_path) in zip(
        THIN_ROAD_RUNS, run_files, strict=True
    ):
        run_thin_roads(
            input_feature=input_feature,
            partition_root_file=root_file,
            output_feature=run_output,
            docu_path=docu_path,
            min_length_m=min_length_m,
            feature_count=max_elements,
            context_radius_m=context_radius_m,
        )

    input_layer = "thin_roads_consensus_input"
    arcpy.management.MakeFeatureLayer(in_features=input_feature, out_layer=input_layer)
    try:
        for index, (_, run_output, _) in enumerate(run_files):
            result = arcpy.management.SelectLayerByLocation(
                in_layer=input_layer,
                overlap_type="SHARE_A_LINE_SEGMENT_WITH",
                select_features=run_output,
                selection_type="NEW_SELECTION",
            )
            print(f"Thin roads run {index + 1} kept {result.getOutput(2)} roads")

        kept_count = 0
        for index, (_, run_output, _) in enumerate(run_files):
            result = arcpy.management.SelectLayerByLocation(
                in_layer=input_layer,
                overlap_type="SHARE_A_LINE_SEGMENT_WITH",
                select_features=run_output,
                selection_type="NEW_SELECTION" if index == 0 else "ADD_TO_SELECTION",
            )
            kept_count = int(result.getOutput(2))
        # A selection of nothing would be read as every road by CopyFeatures.
        if kept_count == 0:
            raise RuntimeError(f"No thin roads run kept any road of {input_feature}")
        print(
            f"Thin roads consensus kept {kept_count} of "
            f"{file_utilities.count_objects(input_layer=input_feature)} roads"
        )
        arcpy.management.CopyFeatures(
            in_features=input_layer, out_feature_class=consensus_feature
        )
    finally:
        arcpy.management.Delete(input_layer)

    run_dissolve_with_intersections(
        input_line_feature=consensus_feature,
        output_processed_feature=output_feature,
        dissolve_field_list=FieldNames.road_all_fields(),
    )


def run_thin_roads(
    input_feature: str,
    partition_root_file: str,
    output_feature: str,
    docu_path: type_defs.SubdirectoryPath,
    min_length_m: int,
    feature_count: int,
    context_radius_m: int,
    special_selection_sql=None,
):
    road = "road"
    processed_road = "processed_road"

    thin_road_input_config = core_config.PartitionInputConfig(
        entries=[
            core_config.InputEntry.processing_input(
                object=road,
                path=input_feature,
            )
        ]
    )

    thin_road_output_config = core_config.PartitionOutputConfig(
        entries=[
            core_config.OutputEntry.vector_output(
                object=road,
                tag=processed_road,
                path=output_feature,
            )
        ]
    )

    thin_road_io_config = core_config.PartitionIOConfig(
        input_config=thin_road_input_config,
        output_config=thin_road_output_config,
        documentation_directory=docu_path,
    )

    thin_roads_init_config = logic_config.ThinRoadNetworkKwargs(
        input_road_line=core_config.InjectIO(
            object=road,
            tag="input",
        ),
        output_road_line=core_config.InjectIO(
            object=road,
            tag=processed_road,
        ),
        work_file_manager_config=core_config.WorkFileConfig(
            root_file=partition_root_file
        ),
        minimum_length=min_length_m,
        invisibility_field_name="invisibility",
        hierarchy_field_name="hierarchy",
        special_selection_sql=special_selection_sql,
    )

    thin_road_class_config = core_config.ClassMethodEntryConfig(
        class_=ThinRoadNetwork,
        method=ThinRoadNetwork.run,
        init_params=thin_roads_init_config,
    )

    thin_road_method_config = core_config.MethodEntriesConfig(
        entries=[thin_road_class_config]
    )

    partition_thin_run_config = core_config.PartitionRunConfig(
        max_elements_per_partition=feature_count,
        context_radius_meters=context_radius_m,
        run_partition_optimization=True,
    )

    partition_thin_roads = PartitionIterator(
        partition_io_config=thin_road_io_config,
        partition_method_inject_config=thin_road_method_config,
        partition_iterator_run_config=partition_thin_run_config,
        work_file_manager_config=core_config.WorkFileConfig(
            root_file=partition_root_file
        ),
    )
    partition_thin_roads.run()
