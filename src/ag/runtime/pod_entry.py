"""The pod entry: one stage on the engine, composed from the settings.

What: `main` reads the settings, resolves the stage reference from the command line,
composes the toolbox over the ArcPy ports and the storage router, and calls
`run_stage`.

How: runs as a module, `python -m ag.runtime.pod_entry --stage module:STAGE`.
`compose.arcpy_ports` opens the session, which is the process's first engine import. The
archive client routes by location scheme; its S3 client is configured from the optional
object-store settings. Logging is configured once, at the level the settings give.

Why: ADR-0018 AR-D25, AR-D27; ADR-0021 ST-D26.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence

from ag.runtime.compose import arcpy_ports, build_toolbox
from ag.runtime.env import read_settings
from ag.runtime.stage_entry import run_stage
from ag.runtime.stage_ref import resolve

# MinIO must load expat before ArcPy loads its older bundled version.
from ag.runtime.storage import archive_client


def main(argv: Sequence[str] | None = None) -> None:
    """Runs the stage named on the command line on the engine."""
    parser = argparse.ArgumentParser(prog=f"python -m {__name__}")
    parser.add_argument("--stage", required=True, help="module:STAGE to run")
    reference = str(parser.parse_args(argv).stage)
    settings = read_settings()
    logging.basicConfig(level=settings.log_level)
    stage = resolve(reference)
    toolbox = build_toolbox(ports=arcpy_ports())
    run_stage(
        stage, settings=settings, toolbox=toolbox, archive=archive_client(settings)
    )


if __name__ == "__main__":
    main()
