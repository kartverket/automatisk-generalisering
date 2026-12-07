"""The scratch manager: every path inside the pod scratch root, and nothing else.

What: `ScratchFileManager` names the stage workspace, one operation workspace per call,
the loose-files directory and the manifest file; materialises a declared handle into the
stage workspace and builds one `ScratchScope` per call, which the stage entry point binds
to that call; creates the workspaces through `TableOps.create_workspace` and the directory
itself; and keeps the manifest, every internal path it issued against the call, trail and
leaf it stands for. The developer's guide to scratch is `docs/user_guide/scratch.md`; a
change to this module is a change to that page.

How: a workspace stem is the rendered stage, or the rendered call identity, followed by
the pod stem, the role's value with the partition index on a partition pod, so a dump
sorts by stage and call and two pods' workspaces never share a name. With the stage
`n100/road/thin_roads` and the calls `dissolve` and `dissolve_2` on partition pod 3:

    n100_road_thin_roads__pod00003.gdb             declared handles
    n100_road_thin_roads__pod00003/                loose files
    n100_road_thin_roads_dissolve__pod00003.gdb    internal scratch of one call
    n100_road_thin_roads_dissolve_2__pod00003.gdb  the second call of the same operation

The stage and the call identities are opaque strings: `Stage` computes the identities,
the stage entry point binds one scope and one materialiser per call with the identity as
the scope's namespace, and the manager only renders them, refusing a call it was not given
and any two of the stage and the calls whose rendered names agree without regard to case. Every path
the manager issues enters a map keyed on the casefolded path, because the engine treats
two names that differ only in case as one and, with overwrite on, the second silently
replaces the first (A34): a repeated (trail, leaf) in one call raises, a declared handle
whose name is case-equal to another's raises, and the same declared handle asked twice
gets the same path. A layer name over the limit is shortened by `workspace.render_trail`
and carries a window of the full name's digest; when the shortened name is taken by a
different trail the manager tries the next window, raises when all are taken, and
records the window in the manifest, so a reader can reproduce the name. Every workspace
path and the manifest path are settled in the constructor, so a bad name fails before
anything is created. No timestamps: the root starts empty and dies with the pod, and a
deterministic path is one that two runs' listings can be diffed on.

Why: the call sits in the workspace and not in the layer name, so a trail keeps the
whole layer-name budget. The manager holds the paths and `workspace.py` the spellings,
so no caller learns the format. Creation goes through the toolbox's `TableOps`, so
staging imports no engine (A5.7, import row 9); the loose-files directory is an ordinary
directory, `os.makedirs` makes it, and `FileExistsError` refuses a taken path as the
port refuses a taken workspace path. ADR-0021 ST-D26 names the role segments; B37 asks
what a stage's identity is.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ag.core.errors import ErrorContext
from ag.core.handles import ScratchHandle, ScratchScope
from ag.core.types import DataType, PodRole
from ag.ports.table_ops import TableOps
from ag.staging.errors import StagingError, WorkspaceError
from ag.staging.workspace import (
    DIGEST_WINDOWS,
    FORMAT,
    Digest,
    join,
    loose_files_path,
    manifest_path,
    name_digest,
    render_identity,
    render_trail,
    workspace_path,
)

STEM_SEPARATOR = "__"
"""Between the rendered identity and the pod stem in a workspace name. Two underscores
so the pod stem reads apart from the identity, whose own separators render as one."""

PARTITION_INDEX_DIGITS = 5
"""Width of the partition index in a pod stem, zero-padded so pods sort by index."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Issued:
    """One internal path and what it stands for: the call identity, the trail, the leaf,
    and the digest window the name carries when it was shortened. The manifest's value;
    `window` is what lets a reader reproduce a shortened name."""

    path: str
    call: str
    trail: tuple[str, ...]
    leaf: str
    window: int

    @property
    def identity(self) -> tuple[str, ...]:
        """(call identity, *trail, leaf): what makes two issues the same name."""
        return (self.call, *self.trail, self.leaf)


