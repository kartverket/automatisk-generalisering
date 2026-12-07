"""Every remote path in the system, built in one module.

What: `StorageRoots`, the two prefixes every run-scoped path is built on, carried by the
settings; `archive_location`, where a published product lives, declared on its identity;
`source_location`, where an external input is read from, declared on its root;
`scratch_location`, where an unpublished stage output goes; `payload_location`, where a
partition payload lives between fan-out, a worker and fan-in; `scratch_dump_location`,
where a pod's whole scratch root goes when the dump policy is on.

How: a run-scoped path is the root, the run id, the producing stage's qualified name and
the object or pod it is for. A payload has two shapes: per partition, `part-<index>` with
five digits, and shared, for a context input every worker reads, so that an unpartitioned
input is transferred once and not once per pod. The dump location takes the stage's
qualified name as an opaque string and the pod stem the scratch manager renders, so a
pod's workspaces stay apart from every other pod's.

Why: fan-out writes partition i's payload where worker i will look, and worker i writes
its output where fan-in will look, so three components compute the same name; one
function each keeps them from drifting. A published product's location outlives the run
and is declared, not derived. ADR-0021 ST-D8, ST-D26.
"""

from __future__ import annotations

from dataclasses import dataclass

from ag.core.data_objects import DataObject, Derived, OriginRoot, ProductIdentity
from ag.core.pipeline import Stage
from ag.core.types import Location, RunId

PARTITION_INDEX_DIGITS = 5
"""Width of the partition index in a payload location, zero-padded so payloads sort."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StorageRoots:
    """The prefixes every run-scoped path is built on, one set per deployment, read once
    by the settings. A pod receives a finished `Location`, never these."""

    payloads: Location
    run_scratch: Location


def archive_location(identity: ProductIdentity) -> Location:
    """Where a published product lives: declared on its identity, never derived from a run."""
    return identity.location


def source_location(root: OriginRoot) -> Location:
    """Where an external input, or another pipeline's product, is read from: declared."""
    return root.location


def scratch_location(
    roots: StorageRoots, run_id: RunId, stage: Stage, obj: Derived
) -> Location:
    """Where an unpublished stage output goes, keyed by the producing stage and not by
    the object's origin. Retention on this prefix is the resume window."""
    return f"{roots.run_scratch}/{run_id}/{stage.qualified_name}/{obj.name}"


def payload_location(
    roots: StorageRoots,
    run_id: RunId,
    stage: Stage,
    obj: DataObject,
    partition_index: int | None,
) -> Location:
    """Where a partition payload lives: per partition when `partition_index` is given,
    shared when it is None, which is what a context input every worker reads takes."""
    name = obj.name if isinstance(obj, Derived) else obj.dataset
    base = f"{roots.payloads}/{run_id}/{stage.qualified_name}"
    if partition_index is None:
        return f"{base}/shared/{name}"
    return f"{base}/part-{partition_index:0{PARTITION_INDEX_DIGITS}d}/{name}"


def scratch_dump_location(
    roots: StorageRoots, run_id: RunId, stage: str, pod_stem: str
) -> Location:
    """Where one pod's scratch root is dumped: under the stage's qualified name, kept
    apart per pod, since which pod misbehaved is most of the diagnostic value."""
    return f"{roots.run_scratch}/{run_id}/{stage}/_scratch/{pod_stem}"
