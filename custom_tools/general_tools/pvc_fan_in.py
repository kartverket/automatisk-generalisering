import logging
import os
import sys
import shutil
from pathlib import Path
from xml.parsers import (
    expat,
)  # arcpy loads older version incompatible with Minio, Therefore this must load before importing arcpy or an s3 call must be made before importing arcpy

import arcpy

from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from composition_configs import core_config
from custom_tools.general_tools.fan_in_partitions import (
    FanInMode,
    fan_in_partitions,
    merge_building_outputs,
)
from data_orchestrator.data_names import DataNames as dn
from env_setup import environment_setup
from main_on_prem import (
    create_s3_client,
    output_archive_object_name,
    pvc_fan_in_dir,
    upload_results_to_scality,
)
from paths import GIS_FILES_ROOT

logger = logging.getLogger(__name__)

MERGED_GDB_NAME = "fan_in_output.gdb"
WORK_GDB_NAME = "indexed_outputs.gdb"
METHOD_BUILDING = "building"
METHOD_ROAD = "road"
FAN_IN_MODES: tuple[FanInMode, ...] = ("strict", "partial")


@dataclass(frozen=True)
class FanInConfig:
    """Fan-in settings, read from the environment by from_env."""

    pipeline_name: str
    partition_count: int
    scale: str
    obj: str
    fc_names: tuple[str, ...]
    method: str
    mode: FanInMode
    indexed_gdb_name: str
    archive_name: str

    @classmethod
    def from_env(cls) -> "FanInConfig":
        """Reads and validates the fan-in settings.

        Required: PIPELINE_NAME, PARTITION_COUNT, SCALE, OBJECT, FAN_IN_FC_NAMES (comma-separated).
        Optional: FAN_IN_METHOD (building|road, default building), FAN_IN_MODE
        (strict|partial, default strict, road only), INDEXED_GDB_NAME,
        FAN_IN_ARCHIVE_NAME.
        """
        fc_names = tuple(
            name.strip()
            for name in os.environ["FAN_IN_FC_NAMES"].split(",")
            if name.strip()
        )
        if not fc_names:
            raise ValueError("FAN_IN_FC_NAMES must name at least one feature class")
        if len(set(fc_names)) != len(fc_names):
            raise ValueError(f"FAN_IN_FC_NAMES has duplicates: {fc_names}")

        method = os.environ.get("FAN_IN_METHOD", METHOD_BUILDING)
        if method not in FAN_IN_METHODS:
            raise ValueError(
                f"FAN_IN_METHOD must be one of {', '.join(FAN_IN_METHODS)}, "
                f"got {method!r}"
            )
        mode = os.environ.get("FAN_IN_MODE", "strict")
        if mode not in FAN_IN_MODES:
            raise ValueError(
                f"FAN_IN_MODE must be one of {', '.join(FAN_IN_MODES)}, got {mode!r}"
            )

        return cls(
            pipeline_name=os.environ["PIPELINE_NAME"],
            partition_count=int(os.environ["PARTITION_COUNT"]),
            scale=os.environ["SCALE"],
            obj=os.environ["OBJECT"],
            fc_names=fc_names,
            method=method,
            mode=cast(FanInMode, mode),
            indexed_gdb_name=os.environ.get("INDEXED_GDB_NAME", "final_outputs.gdb"),
            archive_name=os.environ.get("FAN_IN_ARCHIVE_NAME", "fan_in_output"),
        )


def copy_fc_with_new_name(
    *, source_gdb: Path, source_fc_name: str, target_gdb: Path, target_fc_name: str
) -> None:
    source_fc = source_gdb / source_fc_name
    target_fc = target_gdb / target_fc_name

    if not arcpy.Exists(str(source_fc)):
        logger.warning("Skipping, missing feature class: %s", source_fc)
        return

    arcpy.management.CopyFeatures(
        in_features=str(source_fc), out_feature_class=str(target_fc)
    )
    logger.info("Copied %s -> %s", source_fc, target_fc)


def indexed_gdb_path(*, config: FanInConfig, index: int) -> Path:
    """Path of the indexed outputs gdb that main_on_prem unzipped for a partition."""
    return (
        pvc_fan_in_dir(pipeline_name=config.pipeline_name)
        / str(index)
        / config.indexed_gdb_name
    )


