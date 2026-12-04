"""The scratch dump: the manifest written at the manager's path, one upload per entry of
the root under the pod's dump location, and the policy's two switches.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from ag.adapters.fakes.memory.store import MemoryStore
from ag.adapters.fakes.memory.table_ops import MemoryTableOps
from ag.core.locations import StorageRoots, scratch_dump_location
from ag.core.pipeline import CALL_SEPARATOR
from ag.core.types import Location, PodRole
from ag.staging.scratch import ScratchFileManager
from ag.staging.transfer import ScratchDumpPolicy, dump_scratch, write_manifest
from ag.staging.workspace import MANIFEST_FILE_NAME

STAGE = "n100/road/thin_roads"
CALL = f"{STAGE}{CALL_SEPARATOR}dissolve"
ROOTS = StorageRoots(payloads="/payloads", run_scratch="/run_scratch")
RUN_ID = "run_3"


class Recording:
    """An `ArchiveClient` that records what it was asked to move."""

    def __init__(self) -> None:
        self.uploads: list[tuple[str, Location]] = []

    def upload(self, *, local_path: str, location: Location) -> None:
        self.uploads.append((local_path, location))

    def download(self, *, location: Location, local_path: str) -> None:
        raise AssertionError("the dump downloads nothing")


def manager(root: Path) -> ScratchFileManager:
    made = ScratchFileManager(
        root=str(root),
        stage=STAGE,
        calls=(CALL,),
        role=PodRole.POD,
        partition_index=0,
        table=MemoryTableOps(store=MemoryStore()),
    )
    made.create_workspaces()
    scope = made.scope_for(CALL)
    scope("dissolved")
    scope.child("build_topology")("nodes")
    return made


def test_the_manifest_is_json_keyed_by_path_with_each_entry(tmp_path: Path) -> None:
    made = manager(tmp_path)

    write_manifest(made)

    written = json.loads(Path(made.manifest_path()).read_text(encoding="utf-8"))
    assert set(written) == set(made.manifest())
    nodes = written[
        os.path.join(made.operation_workspace(CALL), "build_topology__nodes")
    ]
    assert nodes == {
        "path": os.path.join(made.operation_workspace(CALL), "build_topology__nodes"),
        "call": CALL,
        "trail": ["build_topology"],
        "leaf": "nodes",
        "window": 0,
    }


def test_the_dump_uploads_every_entry_of_the_root_under_the_pod_location(
    tmp_path: Path,
) -> None:
    made = manager(tmp_path)
    archive = Recording()

    dump_scratch(
        manager=made,
        roots=ROOTS,
        run_id=RUN_ID,
        policy=ScratchDumpPolicy(),
        failed=False,
        archive=archive,
    )

    destination = scratch_dump_location(ROOTS, RUN_ID, STAGE, made.pod_stem)
    assert destination == f"/run_scratch/{RUN_ID}/{STAGE}/_scratch/pod00000"
    entries = sorted(os.listdir(tmp_path))
    assert MANIFEST_FILE_NAME in entries
    assert os.path.basename(made.loose_files()) in entries
    assert archive.uploads == [
        (os.path.join(str(tmp_path), entry), f"{destination}/{entry}")
        for entry in entries
    ]


@pytest.mark.parametrize(
    ("policy", "failed"),
    [
        (ScratchDumpPolicy(enabled=False), True),
        (ScratchDumpPolicy(on_failure_only=True), False),
    ],
)
def test_the_policy_can_keep_the_dump_off(
    tmp_path: Path, policy: ScratchDumpPolicy, failed: bool
) -> None:
    made = manager(tmp_path)
    archive = Recording()

    dump_scratch(
        manager=made,
        roots=ROOTS,
        run_id=RUN_ID,
        policy=policy,
        failed=failed,
        archive=archive,
    )

    assert archive.uploads == []
    assert not os.path.exists(made.manifest_path())


def test_on_failure_only_dumps_a_failed_pod(tmp_path: Path) -> None:
    made = manager(tmp_path)
    archive = Recording()

    dump_scratch(
        manager=made,
        roots=ROOTS,
        run_id=RUN_ID,
        policy=ScratchDumpPolicy(on_failure_only=True),
        failed=True,
        archive=archive,
    )

    assert archive.uploads
