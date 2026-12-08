# Libraries


import arcpy

from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools import file_utilities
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
def merge_divided_roads():
    file_utilities.reclassify_value(
        input_table=Road_N100.data_preparation___thin_road_sti_output___n100_road.value,
        target_field="merge_divided_id",
        target_value="-99",
        replace_value="0",
        reference_field="VEGNUMMER",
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

    arcpy.cartography.MergeDividedRoads(
        in_features=Road_N100.data_preparation___thin_road_sti_output___n100_road.value,
        merge_field="merge_divided_id",
        merge_distance="150 Meters",
        out_features=Road_N100.data_preparation___merge_divided_roads___n100_road.value,
        out_displacement_features=Road_N100.data_preparation___merge_divided_roads_displacement_feature___n100_road.value,
        character_field="character",
        out_table=Road_N100.data_preparation___merge_divided_roads_out_table___n100_road.value,
    )

    # we need to correct ramp ids after merge divided roads to ensure all possible ramps points are included in the output
    correct_ramp_id_after_merge_divided_roads(
        merge_input=Road_N100.data_preparation___thin_road_sti_output___n100_road.value,
        merge_output=Road_N100.data_preparation___merge_divided_roads___n100_road.value,
        merge_out_table=Road_N100.data_preparation___merge_divided_roads_out_table___n100_road.value,
    )
