"""Getting a pod's scratch out: the dump, and the policy that says when.

What: `ScratchDumpPolicy`, whether the pod's scratch root is kept at exit, by default
always; `dump_scratch`, which writes the manifest at the manager's manifest path and
uploads every entry of the scratch root under the dump location through the
`ArchiveClient` it is handed; `write_manifest`, the manifest as JSON keyed by path.

How: the dump copies the tree as it is, one upload per top-level entry of the root, so a
geodatabase, which is a directory, crosses as a directory. The manifest goes first, as
JSON keyed by the issued path with the call, trail, leaf and digest window of each, so a
reader of the dump can resolve any shortened name. Whether a location is a directory on
a volume or an object in a store is the client's: a client over an object store packs a
directory into one object, and this module does not know. The destination comes from
`scratch_dump_location`, one prefix per pod, so which pod misbehaved stays visible.

Why: packing a geodatabase per hop costs CPU, wall clock and a class of lock bugs, so
packing stays at the stage boundary and belongs to the object-store client (ADR-0018
AR-R11; ADR-0021 ST-D26). The dump is always on by default because a stage that succeeds
with wrong data is when the trail is most wanted and least expected. Only `ag.runtime`
imports this module (import row 9), and it is the one place a scratch path meets a
location.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass

from ag.core.locations import StorageRoots, scratch_dump_location
from ag.core.types import RunId
from ag.ports.archive import ArchiveClient
from ag.staging.scratch import ScratchFileManager


@dataclass(frozen=True, slots=True, kw_only=True)
class ScratchDumpPolicy:
    """Whether the pod's scratch root is dumped at exit: always, by default, or on a
    failure only. Each dump is small against the afternoon of not having it."""

    enabled: bool = True
    on_failure_only: bool = False


def dump_scratch(
    *,
    manager: ScratchFileManager,
    roots: StorageRoots,
    run_id: RunId,
    policy: ScratchDumpPolicy,
    failed: bool,
    archive: ArchiveClient,
) -> None:
    """Writes the manifest, then uploads every entry of the scratch root under the pod's
    dump location; does nothing when the policy says so."""
    if not policy.enabled or (policy.on_failure_only and not failed):
        return
    write_manifest(manager)
    destination = scratch_dump_location(roots, run_id, manager.stage, manager.pod_stem)
    for entry in sorted(os.listdir(manager.root)):
        archive.upload(
            local_path=os.path.join(manager.root, entry),
            location=f"{destination}/{entry}",
        )


def write_manifest(manager: ScratchFileManager) -> None:
    """The manifest as JSON at the manager's manifest path: every issued path against
    its call, trail, leaf and window, keys sorted so two dumps diff."""
    entries = {path: asdict(issued) for path, issued in manager.manifest().items()}
    with open(manager.manifest_path(), "w", encoding="utf-8") as stream:
        json.dump(entries, stream, indent=2, sort_keys=True)
