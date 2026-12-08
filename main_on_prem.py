import argparse
import functools
import io
import json
import os
import sys
import logging
import time
import traceback
from datetime import datetime, timezone
from typing import Callable, Dict, ParamSpec, Tuple, TypeVar
from pathlib import Path
import shutil
import tempfile
import urllib3
from minio import Minio
from minio.error import S3Error, ServerError
from generalization.n100.road.pipeline_checkpoint import ScalityPipelineCheckpoint

logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO),
    format="%(asctime)s %(levelname)s: %(message)s",
)


logger = logging.getLogger(__name__)

P = ParamSpec("P")
R = TypeVar("R")

OPERATION_RETRY_ATTEMPTS = 6
OPERATION_RETRY_TOTAL_DELAY_S = 600
OPERATION_RETRY_DELAY_S = OPERATION_RETRY_TOTAL_DELAY_S / OPERATION_RETRY_ATTEMPTS
COMPLETED_OUTPUT_CUTOFF = datetime(2026, 10, 18, tzinfo=timezone.utc)
PVC_FAN_IN_ROOT = Path("/data/pvc_fan_in/")


def pvc_fan_in_dir(*, pipeline_name: str) -> Path:
    """Fan-in folder of one pipeline, so pipelines sharing the PVC never touch
    each other's partition outputs."""
    return PVC_FAN_IN_ROOT / pipeline_name


def output_archive_object_name(
    scale: str,
    obj: str,
    archive_name: str,
    job_completion_index: str | None,
) -> str:
    if job_completion_index:
        archive_name = f"{archive_name}_{job_completion_index}"
    return f"outputs/{scale}_{obj}/{archive_name}.gdb.zip"


def is_transient_error(error: BaseException) -> bool:
    """True for errors worth retrying: network failures and 5xx responses."""
    if isinstance(error, S3Error):
        return error.response.status >= 500
    if isinstance(error, ServerError):
        return error.status_code >= 500
    return isinstance(
        error,
        (
            urllib3.exceptions.HTTPError,
            ConnectionError,
            TimeoutError,
        ),
    )


def retry_on_transient_error(func: Callable[P, R]) -> Callable[P, R]:
    """Retry the whole operation, sleeping a fixed delay between attempts."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        for attempt in range(1, OPERATION_RETRY_ATTEMPTS + 1):
            try:
                return func(*args, **kwargs)
            except Exception as error:
                if not is_transient_error(error) or attempt == OPERATION_RETRY_ATTEMPTS:
                    raise
                logger.warning(
                    "%s failed (attempt %d/%d): %s. Retrying in %.1fs",
                    func.__name__,
                    attempt,
                    OPERATION_RETRY_ATTEMPTS,
                    error,
                    OPERATION_RETRY_DELAY_S,
                )
                time.sleep(OPERATION_RETRY_DELAY_S)
        raise AssertionError("unreachable")

    return wrapper


@retry_on_transient_error
def upload_file(
    client: Minio, bucket_name: str, object_name: str, file_path: str
) -> None:
    """Upload a local zip file, retrying the whole upload on transient errors."""
    client.fput_object(
        bucket_name=bucket_name,
        object_name=object_name,
        file_path=file_path,
        content_type="application/zip",
    )


@retry_on_transient_error
def get_object_last_modified(
    client: Minio, bucket_name: str, object_name: str
) -> datetime:
    """Return an object's last-modified timestamp, retrying transient errors."""
    return client.stat_object(
        bucket_name=bucket_name,
        object_name=object_name,
    ).last_modified


@retry_on_transient_error
def download_file(
    client: Minio, bucket_name: str, object_name: str, file_path: Path
) -> None:
    """Download an object to a local file, retrying the whole download on transient errors."""
    client.fget_object(
        bucket_name=bucket_name,
        object_name=object_name,
        file_path=str(file_path),
    )


def download_and_unzip(
    client: Minio, bucket_name: str, object_name: str, target_dir: Path
) -> None:
    """Download a zip archive from Scality and extract it into a per-archive
    subdirectory of target_dir, so archives with the same inner gdb name
    (one per completion index) do not overwrite each other."""
    target_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp_dir:
        zip_path = Path(tmp_dir) / Path(object_name).name
        logger.info("Downloading s3://%s/%s", bucket_name, object_name)
        download_file(client, bucket_name, object_name, zip_path)
        shutil.unpack_archive(zip_path, target_dir, format="zip")
    logger.info("Unzipped %s to %s", object_name, target_dir)


class RetryingScalityPipelineCheckpoint(ScalityPipelineCheckpoint):
    """Scality checkpoint whose save, load and delete retry on transient errors."""

    @retry_on_transient_error
    def save(self, step_name: str) -> None:
        super().save(step_name)

    @retry_on_transient_error
    def load(self) -> str | None:
        return super().load()

    @retry_on_transient_error
    def delete(self) -> None:
        super().delete()


