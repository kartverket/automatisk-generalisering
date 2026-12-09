"""`compose.build_toolbox` passes the instances it is given through, `arcpy_ports`
composes the ArcPy adapter on the engine `open_session` imports, here the fake, and
`ports_on` composes it on a session the caller holds.
"""

from __future__ import annotations

from ag.adapters.arcpy._base import ArcpyPortBase
from ag.adapters.arcpy.session import open_session
from ag.adapters.fakes.memory.store import MemoryStore
from ag.runtime.compose import NoGraphOps, arcpy_ports, build_toolbox, ports_on
from ag.runtime.local import memory_ports
from tests.support.fake_arcpy import FakeEngine, engine_import


def test_the_toolbox_holds_the_instances_it_was_given() -> None:
    ports = memory_ports(MemoryStore())

    toolbox = build_toolbox(ports=ports)

    assert toolbox.geometry is ports.geometry
    assert toolbox.table is ports.table
    assert toolbox.cartographic is ports.cartographic
    assert toolbox.graph is ports.graph
    assert isinstance(toolbox.graph, NoGraphOps)


def test_arcpy_ports_share_one_session_on_the_engine_the_import_served() -> None:
    engine = FakeEngine()
    with engine_import(engine):
        ports = arcpy_ports()

    for port in (ports.geometry, ports.table, ports.cartographic):
        assert isinstance(port, ArcpyPortBase)
    assert isinstance(ports.graph, NoGraphOps)
    assert engine.env.overwriteOutput is True


def test_ports_on_composes_the_adapter_over_the_session_given() -> None:
    engine = FakeEngine()
    with engine_import(engine):
        session = open_session()

    ports = ports_on(session)

    for port in (ports.geometry, ports.table, ports.cartographic):
        assert isinstance(port, ArcpyPortBase)
    assert isinstance(ports.graph, NoGraphOps)
