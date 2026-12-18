"""The local runner: the same stage function as the pod entry, on the fake.

What: `main` runs one stage under a directory on the developer's machine:
`python -m ag.runtime.local --stage module:STAGE --root DIR [--run-id ID]
[--keep-scratch]`. `memory_ports` builds the `PortSet` over one `MemoryStore`, which is
why this is the only module in `ag` allowed to import `ag.adapters.fakes` (import row 18).

How: the command line becomes settings overrides keyed by the variable names in
`ag.runtime.env`, so this module reads no environment itself: the scratch root, the
payload root and the run-scratch root are three directories under `--root`, the run id
defaults to `DEFAULT_RUN_ID`, and `--keep-scratch` sets the flag. The ports go through the
same `build_toolbox` as the pod's, and the stage runs through the same `run_stage`, with
the storage router, which routes filesystem locations locally and configured S3 locations
to the object store. Nothing here asks where it runs. A stage with inputs stops at the
input check: nothing on the fake's command line puts a dataset into the stage workspace.

Why: a developer without the engine runs a stage's declarations and port-call sequence
from the same entry shape the pod uses (ADR-0018 Direction 6, AR-D11, AR-D25).
"""

from __future__ import annotations

import argparse
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass

from ag.adapters.fakes.memory.cartographic_ops import MemoryCartographicOps
from ag.adapters.fakes.memory.geometry_ops import MemoryGeometryOps
from ag.adapters.fakes.memory.store import MemoryStore
from ag.adapters.fakes.memory.table_ops import MemoryTableOps
from ag.runtime.compose import NoGraphOps, PortSet, build_toolbox
from ag.runtime.env import (
    FALSE,
    KEEP_SCRATCH,
    PAYLOAD_ROOT,
    RUN_ID,
    RUN_SCRATCH_ROOT,
    SCRATCH_ROOT,
    TRUE,
    read_settings,
)
from ag.runtime.stage_entry import run_stage
from ag.runtime.stage_ref import resolve
from ag.runtime.storage import archive_client

DEFAULT_RUN_ID = "local"
"""The run id when the command line gives none."""

SCRATCH_DIR = "scratch"
PAYLOADS_DIR = "payloads"
RUN_SCRATCH_DIR = "run_scratch"
"""The three roots under `--root`, named for the setting each becomes."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Options:
    """The command line, parsed."""

    stage: str
    root: str
    run_id: str
    keep_scratch: bool


def parse(argv: Sequence[str] | None = None) -> Options:
    parser = argparse.ArgumentParser(prog=f"python -m {__name__}")
    parser.add_argument("--stage", required=True, help="module:STAGE to run")
    parser.add_argument(
        "--root", required=True, help="the directory the run works under"
    )
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID, help="the run id")
    parser.add_argument(
        "--keep-scratch",
        action="store_true",
        help="keep the scratch root after the dump",
    )
    namespace = parser.parse_args(argv)
    return Options(
        stage=str(namespace.stage),
        root=str(namespace.root),
        run_id=str(namespace.run_id),
        keep_scratch=bool(namespace.keep_scratch),
    )


def overrides(options: Options) -> dict[str, str]:
    """The command line as settings overrides, keyed by the variable names."""
    return {
        SCRATCH_ROOT: os.path.join(options.root, SCRATCH_DIR),
        PAYLOAD_ROOT: os.path.join(options.root, PAYLOADS_DIR),
        RUN_SCRATCH_ROOT: os.path.join(options.root, RUN_SCRATCH_DIR),
        RUN_ID: options.run_id,
        KEEP_SCRATCH: TRUE if options.keep_scratch else FALSE,
    }


def memory_ports(store: MemoryStore) -> PortSet:
    """The ports over one in-memory store."""
    return PortSet(
        geometry=MemoryGeometryOps(store=store),
        table=MemoryTableOps(store=store),
        cartographic=MemoryCartographicOps(store=store),
        graph=NoGraphOps(),
    )


def main(argv: Sequence[str] | None = None) -> None:
    """Runs the stage named on the command line on the fake."""
    options = parse(argv)
    settings = read_settings(overrides(options))
    logging.basicConfig(level=settings.log_level)
    stage = resolve(options.stage)
    toolbox = build_toolbox(ports=memory_ports(MemoryStore()))
    run_stage(
        stage, settings=settings, toolbox=toolbox, archive=archive_client(settings)
    )


if __name__ == "__main__":
    main()
