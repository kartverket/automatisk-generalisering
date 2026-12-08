# Libraries


from composition_configs import core_config, logic_config
from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools.partition_iterator import PartitionIterator
from custom_tools.generalization_tools.road.collapse_road import collapse_road
from file_manager.n100.file_manager_roads import Road_N100


##########################
# Functionality
##########################


@timing_decorator
def collapse_road_detail(object_limit: int, search_distance: int):
    road = "road"
    processed_road = "processed_road"

    collapse_road_input_config = core_config.PartitionInputConfig(
        entries=[
            core_config.InputEntry.processing_input(
                object=road,
                path=Road_N100.ramps__generalized_ramps__n100_road.value,
            )
        ]
    )

    collapse_road_output_config = core_config.PartitionOutputConfig(
        entries=[
            core_config.OutputEntry.vector_output(
                object=road,
                tag=processed_road,
                path=Road_N100.data_preparation___collapse_road_detail___n100_road.value,
            )
        ]
    )

    collapse_partition_io_config = core_config.PartitionIOConfig(
        input_config=collapse_road_input_config,
        output_config=collapse_road_output_config,
        documentation_directory=Road_N100.collapse_road_docu___n100_road.value,
    )

    collapse_road_func_config = core_config.FuncMethodEntryConfig(
        func=collapse_road,
        params=logic_config.CollapseRoadDetailsKwargs(
            input_road_line=core_config.InjectIO(object=road, tag="input"),
            output_road_line=core_config.InjectIO(object=road, tag=processed_road),
            merge_distnace_m=60,
        ),
    )

    collapse_road_method_config = core_config.MethodEntriesConfig(
        entries=[collapse_road_func_config]
    )

    collapse_partition_run_config = core_config.PartitionRunConfig(
        max_elements_per_partition=object_limit,
        context_radius_meters=search_distance,
    )

    partition_collapse_road_detail = PartitionIterator(
        partition_io_config=collapse_partition_io_config,
        partition_method_inject_config=collapse_road_method_config,
        partition_iterator_run_config=collapse_partition_run_config,
        work_file_manager_config=core_config.WorkFileConfig(
            root_file=Road_N100.data_preparation___collapse_root___n100_road.value
        ),
    )
    partition_collapse_road_detail.run()
