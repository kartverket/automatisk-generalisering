# Libraries


import arcpy

from constants.n100_constants import MediumAlias
from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools import custom_arcpy, file_utilities
from file_manager.n100.file_manager_roads import Road_N100


##########################
# Functionality
##########################


@timing_decorator
def final_output():
    custom_arcpy.select_attribute_and_make_permanent_feature(
        input_layer=Road_N100.dam__cleaned_roads__n100_road.value,
        expression="typeveg IN ('bilferje', 'passasjerferje')",
        output_name=Road_N100.data_preparation___road_final_output___n100_road.value,
        inverted=True,
    )


@timing_decorator
def reclassify_medium():
    file_utilities.reclassify_if_not_in(
        input_table=Road_N100.data_selection___nvdb_roads___n100_road.value,
        target_field="medium",
        allowed_values=[
            MediumAlias.tunnel,
            MediumAlias.bridge,
            MediumAlias.on_surface,
            MediumAlias.building,
        ],
        replace_value=MediumAlias.on_surface,
    )


@timing_decorator
def simplify_road():
    arcpy.cartography.SimplifyLine(
        in_features=Road_N100.data_preparation___collapse_road_detail___n100_road.value,
        out_feature_class=Road_N100.data_preparation___simplified_road___n100_road.value,
        algorithm="POINT_REMOVE",
        tolerance="2 meters",
        error_option="RESOLVE_ERRORS",
    )


@timing_decorator
def smooth_line():
    arcpy.cartography.SmoothLine(
        in_features=Road_N100.data_preparation___merge_divided_roads___n100_road.value,
        out_feature_class=Road_N100.data_preparation___smooth_road___n100_road.value,
        algorithm="PAEK",
        tolerance="300 meters",
        error_option="RESOLVE_ERRORS",
        in_barriers=[
            Road_N100.data_preparation___water_feature_outline___n100_road.value,
            Road_N100.data_selection___railroad___n100_road.value,
            Road_N100.data_preparation___country_boarder___n100_road.value,
        ],
    )
