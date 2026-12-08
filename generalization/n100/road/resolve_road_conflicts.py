# Libraries


import arcpy

from composition_configs import core_config, logic_config
from constants.n100_constants import FieldNames
from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools.geometry_tools import GeometryValidator
from custom_tools.general_tools.partition_iterator import PartitionIterator
from custom_tools.generalization_tools.road.resolve_road_conflicts import (
    ResolveRoadConflicts,
)
from data_orchestrator.orchestrator import InputDataOrchestrator
from file_manager.n100.file_manager_roads import Road_N100
from generalization.n100.road.resolve_road_conflict_preparation import (
    remove_road_points_in_water,
    run_dissolve_with_intersections,
    split_polyline_featureclass,
)
from thin_roads import calculate_boarder_road_hierarchy


##########################
# Functionality
##########################


@timing_decorator
def pre_resolve_road_conflicts():
    remove_road_points_in_water(
        road_fc=Road_N100.road_triangles___removed_triangles___n100_road.value,
        output_fc=Road_N100.road_cleaning_output__n100_road.value,
        arealdekke_fc=Road_N100.data_selection___arealdekke_n10___n100_road.value,
    )

    split_polyline_featureclass(
        input_fc=Road_N100.road_cleaning_output__n100_road.value,
        dissolve_fc=Road_N100.data_preparation___road_split_dissolved___n100_road.value,
        split_fc=Road_N100.data_preparation___road_split_xm__n100_road.value,
        output_fc=Road_N100.data_preparation___road_split_single_part___n100_road.value,
        interval=100,
        type_fields=FieldNames.road_all_fields(),
    )

    arcpy.management.MultipartToSinglepart(
        in_features=Road_N100.data_selection___railroad___n100_road.value,
        out_feature_class=Road_N100.data_preparation___railroad_single_part___n100_road.value,
    )

    # Takes care of long geometries for water features
    split_polyline_featureclass(
        input_fc=Road_N100.data_preparation___water_feature_outline___n100_road.value,
        dissolve_fc=Road_N100.data_preparation__water_feature_outline_dissolved__n100_road.value,
        split_fc=Road_N100.data_preparation__water_feature_outline_split_xm__n100_road.value,
        output_fc=Road_N100.data_preparation___water_feature_outline_single_part___n100_road.value,
        interval=100,
    )

    road_data_validation = GeometryValidator(
        input_features={
            "roads": Road_N100.road_cleaning_output__n100_road.value,
            "railroad": Road_N100.data_preparation___railroad_single_part___n100_road.value,
            "begrensningskurve": Road_N100.data_preparation___water_feature_outline_single_part___n100_road.value,
        },
        output_table_path=f"{Road_N100.data_preparation___geometry_validation___n100_road.value}_6",
    )
    road_data_validation.check_repair_sequence()


