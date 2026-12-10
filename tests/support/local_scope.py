"""A scratch scope and a materialised handle over a plain directory, for calling an
operation's function directly.

What: `local_scope`, a `ScratchScope` whose internal handles land under `root` as
`<trail>__<leaf>`; `local`, a declared handle materialised to `<root>/<name>`. The
scratch manager adds workspaces, a name budget and a collision manifest; an operation
depends on none of that, only on a handle whose `__fspath__` is a path, so a test
supplies these two and nothing else.
"""

from __future__ import annotations

import posixpath

from ag.core.handles import ScratchHandle, ScratchScope
from ag.core.types import DataType

NAMESPACE = "tests.support.local_scope"
SEPARATOR = "__"


def local_scope(root: str) -> ScratchScope:
    """A scope whose handles are paths under `root`; no workspace is created."""

    def materialize(trail: tuple[str, ...], leaf: str, data_type: DataType) -> str:
        return posixpath.join(root, SEPARATOR.join((*trail, leaf)))

    return ScratchScope(namespace=NAMESPACE, trail=(), materialize=materialize)


def local(handle: ScratchHandle, root: str) -> ScratchHandle:
    """A declared handle pointed at `<root>/<name>`: the stage entry's job, by hand."""
    return handle.materialize(posixpath.join(root, handle.name))