class ScratchFileManager:
    """Owns every path in the pod's scratch root. See the module docstring."""

    def __init__(
        self,
        *,
        root: str,
        stage: str,
        calls: Sequence[str],
        role: PodRole,
        partition_index: int | None = None,
        table: TableOps,
        digest: Digest = name_digest,
    ) -> None:
        if (partition_index is None) == (role is PodRole.POD):
            raise StagingError(
                f"role {role.value!r} with partition index {partition_index!r}: only a "
                f"{PodRole.POD.value!r} pod has an index, and every one does."
            )
        self._table = table
        self._root = root
        self._stage = stage
        pod = _pod_stem(role, partition_index)
        self._pod_stem = pod
        self._manifest_path = manifest_path(root)
        self._stage_workspace = workspace_path(
            root, f"{render_identity(stage)}{STEM_SEPARATOR}{pod}"
        )
        self._workspaces = {
            call: workspace_path(root, f"{stem}{STEM_SEPARATOR}{pod}")
            for call, stem in _render_calls(calls, stage=stage).items()
        }
        self._digest = digest
        self._issued: dict[str, Issued] = {}
        self._declared: dict[str, ScratchHandle] = {}

    @property
    def root(self) -> str:
        """The pod scratch root every path here sits under."""
        return self._root

    @property
    def stage(self) -> str:
        """The stage's qualified name this pod runs, as given: opaque here."""
        return self._stage

    @property
    def pod_stem(self) -> str:
        """The pod's stem, the role's value with the partition index on a partition pod;
        what keeps two pods' workspaces, and two pods' dumps, apart."""
        return self._pod_stem

    @property
    def calls(self) -> tuple[str, ...]:
        """The call identities this pod runs, in declaration order."""
        return tuple(self._workspaces)

    def stage_workspace(self) -> str:
        """The workspace every declared handle lives in."""
        return self._stage_workspace

    def operation_workspace(self, call: str) -> str:
        """The workspace holding the internal scratch of `call`."""
        workspace = self._workspaces.get(call)
        if workspace is None:
            raise StagingError(
                f"call identity {call!r} is not one this pod runs: {self.calls!r}."
            )
        return workspace

    def loose_files(self) -> str:
        """The directory for files a geodatabase cannot hold, beside the stage
        workspace."""
        return loose_files_path(self._stage_workspace)

    def manifest_path(self) -> str:
        """Where the manifest is written at the dump: at the root, beside the
        workspaces, since a geodatabase cannot hold it and the loose-files directory is
        the stage's."""
        return self._manifest_path

    def handle(self, declared: ScratchHandle) -> ScratchHandle:
        """`declared` materialised into the stage workspace under its own name, no
        trail: the name is a class attribute and unique in the stage by construction.
        A second handle whose name is case-equal is refused; the same handle again gets
        the same path."""
        path = join(self._stage_workspace, declared.name)
        key = path.casefold()
        before = self._declared.setdefault(key, declared)
        if before != declared:
            raise WorkspaceError(
                f"{declared!r} would be at {path!r}, which {before!r} already holds "
                "without regard to case; the engine treats the two names as one.",
                context=ErrorContext(handle=path),
            )
        return declared.materialize(path)

    def scope_for(self, call: str) -> ScratchScope:
        """The root scope handed to `call`: its trail starts empty, since the call is
        already in its workspace, and its namespace is the call identity."""
        workspace = self.operation_workspace(call)

        def materialize(trail: tuple[str, ...], leaf: str, data_type: DataType) -> str:
            identity = _casefolded((call, *trail, leaf))
            for window in range(DIGEST_WINDOWS):
                layer = render_trail(trail, leaf, window=window, digest=self._digest)
                path = join(workspace, layer)
                key = path.casefold()
                before = self._issued.get(key)
                if before is None:
                    self._issued[key] = Issued(
                        path=path, call=call, trail=trail, leaf=leaf, window=window
                    )
                    return path
                if _casefolded(before.identity) == identity:
                    raise WorkspaceError(
                        f"scratch path {path!r} was already issued in this pod for "
                        f"{before.identity!r}; a repeated leaf within one scope is a "
                        "mistake, and the engine treats two names differing only in "
                        "case as one. Use scratch.child(...) where two tools need the "
                        "same leaf.",
                        context=ErrorContext(handle=path),
                    )
            raise WorkspaceError(
                f"every one of the {DIGEST_WINDOWS} shortened names for "
                f"{(call, *trail, leaf)!r} is taken by another trail in this pod.",
                context=ErrorContext(handle=join(workspace, render_trail(trail, leaf))),
            )

        return ScratchScope(namespace=call, trail=(), materialize=materialize)

    def manifest(self) -> Mapping[str, Issued]:
        """Every internal path issued, against what it stands for. Shipped with the
        scratch dump so a rendered name, shortened or not, is always readable back."""
        return {issued.path: issued for issued in self._issued.values()}

    def create_workspaces(self) -> None:
        """Creates the stage workspace, one workspace per call and the loose-files
        directory, each once; a taken path is the port's or the filesystem's refusal."""
        self._table.create_workspace(path=self._stage_workspace, fmt=FORMAT)
        for workspace in self._workspaces.values():
            self._table.create_workspace(path=workspace, fmt=FORMAT)
        os.makedirs(self.loose_files())


def _casefolded(parts: tuple[str, ...], /) -> tuple[str, ...]:
    """`parts` casefolded one by one, for comparing identities as the engine would."""
    return tuple(part.casefold() for part in parts)


def _pod_stem(role: PodRole, partition_index: int | None, /) -> str:
    """The role's value, with the partition index zero-padded on a partition pod."""
    if partition_index is None:
        return role.value
    return f"{role.value}{partition_index:0{PARTITION_INDEX_DIGITS}d}"


def _render_calls(calls: Sequence[str], *, stage: str) -> dict[str, str]:
    """Each call identity against its rendered stem. A repeated identity is refused, and
    so is a stem that agrees, without regard to case, with another call's or with the
    stage's: the stage and every call share one pod stem, so equal stems would be one
    workspace."""
    stems: dict[str, str] = {}
    seen: dict[str, str] = {render_identity(stage).casefold(): stage}
    for call in calls:
        if call in stems:
            raise StagingError(f"call identity {call!r} is given twice.")
        stem = render_identity(call)
        other = seen.setdefault(stem.casefold(), call)
        if other != call:
            raise WorkspaceError(
                f"identities {other!r} and {call!r} both render to the workspace name "
                f"{stem!r} without regard to case.",
                context=ErrorContext(handle=stem),
            )
        stems[call] = stem
    return stems
