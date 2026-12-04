"""The names of the two entry modules, for whoever dispatches a pod.

What: `POD_ENTRY`, the module a Job runs with `python -m`; `LOCAL_ENTRY`, the local
runner. Each entry's `__name__` equals its constant, which a unit test asserts.

Why: the orchestrator names a pod's entry module and imports no pod-side code (import row
15), so the names live in a module that imports nothing of it. Both entries run in module
form, which keeps their own names out of `__main__` (ADR-0018 AR-D25, AR-D27).
"""

from __future__ import annotations

POD_ENTRY = "ag.runtime.pod_entry"
"""The entry a Job runs: a stage on the engine."""

LOCAL_ENTRY = "ag.runtime.local"
"""The entry a developer runs: the same stage function on the fake."""