@timing_decorator
def resolve_road_conflicts(data_orc: InputDataOrchestrator):
    road_hierarchy = """def Reclass(vegklasse, typeveg):
        if typeveg in ('bilferje', 'ramps'):
            return 0
        elif vegklasse in (0, 1, 2, 3, 4):
            return 1
        elif vegklasse == 5:
            return 2
        elif vegklasse == 6:
            return 3
        elif vegklasse == 7:
            return 4
        else:
            return 5
    """

    arcpy.management.CalculateField(
        in_table=Road_N100.data_preparation___road_split_single_part___n100_road.value,
        field="hierarchy",
        expression="Reclass(!vegklasse!, !typeveg!)",
        expression_type="PYTHON3",
        code_block=road_hierarchy,
    )

    calculate_boarder_road_hierarchy(
        input_road=Road_N100.data_preparation___road_split_single_part___n100_road.value,
        root_file=Road_N100.data_preparation___root_calculate_boarder_hierarchy_2___n100_road.value,
        input_boarder_dagnle=Road_N100.data_preparation___boarder_road_dangle___n100_road.value,
        output_road=Road_N100.data_preparation___calculated_boarder_hierarchy_2___n100_road.value,
    )

    # --- Aliases ---------------------------------------------------------------
    road = "road"
    railroad = "railroad"
    begrensningskurve = "begrensningskurve"
    displacement = "displacement"

    # --- Partition IO (inputs/outputs) ----------------------------------------
    rrc_input_config = core_config.PartitionInputConfig(
        entries=[
            core_config.InputEntry.processing_input(
                object=road,
                path=Road_N100.data_preparation___calculated_boarder_hierarchy_2___n100_road.value,
            ),
            core_config.InputEntry.context_input(
                object=railroad,
                path=Road_N100.data_preparation___railroad_single_part___n100_road.value,
            ),
            core_config.InputEntry.context_input(
                object=begrensningskurve,
                path=Road_N100.data_preparation___water_feature_outline_single_part___n100_road.value,
            ),
        ]
    )

    rrc_output_config = core_config.PartitionOutputConfig(
        entries=[
            core_config.OutputEntry.vector_output(
                object=road,
                tag="resolve_road_conflicts",
                path=Road_N100.data_preparation___resolve_road_conflicts___n100_road.value,
            ),
            core_config.OutputEntry.vector_output(
                object=displacement,
                tag="displacement_feature",
                path=Road_N100.data_preparation___resolve_road_conflicts_displacement_feature___n100_road.value,
            ),
        ]
    )

    rrc_io_config = core_config.PartitionIOConfig(
        input_config=rrc_input_config,
        output_config=rrc_output_config,
        documentation_directory=Road_N100.resolve_road_docu___n100_road.value,
    )

    # --- Symbology specs -------------------------------------------------------
    symbology_resolve_road_roads = data_orc.get_symbology("resolve_road_roads")
    symbology_samferdsel = data_orc.get_symbology("samferdsel")
    symbology_begrensnings_kurve_line = data_orc.get_symbology(
        "begrensnings_kurve_line"
    )
    rrc_specs = [
        logic_config.SymbologyLayerSpec(
            unique_name=road,
            input_feature=core_config.InjectIO(object=road, tag="input"),
            input_lyrx=symbology_resolve_road_roads,
            grouped_lyrx=True,
            target_layer_name="N100_ResolveRoad_road_symbol",
        ),
        logic_config.SymbologyLayerSpec(
            unique_name=railroad,
            input_feature=core_config.InjectIO(object=railroad, tag="input"),
            input_lyrx=symbology_samferdsel,
            grouped_lyrx=True,
            target_layer_name="N100_Samferdsel_senterlinje_jernbane_terreng_sort_maske",
        ),
        logic_config.SymbologyLayerSpec(
            unique_name=begrensningskurve,
            input_feature=core_config.InjectIO(object=begrensningskurve, tag="input"),
            input_lyrx=symbology_begrensnings_kurve_line,
            grouped_lyrx=False,
        ),
    ]

    # --- Class init config (new RRC init kwargs) -------------------------------
    rrc_init = logic_config.RrcInitKwargs(
        input_data_structure=rrc_specs,
        work_file_manager_config=core_config.WorkFileConfig(
            root_file=Road_N100.data_preparation___resolve_road_root___n100_road.value
        ),
        primary_road_unique_name=road,
        output_road_feature=core_config.InjectIO(
            object=road, tag="resolve_road_conflicts"
        ),
        output_displacement_feature=core_config.InjectIO(
            object=displacement, tag="displacement_feature"
        ),
        map_scale="125000",
        hierarchy_field="hierarchy",
    )

    # --- Method wiring ---------------------------------------------------------
    rrc_method = core_config.ClassMethodEntryConfig(
        class_=ResolveRoadConflicts,
        method=ResolveRoadConflicts.run,
        init_params=rrc_init,
    )

    rrc_methods = core_config.MethodEntriesConfig(entries=[rrc_method])

    # --- Partition run + WFM for iterator -------------------------------------
    rrc_run_config = core_config.PartitionRunConfig(
        max_elements_per_partition=100_000,
        context_radius_meters=2000,
        partition_method=core_config.PartitionMethod.VERTICES,
        run_partition_optimization=False,
    )

    rrc_partition_wfm = core_config.WorkFileConfig(
        root_file=Road_N100.data_preparation___resolve_road_partition_root___n100_road.value,
        keep_files=False,
    )

    # --- Execute ---------------------------------------------------------------
    partition_resolve_road_conflicts = PartitionIterator(
        partition_io_config=rrc_io_config,
        partition_method_inject_config=rrc_methods,
        partition_iterator_run_config=rrc_run_config,
        work_file_manager_config=rrc_partition_wfm,
    )

    partition_resolve_road_conflicts.run()

    run_dissolve_with_intersections(
        input_line_feature=Road_N100.data_preparation___resolve_road_conflicts___n100_road.value,
        output_processed_feature=Road_N100.data_preparation___resolve_road_conflicts_dissolved___n100_road.value,
        dissolve_field_list=FieldNames.road_all_fields(),
    )