def create_s3_client(
    endpoint_url: str,
    access_key: str,
    secret_key: str,
) -> Minio:
    """
    Create an S3-compatible client for Scality.
    """
    return Minio(endpoint=endpoint_url, access_key=access_key, secret_key=secret_key)


def upload_results_to_scality(
    client: Minio, bucket_name: str, local_path: Path, object_name: str
) -> None:
    """
    Upload a local ZIP file to a Scality bucket.

    Args:
        client: MinIO client instance.
        bucket_name: Name of the Scality bucket.
        local_zip_path: Path to local .zip file.
        object_name: Destination object name in the bucket.
                     If None, the local filename is used.

    Example:
        upload_zip_to_scality(
            client,
            bucket_name="my-bucket",
            local_zip_path="/tmp/archive.zip",
            object_name="backups/archive.zip"
        )
    """

    local_zip_path = shutil.make_archive(
        base_name=str(local_path),
        format="zip",
        root_dir=local_path.parent,
        base_dir=local_path.name,
    )

    logger.info(f"Uploading {local_zip_path} -> s3://{bucket_name}/{object_name}")

    """
    client.fput_object(
        bucket_name=bucket_name,
        object_name=object_name,
        file_path=local_zip_path,
        content_type="application/zip",
    )"""
    upload_file(client, bucket_name, object_name, local_zip_path)

    logger.info("ZIP upload completed.")


def upload_error_to_scality(
    client: Minio,
    bucket_name: str,
    error: BaseException,
    job_completion_index: str,
    prefix: str = "indexed_error_log",
) -> None:
    """
    Upload the full error (message and traceback) as a JSON file to Scality.

    Retried pods share the same completion index, so the pod name (HOSTNAME)
    is part of the object name to keep every attempt's log.
    Never raises: a failed upload must not mask the original pipeline error.
    """
    object_name = f"{prefix.strip('/')}/{job_completion_index}.json"
    payload = {
        "job_completion_index": job_completion_index,
        "error_type": type(error).__name__,
        "error_message": str(error),
        "traceback": "".join(
            traceback.format_exception(type(error), error, error.__traceback__)
        ),
    }
    data = json.dumps(payload, indent=2).encode("utf-8")

    try:
        client.put_object(
            bucket_name=bucket_name,
            object_name=object_name,
            data=io.BytesIO(data),
            length=len(data),
            content_type="application/json",
        )

        logger.info("Uploaded error file to s3://%s/%s", bucket_name, object_name)
    except Exception:
        logger.exception("Failed to upload error file to Scality")


def check_uid_gid():
    current_uid = os.getuid()
    current_gid = os.getgid()
    logger.info("current uid: %s current gid: %s", current_uid, current_gid)


def check_tmp_writable() -> None:
    with tempfile.NamedTemporaryFile(
        mode="w+",
        encoding="utf-8",
        dir="/tmp",
    ) as f:
        f.write("written to and read from /tmp")
        f.seek(0)
        content = f.read()
    logger.info(content)


# pipeline imports
def pipeline_n100_road(
    args: argparse.Namespace, checkpoint: ScalityPipelineCheckpoint | None = None
) -> None:
    from generalization.n100.road.data_preparation_2 import run as run_n100_road

    logger.info("Starting pipeline for %s", args)
    run_n100_road(checkpoint=checkpoint)


def pipeline_n10_arealdekke(args: argparse.Namespace) -> None:
    # from generalization.n10.arealdekke.orchestrator.arealdekke_orchestrator import run as run_n10_arealdekke
    logger.info("Starting pipeline for %s", args)
    # run_n10_arealdekke()


def pipeline_n100_buildings(
    args: argparse.Namespace, checkpoint: ScalityPipelineCheckpoint | None = None
) -> None:
    from generalization.n100.building.building_main import main as run_n100_buildings

    logger.info("Starting pipeline for %s", args)
    run_n100_buildings(checkpoint=checkpoint)


DISPATCH: Dict[Tuple[str, str], Callable[[argparse.Namespace], None]] = {
    ("n100", "road"): pipeline_n100_road,
    ("n10", "arealdekke"): pipeline_n10_arealdekke,
    ("n100", "building"): pipeline_n100_buildings,
}


def print_available() -> None:
    logger.info("Available pipelines:")
    for scale, obj in DISPATCH.keys():
        logger.info(f"  - scale={scale} object={obj}")


def parse_args():
    parser = argparse.ArgumentParser(description="Dispatch to pipelines")
    parser.add_argument(
        "--scale", type=str, default=os.getenv("SCALE"), help="Scale to run (env SCALE)"
    )
    parser.add_argument(
        "--object",
        dest="obj",
        type=str,
        default=os.getenv("OBJECT"),
        help="Object to process (env OBJECT)",
    )
    return parser.parse_args()


