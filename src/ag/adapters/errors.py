"""The error every adapter may raise for a defect of its own.

What: `AdapterDefectError(AgError)`, raised when an adapter finds its own precondition
broken: the state it owns is not what it requires, through no fault of the caller's
arguments and no failure of the engine.

Why: a tool failure leaves an adapter as `EngineError` and a broken caller contract as
`PortContractError`, both under `ag.ports`; a defect in how the adapter itself was set up
is neither, and a caller that handles a run failure should be able to tell it apart.
Every adapter may import this module (import row 7).
"""

from __future__ import annotations

from ag.core.errors import AgError


class AdapterDefectError(AgError):
    """An adapter's own precondition is broken; neither the caller nor the engine did it."""
