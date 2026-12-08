# Libraries


import os

from custom_tools.decorators.timing_decorator import timing_decorator
from custom_tools.general_tools.geometry_tools import GeometryValidator
from custom_tools.general_tools.integrate_diff import IntegrateDiff
from custom_tools.general_tools.study_area_selector import StudyAreaSelector
from data_orchestrator.data_names import DataNames as dn
from data_orchestrator.datasets import DatasetNamespace
from data_orchestrator.orchestrator import InputDataOrchestrator
from file_manager.n100.file_manager_roads import Road_N100
from paths import require


##########################
# Constants
##########################


# SELECT_STUDY_AREA: "True" selects the AREA municipalities, "False" runs on the global
# data, "Partition" runs the partition PARTITION_INDEX of the fan-out partition feature.
STUDY_AREA_MODE = require("SELECT_STUDY_AREA")
if STUDY_AREA_MODE not in ("True", "False", "Partition"):
    raise ValueError(
        f"SELECT_STUDY_AREA must be True, False or Partition, got {STUDY_AREA_MODE!r}"
    )
SELECT_STUDY_AREA = STUDY_AREA_MODE == "True"
SELECT_PARTITION = STUDY_AREA_MODE == "Partition"

if SELECT_PARTITION:
    try:
        PARTITION_INDEX = int(require("PARTITION_INDEX"))
    except ValueError:
        raise ValueError(
            f"PARTITION_INDEX must be an integer, got {os.environ['PARTITION_INDEX']!r}"
        ) from None
elif os.environ.get("PARTITION_INDEX") is not None:
    raise ValueError(
        f"PARTITION_INDEX is only valid with SELECT_STUDY_AREA=Partition, "
        f"got SELECT_STUDY_AREA={STUDY_AREA_MODE}"
    )
else:
    PARTITION_INDEX = None

# Halo around a fan-out partition that a partition run selects its inputs within.
FAN_OUT_HALO_M = 25_000


##########################
# Functionality
##########################


@timing_decorator
def data_selection_and_validation(
    area_selection: str, data_orc: InputDataOrchestrator
) -> None:
    area: DatasetNamespace = data_orc.get_dataset(dn.area)
    road: DatasetNamespace = data_orc.get_dataset(dn.road)
    railway: DatasetNamespace = data_orc.get_dataset(dn.railway)
    partitioning: DatasetNamespace = data_orc.get_dataset(dn.partitioning)

    selector = StudyAreaSelector(
        input_output_file_dict={
            road.elveg_and_sti: Road_N100.data_selection___nvdb_roads___n100_road.value,
            road.vegsperring: Road_N100.data_selection___vegsperring___n100_road.value,
            railway.Bane_N50: Road_N100.data_selection___railroad___n100_road.value,
            area.Begrensningskurve_N50: Road_N100.data_selection___begrensningskurve___n100_road.value,
            area.AdminGrense_N50: Road_N100.data_selection___admin_boundary___n100_road.value,
            area.ArealdekkeFlate_N10: Road_N100.data_selection___arealdekke_n10___n100_road.value,
        },
        selecting_file=area.AdminFlate_N50,
        selecting_sql_expression=area_selection,
        select_local=SELECT_STUDY_AREA,
        partition_feature=(
            partitioning.road_partitions_fan_out if SELECT_PARTITION else None
        ),
        partition_index=PARTITION_INDEX,
        halo_m=FAN_OUT_HALO_M,
    )

    selector.run()

    input_features_validation = {
        "nvdb_roads": Road_N100.data_selection___nvdb_roads___n100_road.value,
        "railroad": Road_N100.data_selection___railroad___n100_road.value,
        "begrensningskurve": Road_N100.data_selection___begrensningskurve___n100_road.value,
    }
    road_data_validation = GeometryValidator(
        input_features=input_features_validation,
        output_table_path=Road_N100.data_preparation___geometry_validation___n100_road.value,
    )
    road_data_validation.check_repair_sequence()

    # run integrate diff on all inputs

    IntegrateDiff(
        Road_N100.data_selection___nvdb_roads___n100_road.value
    ).run_integration()
    IntegrateDiff(
        Road_N100.data_selection___vegsperring___n100_road.value
    ).run_integration()
    IntegrateDiff(
        Road_N100.data_selection___railroad___n100_road.value
    ).run_integration()
    IntegrateDiff(
        Road_N100.data_selection___begrensningskurve___n100_road.value
    ).run_integration()
    IntegrateDiff(
        Road_N100.data_selection___admin_boundary___n100_road.value
    ).run_integration()
