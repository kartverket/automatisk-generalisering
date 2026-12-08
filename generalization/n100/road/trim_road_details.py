# Libraries


import arcpy

from constants.n100_constants import FieldNames
from custom_tools.decorators.timing_decorator import timing_decorator
from file_manager.n100.file_manager_roads import Road_N100
from generalization.n100.road.resolve_road_conflict_preparation import (
    run_dissolve_with_intersections,
)


##########################
# Functionality
##########################


@timing_decorator
def trim_road_details():
    arcpy.management.MultipartToSinglepart(
        in_features=Road_N100.vegsperring__veg_uten_bom__n100_road.value,
        out_feature_class=Road_N100.data_preparation___road_single_part___n100_road.value,
    )

    run_dissolve_with_intersections(
        input_line_feature=Road_N100.data_preparation___road_single_part___n100_road.value,
        output_processed_feature=Road_N100.data_preparation___dissolved_intersections___n100_road.value,
        dissolve_field_list=FieldNames.road_input_fields.value,
    )

    run_dissolve_with_intersections(
        input_line_feature=Road_N100.data_preparation___dissolved_intersections___n100_road.value,
        output_processed_feature=Road_N100.data_preparation___dissolved_intersections_2___n100_road.value,
        dissolve_field_list=FieldNames.road_input_fields.value,
    )

    arcpy.management.MultipartToSinglepart(
        in_features=Road_N100.data_preparation___dissolved_intersections_2___n100_road.value,
        out_feature_class=Road_N100.data_preparation___road_single_part_2___n100_road.value,
    )
