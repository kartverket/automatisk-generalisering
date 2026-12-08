# Libraries


from composition_configs import core_config
from composition_configs.logic_config import RoadRampsConfig
from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools.partition_iterator import PartitionIterator
from file_manager.n100.file_manager_roads import Road_N100
from generalization.n100.road.ramps import main as ramps
from partition_validation.partition_analyzer import analyze_partition_edges
from partition_validation.unique_identificator import add_persistent_id


##########################
# Functionality
##########################


@timing_decorator
def ramp_partition():
    """
    add_persistent_id(
        input_fc=Road_N100.data_preparation___road_single_part_2___n100_road.value
    )
    """

    road = "road"
    points = "points"
    removed_dangles = "removed_dangles"

    ramps_input_config = core_config.PartitionInputConfig(
        entries=[
            core_config.InputEntry.processing_input(
                object=road,
                path=Road_N100.data_preparation___road_single_part_2___n100_road.value,
            )
        ]
    )

    ramps_output_config = core_config.PartitionOutputConfig(
        entries=[
            core_config.OutputEntry.vector_output(
                object=road,
                tag="generalized",
                path=Road_N100.ramps__generalized_ramps__n100_road.value,
            ),
            core_config.OutputEntry.vector_output(
                object=points,
                tag="output",
                path=Road_N100.ramps__potential_points__n100_road.value,
                extraction_method=core_config.OutputExtractionMethod.CLIP,
                geometry_type="POINT",
            ),
            core_config.OutputEntry.vector_output(
                object=removed_dangles,
                tag="output",
                path=Road_N100.ramps__removed_dangles__n100_road.value,
            ),
        ]
    )

    ramps_io_config = core_config.PartitionIOConfig(
        input_config=ramps_input_config,
        output_config=ramps_output_config,
        documentation_directory=Road_N100.ramps_docu___n100_road.value,
    )

    ramp_config = core_config.FuncMethodEntryConfig(
        func=ramps,
        params=RoadRampsConfig(
            input_roads=core_config.InjectIO(object=road, tag="input"),
            output_roads=core_config.InjectIO(object=road, tag="generalized"),
            output_points=core_config.InjectIO(object=points, tag="output"),
            output_removed_dangles=core_config.InjectIO(
                object=removed_dangles, tag="output"
            ),
            wfm_config=core_config.WorkFileConfig(
                root_file=Road_N100.ramps__ramps_root__n100_road.value
            ),
        ),
    )
    method_config = core_config.MethodEntriesConfig([ramp_config])

    run_config = core_config.PartitionRunConfig(
        max_elements_per_partition=10_000,  # 35_000,
        context_radius_meters=1000,
        run_partition_optimization=False,
    )

    partition_iterator = PartitionIterator(
        partition_io_config=ramps_io_config,
        partition_method_inject_config=method_config,
        partition_iterator_run_config=run_config,
        work_file_manager_config=core_config.WorkFileConfig(
            root_file=Road_N100.data_preparation__partition_ramps_root__n100_road.value
        ),
    )
    partition_iterator.run()

    """
    analyze_partition_edges(
        partition_iterator=partition_iterator,
        input_fc=Road_N100.data_preparation___road_single_part_2___n100_road.value,
        output_fc=Road_N100.ramps__generalized_ramps__n100_road.value,
        partition_areas=Road_N100.partitioning__partition_areas__n100_road.value,
        partition_areas_dissolved=Road_N100.partitioning__partition_areas_dissolved__n100_road.value,
        partition_areas_inner=Road_N100.partitioning__partition_areas_inner__n100_road.value,
        partition_lines=Road_N100.partitioning__partition_lines__n100_road.value,
        partition_buffer=Road_N100.partitioning__partition_buffer__n100_road.value,
        buffer_distance=1000,
    )
    """
