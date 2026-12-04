"""Errors raised in `ag.runtime`: a stage run, its settings and its data.

What: `StageRunError(AgError)`, the base of what a stage run raises; `OutputMissing`, an
operation returned without producing a declared output, or produced one of another kind;
`StageInputMissing`, a stage input is not in the stage workspace when the operations
start; `SettingsError`, the environment or the command line does not give a setting the
run needs, or gives one the parser refuses.

Why: a runtime guard fires in a pod, not at import, so it is an `AgError` with a context
and not a builtin. Only `ag.runtime` imports these; a layer below cannot name them.
"""

from __future__ import annotations

from ag.core.errors import AgError


class StageRunError(AgError):
    """A failure of one stage run that the runtime itself detected."""


class OutputMissing(StageRunError):
    """An operation returned without producing what it declared, or produced another kind."""


class StageInputMissing(StageRunError):
    """A stage input is not in the stage workspace when the operations start."""


class SettingsError(AgError):
    """A setting the run needs is absent, or its value is not one the parser accepts."""
