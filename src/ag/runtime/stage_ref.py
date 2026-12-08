"""Resolves a `module:STAGE` reference into a `Stage`: the one import by string in `ag`.

What: `resolve` splits the reference on `REFERENCE_SEPARATOR`, refuses a module outside
`ag.generalization.` before importing anything, imports it, checks the imported module's
name again and returns the attribute, which must be a `Stage`.

How: three refusals run on the string before the import, since an import executes the
module: a module under the fake adapter, a module under the runtime, and any module not
under the allowed prefix, with its trailing dot, so the package itself and a sibling whose
name merely begins with it are refused. The name is checked again on the imported module,
so a module that rebinds `__name__` is caught. A missing attribute and an attribute that
is not a `Stage` are refused after the import. Every refusal is a `StageRunError`.

Why: the one module allowed to import by string is the one that takes a string from a
user, so without the prefix rule a command line could make a pod import and execute any
module, the fake adapter included, past every import contract; the static scan holds
`importlib` to this file (ADR-0018 AR-D11, AR-D25).
"""

from __future__ import annotations

from importlib import import_module

import ag.adapters
import ag.generalization
import ag.runtime
from ag.core.pipeline import Stage
from ag.runtime.errors import StageRunError

REFERENCE_SEPARATOR = ":"
"""Between the module and the attribute in a reference."""

ALLOWED_PREFIX = f"{ag.generalization.__name__}."
"""Every module a stage is resolved from starts with this, dot included."""

FAKES_PREFIX = f"{ag.adapters.__name__}.fakes."
"""The fake adapter, composed by the local runner alone and never run by reference."""

RUNTIME_PREFIX = f"{ag.runtime.__name__}."
"""The runtime itself, which declares no stage."""

_MISSING = object()


def resolve(reference: str) -> Stage:
    """The `Stage` a `module:STAGE` reference names; see the module docstring for what
    is refused and when."""
    module_name, separator, attribute = reference.partition(REFERENCE_SEPARATOR)
    if not separator or not module_name or not attribute:
        raise StageRunError(
            f"stage reference {reference!r} is not of the form "
            f"module{REFERENCE_SEPARATOR}STAGE."
        )
    _check_module_name(module_name, reference=reference)
    module = import_module(module_name)
    _check_module_name(module.__name__, reference=reference)
    found = getattr(module, attribute, _MISSING)
    if found is _MISSING:
        raise StageRunError(
            f"{reference!r}: module {module.__name__!r} has no attribute {attribute!r}."
        )
    if not isinstance(found, Stage):
        raise StageRunError(
            f"{reference!r} names a {type(found).__name__}, not a {Stage.__name__}."
        )
    return found


def _check_module_name(name: str, *, reference: str) -> None:
    """Refuses `name` unless it is under `ALLOWED_PREFIX`; the two refusals before it
    name what was asked for, so the message says why and not only that."""
    if name.startswith(FAKES_PREFIX):
        raise StageRunError(
            f"{reference!r}: the fake adapter is composed by the local runner alone and "
            "is never run by reference."
        )
    if name.startswith(RUNTIME_PREFIX):
        raise StageRunError(
            f"{reference!r}: a runtime module declares no stage and is never run by "
            "reference."
        )
    if not name.startswith(ALLOWED_PREFIX):
        raise StageRunError(
            f"{reference!r}: a stage is resolved only from a module under "
            f"{ALLOWED_PREFIX!r}."
        )
