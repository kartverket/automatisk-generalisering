# Libraries


import arcpy

from constants.n100_constants import NvdbAlias
from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools import custom_arcpy
from file_manager.n100.file_manager_roads import Road_N100


##########################
# Functionality
##########################


@timing_decorator
def admin_boarder():
    custom_arcpy.select_attribute_and_make_permanent_feature(
        input_layer=Road_N100.data_selection___admin_boundary___n100_road.value,
        expression="OBJTYPE IN ('Riksgrense', 'AvtaltAvgrensningslinje')",
        output_name=Road_N100.data_preparation___country_boarder___n100_road.value,
    )

    custom_arcpy.select_attribute_and_make_permanent_feature(
        input_layer=Road_N100.ramps__generalized_ramps__n100_road.value,
        expression=f"vegkategori  in ('{NvdbAlias.europaveg}', '{NvdbAlias.riksveg}', '{NvdbAlias.fylkesveg}', '{NvdbAlias.kommunalveg}', '{NvdbAlias.privatveg}', '{NvdbAlias.skogsveg}')",
        output_name=Road_N100.data_preparation___car_raod___n100_road.value,
    )

    arcpy.management.FeatureVerticesToPoints(
        in_features=Road_N100.data_preparation___car_raod___n100_road.value,
        out_feature_class=Road_N100.data_preparation___road_dangle___n100_road.value,
        point_location="DANGLE",
    )

    custom_arcpy.select_location_and_make_permanent_feature(
        input_layer=Road_N100.data_preparation___road_dangle___n100_road.value,
        overlap_type=custom_arcpy.OverlapType.WITHIN_A_DISTANCE.value,
        search_distance="1 Meters",
        select_features=Road_N100.data_preparation___country_boarder___n100_road.value,
        output_name=Road_N100.data_preparation___boarder_road_dangle___n100_road.value,
    )