def copy_indexed_outputs(
    *, config: FanInConfig, fc_name: str, target_gdb: Path
) -> None:
    """Copies fc_name from every partition's gdb into target_gdb as
    {fc_name}_{index}. Raises if a partition gdb is missing, or if no partition
    holds fc_name."""
    missing = [
        index
        for index in range(config.partition_count)
        if not indexed_gdb_path(config=config, index=index).exists()
    ]
    if missing:
        raise FileNotFoundError(
            f"Missing {config.indexed_gdb_name} in "
            f"{pvc_fan_in_dir(pipeline_name=config.pipeline_name)} "
            f"for partitions {missing}"
        )

    for index in range(config.partition_count):
        copy_fc_with_new_name(
            source_gdb=indexed_gdb_path(config=config, index=index),
            source_fc_name=fc_name,
            target_gdb=target_gdb,
            target_fc_name=output_prefix(fc_name) + str(index),
        )


def output_prefix(fc_name: str) -> str:
    """Name of a partition output before its index."""
    return f"{fc_name}_"


def fan_in_building(
    *, config: FanInConfig, fc_name: str, work_gdb: Path, output_gdb: Path
) -> None:
    """Keeps, per partition, the features centered in it and merges them."""
    merged = merge_building_outputs(
        indexed_outputs_gdb=str(work_gdb),
        partitioning_gdb=str(partitioning_gdb_path()),
        output_name_prefix=output_prefix(fc_name),
    )
    arcpy.management.CopyFeatures(
        in_features=merged,
        out_feature_class=str(output_gdb / f"{output_prefix(fc_name)}merged"),
    )


def fan_in_road(
    *, config: FanInConfig, fc_name: str, work_gdb: Path, output_gdb: Path
) -> None:
    """Merges the partition outputs so every line is claimed by one partition,
    and writes the unclaimed and unmatched lines next to the result."""
    partitioning_gdb = partitioning_gdb_path()
    prefix = output_prefix(fc_name)
    fan_in_partitions(
        indexed_outputs_gdb=str(work_gdb),
        fan_out_feature=str(partitioning_gdb / dn.road_partitions_fan_out),
        fan_in_feature=str(partitioning_gdb / dn.road_partitions_fan_in),
        output_feature=str(output_gdb / f"{prefix}merged"),
        unclaimed_output=str(output_gdb / f"{prefix}unclaimed"),
        unmatched_output=str(output_gdb / f"{prefix}unmatched"),
        work_file_config=core_config.WorkFileConfig(
            root_file=str(work_gdb.parent / f"{prefix}root"), write_to_memory=True
        ),
        output_name_prefix=prefix,
        mode=config.mode,
    )


FAN_IN_METHODS: dict[str, Callable[..., None]] = {
    METHOD_BUILDING: fan_in_building,
    METHOD_ROAD: fan_in_road,
}


def partitioning_gdb_path() -> Path:
    return GIS_FILES_ROOT / dn.raw_data / f"{dn.partitioning.lower()}.gdb"


def run(*, config: FanInConfig, work_dir: Path) -> Path:
    """Merges the partition outputs of every feature class and returns the gdb
    holding the results."""
    fan_in = FAN_IN_METHODS[config.method]
    output_gdb = work_dir / MERGED_GDB_NAME
    arcpy.management.CreateFileGDB(
        out_folder_path=str(output_gdb.parent), out_name=output_gdb.name
    )

    for fc_name in config.fc_names:
        logger.info("Fan-in (%s) of %s", config.method, fc_name)
        # One gdb per feature class keeps the outputs of each prefix separate.
        work_gdb = work_dir / f"{fc_name}_{WORK_GDB_NAME}"
        arcpy.management.CreateFileGDB(
            out_folder_path=str(work_gdb.parent), out_name=work_gdb.name
        )
        copy_indexed_outputs(config=config, fc_name=fc_name, target_gdb=work_gdb)
        fan_in(config=config, fc_name=fc_name, work_gdb=work_gdb, output_gdb=output_gdb)
    return output_gdb


def main() -> None:
    environment_setup.main()

    config = FanInConfig.from_env()
    logger.info("Fan-in config: %s", config)
    bucket_name = os.environ["SCALITY_BUCKET"]
    s3 = create_s3_client(
        endpoint_url=os.environ["SCALITY_ENDPOINT"],
        access_key=os.environ["scality_user"],
        secret_key=os.environ["scality_pass"],
    )
    s3.bucket_exists(bucket_name)

    output_gdb = run(config=config, work_dir=Path("/tmp"))
    upload_results_to_scality(
        client=s3,
        bucket_name=bucket_name,
        local_path=output_gdb,
        object_name=output_archive_object_name(
            scale=config.scale,
            obj=config.obj,
            archive_name=config.archive_name,
            job_completion_index=None,
        ),
    )
    logger.info("Upload done")

    fan_in_dir = pvc_fan_in_dir(pipeline_name=config.pipeline_name)
    if fan_in_dir.exists():
        logger.info("Deleting %s", fan_in_dir)
        shutil.rmtree(fan_in_dir)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logger.exception("Fan-in failed")
        sys.exit(1)
