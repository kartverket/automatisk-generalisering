# Libraries


from composition_configs import core_config, logic_config
from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools.partition_iterator import PartitionIterator
from custom_tools.generalization_tools.road.simplify_line import simplify_line
from file_manager.n100.file_manager_roads import Road_N100


##########################
# Functionality
##########################


@timing_decorator
def simplify_road(obj_lim: int, radius: int):
    road = "road"
    simplified_road = "simplified_road"

    simplify_road_input_config = core_config.PartitionInputConfig(
        entries=[
            core_config.InputEntry.processing_input(
                object=road,
                path=Road_N100.data_preparation___collapse_road_detail___n100_road.value,
            )
        ]
    )

    simplify_road_output_config = core_config.PartitionOutputConfig(
        entries=[
            core_config.OutputEntry.vector_output(
                object=road,
                tag=simplified_road,
                path=Road_N100.data_preparation___simplified_road___n100_road.value,
            )
        ]
    )

    simplify_road_io_config = core_config.PartitionIOConfig(
        input_config=simplify_road_input_config,
        output_config=simplify_road_output_config,
        documentation_directory=Road_N100.simplify_road_docu___n100_road.value,
    )

    simplify_road_func_config = core_config.FuncMethodEntryConfig(
        func=simplify_line,
        params=logic_config.SimplifyLineKwargs(
            input_line=core_config.InjectIO(object=road, tag="input"),
            output_line=core_config.InjectIO(object=road, tag=simplified_road),
            tolerance_m=2,
        ),
    )

    simplify_road_method_config = core_config.MethodEntriesConfig(
        entries=[simplify_road_func_config]
    )

    simplify_road_run_config = core_config.PartitionRunConfig(
        max_elements_per_partition=obj_lim,
        context_radius_meters=radius,
        run_partition_optimization=False,
    )

    PartitionIterator(
        partition_io_config=simplify_road_io_config,
        partition_method_inject_config=simplify_road_method_config,
        partition_iterator_run_config=simplify_road_run_config,
        work_file_manager_config=core_config.WorkFileConfig(
            root_file=Road_N100.data_preparation___simplify_road_partition_root___n100_road.value
        ),
    ).run()
