"""The recording spy: a toolbox that records every port call and computes nothing.

What: `recording_toolbox` builds a `Toolbox` whose four ports share one `Recorder`;
`PortCall` is one recorded call; `Recorder` holds the calls in order, the handles any
call has mentioned, and `undeclared`, the calls whose method no port Protocol declares.
`PORT_PROTOCOLS` maps each `Toolbox` field to its Protocol, read from the dataclass.

How: each port answers any method name through `__getattr__`, records the call and
returns the empty result `_EMPTY_RESULTS` holds for methods that return something, so an
operation body runs to its end whatever it calls. The table port answers the two catalog
methods for real: `exists` is true for a handle some port call has mentioned, the
catalog queries themselves not counting, so a declared output an operation never passes
anywhere fails the output sweep as it would in a pod; `data_type_of` echoes the handle's
declared type, so the sweep's kind check cannot fail here. Four `cast`s, one per port, because pyright cannot read `__getattr__` as satisfying
a Protocol; they are pinned in the cast-count test.

Why: pyright answers whether each call type-checks; this answers whether a whole stage
runs to completion through the stage entry without an operation reaching for something
no port offers, which is the question the surface-completeness run asks of every fixture
stage. It is not a fake: nothing is computed, `read_rows` yields no rows, so no
operation's logic is exercised, and the conformance suite is where the in-memory adapter
does that. ADR-0020 OP-3.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TypeIs, cast, get_type_hints

from ag.core.handles import ScratchHandle
from ag.core.types import DataType
from ag.ports.cartographic_ops import CartographicOps
from ag.ports.geometry_ops import GeometryOps
from ag.ports.graph_ops import GraphOps
from ag.ports.table_ops import TableOps
from ag.ports.toolbox import Toolbox

PORT_PROTOCOLS: Mapping[str, type] = get_type_hints(Toolbox)
"""`Toolbox` field name to the Protocol the field is typed by."""


def declares(port: str, method: str) -> bool:
    """Whether the Protocol behind `Toolbox.<port>` declares `method`."""
    found = getattr(PORT_PROTOCOLS[port], method, None)
    return inspect.isfunction(found) and not method.startswith("_")


@dataclass(frozen=True)
class PortCall:
    """One recorded call; `port` is the `Toolbox` field name."""

    port: str
    method: str
    arguments: Mapping[str, object]

    def render(self) -> str:
        """`geometry.select(input=roads, where=..., output=kept)`, handles by name."""
        shown = ", ".join(f"{k}={_render(v)}" for k, v in self.arguments.items())
        return f"{self.port}.{self.method}({shown})"


def _is_tuple(value: object) -> TypeIs[tuple[object, ...]]:
    """Narrows to a tuple of objects; `isinstance` alone would narrow to unknown items."""
    return isinstance(value, tuple)


def _render(value: object) -> str:
    if isinstance(value, ScratchHandle):
        return value.name
    if _is_tuple(value):
        return "(" + ", ".join(_render(v) for v in value) + ")"
    return repr(value)


@dataclass
class Recorder:
    """The shared log of one toolbox, and the handles any call has mentioned."""

    calls: list[PortCall] = field(default_factory=list[PortCall])
    written: set[ScratchHandle] = field(default_factory=set[ScratchHandle])

    def record(
        self,
        port: str,
        method: str,
        arguments: Mapping[str, object],
        *,
        mentions: bool = True,
    ) -> None:
        """Appends the call; with `mentions`, every handle among the arguments counts as
        present afterwards. A catalog query passes False: asking whether a handle exists
        is not a mention, or the answer would be yes from the asking on."""
        self.calls.append(PortCall(port=port, method=method, arguments=arguments))
        if mentions:
            for value in arguments.values():
                self._note(value)

    def _note(self, value: object) -> None:
        """A handle in any call counts as present afterwards: reading and writing are
        not told apart, so an operation that reads what it should have written passes,
        and an operation that never mentions a declared output does not."""
        if isinstance(value, ScratchHandle):
            self.written.add(value)
        elif _is_tuple(value):
            for item in value:
                self._note(item)

    def since(self, mark: int) -> tuple[PortCall, ...]:
        return tuple(self.calls[mark:])

    def undeclared(self) -> tuple[PortCall, ...]:
        """The calls whose method no port Protocol declares, in call order."""
        return tuple(c for c in self.calls if not declares(c.port, c.method))


_EMPTY_RESULTS: Mapping[str, object] = {
    TableOps.read_rows.__name__: (),
    "degree": dict[int, int](),
    "connected_components": (),
}
"""The return value of each method some fixture operation uses the result of: empty, in
the shape the caller expects, since nothing was computed, so an operation's
row-processing branch does not execute here. Every other method returns None, which is
what a method that writes a handle returns. The two graph names are strings because no
Protocol declares them yet; they become references with `GraphOps`. An entry is added when
an operation first uses a result, and the surface-completeness run's test is where the
missing entry shows, as a failure in that operation's body."""


class _RecordingPort:
    """Records any method call and returns the declared empty result."""

    def __init__(self, name: str, recorder: Recorder) -> None:
        self._name = name
        self._recorder = recorder

    def __getattr__(self, method: str) -> Callable[..., object]:
        if method.startswith("_"):
            raise AttributeError(method)

        def call(**kwargs: object) -> object:
            self._recorder.record(self._name, method, kwargs)
            return _EMPTY_RESULTS.get(method)

        return call


class _RecordingTableOps(_RecordingPort):
    """The table port with the two catalog methods the output sweep asks answered."""

    def exists(self, *, input: ScratchHandle) -> bool:
        self._recorder.record(
            self._name, TableOps.exists.__name__, {"input": input}, mentions=False
        )
        return input in self._recorder.written

    def data_type_of(self, *, input: ScratchHandle) -> DataType:
        self._recorder.record(
            self._name, TableOps.data_type_of.__name__, {"input": input}, mentions=False
        )
        return input.data_type


def recording_toolbox() -> tuple[Toolbox, Recorder]:
    """A toolbox whose four ports share one recorder; see the module docstring for the
    casts."""
    recorder = Recorder()
    toolbox = Toolbox(
        geometry=cast("GeometryOps", _RecordingPort("geometry", recorder)),
        table=cast("TableOps", _RecordingTableOps("table", recorder)),
        cartographic=cast("CartographicOps", _RecordingPort("cartographic", recorder)),
        graph=cast("GraphOps", _RecordingPort("graph", recorder)),
    )
    return toolbox, recorder
