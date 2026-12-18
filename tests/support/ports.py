"""The port surface, found by import: every Protocol declared under `ag.ports`.

What: `port_protocols` yields `(name, Protocol)` for every Protocol class defined in a
module under `ag.ports`, the package walked with `pkgutil` so a new port module is seen
the day it lands. Shared by the static checks that must cover the whole surface, the
row-shape check and the cell-registry completeness check, so a port cannot be known to
one and not the other. ADR-0017 RS-D14.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from collections.abc import Iterator
from types import ModuleType

import ag.ports


def _modules() -> Iterator[ModuleType]:
    for info in pkgutil.iter_modules(ag.ports.__path__, prefix="ag.ports."):
        yield importlib.import_module(info.name)


def port_protocols() -> Iterator[tuple[str, type]]:
    """Every Protocol class declared in a module under `ag.ports`, with its name."""
    for module in _modules():
        for name, obj in vars(module).items():
            if (
                inspect.isclass(obj)
                and obj.__module__ == module.__name__
                and bool(getattr(obj, "_is_protocol", False))
            ):
                yield name, obj
