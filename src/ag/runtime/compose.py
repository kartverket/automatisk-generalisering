"""The one composition of a toolbox from port instances.

What: `PortSet`, the four processing ports as instances typed by their Protocols;
`build_toolbox`, which assembles the `Toolbox` from one; `arcpy_ports`, the set over the
ArcPy adapter on a session this module opens, and `ports_on`, the same set over a session
the caller holds; `NoGraphOps`, what stands in the graph slot while `GraphOps` has no
members.

How: `build_toolbox` takes instances and never an adapter name, so the import contracts
and not a settings value decide which adapter a toolbox holds: this module cannot import
the fake (import row 18), and `ag.runtime.local` builds its `PortSet` from the fake and
passes it here. `arcpy_ports` opens the session through `open_session`, the process's
first engine import. `NoGraphOps` has no methods; the first method on `GraphOps` makes
the conformance assignment below a type error here, which is where the graph adapter then
has to be composed.

Why: one composition however many entries call it, so that anything that wraps a port
before an operation sees it is added once (ADR-0018 AR-D11, AR-D13; ADR-0020 OP-3).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ag.adapters.arcpy.cartographic_ops import ArcpyCartographicOps
from ag.adapters.arcpy.geometry_ops import ArcpyGeometryOps
from ag.adapters.arcpy.session import ArcpySession, open_session
from ag.adapters.arcpy.table_ops import ArcpyTableOps
from ag.adapters.storage.filesystem import FilesystemArchiveClient
from ag.adapters.storage.router import StorageRouter
from ag.adapters.storage.s3 import S3ArchiveClient
from ag.ports.archive import ArchiveClient
from ag.ports.cartographic_ops import CartographicOps
from ag.ports.geometry_ops import GeometryOps
from ag.ports.graph_ops import GraphOps
from ag.ports.table_ops import TableOps
from ag.ports.toolbox import Toolbox
from ag.runtime.env import Settings


@dataclass(frozen=True, slots=True, kw_only=True)
class PortSet:
    """The four processing ports as instances, each typed by its Protocol."""

    geometry: GeometryOps
    table: TableOps
    cartographic: CartographicOps
    graph: GraphOps


class NoGraphOps:
    """Stands in the graph slot while `GraphOps` declares no method; satisfies the empty
    Protocol by having nothing. Its first method fails the assignment below."""


def build_toolbox(*, ports: PortSet) -> Toolbox:
    """The toolbox over `ports`; the whole composition, and the only one."""
    return Toolbox(
        geometry=ports.geometry,
        table=ports.table,
        cartographic=ports.cartographic,
        graph=ports.graph,
    )


def arcpy_ports() -> PortSet:
    """The ports over the ArcPy adapter, on a session opened here."""
    return ports_on(open_session())


def ports_on(session: ArcpySession) -> PortSet:
    """The ports over the ArcPy adapter on `session`: what `arcpy_ports` composes once it
    has opened the session, and what a test process, which holds its one session already,
    composes directly (ADR-0018 AR-D27)."""
    return PortSet(
        geometry=ArcpyGeometryOps(session=session),
        table=ArcpyTableOps(session=session),
        cartographic=ArcpyCartographicOps(session=session),
        graph=NoGraphOps(),
    )


def archive_client(settings: Settings) -> ArchiveClient:
    """Composes storage adapters from settings; the router selects by location scheme."""
    object_store = settings.object_store
    if object_store is None:
        return StorageRouter(filesystem=FilesystemArchiveClient())
    return StorageRouter(
        filesystem=FilesystemArchiveClient(),
        s3=S3ArchiveClient(
            endpoint=object_store.endpoint,
            access_key=object_store.access_key,
            secret_key=object_store.secret_key,
            secure=object_store.secure,
        ),
    )


if TYPE_CHECKING:
    _conformance: GraphOps = NoGraphOps()