def main():
    """
    Temp function to test on prem solution
    """
    endpoint_url = os.environ.get("SCALITY_ENDPOINT")
    access_key = os.environ.get("scality_user")
    secret_key = os.environ.get("scality_pass")
    bucket_name = os.environ.get("SCALITY_BUCKET")

    args = parse_args()
    job_completion_index = None
    if os.environ.get("JOB_COMPLETION_INDEX"):
        job_completion_index = os.environ.get("JOB_COMPLETION_INDEX")
        os.environ["PARTITION_INDEX"] = job_completion_index

    check_uid_gid()
    check_tmp_writable()
    if not args.scale or not args.obj:
        logger.error("Error: --scale and --object required (or set SCALE/OBJECT env)")
        print_available()
        sys.exit()

    s3 = create_s3_client(
        endpoint_url=endpoint_url,
        access_key=access_key,
        secret_key=secret_key,
    )

    if job_completion_index:
        completion_object_names = [
            output_archive_object_name(
                scale=args.scale,
                obj=args.obj,
                archive_name="output",
                job_completion_index=job_completion_index,
            )
        ]
        if args.scale == "n100" and args.obj == "building":
            completion_object_names.append(
                output_archive_object_name(
                    scale=args.scale,
                    obj=args.obj,
                    archive_name="final_outputs",
                    job_completion_index=job_completion_index,
                )
            )

        for object_name in completion_object_names:
            try:
                last_modified = get_object_last_modified(
                    client=s3,
                    bucket_name=bucket_name,
                    object_name=object_name,
                )
            except S3Error as error:
                logger.info(
                    "S3 error when looking up last modified of output %s: %s",
                    object_name,
                    error,
                )
                break
            if last_modified < COMPLETED_OUTPUT_CUTOFF:
                break
        else:
            logger.info(
                "Skipping completion index %s: all indexed outputs were last "
                "modified at or after %s",
                job_completion_index,
                COMPLETED_OUTPUT_CUTOFF,
            )
            logger.info("Downloading to PVC")
            target_dir = (
                pvc_fan_in_dir(pipeline_name=os.environ["PIPELINE_NAME"])
                / job_completion_index
            )

            if target_dir.exists():
                logger.info(
                    "%s already exists in PVC",
                    job_completion_index,
                )
                return

            objects_to_download = [
                object_name
                for object_name in completion_object_names
                if args.obj != "building" or "final_outputs" in object_name
            ]

            for object_name in objects_to_download:
                download_and_unzip(
                    client=s3,
                    bucket_name=bucket_name,
                    object_name=object_name,
                    target_dir=target_dir,
                )
                logger.info("Downloaded %s to PVC %s", object_name, target_dir)
            return

    key = (args.scale, args.obj)
    handler = DISPATCH.get(key)
    if handler is None:
        logger.error(f"No pipeline for scale={args.scale} object={args.obj}")
        print_available()
        sys.exit()

    from env_setup.project_layout import ProjectLayout
    from paths import GIS_OUTPUTS_ROOT

    layout = ProjectLayout(output_root=GIS_OUTPUTS_ROOT)
    output_gdb_path = layout.gdb(scale=args.scale, name=args.obj)
    if job_completion_index:
        namespace = f"{args.scale}_{args.obj}_{job_completion_index}"
    else:
        namespace = f"{args.scale}_{args.obj}"
    checkpoint = RetryingScalityPipelineCheckpoint(
        client=s3,
        bucket_name=bucket_name,
        gdb_path=output_gdb_path,
        namespace=namespace,
    )
    try:
        handler(args, checkpoint=checkpoint)
    except Exception as e:
        logger.exception(f"Pipeline failed: {e}")
        if job_completion_index:
            upload_error_to_scality(
                client=s3,
                bucket_name=bucket_name,
                error=e,
                job_completion_index=job_completion_index,
            )
        sys.exit(1)

    object_name = output_archive_object_name(
        scale=args.scale,
        obj=args.obj,
        archive_name="output",
        job_completion_index=job_completion_index,
    )
    upload_results_to_scality(
        client=s3,
        bucket_name=bucket_name,
        local_path=output_gdb_path,
        object_name=object_name,
    )
    if args.scale == "n100" and args.obj == "building":
        final_outputs_object_name = output_archive_object_name(
            scale=args.scale,
            obj=args.obj,
            archive_name="final_outputs",
            job_completion_index=job_completion_index,
        )
        upload_results_to_scality(
            client=s3,
            bucket_name=bucket_name,
            local_path=layout.gdb(scale="n100", name="final_outputs"),
            object_name=final_outputs_object_name,
        )

        # copy final outputs to fan-in dir too
        shutil.copytree(
            layout.gdb(scale="n100", name="final_outputs"),
            pvc_fan_in_dir(pipeline_name=args.pipeline_name),
        )
        return

    # add results in fan-in dir
    shutil.copytree(output_gdb_path, pvc_fan_in_dir(pipeline_name=args.pipeline_name))


if __name__ == "__main__":
    main()
